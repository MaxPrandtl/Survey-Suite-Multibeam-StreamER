#pragma once
#include "stdbin_parser.h"
#include "bth0_parser.h"
#include "sth0_parser.h"
#include "truepix_assembler.h"
#include "acoustic_assembler.h"
#include "mqtt_sensor_receiver.h"
#include <hdf5.h>
#include <string>
#include <mutex>

// Maximum column counts for 2-D HDF5 datasets (zero-padded)
static constexpr hsize_t TPX_H5_MAX_SAMPLES = 2048;   // per side (port/stbd)
static constexpr hsize_t AID_H5_MAX_BINS    = 300;    // range bins per beam row

// HDF5 mission file writer.  One instance per recording session.
//
// /navigation/            — STDBIN nav frames (all rates)
// /bathymetry/            — BTH0 pings
// /head_status/           — STH0 ~1 Hz health/status
// /truepix/               — TPX0 assembled pings (port + stbd magnitude)
// /acoustic_image/        — AID0 assembled 8-bit image pings

class HDF5Writer {
public:
    HDF5Writer()  = default;
    ~HDF5Writer() { close(); }

    bool open(const std::string& path);
    void close();
    bool is_open() const;

    void append_nav(const StdbinFrame& frame, double rx_time);
    void append_bathy(const Bth0Frame& frame);
    void append_sth0(const Sth0Frame& frame);
    void append_truepix(const TpxPing& ping);
    void append_acoustic(const AidPing& ping);
    void append_sensors(const MqttSensorFrame& frame);

private:
    hid_t make_1d(hid_t group, const char* name, hid_t h5type, hsize_t chunk);
    hid_t make_2d(hid_t group, const char* name, hid_t h5type,
                  hsize_t chunk_rows, hsize_t cols);
    hid_t make_3d(hid_t group, const char* name, hid_t h5type,
                  hsize_t chunk_pings, hsize_t dim1, hsize_t dim2);

    void append_scalar_f64(hid_t dset, double v);
    void append_scalar_f32(hid_t dset, float  v);
    void append_scalar_u32(hid_t dset, uint32_t v);
    void append_scalar_u16(hid_t dset, uint16_t v);
    void append_row_f32   (hid_t dset, const float*   row, hsize_t cols);
    void append_row_u8    (hid_t dset, const uint8_t* row, hsize_t cols);
    // Append a 2-D slice [beams × bins] to a 3-D dataset
    void append_image_u8  (hid_t dset, const uint8_t* img,
                           hsize_t n_beams, hsize_t n_bins,
                           hsize_t max_beams, hsize_t max_bins);

    mutable std::mutex mtx_;
    hid_t file_  = H5I_INVALID_HID;

    // /navigation — reception timestamp
    hid_t nav_ts_    = H5I_INVALID_HID;   // laptop rx time  (f64)

    // AttitudeHeading (bit 0)
    hid_t nav_hdg_   = H5I_INVALID_HID;
    hid_t nav_roll_  = H5I_INVALID_HID;
    hid_t nav_pitch_ = H5I_INVALID_HID;
    // AttitudeHeadingDeviation (bit 1)
    hid_t nav_hdg_sd_   = H5I_INVALID_HID;
    hid_t nav_roll_sd_  = H5I_INVALID_HID;
    hid_t nav_pitch_sd_ = H5I_INVALID_HID;
    // RealTimeHeaveSurgeSway (bit 2)
    hid_t nav_heave_noBdL_ = H5I_INVALID_HID;
    hid_t nav_heave_atBdL_ = H5I_INVALID_HID;
    hid_t nav_surge_atBdL_ = H5I_INVALID_HID;
    hid_t nav_sway_atBdL_  = H5I_INVALID_HID;
    // SmartHeave (bit 3)
    hid_t nav_smart_heave_ = H5I_INVALID_HID;
    // HeaveSurgeSwaySpeed (bit 4)
    hid_t nav_heave_spd_ = H5I_INVALID_HID;
    hid_t nav_surge_spd_ = H5I_INVALID_HID;
    hid_t nav_sway_spd_  = H5I_INVALID_HID;
    // HeadingRollPitchRate (bit 5)
    hid_t nav_hdg_rate_   = H5I_INVALID_HID;
    hid_t nav_roll_rate_  = H5I_INVALID_HID;
    hid_t nav_pitch_rate_ = H5I_INVALID_HID;
    // RotationRateVesselFrame (bit 6)
    hid_t nav_rot_xv1_ = H5I_INVALID_HID;
    hid_t nav_rot_xv2_ = H5I_INVALID_HID;
    hid_t nav_rot_xv3_ = H5I_INVALID_HID;
    // Position (bit 7)
    hid_t nav_lat_     = H5I_INVALID_HID;
    hid_t nav_lon_     = H5I_INVALID_HID;
    hid_t nav_alt_     = H5I_INVALID_HID;
    hid_t nav_alt_ref_ = H5I_INVALID_HID;   // 0=geoid/MSL, 1=ellipsoid, 255=assente
    // Frame header STDBIN (sempre presenti in V3)
    hid_t nav_counter_ = H5I_INVALID_HID;   // contatore frame → rileva frame persi
    hid_t nav_valtime_ = H5I_INVALID_HID;   // validity_time_100us (tempo di validità INS)
    // PositionDeviation (bit 8)
    hid_t nav_lat_sd_  = H5I_INVALID_HID;
    hid_t nav_lon_sd_  = H5I_INVALID_HID;
    hid_t nav_ne_corr_ = H5I_INVALID_HID;
    hid_t nav_alt_sd_  = H5I_INVALID_HID;
    // SpeedGeographicFrame (bit 9)
    hid_t nav_spd_north_ = H5I_INVALID_HID;
    hid_t nav_spd_east_  = H5I_INVALID_HID;
    hid_t nav_spd_up_    = H5I_INVALID_HID;
    // SpeedGeographicFrameDeviation (bit 10)
    hid_t nav_spd_north_sd_ = H5I_INVALID_HID;
    hid_t nav_spd_east_sd_  = H5I_INVALID_HID;
    hid_t nav_spd_up_sd_    = H5I_INVALID_HID;
    // CurrentGeographicFrame (bit 11)
    hid_t nav_cur_north_ = H5I_INVALID_HID;
    hid_t nav_cur_east_  = H5I_INVALID_HID;
    // CurrentGeographicFrameDeviation (bit 12)
    hid_t nav_cur_north_sd_ = H5I_INVALID_HID;
    hid_t nav_cur_east_sd_  = H5I_INVALID_HID;
    // SystemDate (bit 13)
    hid_t nav_date_day_   = H5I_INVALID_HID;
    hid_t nav_date_month_ = H5I_INVALID_HID;
    hid_t nav_date_year_  = H5I_INVALID_HID;
    // SensorStatus (bit 14)
    hid_t nav_sensor_st1_ = H5I_INVALID_HID;
    hid_t nav_sensor_st2_ = H5I_INVALID_HID;
    // INSAlgorithmStatus (bit 15)
    hid_t nav_ins_alg_st1_ = H5I_INVALID_HID;
    hid_t nav_ins_alg_st2_ = H5I_INVALID_HID;
    hid_t nav_ins_alg_st3_ = H5I_INVALID_HID;
    hid_t nav_ins_alg_st4_ = H5I_INVALID_HID;
    // INSSystemStatus (bit 16)
    hid_t nav_ins_sys_st1_ = H5I_INVALID_HID;
    hid_t nav_ins_sys_st2_ = H5I_INVALID_HID;
    hid_t nav_ins_sys_st3_ = H5I_INVALID_HID;
    // INSUserStatus (bit 17)
    hid_t nav_ins_usr_st_ = H5I_INVALID_HID;
    // AHRSAlgorithmStatus (bit 18)
    hid_t nav_ahrs_alg_st_ = H5I_INVALID_HID;
    // AHRSSystemStatus (bit 19)
    hid_t nav_ahrs_sys_st1_ = H5I_INVALID_HID;
    hid_t nav_ahrs_sys_st2_ = H5I_INVALID_HID;
    hid_t nav_ahrs_sys_st3_ = H5I_INVALID_HID;
    // AHRSUserStatus (bit 20)
    hid_t nav_ahrs_usr_st_ = H5I_INVALID_HID;
    // SpeedVesselFrame (bit 21)
    hid_t nav_spd_xv1_ = H5I_INVALID_HID;
    hid_t nav_spd_xv2_ = H5I_INVALID_HID;
    hid_t nav_spd_xv3_ = H5I_INVALID_HID;
    // AccelerationVesselFrame (bit 22)
    hid_t nav_acc_xv1_ = H5I_INVALID_HID;
    hid_t nav_acc_xv2_ = H5I_INVALID_HID;
    hid_t nav_acc_xv3_ = H5I_INVALID_HID;
    // AccelerationGeographicFrame (bit 23)
    hid_t nav_acc_north_ = H5I_INVALID_HID;
    hid_t nav_acc_east_  = H5I_INVALID_HID;
    hid_t nav_acc_up_    = H5I_INVALID_HID;
    // CourseSpeedOverGround (bit 24)
    hid_t nav_cog_ = H5I_INVALID_HID;
    hid_t nav_sog_ = H5I_INVALID_HID;
    // Temperatures (bit 25)
    hid_t nav_temp_fog_   = H5I_INVALID_HID;
    hid_t nav_temp_acc_   = H5I_INVALID_HID;
    hid_t nav_temp_board_ = H5I_INVALID_HID;
    // AttitudeQuaternion (bit 26)
    hid_t nav_quat_q0_ = H5I_INVALID_HID;
    hid_t nav_quat_q1_ = H5I_INVALID_HID;
    hid_t nav_quat_q2_ = H5I_INVALID_HID;
    hid_t nav_quat_q3_ = H5I_INVALID_HID;
    // AttitudeQuaternionDeviation (bit 27)
    hid_t nav_quat_xi1_sd_ = H5I_INVALID_HID;
    hid_t nav_quat_xi2_sd_ = H5I_INVALID_HID;
    hid_t nav_quat_xi3_sd_ = H5I_INVALID_HID;
    // RawAccelerationVesselFrame (bit 28)
    hid_t nav_racc_xv1_ = H5I_INVALID_HID;
    hid_t nav_racc_xv2_ = H5I_INVALID_HID;
    hid_t nav_racc_xv3_ = H5I_INVALID_HID;
    // AccelerationVesselFrameDeviation (bit 29)
    hid_t nav_acc_xv1_sd_ = H5I_INVALID_HID;
    hid_t nav_acc_xv2_sd_ = H5I_INVALID_HID;
    hid_t nav_acc_xv3_sd_ = H5I_INVALID_HID;
    // RotationRateVesselFrameDeviation (bit 30)
    hid_t nav_rot_xv1_sd_ = H5I_INVALID_HID;
    hid_t nav_rot_xv2_sd_ = H5I_INVALID_HID;
    hid_t nav_rot_xv3_sd_ = H5I_INVALID_HID;

    // ── Extended navigation (ext_nav_mask) ───────────────────────────────────
    // RotationAccelerationVesselFrame (ext bit 0)
    hid_t nav_rotacc_xv1_ = H5I_INVALID_HID;
    hid_t nav_rotacc_xv2_ = H5I_INVALID_HID;
    hid_t nav_rotacc_xv3_ = H5I_INVALID_HID;
    // RotationAccelerationVesselFrameDeviation (ext bit 1)
    hid_t nav_rotacc_xv1_sd_ = H5I_INVALID_HID;
    hid_t nav_rotacc_xv2_sd_ = H5I_INVALID_HID;
    hid_t nav_rotacc_xv3_sd_ = H5I_INVALID_HID;
    // RawRotationRateVesselFrame (ext bit 2)
    hid_t nav_rawrot_xv1_ = H5I_INVALID_HID;
    hid_t nav_rawrot_xv2_ = H5I_INVALID_HID;
    hid_t nav_rawrot_xv3_ = H5I_INVALID_HID;
    // VehicleAttitudeHeading (ext bit 3)
    hid_t nav_veh_hdg_   = H5I_INVALID_HID;
    hid_t nav_veh_roll_  = H5I_INVALID_HID;
    hid_t nav_veh_pitch_ = H5I_INVALID_HID;
    // VehicleAttitudeHeadingDeviation (ext bit 4)
    hid_t nav_veh_hdg_sd_   = H5I_INVALID_HID;
    hid_t nav_veh_roll_sd_  = H5I_INVALID_HID;
    hid_t nav_veh_pitch_sd_ = H5I_INVALID_HID;
    // VehiclePosition (ext bit 5)
    hid_t nav_veh_lat_ = H5I_INVALID_HID;
    hid_t nav_veh_lon_ = H5I_INVALID_HID;
    hid_t nav_veh_alt_ = H5I_INVALID_HID;
    // VehiclePositionDeviation (ext bit 6)
    hid_t nav_veh_lat_sd_ = H5I_INVALID_HID;
    hid_t nav_veh_lon_sd_ = H5I_INVALID_HID;
    hid_t nav_veh_alt_sd_ = H5I_INVALID_HID;

    // ── External sensor inputs (ext_data_mask) ───────────────────────────────
    // UTC (bit 0)
    hid_t nav_utc_vt_  = H5I_INVALID_HID;
    hid_t nav_utc_src_ = H5I_INVALID_HID;
    // GNSS1 (bit 1)
    hid_t nav_gps1_lat_  = H5I_INVALID_HID;
    hid_t nav_gps1_lon_  = H5I_INVALID_HID;
    hid_t nav_gps1_alt_  = H5I_INVALID_HID;
    hid_t nav_gps1_qual_ = H5I_INVALID_HID;
    hid_t nav_gps1_lat_sd_   = H5I_INVALID_HID;
    hid_t nav_gps1_lon_sd_   = H5I_INVALID_HID;
    hid_t nav_gps1_alt_sd_   = H5I_INVALID_HID;
    // GNSS2 (bit 2)
    hid_t nav_gps2_lat_  = H5I_INVALID_HID;
    hid_t nav_gps2_lon_  = H5I_INVALID_HID;
    hid_t nav_gps2_alt_  = H5I_INVALID_HID;
    hid_t nav_gps2_qual_ = H5I_INVALID_HID;
    hid_t nav_gps2_lat_sd_   = H5I_INVALID_HID;
    hid_t nav_gps2_lon_sd_   = H5I_INVALID_HID;
    hid_t nav_gps2_alt_sd_   = H5I_INVALID_HID;
    // GNSS Manual (bit 3)
    hid_t nav_gpsman_lat_  = H5I_INVALID_HID;
    hid_t nav_gpsman_lon_  = H5I_INVALID_HID;
    hid_t nav_gpsman_alt_  = H5I_INVALID_HID;
    // EMLOG1 (bit 4)
    hid_t nav_em1_spd_   = H5I_INVALID_HID;
    hid_t nav_em1_spd_sd_= H5I_INVALID_HID;
    // EMLOG2 (bit 5)
    hid_t nav_em2_spd_   = H5I_INVALID_HID;
    hid_t nav_em2_spd_sd_= H5I_INVALID_HID;
    // USBL1 (bit 6)
    hid_t nav_usbl1_lat_    = H5I_INVALID_HID;
    hid_t nav_usbl1_lon_    = H5I_INVALID_HID;
    hid_t nav_usbl1_alt_    = H5I_INVALID_HID;
    hid_t nav_usbl1_lat_sd_ = H5I_INVALID_HID;
    hid_t nav_usbl1_lon_sd_ = H5I_INVALID_HID;
    hid_t nav_usbl1_alt_sd_ = H5I_INVALID_HID;
    // USBL2 (bit 7)
    hid_t nav_usbl2_lat_    = H5I_INVALID_HID;
    hid_t nav_usbl2_lon_    = H5I_INVALID_HID;
    hid_t nav_usbl2_alt_    = H5I_INVALID_HID;
    hid_t nav_usbl2_lat_sd_ = H5I_INVALID_HID;
    hid_t nav_usbl2_lon_sd_ = H5I_INVALID_HID;
    hid_t nav_usbl2_alt_sd_ = H5I_INVALID_HID;
    // USBL3 (bit 8)
    hid_t nav_usbl3_lat_    = H5I_INVALID_HID;
    hid_t nav_usbl3_lon_    = H5I_INVALID_HID;
    hid_t nav_usbl3_alt_    = H5I_INVALID_HID;
    hid_t nav_usbl3_lat_sd_ = H5I_INVALID_HID;
    hid_t nav_usbl3_lon_sd_ = H5I_INVALID_HID;
    hid_t nav_usbl3_alt_sd_ = H5I_INVALID_HID;
    // Depth (bit 9)
    hid_t nav_depth_    = H5I_INVALID_HID;
    hid_t nav_depth_sd_ = H5I_INVALID_HID;
    // DvlGroundSpeed1 (bit 10)
    hid_t nav_dvlgs1_xv1_    = H5I_INVALID_HID;
    hid_t nav_dvlgs1_xv2_    = H5I_INVALID_HID;
    hid_t nav_dvlgs1_xv3_    = H5I_INVALID_HID;
    hid_t nav_dvlgs1_sv_     = H5I_INVALID_HID;
    hid_t nav_dvlgs1_alt_    = H5I_INVALID_HID;
    hid_t nav_dvlgs1_xv1_sd_ = H5I_INVALID_HID;
    hid_t nav_dvlgs1_xv2_sd_ = H5I_INVALID_HID;
    hid_t nav_dvlgs1_xv3_sd_ = H5I_INVALID_HID;
    // DvlWaterSpeed1 (bit 11)
    hid_t nav_dvlws1_xv1_    = H5I_INVALID_HID;
    hid_t nav_dvlws1_xv2_    = H5I_INVALID_HID;
    hid_t nav_dvlws1_xv3_    = H5I_INVALID_HID;
    hid_t nav_dvlws1_sv_     = H5I_INVALID_HID;
    hid_t nav_dvlws1_xv1_sd_ = H5I_INVALID_HID;
    hid_t nav_dvlws1_xv2_sd_ = H5I_INVALID_HID;
    hid_t nav_dvlws1_xv3_sd_ = H5I_INVALID_HID;
    // SoundVelocity (bit 12)
    hid_t nav_sv_ = H5I_INVALID_HID;
    // DMI (bit 13)
    hid_t nav_dmi_pulses_ = H5I_INVALID_HID;
    // LBL1-4 (bits 14-17): range only (positions are fixed transponders)
    hid_t nav_lbl1_range_    = H5I_INVALID_HID;
    hid_t nav_lbl1_range_sd_ = H5I_INVALID_HID;
    hid_t nav_lbl2_range_    = H5I_INVALID_HID;
    hid_t nav_lbl2_range_sd_ = H5I_INVALID_HID;
    hid_t nav_lbl3_range_    = H5I_INVALID_HID;
    hid_t nav_lbl3_range_sd_ = H5I_INVALID_HID;
    hid_t nav_lbl4_range_    = H5I_INVALID_HID;
    hid_t nav_lbl4_range_sd_ = H5I_INVALID_HID;
    // EventMarkers A/B/C (bits 18-20)
    hid_t nav_evta_count_ = H5I_INVALID_HID;
    hid_t nav_evtb_count_ = H5I_INVALID_HID;
    hid_t nav_evtc_count_ = H5I_INVALID_HID;
    // DvlGroundSpeed2 (bit 21)
    hid_t nav_dvlgs2_xv1_    = H5I_INVALID_HID;
    hid_t nav_dvlgs2_xv2_    = H5I_INVALID_HID;
    hid_t nav_dvlgs2_xv3_    = H5I_INVALID_HID;
    hid_t nav_dvlgs2_alt_    = H5I_INVALID_HID;
    // DvlWaterSpeed2 (bit 22)
    hid_t nav_dvlws2_xv1_    = H5I_INVALID_HID;
    hid_t nav_dvlws2_xv2_    = H5I_INVALID_HID;
    hid_t nav_dvlws2_xv3_    = H5I_INVALID_HID;
    // TurretAngles (bit 24)
    hid_t nav_turret_hdg_   = H5I_INVALID_HID;
    hid_t nav_turret_roll_  = H5I_INVALID_HID;
    hid_t nav_turret_pitch_ = H5I_INVALID_HID;
    // VTG1 (bit 25)
    hid_t nav_vtg1_course_ = H5I_INVALID_HID;
    hid_t nav_vtg1_speed_  = H5I_INVALID_HID;
    // VTG2 (bit 26)
    hid_t nav_vtg2_course_ = H5I_INVALID_HID;
    hid_t nav_vtg2_speed_  = H5I_INVALID_HID;
    // LogBook (bit 27)
    hid_t nav_logbook_id_ = H5I_INVALID_HID;

    bool bth_meta_written_ = false;  // model/serial attributes written once

    // /bathymetry — per-ping scalars
    hid_t bth_ts_             = H5I_INVALID_HID;  // laptop rx time (f64)
    hid_t bth_sonar_ts_       = H5I_INVALID_HID;  // sonar internal time (f64)
    hid_t bth_ping_           = H5I_INVALID_HID;  // ping number (u32)
    hid_t bth_period_s_       = H5I_INVALID_HID;  // ping period s (f32)
    hid_t bth_sv_             = H5I_INVALID_HID;  // sound speed m/s (f32)
    hid_t bth_freq_hz_        = H5I_INVALID_HID;  // frequency Hz (f32)
    hid_t bth_range_          = H5I_INVALID_HID;  // rx range m (f32)
    hid_t bth_tx_power_       = H5I_INVALID_HID;  // Tx power dB (f32)
    hid_t bth_tx_pw_          = H5I_INVALID_HID;  // Tx pulse width s (f32)
    hid_t bth_tx_bw_vert_     = H5I_INVALID_HID;  // Tx BW vertical rad (f32)
    hid_t bth_tx_bw_horiz_    = H5I_INVALID_HID;  // Tx BW horizontal rad (f32)
    hid_t bth_tx_steer_v_     = H5I_INVALID_HID;  // Tx steering vert rad (f32)
    hid_t bth_tx_steer_h_     = H5I_INVALID_HID;  // Tx steering horiz rad (f32)
    hid_t bth_rx_bw_          = H5I_INVALID_HID;  // Rx bandwidth Hz (f32)
    hid_t bth_rx_srate_       = H5I_INVALID_HID;  // Rx sample rate Hz (f32)
    hid_t bth_rx_gain_        = H5I_INVALID_HID;  // Rx gain (×2 for dB) (f32)
    hid_t bth_rx_spread_      = H5I_INVALID_HID;  // Rx spreading dB (f32)
    hid_t bth_rx_absorb_      = H5I_INVALID_HID;  // Rx absorption dB/km (f32)
    hid_t bth_rx_tilt_        = H5I_INVALID_HID;  // mount tilt rad (f32)
    hid_t bth_proj_z_         = H5I_INVALID_HID;  // projector Z offset m (f32)
    hid_t bth_proj_y_         = H5I_INVALID_HID;  // projector Y offset m (f32)
    hid_t bth_proj_x_         = H5I_INVALID_HID;  // projector X offset m (f32)
    hid_t bth_gate_min_       = H5I_INVALID_HID;  // gate min s (f32)
    hid_t bth_gate_max_       = H5I_INVALID_HID;  // gate max s (f32)
    hid_t bth_gate_slope_     = H5I_INVALID_HID;  // gate slope rad (f32)
    hid_t bth_n_points_       = H5I_INVALID_HID;  // number of beams (u16)
    // /bathymetry — per-beam arrays [n_pings × BTH0_MAX_BEAMS]
    hid_t bth_angles_         = H5I_INVALID_HID;  // beam angles rad (f32)
    hid_t bth_depths_         = H5I_INVALID_HID;  // slant range m (f32)
    hid_t bth_intensity_      = H5I_INVALID_HID;  // intensity µPa (f32)
    hid_t bth_quality_        = H5I_INVALID_HID;  // quality nibble (u8)

    // /head_status
    hid_t sth_ts_        = H5I_INVALID_HID;
    hid_t sth_depth_     = H5I_INVALID_HID;
    hid_t sth_pitch_     = H5I_INVALID_HID;
    hid_t sth_roll_      = H5I_INVALID_HID;
    hid_t sth_fpgatemp_  = H5I_INVALID_HID;
    hid_t sth_48v_volts_ = H5I_INVALID_HID;
    hid_t sth_48v_amps_  = H5I_INVALID_HID;

    // /truepix
    hid_t tpx_ts_       = H5I_INVALID_HID;
    hid_t tpx_ping_     = H5I_INVALID_HID;
    hid_t tpx_sv_       = H5I_INVALID_HID;
    hid_t tpx_range_    = H5I_INVALID_HID;
    hid_t tpx_n_smp_    = H5I_INVALID_HID;
    hid_t tpx_port_mag_ = H5I_INVALID_HID;  // 2-D float [pings × TPX_H5_MAX_SAMPLES]
    hid_t tpx_stbd_mag_ = H5I_INVALID_HID;

    // /acoustic_image
    hid_t aid_ts_     = H5I_INVALID_HID;
    hid_t aid_ping_   = H5I_INVALID_HID;
    hid_t aid_sv_     = H5I_INVALID_HID;
    hid_t aid_range_  = H5I_INVALID_HID;
    hid_t aid_n_bins_ = H5I_INVALID_HID;
    hid_t aid_image_  = H5I_INVALID_HID;  // 3-D uint8 [pings × 256 × AID_H5_MAX_BINS]

    // /sensors  (MQTT auxiliary sensors: altimeter, SVS, CT)
    hid_t sen_laptop_ts_  = H5I_INVALID_HID;  // laptop arrival time
    hid_t sen_sensor_ts_  = H5I_INVALID_HID;  // drone clock from payload
    hid_t sen_alt_m_      = H5I_INVALID_HID;  // pa200/range
    hid_t sen_sv_ms_      = H5I_INVALID_HID;  // miniSVS/soundSpeed
    hid_t sen_pres_dbar_  = H5I_INVALID_HID;  // miniSVS/pressure
    hid_t sen_temp_c_     = H5I_INVALID_HID;  // miniCT/temperature
    hid_t sen_cond_       = H5I_INVALID_HID;  // miniCT/conductivity
};
