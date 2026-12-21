#pragma once
#include <cstdint>
#include <cstring>
#include <functional>
#include <unordered_map>
#include <vector>

// Header from the H0 section of an AID0 (Acoustic Image) packet
struct AidH0 {
    uint32_t ping_number;
    double   ping_time_s;
    float    sound_speed_ms;
    float    rx_range_m;
};

// One fully-assembled Acoustic Image ping.
// image[beam * total_bins + bin] — row-major, beams along rows, bins along cols.
// n_beams is typically 256. total_bins varies with range/compression.
struct AidPing {
    AidH0    h0;
    double   rx_time;
    uint32_t total_bins;        // M0_TotalBins (range bins after compression)
    uint16_t n_beams;           // M0_TotalBeams (typically 256)
    float    beam_angles_rad[256];
    bool     has_angles;
    std::vector<uint8_t> image; // [n_beams × total_bins], row-major
};

// Fragment assembler for R2Sonic AID0 (Acoustic Image) packets.
// Each ping produces one H0 + one A1 + many M0 sections.
// M0 sections each carry a slice of range bins for all beams.
// Assembly is complete when bins_placed == total_bins.
class AcousticAssembler {
public:
    using Callback = std::function<void(const AidPing&)>;
    explicit AcousticAssembler(Callback cb) : cb_(std::move(cb)) {}

    // Feed one raw UDP payload (full AID0 packet including outer header).
    void feed(const uint8_t* buf, size_t len, double rx_time);

private:
    void process_h0(uint32_t ping, const uint8_t* sec, uint16_t sz, double rt);
    void process_a1(uint32_t ping, const uint8_t* sec, uint16_t sz);
    void process_m0(uint32_t ping, const uint8_t* sec, uint16_t sz);
    void try_emit(uint32_t ping);

    Callback cb_;

    struct PingBuf {
        AidH0    h0{};
        double   rx_time{0};
        uint32_t total_bins{0};
        uint16_t n_beams{0};
        float    beam_angles[256]{};
        bool     has_angles{false};
        bool     has_h0{false};
        std::vector<uint8_t> image;  // [n_beams × total_bins]
        uint32_t bins_placed{0};
    };
    std::unordered_map<uint32_t, PingBuf> bufs_;
};
