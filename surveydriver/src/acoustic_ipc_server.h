#pragma once
#include "acoustic_assembler.h"
#include <cstdint>

// UDP packet sent from surveydriver to Python AcousticImageWindow at ~10 Hz.
// Port 9879.  type = 0x04.
// Image is 8-bit magnitude, [n_beams rows × AID_IPC_MAX_BINS cols].
// Actual dimensions reported in n_beams / n_bins fields.

static constexpr uint16_t AID_IPC_MAX_BEAMS = 256;
static constexpr uint16_t AID_IPC_MAX_BINS  = 200;

#pragma pack(push, 1)
struct AcousticImg {
    uint8_t  type;           // 0x04
    double   rx_time;
    uint32_t ping_number;
    double   nav_lat_deg;
    double   nav_lon_deg;
    float    nav_heading_deg;
    float    sound_speed_ms;
    float    rx_range_m;
    uint16_t n_beams;        // actual beam count (≤ 256)
    uint16_t n_bins;         // actual bin count sent (≤ AID_IPC_MAX_BINS)
    float    beam_angles_rad[AID_IPC_MAX_BEAMS];  // 1024 bytes
    uint8_t  image[AID_IPC_MAX_BEAMS * AID_IPC_MAX_BINS]; // 51200 bytes
};  // sizeof ≈ 52.3 KB — fits in loopback UDP
#pragma pack(pop)

class AcousticIpcServer {
public:
    explicit AcousticIpcServer(uint16_t port);
    ~AcousticIpcServer();

    bool is_open() const { return sock_ != -1; }

    // Called from the Acoustic assembler callback (receive thread).
    void onPing(const AidPing& ping,
                double nav_lat_deg, double nav_lon_deg, float nav_heading_deg);

private:
    int      sock_{-1};
    uint16_t port_;
    uint32_t count_{0};
};
