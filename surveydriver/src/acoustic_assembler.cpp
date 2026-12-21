#include "acoustic_assembler.h"
#include <cstring>

static inline uint32_t be32(const uint8_t* p) {
    return ((uint32_t)p[0]<<24)|((uint32_t)p[1]<<16)|((uint32_t)p[2]<<8)|p[3];
}
static inline uint16_t be16(const uint8_t* p) {
    return ((uint16_t)p[0]<<8)|p[1];
}
static inline float bef32(const uint8_t* p) {
    uint32_t u = be32(p); float f; std::memcpy(&f, &u, 4); return f;
}

static constexpr uint32_t MAGIC_AID0 = 0x41494430u; // 'AID0'

static inline bool sec_is(const uint8_t* p, char a, char b) {
    return p[0]==(uint8_t)a && p[1]==(uint8_t)b;
}

void AcousticAssembler::feed(const uint8_t* buf, size_t len, double rx_time)
{
    if (len < 12) return;
    if (be32(buf) != MAGIC_AID0) return;

    uint32_t pkt_size = be32(buf + 4);
    if (pkt_size == 0 || pkt_size > (uint32_t)len) pkt_size = (uint32_t)len;

    size_t off = 12;
    uint32_t cur_ping = 0;

    while (off + 4 <= (size_t)pkt_size) {
        const uint8_t* sec = buf + off;
        uint16_t sec_size = be16(sec + 2);
        if (sec_size < 4 || off + sec_size > (size_t)pkt_size) break;

        if (sec_is(sec, 'H', '0') && sec_size >= 40) {
            cur_ping = be32(sec + 36);  // H0_PingNumber at offset 36
            process_h0(cur_ping, sec, sec_size, rx_time);
        }
        else if (sec_is(sec, 'A', '1') && sec_size >= 28) {
            // A1 follows H0 in same packet; cur_ping already set
            if (cur_ping) process_a1(cur_ping, sec, sec_size);
        }
        else if (sec_is(sec, 'M', '0') && sec_size >= 32) {
            uint32_t pn = be32(sec + 4);
            cur_ping = pn;
            process_m0(pn, sec, sec_size);
        }

        off += sec_size;
    }

    if (cur_ping) try_emit(cur_ping);

    // Limit buffer to 8 incomplete pings
    if (bufs_.size() > 8) {
        uint32_t oldest = bufs_.begin()->first;
        for (auto& kv : bufs_)
            if (kv.first < oldest) oldest = kv.first;
        bufs_.erase(oldest);
    }
}

// AID0 H0 section layout (same base as BTH0/WCD0, from section start):
//  0: name(2)+size(2) = 4
//  4: ModelNumber[12]
// 16: SerialNumber[12]
// 28: TimeSeconds(4)
// 32: TimeNanoseconds(4)
// 36: PingNumber(4)
// 40: PingPeriod(4)
// 44: SoundSpeed(4)
// ... (tx/rx parameters)
// 88-92: RxRange(4) approx (may be +2 for WCD0/AID0 TxMiscInfo shift)
// last 2 bytes: H0_Beams (u16) — derived from A1 section instead
void AcousticAssembler::process_h0(uint32_t ping, const uint8_t* sec,
                                    uint16_t sz, double rt)
{
    auto& b = bufs_[ping];
    if (b.has_h0) return;

    b.rx_time = rt;
    b.has_h0  = true;
    b.h0.ping_number = ping;

    if ((uint32_t)sz >= 36) {
        uint32_t ts = be32(sec + 28), ns = be32(sec + 32);
        b.h0.ping_time_s = (double)ts + (double)ns * 1e-9;
    }
    if ((uint32_t)sz >= 48) b.h0.sound_speed_ms = bef32(sec + 44);
    // RxRange: try offset 90 (AID0 has extra TxMiscInfo u16 compared to BTH0)
    if ((uint32_t)sz >= 94) b.h0.rx_range_m = bef32(sec + 90);
}

// A1 section: [u16 name][u16 size][6×f32 MoreInfo][f32 BeamAngle[n_beams]]
// n_beams = (sec_size - 4 - 24) / 4
void AcousticAssembler::process_a1(uint32_t ping, const uint8_t* sec, uint16_t sz)
{
    auto& b = bufs_[ping];
    if (sz < 28) return;
    uint32_t n = ((uint32_t)sz - 28) / 4;
    if (n == 0 || n > 256) return;

    b.n_beams = (uint16_t)n;
    b.has_angles = true;
    const uint8_t* angles_ptr = sec + 28;  // 4 header + 24 MoreInfo
    for (uint32_t i = 0; i < n && i < 256; ++i)
        b.beam_angles[i] = bef32(angles_ptr + i * 4);
}

// M0 section layout (from section start):
//  0: name(2)+size(2)
//  4: PingNumber(4)
//  8: ScalingFactor(4) — reserved
// 12: TotalSamples(4) — range samples before compression
// 16: TotalBins(4)    — range bins in entire ping
// 20: FirstBin(4)
// 24: Bins(2)
// 26: TotalBeams(2)
// 28: Beams(2)        — number of beams in this section (typically = TotalBeams = 256)
// 30: reserved(2) + reserved(4) = 6 bytes? wait let me recalculate:
//  from the manual: u32 M0_reserved → so 4 bytes at offset 28+2=30?
// Actually: Beams(u16@28) + reserved(u32@30) = 6 bytes → data starts at 36
// struct { u8 magnitude; } M0_Data[Beams][Bins]
void AcousticAssembler::process_m0(uint32_t ping, const uint8_t* sec, uint16_t sz)
{
    if ((uint32_t)sz < 36) return;
    uint32_t total_bins  = be32(sec + 16);
    uint32_t first_bin   = be32(sec + 20);
    uint16_t n_bins      = be16(sec + 24);
    uint16_t total_beams = be16(sec + 26);
    uint16_t n_beams_sec = be16(sec + 28);

    if (n_bins == 0 || n_beams_sec == 0 || total_bins == 0) return;
    if (total_beams > 256) total_beams = 256;
    if (n_beams_sec > total_beams) n_beams_sec = total_beams;

    auto& b = bufs_[ping];

    // First M0: allocate image buffer
    if (b.total_bins == 0) {
        b.total_bins = total_bins;
        b.n_beams    = total_beams;
        b.image.assign((size_t)total_beams * total_bins, 0);
    }

    if (first_bin + n_bins > b.total_bins) return;  // out of range

    size_t data_off = 36;  // [4 header + 4 ping + 4 scale + 4 total_smp + 4 total_bins
                           //  + 4 first_bin + 2 bins + 2 total_beams + 2 beams_sec + 4 reserved]
    // Wait: 4+4+4+4+4+4+2+2+2+4 = 34... let me recount:
    // 0:name(2)+size(2)=4, 4:ping(4)=8, 8:scale(4)=12, 12:total_smp(4)=16,
    // 16:total_bins(4)=20, 20:first_bin(4)=24, 24:bins(2)=26, 26:total_beams(2)=28,
    // 28:beams(2)=30, 30:reserved(4)=34 → data at 34
    data_off = 34;

    size_t data_bytes = (size_t)n_beams_sec * n_bins;
    if (data_off + data_bytes > (size_t)sz) return;

    const uint8_t* data = sec + data_off;
    for (uint16_t beam = 0; beam < n_beams_sec; ++beam) {
        size_t row_start = (size_t)beam * b.total_bins;
        std::memcpy(b.image.data() + row_start + first_bin,
                    data + (size_t)beam * n_bins,
                    n_bins);
    }
    b.bins_placed += n_bins;
}

void AcousticAssembler::try_emit(uint32_t ping)
{
    auto it = bufs_.find(ping);
    if (it == bufs_.end()) return;
    auto& b = it->second;
    if (!b.has_h0 || b.total_bins == 0) return;
    if (b.bins_placed < b.total_bins) return;  // incomplete

    AidPing out;
    out.h0          = b.h0;
    out.rx_time     = b.rx_time;
    out.total_bins  = b.total_bins;
    out.n_beams     = b.n_beams;
    out.has_angles  = b.has_angles;
    std::memcpy(out.beam_angles_rad, b.beam_angles, 256 * sizeof(float));
    out.image = std::move(b.image);

    bufs_.erase(it);
    cb_(out);
}
