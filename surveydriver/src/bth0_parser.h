#pragma once
#include <cstdint>
#include <cstddef>

static constexpr uint16_t BTH0_MAX_BEAMS = 1024;

struct Bth0Frame {
    // ── timestamps ────────────────────────────────────────────────────────────
    double   rx_time;                          // laptop arrival time (Unix epoch s)
    double   bth0_time;                        // sonar internal time (0 if no PPS)

    // ── H0 header fields ──────────────────────────────────────────────────────
    uint32_t ping_number;
    float    ping_period_s;                    // seconds between last two pings
    float    sound_speed_ms;                   // m/s
    float    frequency_hz;                     // sonar center frequency Hz
    uint16_t n_points;                         // number of valid beams
    char     model_number[13];                 // null-terminated ASCII, e.g. "2024"
    char     serial_number[13];                // null-terminated ASCII, e.g. "100017"

    // Transmit parameters
    float    tx_power_db;                      // dB re 1 µPa at 1 m
    float    tx_pulse_width_s;                 // seconds
    float    tx_bw_vert_rad;                   // transmit beamwidth vertical (radians)
    float    tx_bw_horiz_rad;                  // transmit beamwidth horizontal (radians)
    float    tx_steer_vert_rad;                // transmit steering vertical (radians)
    float    tx_steer_horiz_rad;               // transmit steering horizontal (radians)
    uint16_t proj_temp_cK;                     // projector temp × 100 in Kelvin
    int16_t  vtx_offset_cdb;                   // Tx voltage offset × 100 in dB

    // Receive parameters
    float    rx_bandwidth_hz;                  // Hz
    float    rx_sample_rate_hz;                // Hz
    float    rx_range_m;                       // sonar range setting (metres)
    float    rx_gain;                          // multiply × 2 for relative dB
    float    rx_spreading_db;                  // dB (times log range in metres)
    float    rx_absorption_db_per_km;          // dB per km
    float    rx_mount_tilt_rad;                // transducer mount tilt (radians)

    // ── per-beam data ─────────────────────────────────────────────────────────
    float    beam_depth_m[BTH0_MAX_BEAMS];     // SLANT RANGE metres
                                               // = R0_two_way_s × sound_speed / 2
                                               // vertical = slant × cos(angle)
                                               // across   = slant × sin(angle)
    float    beam_angle_rad[BTH0_MAX_BEAMS];   // radians, port < 0, starboard > 0
    bool     has_angles;
    float    beam_intensity[BTH0_MAX_BEAMS];   // micropascals (I1 section)
    bool     has_intensity;
    uint8_t  beam_quality[BTH0_MAX_BEAMS];     // 4-bit nibble: bit3=phase, bit2=mag
    bool     has_quality;

    // ── projector lever-arm offsets (from A0/A2 MoreInfo_1/2/3) ──────────────
    float    proj_z_offset_m;                  // Z-offset projector (metres)
    float    proj_y_offset_m;                  // Y-offset projector (metres)
    float    proj_x_offset_m;                  // X-offset projector (metres)
    bool     has_proj_offsets;

    // ── G0 depth gate ─────────────────────────────────────────────────────────
    float    gate_min_s;                       // seconds two-way
    float    gate_max_s;                       // seconds two-way
    float    gate_slope_rad;                   // radians
    bool     has_gate;

    bool     valid;
};

// Parse one complete BTH0 UDP datagram.
// rx_time must be set by the caller (laptop clock at packet arrival).
// Returns true on success.
bool bth0_parse(const uint8_t* data, size_t len, Bth0Frame& frame);
