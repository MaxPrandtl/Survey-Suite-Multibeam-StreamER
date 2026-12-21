#include "acoustic_ipc_server.h"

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

AcousticIpcServer::AcousticIpcServer(uint16_t port)
    : port_(port)
{
    SOCKET s = socket(AF_INET, SOCK_DGRAM, IPPROTO_UDP);
    if (s == INVALID_SOCKET) {
        std::fprintf(stderr, "[acoustic_ipc] socket() failed\n");
        return;
    }
    // Increase send buffer for the ~52 KB packets
    int sndbuf = 256 * 1024;
    setsockopt(s, SOL_SOCKET, SO_SNDBUF,
               reinterpret_cast<const char*>(&sndbuf), sizeof(sndbuf));
    sock_ = (int)s;
    std::printf("[acoustic_ipc] sending AcousticImg to localhost:%u\n", port);
}

AcousticIpcServer::~AcousticIpcServer()
{
    if (sock_ != -1) {
        closesocket((SOCKET)sock_);
        sock_ = -1;
    }
}

void AcousticIpcServer::onPing(const AidPing& ping,
                                double nav_lat_deg, double nav_lon_deg,
                                float nav_heading_deg)
{
    if (sock_ == -1) return;

    // Decimate to ~10 Hz
    if ((count_++) % 6 != 0) return;

    AcousticImg pkt{};
    pkt.type            = 0x04;
    pkt.rx_time         = ping.rx_time;
    pkt.ping_number     = ping.h0.ping_number;
    pkt.nav_lat_deg     = nav_lat_deg;
    pkt.nav_lon_deg     = nav_lon_deg;
    pkt.nav_heading_deg = nav_heading_deg;
    pkt.sound_speed_ms  = ping.h0.sound_speed_ms;
    pkt.rx_range_m      = ping.h0.rx_range_m;

    uint16_t nb = (uint16_t)std::min((uint32_t)ping.n_beams,
                                     (uint32_t)AID_IPC_MAX_BEAMS);
    uint16_t nc = (uint16_t)std::min((uint32_t)ping.total_bins,
                                     (uint32_t)AID_IPC_MAX_BINS);
    pkt.n_beams = nb;
    pkt.n_bins  = nc;

    // Copy beam angles
    if (ping.has_angles)
        std::memcpy(pkt.beam_angles_rad, ping.beam_angles_rad,
                    nb * sizeof(float));

    // Copy image: nc bins per beam, stride = total_bins in source
    uint32_t src_stride = ping.total_bins;
    for (uint16_t beam = 0; beam < nb; ++beam) {
        size_t src_off = (size_t)beam * src_stride;
        size_t dst_off = (size_t)beam * AID_IPC_MAX_BINS;
        if (src_off + nc <= ping.image.size())
            std::memcpy(pkt.image + dst_off, ping.image.data() + src_off, nc);
    }

    sockaddr_in dst{};
    dst.sin_family      = AF_INET;
    dst.sin_addr.s_addr = htonl(INADDR_LOOPBACK);
    dst.sin_port        = htons(port_);
    sendto((SOCKET)sock_, reinterpret_cast<const char*>(&pkt), sizeof(pkt), 0,
           reinterpret_cast<sockaddr*>(&dst), sizeof(dst));
}
