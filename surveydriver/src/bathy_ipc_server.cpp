#include "bathy_ipc_server.h"

#ifdef _WIN32
#  include <winsock2.h>
#  include <ws2tcpip.h>
#else
#  include <sys/socket.h>
#  include <netinet/in.h>
#  include <arpa/inet.h>
#  include <unistd.h>
#  define closesocket close
#  define INVALID_SOCKET (-1)
   typedef int SOCKET;
#endif

#include <cstring>
#include <cstdio>
#include <cmath>

BathyIpcServer::BathyIpcServer(uint16_t ipc_port) : port_(ipc_port)
{
    sock_ = (int)socket(AF_INET, SOCK_DGRAM, IPPROTO_UDP);
    if (sock_ == INVALID_SOCKET) {
        std::fprintf(stderr, "[bathy_ipc] socket() failed\n");
        return;
    }

    // Set send buffer large enough for a BathySummary burst (2 KB × 60 Hz = ~120 KB/s)
    int sndbuf = 512 * 1024;
    setsockopt(sock_, SOL_SOCKET, SO_SNDBUF,
               reinterpret_cast<const char*>(&sndbuf), sizeof(sndbuf));

    sock_valid_ = true;
}

BathyIpcServer::~BathyIpcServer()
{
    if (sock_valid_) closesocket(sock_);
}

void BathyIpcServer::onPing(const Bth0Frame& bth0, const StdbinFrame* nav)
{
    if (!sock_valid_ || !bth0.valid) return;

    BathySummary msg{};
    msg.type        = 0x02;
    msg.rx_time     = bth0.rx_time;
    msg.ping_number = bth0.ping_number;
    msg.sound_speed_ms = bth0.sound_speed_ms;
    msg.rx_range_m  = bth0.rx_range_m;
    msg.n_beams     = bth0.n_points;

    if (nav && nav->has_position) {
        msg.nav_lat_deg = nav->position.latitude_deg;
        msg.nav_lon_deg = nav->position.longitude_deg;
    }
    if (nav && nav->has_attitude) {
        msg.nav_heading_deg = nav->attitude.heading_deg;
        msg.nav_roll_deg    = nav->attitude.roll_deg;
        msg.nav_pitch_deg   = nav->attitude.pitch_deg;
    }

    uint16_t n = bth0.n_points;
    memcpy(msg.beam_depth_m,   bth0.beam_depth_m,   n * sizeof(float));
    if (bth0.has_angles)
        memcpy(msg.beam_angle_rad, bth0.beam_angle_rad, n * sizeof(float));

    sockaddr_in dest{};
    dest.sin_family      = AF_INET;
    dest.sin_port        = htons(port_);
    dest.sin_addr.s_addr = htonl(INADDR_LOOPBACK);

    sendto(sock_, reinterpret_cast<const char*>(&msg), sizeof(msg), 0,
           reinterpret_cast<const sockaddr*>(&dest), sizeof(dest));
}
