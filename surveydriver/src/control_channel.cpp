#include "control_channel.h"

#ifdef _WIN32
#  include <winsock2.h>
#  include <ws2tcpip.h>
   typedef int socklen_t;
#else
#  include <sys/socket.h>
#  include <netinet/in.h>
#  include <unistd.h>
#  define closesocket close
#  define INVALID_SOCKET (-1)
   typedef int SOCKET;
#endif

#include <cstdio>
#include <cstring>

ControlChannel::ControlChannel(uint16_t port) : port_(port) {}

void ControlChannel::start(std::function<void(const RecMessage&)> cb)
{
    if (running_.load()) return;
    running_.store(true);
    thread_ = std::thread(&ControlChannel::run, this, std::move(cb));
}

void ControlChannel::stop()
{
    running_.store(false);
    if (thread_.joinable()) thread_.join();
}

void ControlChannel::run(std::function<void(const RecMessage&)> cb)
{
    SOCKET sock = socket(AF_INET, SOCK_DGRAM, IPPROTO_UDP);
    if (sock == INVALID_SOCKET) {
        std::fprintf(stderr, "[control] socket() failed\n");
        running_.store(false);
        return;
    }

    int opt = 1;
    setsockopt(sock, SOL_SOCKET, SO_REUSEADDR,
               reinterpret_cast<const char*>(&opt), sizeof(opt));

#ifdef _WIN32
    DWORD tv_ms = 200;
    setsockopt(sock, SOL_SOCKET, SO_RCVTIMEO,
               reinterpret_cast<const char*>(&tv_ms), sizeof(tv_ms));
#else
    struct timeval tv{0, 200000};
    setsockopt(sock, SOL_SOCKET, SO_RCVTIMEO, &tv, sizeof(tv));
#endif

    sockaddr_in addr{};
    addr.sin_family      = AF_INET;
    addr.sin_addr.s_addr = htonl(INADDR_LOOPBACK);
    addr.sin_port        = htons(port_);

    if (bind(sock, reinterpret_cast<sockaddr*>(&addr), sizeof(addr)) < 0) {
        std::fprintf(stderr, "[control] bind() failed on port %u\n", port_);
        closesocket(sock);
        running_.store(false);
        return;
    }

    std::printf("[control] listening on localhost:%u\n", port_);

    static char buf[4096];

    while (running_.load()) {
        int n = (int)recvfrom(sock, buf, sizeof(buf) - 1, 0, nullptr, nullptr);
        if (n <= 0) continue;  // timeout or error

        buf[n] = '\0';
        RecMessage msg{};

        switch ((uint8_t)buf[0]) {
            case (uint8_t)RecCmd::START:
                msg.cmd       = RecCmd::START;
                // Remaining bytes are the base path (null-terminated or whole payload)
                if (n > 1) msg.base_path.assign(buf + 1, (size_t)(n - 1));
                // Strip any trailing null
                while (!msg.base_path.empty() && msg.base_path.back() == '\0')
                    msg.base_path.pop_back();
                std::printf("[control] START → %s\n", msg.base_path.c_str());
                break;
            case (uint8_t)RecCmd::SPLIT:
                msg.cmd = RecCmd::SPLIT;
                if (n > 1) msg.base_path.assign(buf + 1, (size_t)(n - 1));
                while (!msg.base_path.empty() && msg.base_path.back() == '\0')
                    msg.base_path.pop_back();
                std::printf("[control] SPLIT → %s\n", msg.base_path.c_str());
                break;
            case (uint8_t)RecCmd::PAUSE:
                msg.cmd = RecCmd::PAUSE;
                std::printf("[control] PAUSE\n");
                break;
            case (uint8_t)RecCmd::RESUME:
                msg.cmd = RecCmd::RESUME;
                std::printf("[control] RESUME\n");
                break;
            case (uint8_t)RecCmd::STOP:
                msg.cmd = RecCmd::STOP;
                std::printf("[control] STOP\n");
                break;
            case (uint8_t)RecCmd::NEW_DTM:
                msg.cmd = RecCmd::NEW_DTM;
                if (n > 1) msg.dtm_path.assign(buf + 1, (size_t)(n - 1));
                while (!msg.dtm_path.empty() && msg.dtm_path.back() == '\0')
                    msg.dtm_path.pop_back();
                std::printf("[control] NEW_DTM → %s\n", msg.dtm_path.c_str());
                break;
            case (uint8_t)RecCmd::APPEND_DTM:
                msg.cmd = RecCmd::APPEND_DTM;
                if (n > 1) msg.dtm_path.assign(buf + 1, (size_t)(n - 1));
                while (!msg.dtm_path.empty() && msg.dtm_path.back() == '\0')
                    msg.dtm_path.pop_back();
                std::printf("[control] APPEND_DTM → %s\n", msg.dtm_path.c_str());
                break;
            case (uint8_t)RecCmd::SET_LEVER:
                msg.cmd = RecCmd::SET_LEVER;
                if (n >= 13) {  // 1 cmd byte + 3 × 4-byte float32
                    std::memcpy(&msg.lever_x_m, buf + 1, 4);
                    std::memcpy(&msg.lever_y_m, buf + 5, 4);
                    std::memcpy(&msg.lever_z_m, buf + 9, 4);
                }
                std::printf("[control] SET_LEVER x=%.3f y=%.3f z=%.3f\n",
                            msg.lever_x_m, msg.lever_y_m, msg.lever_z_m);
                break;
            case (uint8_t)RecCmd::PAUSE_DTM:
                msg.cmd = RecCmd::PAUSE_DTM;
                std::printf("[control] PAUSE_DTM\n");
                break;
            case (uint8_t)RecCmd::RESUME_DTM:
                msg.cmd = RecCmd::RESUME_DTM;
                std::printf("[control] RESUME_DTM\n");
                break;
            default:
                std::fprintf(stderr, "[control] unknown command 0x%02X\n",
                             (uint8_t)buf[0]);
                continue;
        }

        if (cb) cb(msg);
    }

    closesocket(sock);
    std::printf("[control] stopped\n");
}
