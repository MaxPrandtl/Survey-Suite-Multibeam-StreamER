#include "stdbin_parser.h"
#include <cstring>

// ── Big-endian read helpers ──────────────────────────────────────────────────

static inline uint16_t rd_u16(const uint8_t* p) {
    return (uint16_t(p[0]) << 8) | p[1];
}
static inline uint32_t rd_u32(const uint8_t* p) {
    return (uint32_t(p[0]) << 24) | (uint32_t(p[1]) << 16)
         | (uint32_t(p[2]) <<  8) |  uint32_t(p[3]);
}
static inline int32_t rd_i32(const uint8_t* p) {
    return (int32_t)rd_u32(p);
}
static inline uint64_t rd_u64(const uint8_t* p) {
    return ((uint64_t)rd_u32(p) << 32) | rd_u32(p + 4);
}
static inline float rd_f32(const uint8_t* p) {
    uint32_t u = rd_u32(p);
    float f;
    memcpy(&f, &u, sizeof f);
    return f;
}
static inline double rd_f64(const uint8_t* p) {
    uint64_t u = rd_u64(p);
    double d;
    memcpy(&d, &u, sizeof d);
    return d;
}

// ── Block size tables (from firmware MemoryBlockParser constructors) ──────────
// 0 = unknown size → cannot skip, abort remaining parsing.

static const uint8_t NAV_SIZES[31] = {
    12, 12, 16,  8, 12, 12, 12, 21, 16, 12,
    12,  8,  8,  4,  8, 16, 12,  4,  4, 12,
     4, 12, 12, 12,  8, 12, 16, 12, 12, 12, 12
};

static const uint8_t EXT_NAV_SIZES[7] = {
    12, 12, 12, 12, 12, 21, 16
};

static const uint8_t EXT_DATA_SIZES[28] = {
//   0    1    2    3    4    5    6    7    8    9
     5,  46,  46,  46,  13,  13,  49,  49,  49,  12,
//  10   11   12   13   14   15   16   17   18   19
    37,  33,   8,   8,  41,  41,  41,  41,   9,   9,
//  20   21   22   23   24   25   26   27
     9,  37,  33,   0,  16,  17,  17,  12
};

// ── GNSS block decoder (46 B) ────────────────────────────────────────────────
static void decode_gnss(const uint8_t* d, SD_Gnss& g) {
    g.validity_time_100us = rd_i32(d);
    g.gnss_id      = d[4];
    g.gnss_quality = d[5];
    g.latitude_deg = rd_f64(d + 6);
    g.longitude_deg= rd_f64(d + 14);
    g.altitude_m   = rd_f32(d + 22);
    g.lat_stddev_m = rd_f32(d + 26);
    g.lon_stddev_m = rd_f32(d + 30);
    g.alt_stddev_m = rd_f32(d + 34);
    g.lat_lon_cov_m2 = rd_f32(d + 38);
    g.geoidal_sep_m  = rd_f32(d + 42);
}

// ── USBL block decoder (49 B) ────────────────────────────────────────────────
static void decode_usbl(const uint8_t* d, SD_Usbl& u) {
    u.validity_time_100us = rd_i32(d);
    u.usbl_id = d[4];
    memcpy(u.beacon_id, d + 5, 8);
    u.latitude_deg  = rd_f64(d + 13);
    u.longitude_deg = rd_f64(d + 21);
    u.altitude_m    = rd_f32(d + 29);
    u.north_stddev_m  = rd_f32(d + 33);
    u.east_stddev_m   = rd_f32(d + 37);
    u.lat_lon_cov_m2  = rd_f32(d + 41);
    u.altitude_stddev_m = rd_f32(d + 45);
}

// ── DVL ground speed decoder (37 B) ─────────────────────────────────────────
static void decode_dvl_gs(const uint8_t* d, SD_DvlGroundSpeed& g) {
    g.validity_time_100us = rd_i32(d);
    g.dvl_id        = d[4];
    g.xv1_ms        = rd_f32(d +  5);
    g.xv2_ms        = rd_f32(d +  9);
    g.xv3_ms        = rd_f32(d + 13);
    g.sound_speed_ms= rd_f32(d + 17);
    g.altitude_m    = rd_f32(d + 21);
    g.xv1_stddev_ms = rd_f32(d + 25);
    g.xv2_stddev_ms = rd_f32(d + 29);
    g.xv3_stddev_ms = rd_f32(d + 33);
}

// ── DVL water speed decoder (33 B) ──────────────────────────────────────────
static void decode_dvl_ws(const uint8_t* d, SD_DvlWaterSpeed& w) {
    w.validity_time_100us = rd_i32(d);
    w.dvl_id        = d[4];
    w.xv1_ms        = rd_f32(d +  5);
    w.xv2_ms        = rd_f32(d +  9);
    w.xv3_ms        = rd_f32(d + 13);
    w.sound_speed_ms= rd_f32(d + 17);
    w.xv1_stddev_ms = rd_f32(d + 21);
    w.xv2_stddev_ms = rd_f32(d + 25);
    w.xv3_stddev_ms = rd_f32(d + 29);
}

// ── LBL decoder (41 B) ───────────────────────────────────────────────────────
static void decode_lbl(const uint8_t* d, SD_Lbl& l) {
    l.validity_time_100us = rd_i32(d);
    l.rfu = d[4];
    memcpy(l.beacon_id, d + 5, 8);
    l.beacon_lat_deg  = rd_f64(d + 13);
    l.beacon_lon_deg  = rd_f64(d + 21);
    l.beacon_alt_m    = rd_f32(d + 29);
    l.range_m         = rd_f32(d + 33);
    l.range_stddev_m  = rd_f32(d + 37);
}

// ── Main parser ───────────────────────────────────────────────────────────────

bool stdbin_parse(const uint8_t* data, size_t len, StdbinFrame& frame) {
    if (len < 29) return false;
    if (data[0] != 'I' || data[1] != 'X') return false;
    if (data[2] != 3) return false;   // V3 only

    frame = StdbinFrame{};
    frame.proto_version = 3;

    size_t off = 3;
    frame.nav_mask      = rd_u32(data + off); off += 4;
    frame.ext_nav_mask  = rd_u32(data + off); off += 4;
    frame.ext_data_mask = rd_u32(data + off); off += 4;

    uint16_t tsize = rd_u16(data + off); off += 2;
    frame.validity_time_100us = rd_u32(data + off); off += 4;
    frame.counter             = rd_u32(data + off); off += 4;
    // off == 25

    if (len < tsize || tsize < 29) return false;

    // Checksum: sum of first (tsize-4) bytes == last 4 bytes BE
    uint32_t sum = 0;
    for (uint16_t i = 0; i < tsize - 4; ++i) sum += data[i];
    if (sum != rd_u32(data + tsize - 4)) return false;

    const size_t end = tsize - 4;

    // ── Navigation blocks ────────────────────────────────────────────────────
    for (int bit = 0; bit <= 30; ++bit) {
        if (!(frame.nav_mask & (1u << bit))) continue;
        uint8_t sz = NAV_SIZES[bit];
        if (off + sz > end) return false;
        const uint8_t* d = data + off;

        switch (bit) {
        case 0:   // AttitudeHeading
            frame.has_attitude = true;
            frame.attitude.heading_deg = rd_f32(d);
            frame.attitude.roll_deg    = rd_f32(d + 4);
            frame.attitude.pitch_deg   = rd_f32(d + 8);
            break;
        case 1:   // AttitudeHeadingDeviation
            frame.has_attitude_dev = true;
            frame.attitude_dev.heading_stddev_deg = rd_f32(d);
            frame.attitude_dev.roll_stddev_deg    = rd_f32(d + 4);
            frame.attitude_dev.pitch_stddev_deg   = rd_f32(d + 8);
            break;
        case 2:   // RealTimeHeaveSurgeSway
            frame.has_rt_heave = true;
            frame.rt_heave.rt_heave_noBdL_m = rd_f32(d);
            frame.rt_heave.rt_heave_atBdL_m = rd_f32(d + 4);
            frame.rt_heave.rt_surge_atBdL_m = rd_f32(d + 8);
            frame.rt_heave.rt_sway_atBdL_m  = rd_f32(d + 12);
            break;
        case 3:   // SmartHeave
            frame.has_smart_heave = true;
            frame.smart_heave.validity_time_100us = rd_i32(d);
            frame.smart_heave.smart_heave_m       = rd_f32(d + 4);
            break;
        case 4:   // HeaveSurgeSwaySpeed
            frame.has_heave_speed = true;
            frame.heave_speed.heave_speed_ms = rd_f32(d);
            frame.heave_speed.surge_speed_ms = rd_f32(d + 4);
            frame.heave_speed.sway_speed_ms  = rd_f32(d + 8);
            break;
        case 5:   // HeadingRollPitchRate
            frame.has_hrp_rate = true;
            frame.hrp_rate.heading_rate_degs = rd_f32(d);
            frame.hrp_rate.roll_rate_degs    = rd_f32(d + 4);
            frame.hrp_rate.pitch_rate_degs   = rd_f32(d + 8);
            break;
        case 6:   // RotationRateVesselFrame
            frame.has_rot_vessel = true;
            frame.rot_vessel.xv1_degsec = rd_f32(d);
            frame.rot_vessel.xv2_degsec = rd_f32(d + 4);
            frame.rot_vessel.xv3_degsec = rd_f32(d + 8);
            break;
        case 7:   // Position
            frame.has_position = true;
            frame.position.latitude_deg  = rd_f64(d);
            frame.position.longitude_deg = rd_f64(d + 8);
            frame.position.altitude_ref  = d[16];
            frame.position.altitude_m    = rd_f32(d + 17);
            break;
        case 8:   // PositionDeviation
            frame.has_pos_dev = true;
            frame.pos_dev.north_stddev_m    = rd_f32(d);
            frame.pos_dev.east_stddev_m     = rd_f32(d + 4);
            frame.pos_dev.north_east_corr   = rd_f32(d + 8);
            frame.pos_dev.altitude_stddev_m = rd_f32(d + 12);
            break;
        case 9:   // SpeedGeographicFrame
            frame.has_speed_geo = true;
            frame.speed_geo.north_ms = rd_f32(d);
            frame.speed_geo.east_ms  = rd_f32(d + 4);
            frame.speed_geo.up_ms    = rd_f32(d + 8);
            break;
        case 10:  // SpeedGeographicFrameDeviation
            frame.has_speed_geo_dev = true;
            frame.speed_geo_dev.north_stddev_ms = rd_f32(d);
            frame.speed_geo_dev.east_stddev_ms  = rd_f32(d + 4);
            frame.speed_geo_dev.up_stddev_ms    = rd_f32(d + 8);
            break;
        case 11:  // CurrentGeographicFrame
            frame.has_current_geo = true;
            frame.current_geo.north_ms = rd_f32(d);
            frame.current_geo.east_ms  = rd_f32(d + 4);
            break;
        case 12:  // CurrentGeographicFrameDeviation
            frame.has_current_geo_dev = true;
            frame.current_geo_dev.north_stddev_ms = rd_f32(d);
            frame.current_geo_dev.east_stddev_ms  = rd_f32(d + 4);
            break;
        case 13:  // SystemDate  (day u8, month u8, year u16 BE)
            frame.has_sys_date = true;
            frame.sys_date.day   = d[0];
            frame.sys_date.month = d[1];
            frame.sys_date.year  = rd_u16(d + 2);
            break;
        case 14:  // SensorStatus
            frame.has_sensor_status = true;
            frame.sensor_status.status1 = rd_u32(d);
            frame.sensor_status.status2 = rd_u32(d + 4);
            break;
        case 15:  // INSAlgorithmStatus (4 words in V3)
            frame.has_ins_status     = true;
            frame.ins_status.status1 = rd_u32(d);
            frame.ins_status.status2 = rd_u32(d + 4);
            frame.ins_status.status3 = rd_u32(d + 8);
            frame.ins_status.status4 = rd_u32(d + 12);
            break;
        case 16:  // INSSystemStatus
            frame.has_ins_sys     = true;
            frame.ins_sys.status1 = rd_u32(d);
            frame.ins_sys.status2 = rd_u32(d + 4);
            frame.ins_sys.status3 = rd_u32(d + 8);
            break;
        case 17:  // INSUserStatus
            frame.has_ins_user    = true;
            frame.ins_user.status = rd_u32(d);
            break;
        case 18:  // AHRSAlgorithmStatus
            frame.has_ahrs_alg    = true;
            frame.ahrs_alg.status = rd_u32(d);
            break;
        case 19:  // AHRSSystemStatus
            frame.has_ahrs_sys     = true;
            frame.ahrs_sys.status1 = rd_u32(d);
            frame.ahrs_sys.status2 = rd_u32(d + 4);
            frame.ahrs_sys.status3 = rd_u32(d + 8);
            break;
        case 20:  // AHRSUserStatus
            frame.has_ahrs_user    = true;
            frame.ahrs_user.status = rd_u32(d);
            break;
        case 21:  // SpeedVesselFrame
            frame.has_speed_vessel  = true;
            frame.speed_vessel.xv1_ms = rd_f32(d);
            frame.speed_vessel.xv2_ms = rd_f32(d + 4);
            frame.speed_vessel.xv3_ms = rd_f32(d + 8);
            break;
        case 22:  // AccelerationVesselFrame (gravity-compensated)
            frame.has_accel_vessel    = true;
            frame.accel_vessel.xv1_ms2 = rd_f32(d);
            frame.accel_vessel.xv2_ms2 = rd_f32(d + 4);
            frame.accel_vessel.xv3_ms2 = rd_f32(d + 8);
            break;
        case 23:  // AccelerationGeographicFrame
            frame.has_accel_geo       = true;
            frame.accel_geo.north_ms2 = rd_f32(d);
            frame.accel_geo.east_ms2  = rd_f32(d + 4);
            frame.accel_geo.up_ms2    = rd_f32(d + 8);
            break;
        case 24:  // CourseSpeedOverGround
            frame.has_course_gnd       = true;
            frame.course_gnd.course_deg = rd_f32(d);
            frame.course_gnd.speed_ms   = rd_f32(d + 4);
            break;
        case 25:  // Temperatures
            frame.has_temperatures           = true;
            frame.temperatures.mean_temp_fog_c = rd_f32(d);
            frame.temperatures.mean_temp_acc_c = rd_f32(d + 4);
            frame.temperatures.board_temp_c    = rd_f32(d + 8);
            break;
        case 26:  // AttitudeQuaternion
            frame.has_quat  = true;
            frame.quat.q0   = rd_f32(d);
            frame.quat.q1   = rd_f32(d + 4);
            frame.quat.q2   = rd_f32(d + 8);
            frame.quat.q3   = rd_f32(d + 12);
            break;
        case 27:  // AttitudeQuaternionDeviation
            frame.has_quat_dev         = true;
            frame.quat_dev.xi1_stddev  = rd_f32(d);
            frame.quat_dev.xi2_stddev  = rd_f32(d + 4);
            frame.quat_dev.xi3_stddev  = rd_f32(d + 8);
            break;
        case 28:  // RawAccelerationVesselFrame (NOT gravity-compensated)
            frame.has_raw_accel      = true;
            frame.raw_accel.xv1_ms2  = rd_f32(d);
            frame.raw_accel.xv2_ms2  = rd_f32(d + 4);
            frame.raw_accel.xv3_ms2  = rd_f32(d + 8);
            break;
        case 29:  // AccelerationVesselFrameDeviation
            frame.has_accel_dev             = true;
            frame.accel_dev.xv1_stddev_ms2  = rd_f32(d);
            frame.accel_dev.xv2_stddev_ms2  = rd_f32(d + 4);
            frame.accel_dev.xv3_stddev_ms2  = rd_f32(d + 8);
            break;
        case 30:  // RotationRateVesselFrameDeviation
            frame.has_rot_rate_dev              = true;
            frame.rot_rate_dev.xv1_stddev_degs  = rd_f32(d);
            frame.rot_rate_dev.xv2_stddev_degs  = rd_f32(d + 4);
            frame.rot_rate_dev.xv3_stddev_degs  = rd_f32(d + 8);
            break;
        default:
            break;
        }
        off += sz;
    }

    // ── Extended navigation blocks ───────────────────────────────────────────
    for (int bit = 0; bit <= 6; ++bit) {
        if (!(frame.ext_nav_mask & (1u << bit))) continue;
        uint8_t sz = EXT_NAV_SIZES[bit];
        if (off + sz > end) return false;
        const uint8_t* d = data + off;

        switch (bit) {
        case 0:  // RotationAccelerationVesselFrame
            frame.has_rot_accel = true;
            frame.rot_accel.xv1_degsec2 = rd_f32(d);
            frame.rot_accel.xv2_degsec2 = rd_f32(d + 4);
            frame.rot_accel.xv3_degsec2 = rd_f32(d + 8);
            break;
        case 1:  // RotationAccelerationVesselFrameDeviation
            frame.has_rot_accel_dev = true;
            frame.rot_accel_dev.xv1_stddev_degsec2 = rd_f32(d);
            frame.rot_accel_dev.xv2_stddev_degsec2 = rd_f32(d + 4);
            frame.rot_accel_dev.xv3_stddev_degsec2 = rd_f32(d + 8);
            break;
        case 2:  // RawRotationRateVesselFrame
            frame.has_raw_rot = true;
            frame.raw_rot.xv1_degsec = rd_f32(d);
            frame.raw_rot.xv2_degsec = rd_f32(d + 4);
            frame.raw_rot.xv3_degsec = rd_f32(d + 8);
            break;
        case 3:  // VehicleAttitudeHeading (turret)
            frame.has_vehicle_att = true;
            frame.vehicle_att.heading_deg = rd_f32(d);
            frame.vehicle_att.roll_deg    = rd_f32(d + 4);
            frame.vehicle_att.pitch_deg   = rd_f32(d + 8);
            break;
        case 4:  // VehicleAttitudeHeadingDeviation
            frame.has_vehicle_att_dev = true;
            frame.vehicle_att_dev.heading_stddev_deg = rd_f32(d);
            frame.vehicle_att_dev.roll_stddev_deg    = rd_f32(d + 4);
            frame.vehicle_att_dev.pitch_stddev_deg   = rd_f32(d + 8);
            break;
        case 5:  // VehiclePosition
            frame.has_vehicle_pos = true;
            frame.vehicle_pos.latitude_deg  = rd_f64(d);
            frame.vehicle_pos.longitude_deg = rd_f64(d + 8);
            frame.vehicle_pos.altitude_ref  = d[16];
            frame.vehicle_pos.altitude_m    = rd_f32(d + 17);
            break;
        case 6:  // VehiclePositionDeviation
            frame.has_vehicle_pos_dev = true;
            frame.vehicle_pos_dev.north_stddev_m    = rd_f32(d);
            frame.vehicle_pos_dev.east_stddev_m     = rd_f32(d + 4);
            frame.vehicle_pos_dev.north_east_corr   = rd_f32(d + 8);
            frame.vehicle_pos_dev.altitude_stddev_m = rd_f32(d + 12);
            break;
        default:
            break;
        }
        off += sz;
    }

    // ── External sensor blocks ───────────────────────────────────────────────
    for (int bit = 0; bit <= 27; ++bit) {
        if (!(frame.ext_data_mask & (1u << bit))) continue;
        uint8_t sz = EXT_DATA_SIZES[bit];
        if (sz == 0) return false;   // unknown size, cannot advance
        if (off + sz > end) return false;
        const uint8_t* d = data + off;

        switch (bit) {
        case 0:   // UTC
            frame.has_utc = true;
            frame.utc.validity_time_100us = rd_u32(d);
            frame.utc.source = d[4];
            break;
        case 1:   // GNSS1
            frame.has_gnss1 = true;
            decode_gnss(d, frame.gnss1);
            break;
        case 2:   // GNSS2
            frame.has_gnss2 = true;
            decode_gnss(d, frame.gnss2);
            break;
        case 3:   // GNSS Manual
            frame.has_gnss_man = true;
            decode_gnss(d, frame.gnss_man);
            break;
        case 4:   // EMLOG1
            frame.has_emlog1 = true;
            frame.emlog1.validity_time_100us = rd_i32(d);
            frame.emlog1.emlog_id            = d[4];
            frame.emlog1.xv1_waterSpeed_ms   = rd_f32(d + 5);
            frame.emlog1.xv1_speed_stddev_ms = rd_f32(d + 9);
            break;
        case 5:   // EMLOG2
            frame.has_emlog2 = true;
            frame.emlog2.validity_time_100us = rd_i32(d);
            frame.emlog2.emlog_id            = d[4];
            frame.emlog2.xv1_waterSpeed_ms   = rd_f32(d + 5);
            frame.emlog2.xv1_speed_stddev_ms = rd_f32(d + 9);
            break;
        case 6:   // USBL1
            frame.has_usbl1 = true;
            decode_usbl(d, frame.usbl1);
            break;
        case 7:   // USBL2
            frame.has_usbl2 = true;
            decode_usbl(d, frame.usbl2);
            break;
        case 8:   // USBL3
            frame.has_usbl3 = true;
            decode_usbl(d, frame.usbl3);
            break;
        case 9:   // Depth
            frame.has_depth = true;
            frame.depth.validity_time_100us = rd_i32(d);
            frame.depth.depth_m             = rd_f32(d + 4);
            frame.depth.depth_stddev_m      = rd_f32(d + 8);
            break;
        case 10:  // DvlGroundSpeed1
            frame.has_dvl_gs1 = true;
            decode_dvl_gs(d, frame.dvl_gs1);
            break;
        case 11:  // DvlWaterSpeed1
            frame.has_dvl_ws1 = true;
            decode_dvl_ws(d, frame.dvl_ws1);
            break;
        case 12:  // SoundVelocity
            frame.has_sv = true;
            frame.sv.validity_time_100us = rd_i32(d);
            frame.sv.speed_ms            = rd_f32(d + 4);
            break;
        case 13:  // DMI
            frame.has_dmi = true;
            frame.dmi.validity_time_100us = rd_i32(d);
            frame.dmi.pulse_count         = rd_i32(d + 4);
            break;
        case 14:  // LBL1
            frame.has_lbl1 = true;
            decode_lbl(d, frame.lbl1);
            break;
        case 15:  // LBL2
            frame.has_lbl2 = true;
            decode_lbl(d, frame.lbl2);
            break;
        case 16:  // LBL3
            frame.has_lbl3 = true;
            decode_lbl(d, frame.lbl3);
            break;
        case 17:  // LBL4
            frame.has_lbl4 = true;
            decode_lbl(d, frame.lbl4);
            break;
        case 18:  // EventMarker A
            frame.has_evt_a = true;
            frame.evt_a.validity_time_100us = rd_i32(d);
            frame.evt_a.event_id            = d[4];
            frame.evt_a.event_count         = rd_u32(d + 5);
            break;
        case 19:  // EventMarker B
            frame.has_evt_b = true;
            frame.evt_b.validity_time_100us = rd_i32(d);
            frame.evt_b.event_id            = d[4];
            frame.evt_b.event_count         = rd_u32(d + 5);
            break;
        case 20:  // EventMarker C
            frame.has_evt_c = true;
            frame.evt_c.validity_time_100us = rd_i32(d);
            frame.evt_c.event_id            = d[4];
            frame.evt_c.event_count         = rd_u32(d + 5);
            break;
        case 21:  // DvlGroundSpeed2
            frame.has_dvl_gs2 = true;
            decode_dvl_gs(d, frame.dvl_gs2);
            break;
        case 22:  // DvlWaterSpeed2
            frame.has_dvl_ws2 = true;
            decode_dvl_ws(d, frame.dvl_ws2);
            break;
        // case 23: unknown size (EXT_DATA_SIZES[23]==0) — already guarded above
        case 24:  // TurretAngles
            frame.has_turret = true;
            frame.turret.validity_time_100us = rd_i32(d);
            frame.turret.heading_deg         = rd_f32(d + 4);
            frame.turret.roll_deg            = rd_f32(d + 8);
            frame.turret.pitch_deg           = rd_f32(d + 12);
            break;
        case 25:  // VTG1
            frame.has_vtg1 = true;
            frame.vtg1.validity_time_100us  = rd_i32(d);
            frame.vtg1.vtg_id               = d[4];
            frame.vtg1.true_course_deg       = rd_f32(d + 5);
            frame.vtg1.magnetic_course_deg   = rd_f32(d + 9);
            frame.vtg1.speed_ms              = rd_f32(d + 13);
            break;
        case 26:  // VTG2
            frame.has_vtg2 = true;
            frame.vtg2.validity_time_100us  = rd_i32(d);
            frame.vtg2.vtg_id               = d[4];
            frame.vtg2.true_course_deg       = rd_f32(d + 5);
            frame.vtg2.magnetic_course_deg   = rd_f32(d + 9);
            frame.vtg2.speed_ms              = rd_f32(d + 13);
            break;
        case 27:  // LogBook  (12 B: validity_time i32 + log_id u32 + 4 padding)
            frame.has_logbook = true;
            frame.logbook.validity_time_100us = rd_i32(d);
            frame.logbook.log_id              = rd_u32(d + 4);
            // remaining 4 B are the first chars of custom_text, ignored here
            break;
        default:
            break;
        }
        off += sz;
    }

    return true;
}
