#include "stdbin_thread.h"

#ifdef _WIN32
#  include <winsock2.h>
#  include <ws2tcpip.h>
   using socklen_t = int;
#else
#  include <sys/socket.h>
#  include <netinet/in.h>
#  include <unistd.h>
#  define INVALID_SOCKET (-1)
#  define SOCKET_ERROR   (-1)
#  define closesocket    close
   using SOCKET = int;
#endif

#include <chrono>
#include <cstdio>
#include <cstring>

static constexpr size_t BUF_SIZE = 4096;

void StdbinThread::start(uint16_t udp_port,
                         std::function<void(const StdbinFrame&)> callback,
                         std::function<void(double, uint16_t, const uint8_t*, uint16_t)> raw_cb) {
    if (running_.load()) return;
    running_.store(true);
    thread_ = std::thread(&StdbinThread::run, this, udp_port,
                          std::move(callback), std::move(raw_cb));
}

void StdbinThread::stop() {
    running_.store(false);
    if (thread_.joinable()) thread_.join();
}

bool StdbinThread::latest(StdbinFrame& out) const {
    std::lock_guard<std::mutex> lk(mtx_);
    if (!has_frame_) return false;
    out = latest_;
    return true;
}

void StdbinThread::run(uint16_t port,
                       std::function<void(const StdbinFrame&)> cb,
                       std::function<void(double, uint16_t, const uint8_t*, uint16_t)> raw_cb) {
    SOCKET sock = socket(AF_INET, SOCK_DGRAM, IPPROTO_UDP);
    if (sock == INVALID_SOCKET) {
        std::fprintf(stderr, "[stdbin] socket() failed\n");
        running_.store(false);
        return;
    }

    // Allow multiple binds on same port (useful for testing alongside Qinsy)
    int yes = 1;
    setsockopt(sock, SOL_SOCKET, SO_REUSEADDR,
               reinterpret_cast<const char*>(&yes), sizeof yes);

    // Receive timeout so the loop can check running_ periodically
    struct timeval tv{};
    tv.tv_sec  = 0;
    tv.tv_usec = 200000;  // 200 ms
    setsockopt(sock, SOL_SOCKET, SO_RCVTIMEO,
               reinterpret_cast<const char*>(&tv), sizeof tv);

    sockaddr_in addr{};
    addr.sin_family      = AF_INET;
    addr.sin_addr.s_addr = INADDR_ANY;
    addr.sin_port        = htons(port);

    if (bind(sock, reinterpret_cast<sockaddr*>(&addr), sizeof addr) == SOCKET_ERROR) {
        std::fprintf(stderr, "[stdbin] bind() failed on port %u\n", port);
        closesocket(sock);
        running_.store(false);
        return;
    }
    std::printf("[stdbin] listening on UDP :%u\n", port);

    uint8_t buf[BUF_SIZE];
    StdbinFrame frame;

    while (running_.load()) {
        sockaddr_in src{};
        socklen_t   src_len = sizeof src;
        int n = recvfrom(sock, reinterpret_cast<char*>(buf), BUF_SIZE, 0,
                         reinterpret_cast<sockaddr*>(&src), &src_len);

        if (n <= 0) continue;  // timeout or error — loop and check running_

        rx_count_.fetch_add(1);

        // Stamp reception time
        using clock = std::chrono::system_clock;
        auto now = clock::now().time_since_epoch();
        double ts = std::chrono::duration<double>(now).count();

        // Dump raw UDP payload before parsing (same pattern as R2Sonic receiver)
        if (raw_cb) raw_cb(ts, port, buf, static_cast<uint16_t>(n));

        if (stdbin_parse(buf, static_cast<size_t>(n), frame)) {
            frame.rx_time = ts;
            ok_count_.fetch_add(1);

            {
                std::lock_guard<std::mutex> lk(mtx_);
                latest_    = frame;
                has_frame_ = true;
            }

            if (cb) cb(frame);
        } else {
            bad_count_.fetch_add(1);
        }
    }

    closesocket(sock);
    std::printf("[stdbin] thread stopped\n");
}
