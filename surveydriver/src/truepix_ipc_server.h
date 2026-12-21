#pragma once
#include "truepix_assembler.h"
#include <cstdint>

// UDP packet sent from surveydriver to Python SidescanWindow at ~10 Hz.
// Port 9878.  type = 0x03.
// Carries one assembled TruePix ping with magnitude data for port and starboard.
// Samples are capped at TPX_IPC_MAX_SAMPLES per side (zero-padded if shorter).

static constexpr uint16_t TPX_IPC_MAX_SAMPLES = 4096;

#pragma pack(push, 1)
struct TruePixRow {
    uint8_t  type;           // 0x03
    double   rx_time;        // laptop rx timestamp
    uint32_t ping_number;
    double   nav_lat_deg;    // from latest StdbinFrame (0 if not available)
    double   nav_lon_deg;
    float    nav_heading_deg;
    float    sound_speed_ms;
    float    rx_range_m;
    uint16_t n_samples;      // actual samples per side (may be < TPX_IPC_MAX_SAMPLES)
    float    port_mag[TPX_IPC_MAX_SAMPLES];
    float    stbd_mag[TPX_IPC_MAX_SAMPLES];
};  // sizeof ≈ 32811 bytes — well within loopback UDP limit (65535)
#pragma pack(pop)

class TruePixIpcServer {
public:
    explicit TruePixIpcServer(uint16_t port);
    ~TruePixIpcServer();

    bool is_open() const { return sock_ != -1; }

    // Called from the TruePix assembler callback (receive thread).
    // nav_* come from the latest StdbinFrame (pass 0 if unavailable).
    void onPing(const TpxPing& ping,
                double nav_lat_deg, double nav_lon_deg, float nav_heading_deg);

private:
    int      sock_{-1};
    uint16_t port_;
    uint32_t count_{0};  // decimation counter
};
