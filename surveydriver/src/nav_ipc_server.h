#pragma once
#include "stdbin_parser.h"
#include <cstdint>

// ── NavSummary IPC struct ────────────────────────────────────────────────────
// Sent via UDP localhost:9876 on every STDBIN frame (~50 Hz).
// Packed with no padding — Python reads it with struct.unpack('=BdfffddffIfffI', data).
//
// Python format string : '=BdfffddffIfffI'
// Python struct.calcsize: 65 bytes

#pragma pack(push, 1)
struct NavSummary {
    uint8_t  type;            // always 0x01
    double   timestamp;       // seconds since Unix epoch (rx_time from STDBIN thread)
    float    heading_deg;
    float    roll_deg;
    float    pitch_deg;
    double   latitude_deg;
    double   longitude_deg;
    float    altitude_m;      // positive up (from Position block)
    float    depth_m;         // positive down (from external Depth block, NaN if absent)
    uint32_t ins_status1;     // INS algorithm status word 1 (0 if absent)
    float    dvl_altitude_m;  // DVL bottom range in metres (NaN if absent)
    float    north_speed_ms;
    float    east_speed_ms;
    uint32_t counter;         // STDBIN frame counter
};
#pragma pack(pop)
static_assert(sizeof(NavSummary) == 65, "NavSummary layout mismatch");

// ── NavIpcServer ─────────────────────────────────────────────────────────────
// Creates a UDP send socket and calls send_frame() on each STDBIN frame.
// Call onFrame() from any thread; it is cheap (pack + sendto, no blocking).

class NavIpcServer {
public:
    explicit NavIpcServer(uint16_t ipc_port = 9876);
    ~NavIpcServer();

    // Pack a NavSummary from 'frame' and send it.
    void onFrame(const StdbinFrame& frame);

    bool is_open() const { return sock_valid_; }

private:
    int      sock_       = -1;
    bool     sock_valid_ = false;
    uint16_t port_;
};
