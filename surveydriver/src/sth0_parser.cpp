#include "sth0_parser.h"
#include <cstring>

// Big-endian read helpers
static inline uint32_t be32(const uint8_t* p) {
    return ((uint32_t)p[0]<<24)|((uint32_t)p[1]<<16)|((uint32_t)p[2]<<8)|p[3];
}
static inline uint16_t be16(const uint8_t* p) {
    return ((uint16_t)p[0]<<8)|p[1];
}
static inline float bef32(const uint8_t* p) {
    uint32_t u = be32(p); float f; std::memcpy(&f, &u, 4); return f;
}

// STH0 section word count: 4th char of 4-byte name encodes # of u32 words.
// '0'-'9' → 0-9, 'a'-'z' → 10-35 (lowercase).
static uint32_t section_words(const uint8_t name4[4]) {
    char c = (char)name4[3];
    if (c >= '0' && c <= '9') return (uint32_t)(c - '0');
    if (c >= 'a' && c <= 'z') return (uint32_t)(10 + (c - 'a'));
    if (c >= 'A' && c <= 'Z') return (uint32_t)(10 + (c - 'A'));
    return 0;
}

static constexpr uint32_t MAGIC_STH0 = 0x53544830u; // 'STH0'

bool sth0_parse(const uint8_t* buf, size_t len, Sth0Frame& out)
{
    if (len < 12) return false;
    if (be32(buf) != MAGIC_STH0) return false;

    uint32_t pkt_size = be32(buf + 4);  // total packet size
    if (pkt_size > len) pkt_size = (uint32_t)len;

    out = Sth0Frame{};  // zero-init
    out.serial_number[0] = '\0';

    // Parse sections: each is [4-byte name][n*4 bytes data], no separate size field
    size_t off = 12;
    bool found_any = false;

    while (off + 4 <= pkt_size) {
        const uint8_t* name4 = buf + off;
        uint32_t words = section_words(name4);
        size_t data_bytes = words * 4;
        size_t sec_end = off + 4 + data_bytes;
        if (sec_end > pkt_size) break;

        const uint8_t* d = buf + off + 4;  // start of section data

        // Match section name as 4 ASCII bytes
        if (std::memcmp(name4, "SENa", 4) == 0 && words >= 10) {
            // u32 gps_time_sec, u32 gps_time_nsec, f32×8
            out.gps_time_sec        = be32(d +  0);
            out.gps_time_nsec       = be32(d +  4);
            out.sensor_pitch_rad    = bef32(d +  8);
            out.sensor_roll_rad     = bef32(d + 12);
            out.sensor_heave_m      = bef32(d + 16);
            out.sensor_heading_rad  = bef32(d + 20);
            out.sensor_velocity_ms  = bef32(d + 24);
            out.sensor_pdepth_uncal_m = bef32(d + 28);
            out.sensor_pdepth_cal_m   = bef32(d + 32);
            out.sensor_fpga_temp_c    = bef32(d + 36);
            out.has_sensor = true;
            found_any = true;
        }
        else if (std::memcmp(name4, "ADC3", 4) == 0 && words >= 3) {
            out.adc_48v_volts = bef32(d +  0);
            out.adc_48v_amps  = bef32(d +  4);
            out.adc_tx_volts  = bef32(d +  8);
            out.has_adc = true;
            found_any = true;
        }
        else if (std::memcmp(name4, "OPT1", 4) == 0 && words >= 1) {
            out.options     = be32(d);
            out.has_options = true;
            found_any = true;
        }
        else if (std::memcmp(name4, "SER3", 4) == 0 && words >= 3) {
            // 3 × u32 packed as ASCII — copy raw bytes as string
            std::memcpy(out.serial_number, d, 12);
            out.serial_number[12] = '\0';
            found_any = true;
        }

        off = sec_end;
    }

    return found_any;
}
