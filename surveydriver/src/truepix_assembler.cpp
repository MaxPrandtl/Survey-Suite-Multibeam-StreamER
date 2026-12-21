#include "truepix_assembler.h"
#include <cstring>

// Big-endian helpers (same as in other parsers)
static inline uint32_t be32(const uint8_t* p) {
    return ((uint32_t)p[0]<<24)|((uint32_t)p[1]<<16)|((uint32_t)p[2]<<8)|p[3];
}
static inline uint16_t be16(const uint8_t* p) {
    return ((uint16_t)p[0]<<8)|p[1];
}
static inline float bef32(const uint8_t* p) {
    uint32_t u = be32(p); float f; std::memcpy(&f, &u, 4); return f;
}
static inline int16_t bes16(const uint8_t* p) {
    return (int16_t)be16(p);
}
static inline uint16_t be_u16(const uint8_t* p) { return be16(p); }

static constexpr uint32_t MAGIC_TPX0 = 0x54505830u; // 'TPX0'

// section name match: 2 ASCII bytes at p
static inline bool sec_is(const uint8_t* p, char a, char b) {
    return p[0] == (uint8_t)a && p[1] == (uint8_t)b;
}

void TruePixAssembler::feed(const uint8_t* buf, size_t len, double rx_time)
{
    if (len < 12) return;
    uint32_t magic = be32(buf);
    if (magic != MAGIC_TPX0) return;

    uint32_t pkt_size = be32(buf + 4);
    if (pkt_size == 0 || pkt_size > (uint32_t)len) pkt_size = (uint32_t)len;

    // Parse sections: [u16 name][u16 size][data...]  size = total incl. name+size
    size_t off = 12;
    uint32_t cur_ping = 0;  // discovered from D0/D1 PingNumber

    while (off + 4 <= (size_t)pkt_size) {
        const uint8_t* sec = buf + off;
        uint16_t sec_size = be_u16(sec + 2);
        if (sec_size < 4 || off + sec_size > (size_t)pkt_size) break;

        if (sec_is(sec, 'H', '0')) {
            if (sec_size >= 40) {
                cur_ping = be32(sec + 36);
                process_h0(cur_ping, sec, sec_size, rx_time);
            }
        }
        else if (sec_is(sec, 'D', '0')) {
            if (sec_size >= 24) {
                uint32_t pn = be32(sec + 4);
                cur_ping = pn;
                process_d0(pn, sec, sec_size);
            }
        }
        else if (sec_is(sec, 'D', '1')) {
            if (sec_size >= 24) {
                uint32_t pn = be32(sec + 4);
                cur_ping = pn;
                process_d1(pn, sec, sec_size);
            }
        }

        off += sec_size;
    }

    // After all sections in this packet, check if ping is complete
    if (cur_ping != 0) try_emit(cur_ping);

    // Keep at most 8 incomplete pings (drop oldest)
    if (bufs_.size() > 8) {
        uint32_t oldest = bufs_.begin()->first;
        for (auto& kv : bufs_)
            if (kv.first < oldest) oldest = kv.first;
        bufs_.erase(oldest);
    }
}

// H0 section layout (from section start = first byte of SectionName):
//  0: name(2) + size(2) = 4 bytes
//  4: ModelNumber[12]
// 16: SerialNumber[12]
// 28: TimeSeconds(4)
// 32: TimeNanoseconds(4)
// 36: PingNumber(4)
// 40: PingPeriod(4)
// 44: SoundSpeed(4)
// 88: RxRange(4)
// SectionSize-24: MoreInfo[6] (6×f32) — Z/Y/X offsets at [1]/[2]/[3]
void TruePixAssembler::process_h0(uint32_t ping, const uint8_t* sec,
                                   uint16_t sz, double rt)
{
    auto& b = bufs_[ping];
    if (b.has_h0) return;  // keep first H0

    b.rx_time  = rt;
    b.has_h0   = true;
    b.h0.ping_number = ping;

    if (sz >= 32 + 8) {
        uint32_t ts_sec  = be32(sec + 28);
        uint32_t ts_nsec = be32(sec + 32);
        b.h0.ping_time_s = (double)ts_sec + (double)ts_nsec * 1e-9;
    }
    if (sz >= 48) b.h0.sound_speed_ms = bef32(sec + 44);
    if (sz >= 92) b.h0.rx_range_m     = bef32(sec + 88);

    if ((uint32_t)sz >= 28) {
        uint32_t mi_off = (uint32_t)sz - 24;
        if (mi_off + 16 <= (uint32_t)sz) {
            b.h0.z_offset_m = bef32(sec + mi_off + 4);
            b.h0.y_offset_m = bef32(sec + mi_off + 8);
            b.h0.x_offset_m = bef32(sec + mi_off + 12);
        }
    }
}

// D0 section layout (from section start):
//  0: name(2) + size(2)
//  4: PingNumber(4)
//  8: TotalSamples(4)
// 12: FirstSample(4)
// 16: Samples(2)
// 18: reserved(2)
// 20: MagnitudeScaling[8] (f32[8] = 32 bytes)
// 52: D0_Data[Samples] — { u16 PortMag; u16 StbdMag; }
void TruePixAssembler::process_d0(uint32_t ping, const uint8_t* sec, uint16_t sz)
{
    if ((uint32_t)sz < 52 + 4) return;
    uint32_t total_smp = be32(sec + 8);
    uint32_t first_smp = be32(sec + 12);
    uint16_t n_smp     = be16(sec + 16);
    if (n_smp == 0) return;

    auto& b = bufs_[ping];
    if (b.total_samples == 0) {
        b.total_samples = total_smp;
        b.port_mag.assign(total_smp, 0.f);
        b.stbd_mag.assign(total_smp, 0.f);
        b.has_angles = false;
    }

    if (first_smp + n_smp > b.total_samples) return;
    const uint8_t* data = sec + 52;
    uint32_t end_smp = first_smp + n_smp;
    if (end_smp > b.total_samples || 52 + n_smp * 4u > (uint32_t)sz) return;

    for (uint32_t i = 0; i < n_smp; ++i) {
        b.port_mag[first_smp + i] = (float)be16(data + i * 4);
        b.stbd_mag[first_smp + i] = (float)be16(data + i * 4 + 2);
    }
    b.placed += n_smp;
}

// D1 section: same header as D0 but with AngleScalingFactor at offset 52 (extra f32)
// D1_Data struct { u16 PortMag; s16 PortAngle; u16 StbdMag; s16 StbdAngle; }
void TruePixAssembler::process_d1(uint32_t ping, const uint8_t* sec, uint16_t sz)
{
    if ((uint32_t)sz < 56 + 8) return;
    uint32_t total_smp = be32(sec + 8);
    uint32_t first_smp = be32(sec + 12);
    uint16_t n_smp     = be16(sec + 16);
    float angle_scale  = bef32(sec + 52);
    if (n_smp == 0) return;

    auto& b = bufs_[ping];
    if (b.total_samples == 0) {
        b.total_samples = total_smp;
        b.port_mag.assign(total_smp, 0.f);
        b.stbd_mag.assign(total_smp, 0.f);
        b.port_angle_rad.assign(total_smp, 0.f);
        b.stbd_angle_rad.assign(total_smp, 0.f);
        b.has_angles = true;
        b.angle_scale = angle_scale;
    }

    if (first_smp + n_smp > b.total_samples) return;
    if (56 + n_smp * 8u > (uint32_t)sz) return;

    const uint8_t* data = sec + 56;
    for (uint32_t i = 0; i < n_smp; ++i) {
        b.port_mag[first_smp + i]       = (float)be16(data + i*8);
        b.port_angle_rad[first_smp + i] = (float)bes16(data + i*8 + 2) * angle_scale;
        b.stbd_mag[first_smp + i]       = (float)be16(data + i*8 + 4);
        b.stbd_angle_rad[first_smp + i] = (float)bes16(data + i*8 + 6) * angle_scale;
    }
    b.placed += n_smp;
}

void TruePixAssembler::try_emit(uint32_t ping)
{
    auto it = bufs_.find(ping);
    if (it == bufs_.end()) return;
    auto& b = it->second;
    if (!b.has_h0 || b.total_samples == 0) return;
    if (b.placed < b.total_samples) return;

    TpxPing out;
    out.h0             = b.h0;
    out.rx_time        = b.rx_time;
    out.total_samples  = b.total_samples;
    out.has_angles     = b.has_angles;
    out.port_mag       = std::move(b.port_mag);
    out.stbd_mag       = std::move(b.stbd_mag);
    out.port_angle_rad = std::move(b.port_angle_rad);
    out.stbd_angle_rad = std::move(b.stbd_angle_rad);

    bufs_.erase(it);
    cb_(out);
}
