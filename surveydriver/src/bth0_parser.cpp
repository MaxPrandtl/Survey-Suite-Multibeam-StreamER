#include "bth0_parser.h"
#include <cstring>
#include <cstdlib>

// ---------------------------------------------------------------------------
// Big-endian read helpers
// ---------------------------------------------------------------------------

static inline uint16_t be16(const uint8_t* p) {
    return (uint16_t)(((uint16_t)p[0] << 8) | p[1]);
}

static inline uint32_t be32(const uint8_t* p) {
    return ((uint32_t)p[0] << 24) | ((uint32_t)p[1] << 16) |
           ((uint32_t)p[2] <<  8) |  (uint32_t)p[3];
}

static inline float bef32(const uint8_t* p) {
    uint32_t raw = be32(p);
    float f;
    memcpy(&f, &raw, sizeof(f));
    return f;
}

// ---------------------------------------------------------------------------
// Section name constants (big-endian u16 ASCII)
// ---------------------------------------------------------------------------
static constexpr uint32_t MAGIC_BTH0 = 0x42544830u; // 'BTH0'
static constexpr uint16_t SEC_H0     = 0x4830u;     // 'H0'
static constexpr uint16_t SEC_R0     = 0x5230u;     // 'R0'
static constexpr uint16_t SEC_A0     = 0x4130u;     // 'A0'
static constexpr uint16_t SEC_A2     = 0x4132u;     // 'A2'
static constexpr uint16_t SEC_I1     = 0x4931u;     // 'I1'
static constexpr uint16_t SEC_G0     = 0x4730u;     // 'G0'
static constexpr uint16_t SEC_Q0     = 0x5130u;     // 'Q0'

// ---------------------------------------------------------------------------
// H0 section — field byte offsets from start of H0 data (after name+size hdr)
// ---------------------------------------------------------------------------
static constexpr size_t H0_OFF_MODEL_NUM       =   0; //  12 bytes ASCII
static constexpr size_t H0_OFF_SERIAL_NUM      =  12; //  12 bytes ASCII
static constexpr size_t H0_OFF_TIME_SEC        =  24; // u32
static constexpr size_t H0_OFF_TIME_NS         =  28; // u32
static constexpr size_t H0_OFF_PING_NUMBER     =  32; // u32
static constexpr size_t H0_OFF_PING_PERIOD     =  36; // f32
static constexpr size_t H0_OFF_SOUND_SPEED     =  40; // f32
static constexpr size_t H0_OFF_FREQUENCY       =  44; // f32
static constexpr size_t H0_OFF_TX_POWER        =  48; // f32  dB re 1 µPa at 1 m
static constexpr size_t H0_OFF_TX_PW           =  52; // f32  seconds
static constexpr size_t H0_OFF_TX_BW_VERT      =  56; // f32  radians
static constexpr size_t H0_OFF_TX_BW_HORIZ     =  60; // f32  radians
static constexpr size_t H0_OFF_TX_STEER_VERT   =  64; // f32  radians
static constexpr size_t H0_OFF_TX_STEER_HORIZ  =  68; // f32  radians
static constexpr size_t H0_OFF_PROJ_TEMP       =  72; // u16  ×100 Kelvin
static constexpr size_t H0_OFF_VTX_OFFSET      =  74; // s16  ×100 dB
static constexpr size_t H0_OFF_RX_BANDWIDTH    =  76; // f32  Hz
static constexpr size_t H0_OFF_RX_SAMPLERATE   =  80; // f32  Hz
static constexpr size_t H0_OFF_RX_RANGE        =  84; // f32  metres
static constexpr size_t H0_OFF_RX_GAIN         =  88; // f32  ×2 = relative dB
static constexpr size_t H0_OFF_RX_SPREADING    =  92; // f32  dB×log(range)
static constexpr size_t H0_OFF_RX_ABSORPTION   =  96; // f32  dB/km
static constexpr size_t H0_OFF_RX_MOUNT_TILT   = 100; // f32  radians
// RxMiscInfo(4) reserved(2)
static constexpr size_t H0_OFF_POINTS          = 110; // u16
static constexpr size_t H0_DATA_SIZE           = 112; // total H0 data bytes
static constexpr size_t H0_SECTION_SIZE        = 116; // 4-byte hdr + 112 data

// ---------------------------------------------------------------------------
bool bth0_parse(const uint8_t* data, size_t len, Bth0Frame& frame)
{
    frame.valid             = false;
    frame.has_angles        = false;
    frame.has_intensity     = false;
    frame.has_quality       = false;
    frame.has_proj_offsets  = false;
    frame.has_gate          = false;
    frame.proj_z_offset_m   = 0.f;
    frame.proj_y_offset_m   = 0.f;
    frame.proj_x_offset_m   = 0.f;
    frame.gate_min_s        = 0.f;
    frame.gate_max_s        = 0.f;
    frame.gate_slope_rad    = 0.f;

    // Minimum: packet header(12) + H0 section(116)
    if (len < 12 + H0_SECTION_SIZE) return false;

    // Validate packet magic 'BTH0'
    if (be32(data) != MAGIC_BTH0) return false;

    // -----------------------------------------------------------------------
    // Parse H0 section (always at fixed offset 12)
    // -----------------------------------------------------------------------
    const uint8_t* h0 = data + 12;
    if (be16(h0) != SEC_H0) return false;
    uint16_t h0_size = be16(h0 + 2); // section total size incl. name+size
    if (h0_size < H0_SECTION_SIZE)   return false;

    const uint8_t* h0d = h0 + 4; // H0 data start

    frame.bth0_time    = (double)be32(h0d + H0_OFF_TIME_SEC)
                       + (double)be32(h0d + H0_OFF_TIME_NS) * 1e-9;
    frame.ping_number  = be32(h0d  + H0_OFF_PING_NUMBER);
    frame.ping_period_s = bef32(h0d + H0_OFF_PING_PERIOD);
    frame.sound_speed_ms = bef32(h0d + H0_OFF_SOUND_SPEED);
    frame.frequency_hz = bef32(h0d + H0_OFF_FREQUENCY);
    frame.rx_range_m   = bef32(h0d + H0_OFF_RX_RANGE);
    frame.n_points     = be16(h0d  + H0_OFF_POINTS);

    // model / serial (12-byte null-padded ASCII)
    memcpy(frame.model_number,  h0d + H0_OFF_MODEL_NUM,  12);
    memcpy(frame.serial_number, h0d + H0_OFF_SERIAL_NUM, 12);
    frame.model_number[12]  = '\0';
    frame.serial_number[12] = '\0';

    // transmit parameters
    frame.tx_power_db          = bef32(h0d + H0_OFF_TX_POWER);
    frame.tx_pulse_width_s     = bef32(h0d + H0_OFF_TX_PW);
    frame.tx_bw_vert_rad       = bef32(h0d + H0_OFF_TX_BW_VERT);
    frame.tx_bw_horiz_rad      = bef32(h0d + H0_OFF_TX_BW_HORIZ);
    frame.tx_steer_vert_rad    = bef32(h0d + H0_OFF_TX_STEER_VERT);
    frame.tx_steer_horiz_rad   = bef32(h0d + H0_OFF_TX_STEER_HORIZ);
    frame.proj_temp_cK         = be16(h0d  + H0_OFF_PROJ_TEMP);
    frame.vtx_offset_cdb       = (int16_t)be16(h0d + H0_OFF_VTX_OFFSET);

    // receive parameters
    frame.rx_bandwidth_hz         = bef32(h0d + H0_OFF_RX_BANDWIDTH);
    frame.rx_sample_rate_hz       = bef32(h0d + H0_OFF_RX_SAMPLERATE);
    frame.rx_gain                 = bef32(h0d + H0_OFF_RX_GAIN);
    frame.rx_spreading_db         = bef32(h0d + H0_OFF_RX_SPREADING);
    frame.rx_absorption_db_per_km = bef32(h0d + H0_OFF_RX_ABSORPTION);
    frame.rx_mount_tilt_rad       = bef32(h0d + H0_OFF_RX_MOUNT_TILT);

    if (frame.n_points == 0 || frame.n_points > BTH0_MAX_BEAMS) return false;

    // -----------------------------------------------------------------------
    // Iterate remaining sections
    // -----------------------------------------------------------------------
    size_t pos = 12 + h0_size; // byte offset past H0

    // Temporary storage for R0 (convert to depth after all sections parsed)
    float    r0_scaling  = 0.0f;
    uint16_t r0_raw[BTH0_MAX_BEAMS] = {};
    bool     has_R0 = false;

    while (pos + 4 <= len) {
        uint16_t sec_name = be16(data + pos);
        uint16_t sec_size = be16(data + pos + 2);

        if (sec_size < 4) break; // malformed
        if (pos + sec_size > len) break;

        const uint8_t* sd = data + pos + 4; // section data (past name+size)

        // ------------------------------------------------------------------
        // R0: 16-bit ranges [seconds two-way]
        // layout: ScalingFactor(f32) | Range[N](u16) | pad(0 or 2 bytes)
        // ------------------------------------------------------------------
        if (sec_name == SEC_R0) {
            r0_scaling = bef32(sd);
            const uint8_t* rp = sd + 4;
            for (uint16_t i = 0; i < frame.n_points; i++) {
                r0_raw[i] = be16(rp + i * 2);
            }
            has_R0 = true;
        }
        // ------------------------------------------------------------------
        // A0: equi-angle spacing (angles linearly interpolated)
        // layout: AngleFirst(f32) | AngleLast(f32) | MoreInfo[6](24 bytes)
        //   MoreInfo_0(f32)=reserved | MoreInfo_1(f32)=Z | MoreInfo_2(f32)=Y | MoreInfo_3(f32)=X
        // ------------------------------------------------------------------
        else if (sec_name == SEC_A0) {
            float first = bef32(sd);
            float last  = bef32(sd + 4);
            float step  = (frame.n_points > 1)
                          ? (last - first) / (float)(frame.n_points - 1)
                          : 0.0f;
            for (uint16_t i = 0; i < frame.n_points; i++) {
                frame.beam_angle_rad[i] = first + (float)i * step;
            }
            frame.has_angles = true;
            // projector lever-arm offsets: sd+8=MoreInfo[0..5]
            // MoreInfo_1=Z (sd+12), MoreInfo_2=Y (sd+16), MoreInfo_3=X (sd+20)
            if (sec_size >= 4 + 8 + 24) { // name+size + 2 angles + 6 MoreInfo
                frame.proj_z_offset_m  = bef32(sd + 12);
                frame.proj_y_offset_m  = bef32(sd + 16);
                frame.proj_x_offset_m  = bef32(sd + 20);
                frame.has_proj_offsets = true;
            }
        }
        // ------------------------------------------------------------------
        // A2: equi-distant spacing (cumulative angle steps)
        // layout: AngleFirst(f32) | ScalingFactor(f32) | MoreInfo[6](24 B)
        //         | AngleStep[N](u16)
        // angle[n] = AngleFirst + (32-bit cumulative sum of step[0..n]) * SF
        // ------------------------------------------------------------------
        else if (sec_name == SEC_A2) {
            float first = bef32(sd);
            float sf    = bef32(sd + 4);
            // projector offsets: same MoreInfo layout as A0
            if (sec_size >= 4 + 8 + 24) {
                frame.proj_z_offset_m  = bef32(sd + 12);
                frame.proj_y_offset_m  = bef32(sd + 16);
                frame.proj_x_offset_m  = bef32(sd + 20);
                frame.has_proj_offsets = true;
            }
            const uint8_t* sp = sd + 32; // skip AngleFirst + SF + MoreInfo[6]
            uint32_t cum = 0;
            for (uint16_t i = 0; i < frame.n_points; i++) {
                cum += be16(sp + i * 2);
                frame.beam_angle_rad[i] = first + (float)cum * sf;
            }
            frame.has_angles = true;
        }
        // ------------------------------------------------------------------
        // I1: 16-bit intensity
        // layout: ScalingFactor(f32) | Intensity[N](u16)
        // intensity[n] = Intensity[n] * ScalingFactor [micropascals]
        // ------------------------------------------------------------------
        else if (sec_name == SEC_I1) {
            float sf = bef32(sd);
            const uint8_t* ip = sd + 4;
            for (uint16_t i = 0; i < frame.n_points; i++) {
                frame.beam_intensity[i] = (float)be16(ip + i * 2) * sf;
            }
            frame.has_intensity = true;
        }
        // ------------------------------------------------------------------
        // G0: straight-line depth gate
        // layout: DepthGateMin(f32) | DepthGateMax(f32) | DepthGateSlope(f32)
        // values in seconds two-way
        // ------------------------------------------------------------------
        else if (sec_name == SEC_G0) {
            if (sec_size >= 4 + 12) { // name+size + 3 floats
                frame.gate_min_s     = bef32(sd);
                frame.gate_max_s     = bef32(sd + 4);
                frame.gate_slope_rad = bef32(sd + 8);
                frame.has_gate       = true;
            }
        }
        // ------------------------------------------------------------------
        // Q0: 4-bit quality flags, 8 beams per u32, packed left-to-right
        // bits: 3=phase_detect, 2=magnitude_detect, 1=reserved, 0=reserved
        // ------------------------------------------------------------------
        else if (sec_name == SEC_Q0) {
            const uint8_t* qp = sd;
            for (uint16_t i = 0; i < frame.n_points; i++) {
                uint32_t word  = be32(qp + (i / 8) * 4);
                uint32_t shift = (uint32_t)(7 - (i % 8)) * 4;
                frame.beam_quality[i] = (uint8_t)((word >> shift) & 0xFu);
            }
            frame.has_quality = true;
        }

        pos += sec_size;
    }

    if (!has_R0) return false;

    // -----------------------------------------------------------------------
    // Convert raw ranges [seconds two-way] to depth [metres positive-down]
    // depth = (range_s * sound_speed) / 2
    // -----------------------------------------------------------------------
    for (uint16_t i = 0; i < frame.n_points; i++) {
        float range_s = (float)r0_raw[i] * r0_scaling;
        frame.beam_depth_m[i] = range_s * frame.sound_speed_ms * 0.5f;
    }

    frame.valid = true;
    return true;
}
