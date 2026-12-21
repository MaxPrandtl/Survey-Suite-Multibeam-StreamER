#include "nav_ipc_server.h"

#ifdef _WIN32
#  include <winsock2.h>
#  include <ws2tcpip.h>
   using SOCK_T = SOCKET;
#  define INVALID_SOCK INVALID_SOCKET
#  define close_sock   closesocket
#else
#  include <sys/socket.h>
#  include <netinet/in.h>
#  include <arpa/inet.h>
#  include <unistd.h>
   using SOCK_T = int;
#  define INVALID_SOCK (-1)
#  define close_sock   close
#endif

#include <cmath>
#include <cstdio>
#include <cstring>
#include <limits>

NavIpcServer::NavIpcServer(uint16_t ipc_port) : port_(ipc_port) {
    SOCK_T s = socket(AF_INET, SOCK_DGRAM, IPPROTO_UDP);
    if (s == INVALID_SOCK) {
        std::fprintf(stderr, "[ipc] socket() failed\n");
        return;
    }
    sock_       = (int)s;
    sock_valid_ = true;
}

NavIpcServer::~NavIpcServer() {
    if (sock_valid_) close_sock((SOCK_T)sock_);
}

void NavIpcServer::onFrame(const StdbinFrame& f) {
    if (!sock_valid_) return;

    NavSummary ns{};
    ns.type      = 0x01;
    ns.timestamp = f.rx_time;
    ns.counter   = f.counter;

    if (f.has_attitude) {
        ns.heading_deg = f.attitude.heading_deg;
        ns.roll_deg    = f.attitude.roll_deg;
        ns.pitch_deg   = f.attitude.pitch_deg;
    } else {
        ns.heading_deg = ns.roll_deg = ns.pitch_deg = std::numeric_limits<float>::quiet_NaN();
    }

    if (f.has_position) {
        ns.latitude_deg  = f.position.latitude_deg;
        ns.longitude_deg = f.position.longitude_deg;
        ns.altitude_m    = f.position.altitude_m;
    } else {
        ns.latitude_deg  = ns.longitude_deg = std::numeric_limits<double>::quiet_NaN();
        ns.altitude_m    = std::numeric_limits<float>::quiet_NaN();
    }

    ns.depth_m = f.has_depth
        ? f.depth.depth_m
        : std::numeric_limits<float>::quiet_NaN();

    ns.ins_status1 = f.has_ins_status ? f.ins_status.status1 : 0u;

    ns.dvl_altitude_m = f.has_dvl_gs1
        ? f.dvl_gs1.altitude_m
        : std::numeric_limits<float>::quiet_NaN();

    if (f.has_speed_geo) {
        ns.north_speed_ms = f.speed_geo.north_ms;
        ns.east_speed_ms  = f.speed_geo.east_ms;
    } else {
        ns.north_speed_ms = ns.east_speed_ms = std::numeric_limits<float>::quiet_NaN();
    }

    sockaddr_in dest{};
    dest.sin_family      = AF_INET;
    dest.sin_port        = htons(port_);
    dest.sin_addr.s_addr = htonl(INADDR_LOOPBACK);  // 127.0.0.1

    sendto((SOCK_T)sock_,
           reinterpret_cast<const char*>(&ns), sizeof ns, 0,
           reinterpret_cast<sockaddr*>(&dest), sizeof dest);
}
