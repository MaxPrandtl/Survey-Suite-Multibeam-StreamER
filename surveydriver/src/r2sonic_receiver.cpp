#include "r2sonic_receiver.h"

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
#  define SOCKET_ERROR  (-1)
   typedef int SOCKET;
#endif

#include <chrono>
#include <cstdio>
#include <cstring>

static constexpr size_t UDP_BUF = 65536;

static inline uint32_t peek_be32(const uint8_t* p) {
    return ((uint32_t)p[0] << 24) | ((uint32_t)p[1] << 16) |
           ((uint32_t)p[2] <<  8) |  (uint32_t)p[3];
}

static SOCKET make_udp_socket(uint16_t port) {
    SOCKET sock = socket(AF_INET, SOCK_DGRAM, IPPROTO_UDP);
    if (sock == INVALID_SOCKET) {
        std::fprintf(stderr, "[r2sonic] socket() failed\n");
        return INVALID_SOCKET;
    }
    int opt = 1;
    setsockopt(sock, SOL_SOCKET, SO_REUSEADDR,
               reinterpret_cast<const char*>(&opt), sizeof(opt));
    int rcvbuf = 4 * 1024 * 1024;
    setsockopt(sock, SOL_SOCKET, SO_RCVBUF,
               reinterpret_cast<const char*>(&rcvbuf), sizeof(rcvbuf));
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
    addr.sin_addr.s_addr = INADDR_ANY;
    addr.sin_port        = htons(port);
    if (bind(sock, reinterpret_cast<sockaddr*>(&addr), sizeof(addr)) < 0) {
        std::fprintf(stderr, "[r2sonic] bind() failed on port %u\n", port);
        closesocket(sock);
        return INVALID_SOCKET;
    }
    return sock;
}

static double now_unix() {
    return (double)std::chrono::duration_cast<std::chrono::microseconds>(
        std::chrono::system_clock::now().time_since_epoch()).count() * 1e-6;
}

// ── BTH0 (BasePort+0) ────────────────────────────────────────────────────────

void R2SonicReceiver::start(uint16_t bthy_port,
                             std::function<void(const Bth0Frame&)> bth0_cb,
                             RawWriteFn raw_fn)
{
    if (running_.load()) return;
    running_.store(true);
    thread_ = std::thread(&R2SonicReceiver::run_bthy, this,
                          bthy_port, std::move(bth0_cb), std::move(raw_fn));
}

void R2SonicReceiver::run_bthy(uint16_t port,
                                std::function<void(const Bth0Frame&)> cb,
                                RawWriteFn raw_fn)
{
    SOCKET sock = make_udp_socket(port);
    if (sock == INVALID_SOCKET) { running_.store(false); return; }
    std::printf("[r2sonic] BTH0 listening on UDP :%u\n", port);

    static uint8_t buf[UDP_BUF];

    while (running_.load()) {
        sockaddr_in sender{};
        socklen_t slen = sizeof(sender);
        int n = (int)recvfrom(sock, reinterpret_cast<char*>(buf), UDP_BUF, 0,
                              reinterpret_cast<sockaddr*>(&sender), &slen);
        if (n <= 0) continue;

        rx_count_.fetch_add(1);
        double rt = now_unix();

        if ((size_t)n >= 4 && peek_be32(buf) == R2S_BTH0) {
            Bth0Frame frame{};
            frame.rx_time = rt;
            if (bth0_parse(buf, (size_t)n, frame)) {
                bth0_ok_.fetch_add(1);
                {
                    std::lock_guard<std::mutex> lk(mtx_);
                    latest_    = frame;
                    has_frame_ = true;
                }
                if (cb) cb(frame);
            } else {
                bth0_bad_.fetch_add(1);
            }
        } else {
            other_.fetch_add(1);
        }

        if (raw_fn) raw_fn(rt, port, buf, (uint16_t)n);
    }
    closesocket(sock);
    std::printf("[r2sonic] BTH0 receiver stopped\n");
}

// ── TPX0 (BasePort+1) ────────────────────────────────────────────────────────

void R2SonicReceiver::start_tpx(uint16_t tpx_port,
                                  std::function<void(const TpxPing&)> tpx_cb,
                                  RawWriteFn raw_fn)
{
    tpx_thread_ = std::thread(&R2SonicReceiver::run_tpx, this,
                               tpx_port, std::move(tpx_cb), std::move(raw_fn));
}

void R2SonicReceiver::run_tpx(uint16_t port,
                                std::function<void(const TpxPing&)> cb,
                                RawWriteFn raw_fn)
{
    SOCKET sock = make_udp_socket(port);
    if (sock == INVALID_SOCKET) return;
    std::printf("[r2sonic] TPX0 listening on UDP :%u\n", port);

    TruePixAssembler asm_(std::move(cb));
    static uint8_t buf[UDP_BUF];

    while (running_.load()) {
        sockaddr_in sender{};
        socklen_t slen = sizeof(sender);
        int n = (int)recvfrom(sock, reinterpret_cast<char*>(buf), UDP_BUF, 0,
                              reinterpret_cast<sockaddr*>(&sender), &slen);
        if (n <= 0) continue;

        double rt = now_unix();
        if (raw_fn) raw_fn(rt, port, buf, (uint16_t)n);
        asm_.feed(buf, (size_t)n, rt);
    }
    closesocket(sock);
    std::printf("[r2sonic] TPX0 receiver stopped\n");
}

// ── STH0 (BasePort+2) ────────────────────────────────────────────────────────

void R2SonicReceiver::start_sth(uint16_t sth_port,
                                  std::function<void(const Sth0Frame&)> sth_cb,
                                  RawWriteFn raw_fn)
{
    sth_thread_ = std::thread(&R2SonicReceiver::run_sth, this,
                               sth_port, std::move(sth_cb), std::move(raw_fn));
}

void R2SonicReceiver::run_sth(uint16_t port,
                                std::function<void(const Sth0Frame&)> cb,
                                RawWriteFn raw_fn)
{
    SOCKET sock = make_udp_socket(port);
    if (sock == INVALID_SOCKET) return;
    std::printf("[r2sonic] STH0 listening on UDP :%u\n", port);

    static uint8_t buf[UDP_BUF];

    while (running_.load()) {
        sockaddr_in sender{};
        socklen_t slen = sizeof(sender);
        int n = (int)recvfrom(sock, reinterpret_cast<char*>(buf), UDP_BUF, 0,
                              reinterpret_cast<sockaddr*>(&sender), &slen);
        if (n <= 0) continue;

        double rt = now_unix();
        if (raw_fn) raw_fn(rt, port, buf, (uint16_t)n);

        if ((size_t)n >= 4 && peek_be32(buf) == R2S_STH0) {
            Sth0Frame frame{};
            frame.rx_time = rt;
            if (sth0_parse(buf, (size_t)n, frame)) {
                if (cb) cb(frame);
            }
        }
    }
    closesocket(sock);
    std::printf("[r2sonic] STH0 receiver stopped\n");
}

// ── AID0 (BasePort+3) ────────────────────────────────────────────────────────

void R2SonicReceiver::start_aid(uint16_t aid_port,
                                  std::function<void(const AidPing&)> aid_cb,
                                  RawWriteFn raw_fn)
{
    aid_thread_ = std::thread(&R2SonicReceiver::run_aid, this,
                               aid_port, std::move(aid_cb), std::move(raw_fn));
}

void R2SonicReceiver::run_aid(uint16_t port,
                                std::function<void(const AidPing&)> cb,
                                RawWriteFn raw_fn)
{
    SOCKET sock = make_udp_socket(port);
    if (sock == INVALID_SOCKET) return;
    std::printf("[r2sonic] AID0 listening on UDP :%u\n", port);

    AcousticAssembler asm_(std::move(cb));
    static uint8_t buf[UDP_BUF];

    while (running_.load()) {
        sockaddr_in sender{};
        socklen_t slen = sizeof(sender);
        int n = (int)recvfrom(sock, reinterpret_cast<char*>(buf), UDP_BUF, 0,
                              reinterpret_cast<sockaddr*>(&sender), &slen);
        if (n <= 0) continue;

        double rt = now_unix();
        if (raw_fn) raw_fn(rt, port, buf, (uint16_t)n);
        asm_.feed(buf, (size_t)n, rt);
    }
    closesocket(sock);
    std::printf("[r2sonic] AID0 receiver stopped\n");
}

// ── WCD0 (BasePort+5) ────────────────────────────────────────────────────────

void R2SonicReceiver::start_wcd(uint16_t wcd_port, RawWriteFn raw_wc_fn)
{
    wcd_thread_ = std::thread(&R2SonicReceiver::run_wcd, this,
                               wcd_port, std::move(raw_wc_fn));
}

void R2SonicReceiver::run_wcd(uint16_t port, RawWriteFn raw_wc_fn)
{
    SOCKET sock = make_udp_socket(port);
    if (sock == INVALID_SOCKET) return;
    std::printf("[r2sonic] WCD0 listening on UDP :%u\n", port);

    static uint8_t buf[UDP_BUF];

    while (running_.load()) {
        sockaddr_in sender{};
        socklen_t slen = sizeof(sender);
        int n = (int)recvfrom(sock, reinterpret_cast<char*>(buf), UDP_BUF, 0,
                              reinterpret_cast<sockaddr*>(&sender), &slen);
        if (n <= 0) continue;

        wcd0_.fetch_add(1);
        double rt = now_unix();
        if (raw_wc_fn) raw_wc_fn(rt, port, buf, (uint16_t)n);
    }
    closesocket(sock);
    std::printf("[r2sonic] WCD0 receiver stopped\n");
}

// ── SNI0 (BasePort+6) ────────────────────────────────────────────────────────

void R2SonicReceiver::start_sni(uint16_t sni_port, RawWriteFn raw_fn)
{
    sni_thread_ = std::thread(&R2SonicReceiver::run_sni, this,
                               sni_port, std::move(raw_fn));
}

void R2SonicReceiver::run_sni(uint16_t port, RawWriteFn raw_fn)
{
    SOCKET sock = make_udp_socket(port);
    if (sock == INVALID_SOCKET) return;
    std::printf("[r2sonic] SNI0 listening on UDP :%u\n", port);

    static uint8_t buf[UDP_BUF];

    while (running_.load()) {
        sockaddr_in sender{};
        socklen_t slen = sizeof(sender);
        int n = (int)recvfrom(sock, reinterpret_cast<char*>(buf), UDP_BUF, 0,
                              reinterpret_cast<sockaddr*>(&sender), &slen);
        if (n <= 0) continue;

        double rt = now_unix();
        if (raw_fn) raw_fn(rt, port, buf, (uint16_t)n);
    }
    closesocket(sock);
    std::printf("[r2sonic] SNI0 receiver stopped\n");
}

// ── Common ────────────────────────────────────────────────────────────────────

void R2SonicReceiver::stop()
{
    running_.store(false);
    auto join = [](std::thread& t) { if (t.joinable()) t.join(); };
    join(thread_);
    join(tpx_thread_);
    join(sth_thread_);
    join(aid_thread_);
    join(wcd_thread_);
    join(sni_thread_);
}

bool R2SonicReceiver::latest(Bth0Frame& out) const
{
    std::lock_guard<std::mutex> lk(mtx_);
    if (!has_frame_) return false;
    out = latest_;
    return true;
}
