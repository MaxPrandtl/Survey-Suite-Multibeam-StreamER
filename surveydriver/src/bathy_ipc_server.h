#pragma once
#include "bth0_parser.h"
#include "stdbin_parser.h"
#include <cstdint>

// ── BathySummary IPC struct ──────────────────────────────────────────────────
// Sent via UDP localhost:9877 on every BTH0 ping (full sonar rate, no decimation).
// Python rate-limits display with a QTimer; the struct carries the full swath.
//
// Python format string : '=BdIddffffH256f256f'
// Python struct.calcsize: 2095 bytes
//
// Field notes:
//   nav_*   : interpolated from latest STDBIN frame (matched by laptop rx_time)
//   n_beams : number of valid beams (≤ 256); arrays beyond n_beams are zero

#pragma pack(push, 1)
struct BathySummary {
    uint8_t  type;                      // always 0x02
    double   rx_time;                   // laptop arrival time of BTH0 packet
    uint32_t ping_number;
    double   nav_lat_deg;               // from STDBIN (latest available)
    double   nav_lon_deg;
    float    nav_heading_deg;
    float    nav_roll_deg;
    float    nav_pitch_deg;
    float    sound_speed_ms;
    float    rx_range_m;                // H0 receive window (gain gate depth = rx_range_m × sv / 2)
    uint16_t n_beams;
    float    beam_depth_m[1024];        // positive down, metres
    float    beam_angle_rad[1024];      // port < 0, starboard > 0
};
#pragma pack(pop)
static_assert(sizeof(BathySummary) == 8243, "BathySummary layout mismatch");

// ── BathyIpcServer ───────────────────────────────────────────────────────────
// Creates a UDP send socket and calls onPing() on each BTH0 frame.
// Call onPing() from any thread; it is cheap (pack + sendto, no blocking).

class BathyIpcServer {
public:
    explicit BathyIpcServer(uint16_t ipc_port = 9877);
    ~BathyIpcServer();

    // Pack a BathySummary from bth0 + nav and send to localhost:port.
    // nav is the latest available STDBIN frame (or nullptr to send zeros).
    void onPing(const Bth0Frame& bth0, const StdbinFrame* nav);

    bool is_open() const { return sock_valid_; }

private:
    int      sock_       = -1;
    bool     sock_valid_ = false;
    uint16_t port_;
};
