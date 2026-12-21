#pragma once
#include <cstdint>
#include <cstddef>

// ── STDBIN V3 — complete data model ──────────────────────────────────────────
// All structs derived from ixblue_stdbin_decoder data models (firmware copy).
// Wire order: big-endian.

// ── Navigation blocks (navigationBitMask) ────────────────────────────────────

struct SD_AttitudeHeading {          // bit  0,  12 B
    float heading_deg;
    float roll_deg;
    float pitch_deg;
};

struct SD_AttitudeHeadingDev {       // bit  1,  12 B
    float heading_stddev_deg;
    float roll_stddev_deg;
    float pitch_stddev_deg;
};

struct SD_RtHeaveSurgeSway {         // bit  2,  16 B
    float rt_heave_noBdL_m;  // positive up, no lever arm
    float rt_heave_atBdL_m;  // positive up, at lever arm
    float rt_surge_atBdL_m;  // positive forward
    float rt_sway_atBdL_m;   // positive port side
};

struct SD_SmartHeave {               // bit  3,   8 B
    int32_t validity_time_100us;
    float   smart_heave_m;           // positive up
};

struct SD_HeaveSurgeSwaySpeed {      // bit  4,  12 B
    float heave_speed_ms;   // positive up
    float surge_speed_ms;   // positive forward
    float sway_speed_ms;    // positive port side
};

struct SD_HeadingRollPitchRate {     // bit  5,  12 B
    float heading_rate_degs;
    float roll_rate_degs;
    float pitch_rate_degs;
};

struct SD_RotationRateVessel {       // bit  6,  12 B  (earth-rotation compensated)
    float xv1_degsec;
    float xv2_degsec;
    float xv3_degsec;
};

struct SD_Position {                 // bit  7,  21 B
    double  latitude_deg;
    double  longitude_deg;
    uint8_t altitude_ref;            // 0=geoid (MSL), 1=ellipsoid  (per ixblue_stdbin_decoder)
    float   altitude_m;              // positive up
};

struct SD_PositionDev {              // bit  8,  16 B
    float north_stddev_m;
    float east_stddev_m;
    float north_east_corr;
    float altitude_stddev_m;
};

struct SD_SpeedGeo {                 // bit  9,  12 B
    float north_ms;
    float east_ms;
    float up_ms;
};

struct SD_SpeedGeoDev {              // bit 10,  12 B
    float north_stddev_ms;
    float east_stddev_ms;
    float up_stddev_ms;
};

struct SD_CurrentGeo {               // bit 11,   8 B
    float north_ms;
    float east_ms;
};

struct SD_CurrentGeoDev {            // bit 12,   8 B
    float north_stddev_ms;
    float east_stddev_ms;
};

struct SD_SystemDate {               // bit 13,   4 B
    uint8_t  day;
    uint8_t  month;
    uint16_t year;
};

struct SD_SensorStatus {             // bit 14,   8 B
    uint32_t status1;
    uint32_t status2;
};

struct SD_InsAlgStatus {             // bit 15,  16 B  (4 words in V3)
    uint32_t status1;
    uint32_t status2;
    uint32_t status3;
    uint32_t status4;
};

struct SD_InsSysStatus {             // bit 16,  12 B
    uint32_t status1;
    uint32_t status2;
    uint32_t status3;
};

struct SD_InsUserStatus {            // bit 17,   4 B
    uint32_t status;
};

struct SD_AhrsAlgStatus {            // bit 18,   4 B
    uint32_t status;
};

struct SD_AhrsSysStatus {            // bit 19,  12 B
    uint32_t status1;
    uint32_t status2;
    uint32_t status3;
};

struct SD_AhrsUserStatus {           // bit 20,   4 B
    uint32_t status;
};

struct SD_SpeedVessel {              // bit 21,  12 B
    float xv1_ms;
    float xv2_ms;
    float xv3_ms;
};

struct SD_AccelVessel {              // bit 22,  12 B  (gravity-compensated)
    float xv1_ms2;
    float xv2_ms2;
    float xv3_ms2;
};

struct SD_AccelGeo {                 // bit 23,  12 B
    float north_ms2;
    float east_ms2;
    float up_ms2;
};

struct SD_CourseSpeedGnd {           // bit 24,   8 B
    float course_deg;
    float speed_ms;
};

struct SD_Temperatures {             // bit 25,  12 B
    float mean_temp_fog_c;
    float mean_temp_acc_c;
    float board_temp_c;
};

struct SD_AttitudeQuat {             // bit 26,  16 B
    float q0;
    float q1;
    float q2;
    float q3;
};

struct SD_AttitudeQuatDev {          // bit 27,  12 B
    float xi1_stddev;
    float xi2_stddev;
    float xi3_stddev;
};

struct SD_RawAccelVessel {           // bit 28,  12 B  (NOT gravity-compensated)
    float xv1_ms2;
    float xv2_ms2;
    float xv3_ms2;
};

struct SD_AccelVesselDev {           // bit 29,  12 B
    float xv1_stddev_ms2;
    float xv2_stddev_ms2;
    float xv3_stddev_ms2;
};

struct SD_RotRateVesselDev {         // bit 30,  12 B
    float xv1_stddev_degs;
    float xv2_stddev_degs;
    float xv3_stddev_degs;
};

// ── Extended navigation blocks (extendedNavigationBitMask) ───────────────────

struct SD_RotAccelVessel {           // ext bit 0,  12 B
    float xv1_degsec2;
    float xv2_degsec2;
    float xv3_degsec2;
};

struct SD_RotAccelVesselDev {        // ext bit 1,  12 B
    float xv1_stddev_degsec2;
    float xv2_stddev_degsec2;
    float xv3_stddev_degsec2;
};

struct SD_RawRotRateVessel {         // ext bit 2,  12 B
    float xv1_degsec;
    float xv2_degsec;
    float xv3_degsec;
};

struct SD_VehicleAttitude {          // ext bit 3,  12 B  (turret feature)
    float heading_deg;
    float roll_deg;
    float pitch_deg;
};

struct SD_VehicleAttitudeDev {       // ext bit 4,  12 B
    float heading_stddev_deg;
    float roll_stddev_deg;
    float pitch_stddev_deg;
};

struct SD_VehiclePosition {          // ext bit 5,  21 B  (turret feature)
    double  latitude_deg;
    double  longitude_deg;
    uint8_t altitude_ref;
    float   altitude_m;
};

struct SD_VehiclePositionDev {       // ext bit 6,  16 B
    float north_stddev_m;
    float east_stddev_m;
    float north_east_corr;
    float altitude_stddev_m;
};

// ── External sensor blocks (externalSensorBitMask) ───────────────────────────

struct SD_Utc {                      // ext_data bit  0,   5 B
    uint32_t validity_time_100us;
    uint8_t  source;
};

struct SD_Gnss {                     // ext_data bit 1/2/3, 46 B each
    int32_t validity_time_100us;
    uint8_t gnss_id;
    uint8_t gnss_quality;
    double  latitude_deg;
    double  longitude_deg;
    float   altitude_m;
    float   lat_stddev_m;
    float   lon_stddev_m;
    float   alt_stddev_m;
    float   lat_lon_cov_m2;
    float   geoidal_sep_m;
};

struct SD_Emlog {                    // ext_data bit 4/5,  13 B each
    int32_t validity_time_100us;
    uint8_t emlog_id;
    float   xv1_waterSpeed_ms;
    float   xv1_speed_stddev_ms;
};

struct SD_Usbl {                     // ext_data bit 6/7/8, 49 B each
    int32_t  validity_time_100us;
    uint8_t  usbl_id;
    uint8_t  beacon_id[8];
    double   latitude_deg;
    double   longitude_deg;
    float    altitude_m;
    float    north_stddev_m;
    float    east_stddev_m;
    float    lat_lon_cov_m2;
    float    altitude_stddev_m;
};

struct SD_Depth {                    // ext_data bit  9,  12 B
    int32_t validity_time_100us;
    float   depth_m;
    float   depth_stddev_m;
};

struct SD_DvlGroundSpeed {           // ext_data bit 10/21, 37 B each
    int32_t validity_time_100us;
    uint8_t dvl_id;
    float   xv1_ms;
    float   xv2_ms;
    float   xv3_ms;
    float   sound_speed_ms;
    float   altitude_m;
    float   xv1_stddev_ms;
    float   xv2_stddev_ms;
    float   xv3_stddev_ms;
};

struct SD_DvlWaterSpeed {            // ext_data bit 11/22, 33 B each
    int32_t validity_time_100us;
    uint8_t dvl_id;
    float   xv1_ms;
    float   xv2_ms;
    float   xv3_ms;
    float   sound_speed_ms;
    float   xv1_stddev_ms;
    float   xv2_stddev_ms;
    float   xv3_stddev_ms;
};

struct SD_SoundVelocity {            // ext_data bit 12,   8 B
    int32_t validity_time_100us;
    float   speed_ms;
};

struct SD_Dmi {                      // ext_data bit 13,   8 B
    int32_t validity_time_100us;
    int32_t pulse_count;
};

struct SD_Lbl {                      // ext_data bit 14-17, 41 B each
    int32_t validity_time_100us;
    uint8_t rfu;
    uint8_t beacon_id[8];
    double  beacon_lat_deg;
    double  beacon_lon_deg;
    float   beacon_alt_m;
    float   range_m;
    float   range_stddev_m;
};

struct SD_EventMarker {              // ext_data bit 18-20, 9 B each
    int32_t  validity_time_100us;
    uint8_t  event_id;
    uint32_t event_count;
};

struct SD_TurretAngles {             // ext_data bit 24,  16 B
    int32_t validity_time_100us;
    float   heading_deg;
    float   roll_deg;
    float   pitch_deg;
};

struct SD_Vtg {                      // ext_data bit 25/26, 17 B each
    int32_t validity_time_100us;
    uint8_t vtg_id;
    float   true_course_deg;
    float   magnetic_course_deg;
    float   speed_ms;
};

struct SD_LogBook {                  // ext_data bit 27,  12 B
    int32_t  validity_time_100us;
    uint32_t log_id;
    // 32-byte custom_text deliberately omitted; only 8B are in V3 (u32+u32+u32-4)
    // EXT_DATA_SIZES[27]=12 → only validity_time + log_id
};

// ── Complete parsed frame ─────────────────────────────────────────────────────

struct StdbinFrame {
    // ── Header ──────────────────────────────────────────────────────────────
    uint8_t  proto_version       = 0;
    uint32_t nav_mask            = 0;
    uint32_t ext_nav_mask        = 0;
    uint32_t ext_data_mask       = 0;
    uint32_t validity_time_100us = 0;
    uint32_t counter             = 0;
    double   rx_time             = 0.0;   // set by StdbinThread

    // ── Navigation blocks ────────────────────────────────────────────────────
    bool has_attitude      = false;  SD_AttitudeHeading     attitude;
    bool has_attitude_dev  = false;  SD_AttitudeHeadingDev  attitude_dev;
    bool has_rt_heave      = false;  SD_RtHeaveSurgeSway    rt_heave;
    bool has_smart_heave   = false;  SD_SmartHeave          smart_heave;
    bool has_heave_speed   = false;  SD_HeaveSurgeSwaySpeed heave_speed;
    bool has_hrp_rate      = false;  SD_HeadingRollPitchRate hrp_rate;
    bool has_rot_vessel    = false;  SD_RotationRateVessel  rot_vessel;
    bool has_position      = false;  SD_Position            position;
    bool has_pos_dev       = false;  SD_PositionDev         pos_dev;
    bool has_speed_geo     = false;  SD_SpeedGeo            speed_geo;
    bool has_speed_geo_dev = false;  SD_SpeedGeoDev         speed_geo_dev;
    bool has_current_geo   = false;  SD_CurrentGeo          current_geo;
    bool has_current_geo_dev = false; SD_CurrentGeoDev      current_geo_dev;
    bool has_sys_date      = false;  SD_SystemDate          sys_date;
    bool has_sensor_status = false;  SD_SensorStatus        sensor_status;
    bool has_ins_status    = false;  SD_InsAlgStatus        ins_status;
    bool has_ins_sys       = false;  SD_InsSysStatus        ins_sys;
    bool has_ins_user      = false;  SD_InsUserStatus       ins_user;
    bool has_ahrs_alg      = false;  SD_AhrsAlgStatus       ahrs_alg;
    bool has_ahrs_sys      = false;  SD_AhrsSysStatus       ahrs_sys;
    bool has_ahrs_user     = false;  SD_AhrsUserStatus      ahrs_user;
    bool has_speed_vessel  = false;  SD_SpeedVessel         speed_vessel;
    bool has_accel_vessel  = false;  SD_AccelVessel         accel_vessel;
    bool has_accel_geo     = false;  SD_AccelGeo            accel_geo;
    bool has_course_gnd    = false;  SD_CourseSpeedGnd      course_gnd;
    bool has_temperatures  = false;  SD_Temperatures        temperatures;
    bool has_quat          = false;  SD_AttitudeQuat        quat;
    bool has_quat_dev      = false;  SD_AttitudeQuatDev     quat_dev;
    bool has_raw_accel     = false;  SD_RawAccelVessel      raw_accel;
    bool has_accel_dev     = false;  SD_AccelVesselDev      accel_dev;
    bool has_rot_rate_dev  = false;  SD_RotRateVesselDev    rot_rate_dev;

    // ── Extended navigation blocks ───────────────────────────────────────────
    bool has_rot_accel        = false;  SD_RotAccelVessel      rot_accel;
    bool has_rot_accel_dev    = false;  SD_RotAccelVesselDev   rot_accel_dev;
    bool has_raw_rot          = false;  SD_RawRotRateVessel    raw_rot;
    bool has_vehicle_att      = false;  SD_VehicleAttitude     vehicle_att;
    bool has_vehicle_att_dev  = false;  SD_VehicleAttitudeDev  vehicle_att_dev;
    bool has_vehicle_pos      = false;  SD_VehiclePosition     vehicle_pos;
    bool has_vehicle_pos_dev  = false;  SD_VehiclePositionDev  vehicle_pos_dev;

    // ── External sensor blocks (inputs fed into Phins) ───────────────────────
    bool has_utc        = false;  SD_Utc        utc;
    bool has_gnss1      = false;  SD_Gnss       gnss1;
    bool has_gnss2      = false;  SD_Gnss       gnss2;
    bool has_gnss_man   = false;  SD_Gnss       gnss_man;
    bool has_emlog1     = false;  SD_Emlog      emlog1;
    bool has_emlog2     = false;  SD_Emlog      emlog2;
    bool has_usbl1      = false;  SD_Usbl       usbl1;
    bool has_usbl2      = false;  SD_Usbl       usbl2;
    bool has_usbl3      = false;  SD_Usbl       usbl3;
    bool has_depth      = false;  SD_Depth      depth;
    bool has_dvl_gs1    = false;  SD_DvlGroundSpeed dvl_gs1;
    bool has_dvl_ws1    = false;  SD_DvlWaterSpeed  dvl_ws1;
    bool has_sv         = false;  SD_SoundVelocity  sv;
    bool has_dmi        = false;  SD_Dmi        dmi;
    bool has_lbl1       = false;  SD_Lbl        lbl1;
    bool has_lbl2       = false;  SD_Lbl        lbl2;
    bool has_lbl3       = false;  SD_Lbl        lbl3;
    bool has_lbl4       = false;  SD_Lbl        lbl4;
    bool has_evt_a      = false;  SD_EventMarker evt_a;
    bool has_evt_b      = false;  SD_EventMarker evt_b;
    bool has_evt_c      = false;  SD_EventMarker evt_c;
    bool has_dvl_gs2    = false;  SD_DvlGroundSpeed dvl_gs2;
    bool has_dvl_ws2    = false;  SD_DvlWaterSpeed  dvl_ws2;
    bool has_turret     = false;  SD_TurretAngles   turret;
    bool has_vtg1       = false;  SD_Vtg        vtg1;
    bool has_vtg2       = false;  SD_Vtg        vtg2;
    bool has_logbook    = false;  SD_LogBook    logbook;
};

bool stdbin_parse(const uint8_t* data, size_t len, StdbinFrame& frame);
