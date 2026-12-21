#pragma once
#include <cstdint>
#include <functional>
#include <unordered_map>
#include <vector>

// Header info from the H0 section of a TPX0 packet (first fragment per ping)
struct TpxH0 {
    uint32_t ping_number;
    double   ping_time_s;     // TimeSeconds + TimeNanoseconds/1e9
    float    sound_speed_ms;
    float    rx_range_m;
    float    z_offset_m;     // lever arm Z (from MoreInfo_1)
    float    y_offset_m;
    float    x_offset_m;
};

// One fully-assembled TruePix ping (all D0/D1 fragments collected)
struct TpxPing {
    TpxH0    h0;
    double   rx_time;         // laptop clock at first fragment
    uint32_t total_samples;   // D0_TotalSamples (per side)
    bool     has_angles;      // true = D1 mode, angle arrays are valid
    std::vector<float> port_mag;         // [total_samples], micropascal scale
    std::vector<float> stbd_mag;
    std::vector<float> port_angle_rad;   // [total_samples], D1 only
    std::vector<float> stbd_angle_rad;
};

// Fragment assembler for R2Sonic TPX0 (TruePix) packets.
// One ping spans several UDP packets; each carries a D0 or D1 section
// with a FirstSample offset and Samples count. The assembler collects
// fragments keyed on ping_number and fires the callback when complete.
class TruePixAssembler {
public:
    using Callback = std::function<void(const TpxPing&)>;
    explicit TruePixAssembler(Callback cb) : cb_(std::move(cb)) {}

    // Feed one raw UDP payload (full packet: outer header + sections).
    void feed(const uint8_t* buf, size_t len, double rx_time);

private:
    void process_h0(uint32_t ping, const uint8_t* sec, uint16_t sz, double rt);
    void process_d0(uint32_t ping, const uint8_t* sec, uint16_t sz);
    void process_d1(uint32_t ping, const uint8_t* sec, uint16_t sz);
    void try_emit(uint32_t ping);

    Callback cb_;

    struct PingBuf {
        TpxH0    h0{};
        double   rx_time{0};
        uint32_t total_samples{0};
        bool     has_angles{false};
        float    angle_scale{0.f};
        std::vector<float> port_mag;
        std::vector<float> stbd_mag;
        std::vector<float> port_angle_rad;
        std::vector<float> stbd_angle_rad;
        uint32_t placed{0};
        bool     has_h0{false};
    };
    std::unordered_map<uint32_t, PingBuf> bufs_;
};
