#include "truepix_ipc_server.h"

#ifdef _WIN32
#  define NOMINMAX
#  include <winsock2.h>
#  include <ws2tcpip.h>
   typedef int socklen_t;
#else
#  include <sys/socket.h>
#  include <netinet/in.h>
#  include <arpa/inet.h>
#  define closesocket close
   typedef int SOCKET;
   static constexpr int INVALID_SOCKET = -1;
#endif

#include <cstdio>
#include <cstring>
#include <algorithm>

TruePixIpcServer::TruePixIpcServer(uint16_t port)
    : port_(port)
{
    SOCKET s = socket(AF_INET, SOCK_DGRAM, IPPROTO_UDP);
    if (s == INVALID_SOCKET) {
        std::fprintf(stderr, "[truepix_ipc] socket() failed\n");
        return;
    }
    sock_ = (int)s;
    std::printf("[truepix_ipc] sending TruePixRow to localhost:%u\n", port);
}

TruePixIpcServer::~TruePixIpcServer()
{
    if (sock_ != -1) {
        closesocket((SOCKET)sock_);
        sock_ = -1;
    }
}

void TruePixIpcServer::onPing(const TpxPing& ping,
                               double nav_lat_deg, double nav_lon_deg,
                               float nav_heading_deg)
{
    if (sock_ == -1) return;

    // Decimate: send every 6th ping → ~10 Hz at 60 Hz ping rate
    if ((count_++) % 6 != 0) return;

    TruePixRow pkt{};
    pkt.type           = 0x03;
    pkt.rx_time        = ping.rx_time;
    pkt.ping_number    = ping.h0.ping_number;
    pkt.nav_lat_deg    = nav_lat_deg;
    pkt.nav_lon_deg    = nav_lon_deg;
    pkt.nav_heading_deg= nav_heading_deg;
    pkt.sound_speed_ms = ping.h0.sound_speed_ms;
    pkt.rx_range_m     = ping.h0.rx_range_m;

    uint16_t n = (uint16_t)std::min((size_t)ping.total_samples,
                                    (size_t)TPX_IPC_MAX_SAMPLES);
    pkt.n_samples = n;

    for (uint16_t i = 0; i < n; ++i) {
        pkt.port_mag[i] = (i < ping.port_mag.size()) ? ping.port_mag[i] : 0.f;
        pkt.stbd_mag[i] = (i < ping.stbd_mag.size()) ? ping.stbd_mag[i] : 0.f;
    }

    sockaddr_in dst{};
    dst.sin_family      = AF_INET;
    dst.sin_addr.s_addr = htonl(INADDR_LOOPBACK);
    dst.sin_port        = htons(port_);
    sendto((SOCKET)sock_, reinterpret_cast<const char*>(&pkt), sizeof(pkt), 0,
           reinterpret_cast<sockaddr*>(&dst), sizeof(dst));
}
