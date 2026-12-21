#include "hdf5_writer.h"
#include <cstring>
#include <cstdio>
#include <algorithm>
#include <limits>

static constexpr float  kNaNf = std::numeric_limits<float>::quiet_NaN();
static constexpr double kNaNd = std::numeric_limits<double>::quiet_NaN();

// ── Dataset creation helpers ──────────────────────────────────────────────────

hid_t HDF5Writer::make_1d(hid_t group, const char* name,
                           hid_t h5type, hsize_t chunk)
{
    hsize_t dims[1]    = {0};
    hsize_t maxdims[1] = {H5S_UNLIMITED};
    hid_t space = H5Screate_simple(1, dims, maxdims);
    hid_t plist = H5Pcreate(H5P_DATASET_CREATE);
    H5Pset_chunk(plist, 1, &chunk);
    hid_t dset = H5Dcreate(group, name, h5type, space,
                            H5P_DEFAULT, plist, H5P_DEFAULT);
    H5Pclose(plist); H5Sclose(space);
    return dset;
}

hid_t HDF5Writer::make_2d(hid_t group, const char* name,
                           hid_t h5type, hsize_t chunk_rows, hsize_t cols)
{
    hsize_t dims[2]    = {0, cols};
    hsize_t maxdims[2] = {H5S_UNLIMITED, cols};
    hid_t space = H5Screate_simple(2, dims, maxdims);
    hsize_t chunk[2] = {chunk_rows, cols};
    hid_t plist = H5Pcreate(H5P_DATASET_CREATE);
    H5Pset_chunk(plist, 2, chunk);
    hid_t dset = H5Dcreate(group, name, h5type, space,
                            H5P_DEFAULT, plist, H5P_DEFAULT);
    H5Pclose(plist); H5Sclose(space);
    return dset;
}

hid_t HDF5Writer::make_3d(hid_t group, const char* name,
                           hid_t h5type, hsize_t chunk_pings,
                           hsize_t dim1, hsize_t dim2)
{
    hsize_t dims[3]    = {0, dim1, dim2};
    hsize_t maxdims[3] = {H5S_UNLIMITED, dim1, dim2};
    hid_t space = H5Screate_simple(3, dims, maxdims);
    hsize_t chunk[3] = {chunk_pings, dim1, dim2};
    hid_t plist = H5Pcreate(H5P_DATASET_CREATE);
    H5Pset_chunk(plist, 3, chunk);
    hid_t dset = H5Dcreate(group, name, h5type, space,
                            H5P_DEFAULT, plist, H5P_DEFAULT);
    H5Pclose(plist); H5Sclose(space);
    return dset;
}

// ── Append helpers ────────────────────────────────────────────────────────────

void HDF5Writer::append_scalar_f64(hid_t dset, double v)
{
    hid_t fs = H5Dget_space(dset);
    hsize_t cur; H5Sget_simple_extent_dims(fs, &cur, nullptr); H5Sclose(fs);
    hsize_t ns = cur + 1; H5Dset_extent(dset, &ns);
    fs = H5Dget_space(dset);
    hsize_t off = cur, cnt = 1;
    H5Sselect_hyperslab(fs, H5S_SELECT_SET, &off, nullptr, &cnt, nullptr);
    hid_t ms = H5Screate_simple(1, &cnt, nullptr);
    H5Dwrite(dset, H5T_NATIVE_DOUBLE, ms, fs, H5P_DEFAULT, &v);
    H5Sclose(ms); H5Sclose(fs);
}

void HDF5Writer::append_scalar_f32(hid_t dset, float v)
{
    hid_t fs = H5Dget_space(dset);
    hsize_t cur; H5Sget_simple_extent_dims(fs, &cur, nullptr); H5Sclose(fs);
    hsize_t ns = cur + 1; H5Dset_extent(dset, &ns);
    fs = H5Dget_space(dset);
    hsize_t off = cur, cnt = 1;
    H5Sselect_hyperslab(fs, H5S_SELECT_SET, &off, nullptr, &cnt, nullptr);
    hid_t ms = H5Screate_simple(1, &cnt, nullptr);
    H5Dwrite(dset, H5T_NATIVE_FLOAT, ms, fs, H5P_DEFAULT, &v);
    H5Sclose(ms); H5Sclose(fs);
}

void HDF5Writer::append_scalar_u32(hid_t dset, uint32_t v)
{
    hid_t fs = H5Dget_space(dset);
    hsize_t cur; H5Sget_simple_extent_dims(fs, &cur, nullptr); H5Sclose(fs);
    hsize_t ns = cur + 1; H5Dset_extent(dset, &ns);
    fs = H5Dget_space(dset);
    hsize_t off = cur, cnt = 1;
    H5Sselect_hyperslab(fs, H5S_SELECT_SET, &off, nullptr, &cnt, nullptr);
    hid_t ms = H5Screate_simple(1, &cnt, nullptr);
    H5Dwrite(dset, H5T_NATIVE_UINT32, ms, fs, H5P_DEFAULT, &v);
    H5Sclose(ms); H5Sclose(fs);
}

void HDF5Writer::append_scalar_u16(hid_t dset, uint16_t v)
{
    hid_t fs = H5Dget_space(dset);
    hsize_t cur; H5Sget_simple_extent_dims(fs, &cur, nullptr); H5Sclose(fs);
    hsize_t ns = cur + 1; H5Dset_extent(dset, &ns);
    fs = H5Dget_space(dset);
    hsize_t off = cur, cnt = 1;
    H5Sselect_hyperslab(fs, H5S_SELECT_SET, &off, nullptr, &cnt, nullptr);
    hid_t ms = H5Screate_simple(1, &cnt, nullptr);
    H5Dwrite(dset, H5T_NATIVE_UINT16, ms, fs, H5P_DEFAULT, &v);
    H5Sclose(ms); H5Sclose(fs);
}

void HDF5Writer::append_row_f32(hid_t dset, const float* row, hsize_t cols)
{
    hid_t fs = H5Dget_space(dset);
    hsize_t dims[2]; H5Sget_simple_extent_dims(fs, dims, nullptr); H5Sclose(fs);
    hsize_t nd[2] = {dims[0]+1, cols}; H5Dset_extent(dset, nd);
    fs = H5Dget_space(dset);
    hsize_t off[2] = {dims[0], 0}, cnt[2] = {1, cols};
    H5Sselect_hyperslab(fs, H5S_SELECT_SET, off, nullptr, cnt, nullptr);
    hid_t ms = H5Screate_simple(2, cnt, nullptr);
    H5Dwrite(dset, H5T_NATIVE_FLOAT, ms, fs, H5P_DEFAULT, row);
    H5Sclose(ms); H5Sclose(fs);
}

void HDF5Writer::append_row_u8(hid_t dset, const uint8_t* row, hsize_t cols)
{
    hid_t fs = H5Dget_space(dset);
    hsize_t dims[2]; H5Sget_simple_extent_dims(fs, dims, nullptr); H5Sclose(fs);
    hsize_t nd[2] = {dims[0]+1, cols}; H5Dset_extent(dset, nd);
    fs = H5Dget_space(dset);
    hsize_t off[2] = {dims[0], 0}, cnt[2] = {1, cols};
    H5Sselect_hyperslab(fs, H5S_SELECT_SET, off, nullptr, cnt, nullptr);
    hid_t ms = H5Screate_simple(2, cnt, nullptr);
    H5Dwrite(dset, H5T_NATIVE_UINT8, ms, fs, H5P_DEFAULT, row);
    H5Sclose(ms); H5Sclose(fs);
}

// Append a beams×bins image as one ping slice of a 3-D [pings × max_beams × max_bins]
void HDF5Writer::append_image_u8(hid_t dset, const uint8_t* img,
                                  hsize_t n_beams, hsize_t n_bins,
                                  hsize_t max_beams, hsize_t max_bins)
{
    hid_t fs = H5Dget_space(dset);
    hsize_t dims[3]; H5Sget_simple_extent_dims(fs, dims, nullptr); H5Sclose(fs);
    hsize_t nd[3] = {dims[0]+1, max_beams, max_bins};
    H5Dset_extent(dset, nd);
    fs = H5Dget_space(dset);

    // We write only the actual beams×bins (not the padding), using a hyperslab
    hsize_t off[3] = {dims[0], 0, 0};
    hsize_t cnt[3] = {1, n_beams, n_bins};
    H5Sselect_hyperslab(fs, H5S_SELECT_SET, off, nullptr, cnt, nullptr);
    hid_t ms = H5Screate_simple(3, cnt, nullptr);
    H5Dwrite(dset, H5T_NATIVE_UINT8, ms, fs, H5P_DEFAULT, img);
    H5Sclose(ms); H5Sclose(fs);
}

// ── open ──────────────────────────────────────────────────────────────────────
bool HDF5Writer::open(const std::string& path)
{
    std::lock_guard<std::mutex> lk(mtx_);
    file_ = H5Fcreate(path.c_str(), H5F_ACC_TRUNC, H5P_DEFAULT, H5P_DEFAULT);
    if (file_ < 0) {
        std::fprintf(stderr, "[hdf5] H5Fcreate failed: %s\n", path.c_str());
        return false;
    }

    // /navigation — full STDBIN V3 output (all blocks)
    hid_t gnav = H5Gcreate(file_, "/navigation", H5P_DEFAULT, H5P_DEFAULT, H5P_DEFAULT);
    nav_ts_ = make_1d(gnav, "timestamps", H5T_IEEE_F64LE, 512);

    // AttitudeHeading (nav bit 0)
    nav_hdg_   = make_1d(gnav, "heading_deg",  H5T_IEEE_F32LE, 512);
    nav_roll_  = make_1d(gnav, "roll_deg",     H5T_IEEE_F32LE, 512);
    nav_pitch_ = make_1d(gnav, "pitch_deg",    H5T_IEEE_F32LE, 512);
    // AttitudeHeadingDeviation (nav bit 1)
    nav_hdg_sd_   = make_1d(gnav, "heading_sd_deg",  H5T_IEEE_F32LE, 512);
    nav_roll_sd_  = make_1d(gnav, "roll_sd_deg",     H5T_IEEE_F32LE, 512);
    nav_pitch_sd_ = make_1d(gnav, "pitch_sd_deg",    H5T_IEEE_F32LE, 512);
    // RealTimeHeaveSurgeSway (nav bit 2)
    nav_heave_noBdL_ = make_1d(gnav, "rt_heave_noBdL_m",  H5T_IEEE_F32LE, 512);
    nav_heave_atBdL_ = make_1d(gnav, "rt_heave_atBdL_m",  H5T_IEEE_F32LE, 512);
    nav_surge_atBdL_ = make_1d(gnav, "rt_surge_atBdL_m",  H5T_IEEE_F32LE, 512);
    nav_sway_atBdL_  = make_1d(gnav, "rt_sway_atBdL_m",   H5T_IEEE_F32LE, 512);
    // SmartHeave (nav bit 3)
    nav_smart_heave_ = make_1d(gnav, "smart_heave_m",     H5T_IEEE_F32LE, 512);
    // HeaveSurgeSwaySpeed (nav bit 4)
    nav_heave_spd_ = make_1d(gnav, "heave_speed_ms",  H5T_IEEE_F32LE, 512);
    nav_surge_spd_ = make_1d(gnav, "surge_speed_ms",  H5T_IEEE_F32LE, 512);
    nav_sway_spd_  = make_1d(gnav, "sway_speed_ms",   H5T_IEEE_F32LE, 512);
    // HeadingRollPitchRate (nav bit 5)
    nav_hdg_rate_   = make_1d(gnav, "heading_rate_degs",  H5T_IEEE_F32LE, 512);
    nav_roll_rate_  = make_1d(gnav, "roll_rate_degs",     H5T_IEEE_F32LE, 512);
    nav_pitch_rate_ = make_1d(gnav, "pitch_rate_degs",    H5T_IEEE_F32LE, 512);
    // RotationRateVesselFrame (nav bit 6)
    nav_rot_xv1_ = make_1d(gnav, "rot_rate_xv1_degs",  H5T_IEEE_F32LE, 512);
    nav_rot_xv2_ = make_1d(gnav, "rot_rate_xv2_degs",  H5T_IEEE_F32LE, 512);
    nav_rot_xv3_ = make_1d(gnav, "rot_rate_xv3_degs",  H5T_IEEE_F32LE, 512);
    // Position (nav bit 7)
    nav_lat_ = make_1d(gnav, "latitude",    H5T_IEEE_F64LE, 512);
    nav_lon_ = make_1d(gnav, "longitude",   H5T_IEEE_F64LE, 512);
    nav_alt_ = make_1d(gnav, "altitude_m",  H5T_IEEE_F32LE, 512);
    nav_alt_ref_ = make_1d(gnav, "altitude_ref", H5T_STD_U32LE, 512);
    // Frame header (sempre presenti in STDBIN V3)
    nav_counter_ = make_1d(gnav, "counter",             H5T_STD_U32LE, 512);
    nav_valtime_ = make_1d(gnav, "validity_time_100us", H5T_STD_U32LE, 512);
    // PositionDeviation (nav bit 8)
    nav_lat_sd_  = make_1d(gnav, "lat_sd_m",  H5T_IEEE_F32LE, 512);
    nav_lon_sd_  = make_1d(gnav, "lon_sd_m",  H5T_IEEE_F32LE, 512);
    nav_ne_corr_ = make_1d(gnav, "ne_corr",   H5T_IEEE_F32LE, 512);
    nav_alt_sd_  = make_1d(gnav, "alt_sd_m",  H5T_IEEE_F32LE, 512);
    // SpeedGeographicFrame (nav bit 9)
    nav_spd_north_ = make_1d(gnav, "speed_north_ms",  H5T_IEEE_F32LE, 512);
    nav_spd_east_  = make_1d(gnav, "speed_east_ms",   H5T_IEEE_F32LE, 512);
    nav_spd_up_    = make_1d(gnav, "speed_up_ms",     H5T_IEEE_F32LE, 512);
    // SpeedGeographicFrameDeviation (nav bit 10)
    nav_spd_north_sd_ = make_1d(gnav, "speed_north_sd_ms",  H5T_IEEE_F32LE, 512);
    nav_spd_east_sd_  = make_1d(gnav, "speed_east_sd_ms",   H5T_IEEE_F32LE, 512);
    nav_spd_up_sd_    = make_1d(gnav, "speed_up_sd_ms",     H5T_IEEE_F32LE, 512);
    // CurrentGeographicFrame (nav bit 11)
    nav_cur_north_ = make_1d(gnav, "current_north_ms",  H5T_IEEE_F32LE, 512);
    nav_cur_east_  = make_1d(gnav, "current_east_ms",   H5T_IEEE_F32LE, 512);
    // CurrentGeographicFrameDeviation (nav bit 12)
    nav_cur_north_sd_ = make_1d(gnav, "current_north_sd_ms",  H5T_IEEE_F32LE, 512);
    nav_cur_east_sd_  = make_1d(gnav, "current_east_sd_ms",   H5T_IEEE_F32LE, 512);
    // SystemDate (nav bit 13)
    nav_date_day_   = make_1d(gnav, "date_day",    H5T_STD_U32LE, 512);
    nav_date_month_ = make_1d(gnav, "date_month",  H5T_STD_U32LE, 512);
    nav_date_year_  = make_1d(gnav, "date_year",   H5T_STD_U32LE, 512);
    // SensorStatus (nav bit 14)
    nav_sensor_st1_ = make_1d(gnav, "sensor_status1",  H5T_STD_U32LE, 512);
    nav_sensor_st2_ = make_1d(gnav, "sensor_status2",  H5T_STD_U32LE, 512);
    // INSAlgorithmStatus (nav bit 15)
    nav_ins_alg_st1_ = make_1d(gnav, "ins_alg_status1",  H5T_STD_U32LE, 512);
    nav_ins_alg_st2_ = make_1d(gnav, "ins_alg_status2",  H5T_STD_U32LE, 512);
    nav_ins_alg_st3_ = make_1d(gnav, "ins_alg_status3",  H5T_STD_U32LE, 512);
    nav_ins_alg_st4_ = make_1d(gnav, "ins_alg_status4",  H5T_STD_U32LE, 512);
    // INSSystemStatus (nav bit 16)
    nav_ins_sys_st1_ = make_1d(gnav, "ins_sys_status1",  H5T_STD_U32LE, 512);
    nav_ins_sys_st2_ = make_1d(gnav, "ins_sys_status2",  H5T_STD_U32LE, 512);
    nav_ins_sys_st3_ = make_1d(gnav, "ins_sys_status3",  H5T_STD_U32LE, 512);
    // INSUserStatus (nav bit 17)
    nav_ins_usr_st_ = make_1d(gnav, "ins_user_status",  H5T_STD_U32LE, 512);
    // AHRSAlgorithmStatus (nav bit 18)
    nav_ahrs_alg_st_ = make_1d(gnav, "ahrs_alg_status",  H5T_STD_U32LE, 512);
    // AHRSSystemStatus (nav bit 19)
    nav_ahrs_sys_st1_ = make_1d(gnav, "ahrs_sys_status1",  H5T_STD_U32LE, 512);
    nav_ahrs_sys_st2_ = make_1d(gnav, "ahrs_sys_status2",  H5T_STD_U32LE, 512);
    nav_ahrs_sys_st3_ = make_1d(gnav, "ahrs_sys_status3",  H5T_STD_U32LE, 512);
    // AHRSUserStatus (nav bit 20)
    nav_ahrs_usr_st_ = make_1d(gnav, "ahrs_user_status",  H5T_STD_U32LE, 512);
    // SpeedVesselFrame (nav bit 21)
    nav_spd_xv1_ = make_1d(gnav, "speed_xv1_ms",  H5T_IEEE_F32LE, 512);
    nav_spd_xv2_ = make_1d(gnav, "speed_xv2_ms",  H5T_IEEE_F32LE, 512);
    nav_spd_xv3_ = make_1d(gnav, "speed_xv3_ms",  H5T_IEEE_F32LE, 512);
    // AccelerationVesselFrame (nav bit 22)
    nav_acc_xv1_ = make_1d(gnav, "acc_xv1_ms2",  H5T_IEEE_F32LE, 512);
    nav_acc_xv2_ = make_1d(gnav, "acc_xv2_ms2",  H5T_IEEE_F32LE, 512);
    nav_acc_xv3_ = make_1d(gnav, "acc_xv3_ms2",  H5T_IEEE_F32LE, 512);
    // AccelerationGeographicFrame (nav bit 23)
    nav_acc_north_ = make_1d(gnav, "acc_north_ms2",  H5T_IEEE_F32LE, 512);
    nav_acc_east_  = make_1d(gnav, "acc_east_ms2",   H5T_IEEE_F32LE, 512);
    nav_acc_up_    = make_1d(gnav, "acc_up_ms2",     H5T_IEEE_F32LE, 512);
    // CourseSpeedOverGround (nav bit 24)
    nav_cog_ = make_1d(gnav, "course_over_gnd_deg",  H5T_IEEE_F32LE, 512);
    nav_sog_ = make_1d(gnav, "speed_over_gnd_ms",    H5T_IEEE_F32LE, 512);
    // Temperatures (nav bit 25)
    nav_temp_fog_   = make_1d(gnav, "temp_fog_c",    H5T_IEEE_F32LE, 512);
    nav_temp_acc_   = make_1d(gnav, "temp_acc_c",    H5T_IEEE_F32LE, 512);
    nav_temp_board_ = make_1d(gnav, "temp_board_c",  H5T_IEEE_F32LE, 512);
    // AttitudeQuaternion (nav bit 26)
    nav_quat_q0_ = make_1d(gnav, "quat_q0",  H5T_IEEE_F32LE, 512);
    nav_quat_q1_ = make_1d(gnav, "quat_q1",  H5T_IEEE_F32LE, 512);
    nav_quat_q2_ = make_1d(gnav, "quat_q2",  H5T_IEEE_F32LE, 512);
    nav_quat_q3_ = make_1d(gnav, "quat_q3",  H5T_IEEE_F32LE, 512);
    // AttitudeQuaternionDeviation (nav bit 27)
    nav_quat_xi1_sd_ = make_1d(gnav, "quat_xi1_sd",  H5T_IEEE_F32LE, 512);
    nav_quat_xi2_sd_ = make_1d(gnav, "quat_xi2_sd",  H5T_IEEE_F32LE, 512);
    nav_quat_xi3_sd_ = make_1d(gnav, "quat_xi3_sd",  H5T_IEEE_F32LE, 512);
    // RawAccelerationVesselFrame (nav bit 28)
    nav_racc_xv1_ = make_1d(gnav, "raw_acc_xv1_ms2",  H5T_IEEE_F32LE, 512);
    nav_racc_xv2_ = make_1d(gnav, "raw_acc_xv2_ms2",  H5T_IEEE_F32LE, 512);
    nav_racc_xv3_ = make_1d(gnav, "raw_acc_xv3_ms2",  H5T_IEEE_F32LE, 512);
    // AccelerationVesselFrameDeviation (nav bit 29)
    nav_acc_xv1_sd_ = make_1d(gnav, "acc_xv1_sd_ms2",  H5T_IEEE_F32LE, 512);
    nav_acc_xv2_sd_ = make_1d(gnav, "acc_xv2_sd_ms2",  H5T_IEEE_F32LE, 512);
    nav_acc_xv3_sd_ = make_1d(gnav, "acc_xv3_sd_ms2",  H5T_IEEE_F32LE, 512);
    // RotationRateVesselFrameDeviation (nav bit 30)
    nav_rot_xv1_sd_ = make_1d(gnav, "rot_xv1_sd_degs",  H5T_IEEE_F32LE, 512);
    nav_rot_xv2_sd_ = make_1d(gnav, "rot_xv2_sd_degs",  H5T_IEEE_F32LE, 512);
    nav_rot_xv3_sd_ = make_1d(gnav, "rot_xv3_sd_degs",  H5T_IEEE_F32LE, 512);
    // Extended navigation (ext_nav_mask bits 0-6)
    nav_rotacc_xv1_ = make_1d(gnav, "rot_acc_xv1_degs2",  H5T_IEEE_F32LE, 512);
    nav_rotacc_xv2_ = make_1d(gnav, "rot_acc_xv2_degs2",  H5T_IEEE_F32LE, 512);
    nav_rotacc_xv3_ = make_1d(gnav, "rot_acc_xv3_degs2",  H5T_IEEE_F32LE, 512);
    nav_rotacc_xv1_sd_ = make_1d(gnav, "rot_acc_xv1_sd_degs2",  H5T_IEEE_F32LE, 512);
    nav_rotacc_xv2_sd_ = make_1d(gnav, "rot_acc_xv2_sd_degs2",  H5T_IEEE_F32LE, 512);
    nav_rotacc_xv3_sd_ = make_1d(gnav, "rot_acc_xv3_sd_degs2",  H5T_IEEE_F32LE, 512);
    nav_rawrot_xv1_ = make_1d(gnav, "raw_rot_xv1_degs",  H5T_IEEE_F32LE, 512);
    nav_rawrot_xv2_ = make_1d(gnav, "raw_rot_xv2_degs",  H5T_IEEE_F32LE, 512);
    nav_rawrot_xv3_ = make_1d(gnav, "raw_rot_xv3_degs",  H5T_IEEE_F32LE, 512);
    nav_veh_hdg_   = make_1d(gnav, "veh_heading_deg",  H5T_IEEE_F32LE, 512);
    nav_veh_roll_  = make_1d(gnav, "veh_roll_deg",     H5T_IEEE_F32LE, 512);
    nav_veh_pitch_ = make_1d(gnav, "veh_pitch_deg",    H5T_IEEE_F32LE, 512);
    nav_veh_hdg_sd_   = make_1d(gnav, "veh_heading_sd_deg",  H5T_IEEE_F32LE, 512);
    nav_veh_roll_sd_  = make_1d(gnav, "veh_roll_sd_deg",     H5T_IEEE_F32LE, 512);
    nav_veh_pitch_sd_ = make_1d(gnav, "veh_pitch_sd_deg",    H5T_IEEE_F32LE, 512);
    nav_veh_lat_ = make_1d(gnav, "veh_latitude",   H5T_IEEE_F64LE, 512);
    nav_veh_lon_ = make_1d(gnav, "veh_longitude",  H5T_IEEE_F64LE, 512);
    nav_veh_alt_ = make_1d(gnav, "veh_altitude_m", H5T_IEEE_F32LE, 512);
    nav_veh_lat_sd_ = make_1d(gnav, "veh_lat_sd_m",  H5T_IEEE_F32LE, 512);
    nav_veh_lon_sd_ = make_1d(gnav, "veh_lon_sd_m",  H5T_IEEE_F32LE, 512);
    nav_veh_alt_sd_ = make_1d(gnav, "veh_alt_sd_m",  H5T_IEEE_F32LE, 512);
    // External sensor inputs (ext_data_mask bits 0-27)
    nav_utc_vt_  = make_1d(gnav, "utc_validity_time",  H5T_IEEE_F32LE, 512);
    nav_utc_src_ = make_1d(gnav, "utc_source",          H5T_STD_U32LE,  512);
    nav_gps1_lat_    = make_1d(gnav, "gnss1_latitude",    H5T_IEEE_F64LE, 512);
    nav_gps1_lon_    = make_1d(gnav, "gnss1_longitude",   H5T_IEEE_F64LE, 512);
    nav_gps1_alt_    = make_1d(gnav, "gnss1_altitude_m",  H5T_IEEE_F64LE, 512);
    nav_gps1_qual_   = make_1d(gnav, "gnss1_quality",     H5T_STD_U32LE,  512);
    nav_gps1_lat_sd_ = make_1d(gnav, "gnss1_lat_sd_m",   H5T_IEEE_F32LE, 512);
    nav_gps1_lon_sd_ = make_1d(gnav, "gnss1_lon_sd_m",   H5T_IEEE_F32LE, 512);
    nav_gps1_alt_sd_ = make_1d(gnav, "gnss1_alt_sd_m",   H5T_IEEE_F32LE, 512);
    nav_gps2_lat_    = make_1d(gnav, "gnss2_latitude",    H5T_IEEE_F64LE, 512);
    nav_gps2_lon_    = make_1d(gnav, "gnss2_longitude",   H5T_IEEE_F64LE, 512);
    nav_gps2_alt_    = make_1d(gnav, "gnss2_altitude_m",  H5T_IEEE_F64LE, 512);
    nav_gps2_qual_   = make_1d(gnav, "gnss2_quality",     H5T_STD_U32LE,  512);
    nav_gps2_lat_sd_ = make_1d(gnav, "gnss2_lat_sd_m",   H5T_IEEE_F32LE, 512);
    nav_gps2_lon_sd_ = make_1d(gnav, "gnss2_lon_sd_m",   H5T_IEEE_F32LE, 512);
    nav_gps2_alt_sd_ = make_1d(gnav, "gnss2_alt_sd_m",   H5T_IEEE_F32LE, 512);
    nav_gpsman_lat_  = make_1d(gnav, "gnss_man_latitude",    H5T_IEEE_F64LE, 512);
    nav_gpsman_lon_  = make_1d(gnav, "gnss_man_longitude",   H5T_IEEE_F64LE, 512);
    nav_gpsman_alt_  = make_1d(gnav, "gnss_man_altitude_m",  H5T_IEEE_F64LE, 512);
    nav_em1_spd_     = make_1d(gnav, "emlog1_speed_ms",      H5T_IEEE_F32LE, 512);
    nav_em1_spd_sd_  = make_1d(gnav, "emlog1_speed_sd_ms",   H5T_IEEE_F32LE, 512);
    nav_em2_spd_     = make_1d(gnav, "emlog2_speed_ms",      H5T_IEEE_F32LE, 512);
    nav_em2_spd_sd_  = make_1d(gnav, "emlog2_speed_sd_ms",   H5T_IEEE_F32LE, 512);
    nav_usbl1_lat_    = make_1d(gnav, "usbl1_latitude",    H5T_IEEE_F64LE, 512);
    nav_usbl1_lon_    = make_1d(gnav, "usbl1_longitude",   H5T_IEEE_F64LE, 512);
    nav_usbl1_alt_    = make_1d(gnav, "usbl1_altitude_m",  H5T_IEEE_F32LE, 512);
    nav_usbl1_lat_sd_ = make_1d(gnav, "usbl1_lat_sd_m",    H5T_IEEE_F32LE, 512);
    nav_usbl1_lon_sd_ = make_1d(gnav, "usbl1_lon_sd_m",    H5T_IEEE_F32LE, 512);
    nav_usbl1_alt_sd_ = make_1d(gnav, "usbl1_alt_sd_m",    H5T_IEEE_F32LE, 512);
    nav_usbl2_lat_    = make_1d(gnav, "usbl2_latitude",    H5T_IEEE_F64LE, 512);
    nav_usbl2_lon_    = make_1d(gnav, "usbl2_longitude",   H5T_IEEE_F64LE, 512);
    nav_usbl2_alt_    = make_1d(gnav, "usbl2_altitude_m",  H5T_IEEE_F32LE, 512);
    nav_usbl2_lat_sd_ = make_1d(gnav, "usbl2_lat_sd_m",    H5T_IEEE_F32LE, 512);
    nav_usbl2_lon_sd_ = make_1d(gnav, "usbl2_lon_sd_m",    H5T_IEEE_F32LE, 512);
    nav_usbl2_alt_sd_ = make_1d(gnav, "usbl2_alt_sd_m",    H5T_IEEE_F32LE, 512);
    nav_usbl3_lat_    = make_1d(gnav, "usbl3_latitude",    H5T_IEEE_F64LE, 512);
    nav_usbl3_lon_    = make_1d(gnav, "usbl3_longitude",   H5T_IEEE_F64LE, 512);
    nav_usbl3_alt_    = make_1d(gnav, "usbl3_altitude_m",  H5T_IEEE_F32LE, 512);
    nav_usbl3_lat_sd_ = make_1d(gnav, "usbl3_lat_sd_m",    H5T_IEEE_F32LE, 512);
    nav_usbl3_lon_sd_ = make_1d(gnav, "usbl3_lon_sd_m",    H5T_IEEE_F32LE, 512);
    nav_usbl3_alt_sd_ = make_1d(gnav, "usbl3_alt_sd_m",    H5T_IEEE_F32LE, 512);
    nav_depth_       = make_1d(gnav, "depth_m",       H5T_IEEE_F32LE, 512);
    nav_depth_sd_    = make_1d(gnav, "depth_sd_m",    H5T_IEEE_F32LE, 512);
    nav_dvlgs1_xv1_    = make_1d(gnav, "dvlgs1_xv1_ms",     H5T_IEEE_F32LE, 512);
    nav_dvlgs1_xv2_    = make_1d(gnav, "dvlgs1_xv2_ms",     H5T_IEEE_F32LE, 512);
    nav_dvlgs1_xv3_    = make_1d(gnav, "dvlgs1_xv3_ms",     H5T_IEEE_F32LE, 512);
    nav_dvlgs1_sv_     = make_1d(gnav, "dvlgs1_sv_ms",      H5T_IEEE_F32LE, 512);
    nav_dvlgs1_alt_    = make_1d(gnav, "dvlgs1_alt_m",      H5T_IEEE_F32LE, 512);
    nav_dvlgs1_xv1_sd_ = make_1d(gnav, "dvlgs1_xv1_sd_ms", H5T_IEEE_F32LE, 512);
    nav_dvlgs1_xv2_sd_ = make_1d(gnav, "dvlgs1_xv2_sd_ms", H5T_IEEE_F32LE, 512);
    nav_dvlgs1_xv3_sd_ = make_1d(gnav, "dvlgs1_xv3_sd_ms", H5T_IEEE_F32LE, 512);
    nav_dvlws1_xv1_    = make_1d(gnav, "dvlws1_xv1_ms",     H5T_IEEE_F32LE, 512);
    nav_dvlws1_xv2_    = make_1d(gnav, "dvlws1_xv2_ms",     H5T_IEEE_F32LE, 512);
    nav_dvlws1_xv3_    = make_1d(gnav, "dvlws1_xv3_ms",     H5T_IEEE_F32LE, 512);
    nav_dvlws1_sv_     = make_1d(gnav, "dvlws1_sv_ms",      H5T_IEEE_F32LE, 512);
    nav_dvlws1_xv1_sd_ = make_1d(gnav, "dvlws1_xv1_sd_ms", H5T_IEEE_F32LE, 512);
    nav_dvlws1_xv2_sd_ = make_1d(gnav, "dvlws1_xv2_sd_ms", H5T_IEEE_F32LE, 512);
    nav_dvlws1_xv3_sd_ = make_1d(gnav, "dvlws1_xv3_sd_ms", H5T_IEEE_F32LE, 512);
    nav_sv_          = make_1d(gnav, "sound_velocity_ms",  H5T_IEEE_F32LE, 512);
    nav_dmi_pulses_  = make_1d(gnav, "dmi_pulses",          H5T_STD_U32LE,  512);
    nav_lbl1_range_    = make_1d(gnav, "lbl1_range_m",     H5T_IEEE_F32LE, 512);
    nav_lbl1_range_sd_ = make_1d(gnav, "lbl1_range_sd_m",  H5T_IEEE_F32LE, 512);
    nav_lbl2_range_    = make_1d(gnav, "lbl2_range_m",     H5T_IEEE_F32LE, 512);
    nav_lbl2_range_sd_ = make_1d(gnav, "lbl2_range_sd_m",  H5T_IEEE_F32LE, 512);
    nav_lbl3_range_    = make_1d(gnav, "lbl3_range_m",     H5T_IEEE_F32LE, 512);
    nav_lbl3_range_sd_ = make_1d(gnav, "lbl3_range_sd_m",  H5T_IEEE_F32LE, 512);
    nav_lbl4_range_    = make_1d(gnav, "lbl4_range_m",     H5T_IEEE_F32LE, 512);
    nav_lbl4_range_sd_ = make_1d(gnav, "lbl4_range_sd_m",  H5T_IEEE_F32LE, 512);
    nav_evta_count_  = make_1d(gnav, "event_a_count",  H5T_STD_U32LE, 512);
    nav_evtb_count_  = make_1d(gnav, "event_b_count",  H5T_STD_U32LE, 512);
    nav_evtc_count_  = make_1d(gnav, "event_c_count",  H5T_STD_U32LE, 512);
    nav_dvlgs2_xv1_ = make_1d(gnav, "dvlgs2_xv1_ms",  H5T_IEEE_F32LE, 512);
    nav_dvlgs2_xv2_ = make_1d(gnav, "dvlgs2_xv2_ms",  H5T_IEEE_F32LE, 512);
    nav_dvlgs2_xv3_ = make_1d(gnav, "dvlgs2_xv3_ms",  H5T_IEEE_F32LE, 512);
    nav_dvlgs2_alt_ = make_1d(gnav, "dvlgs2_alt_m",   H5T_IEEE_F32LE, 512);
    nav_dvlws2_xv1_ = make_1d(gnav, "dvlws2_xv1_ms",  H5T_IEEE_F32LE, 512);
    nav_dvlws2_xv2_ = make_1d(gnav, "dvlws2_xv2_ms",  H5T_IEEE_F32LE, 512);
    nav_dvlws2_xv3_ = make_1d(gnav, "dvlws2_xv3_ms",  H5T_IEEE_F32LE, 512);
    nav_turret_hdg_   = make_1d(gnav, "turret_heading_deg",  H5T_IEEE_F32LE, 512);
    nav_turret_roll_  = make_1d(gnav, "turret_roll_deg",     H5T_IEEE_F32LE, 512);
    nav_turret_pitch_ = make_1d(gnav, "turret_pitch_deg",    H5T_IEEE_F32LE, 512);
    nav_vtg1_course_ = make_1d(gnav, "vtg1_course_deg",  H5T_IEEE_F32LE, 512);
    nav_vtg1_speed_  = make_1d(gnav, "vtg1_speed_ms",    H5T_IEEE_F32LE, 512);
    nav_vtg2_course_ = make_1d(gnav, "vtg2_course_deg",  H5T_IEEE_F32LE, 512);
    nav_vtg2_speed_  = make_1d(gnav, "vtg2_speed_ms",    H5T_IEEE_F32LE, 512);
    nav_logbook_id_  = make_1d(gnav, "logbook_id",        H5T_STD_U32LE, 512);
    H5Gclose(gnav);

    // /bathymetry — per-ping scalars
    hid_t gbth = H5Gcreate(file_, "/bathymetry", H5P_DEFAULT, H5P_DEFAULT, H5P_DEFAULT);
    bth_ts_          = make_1d(gbth, "rx_timestamps",     H5T_IEEE_F64LE, 256);
    bth_sonar_ts_    = make_1d(gbth, "sonar_timestamps",  H5T_IEEE_F64LE, 256);
    bth_ping_        = make_1d(gbth, "ping_numbers",      H5T_STD_U32LE,  256);
    bth_period_s_    = make_1d(gbth, "ping_period_s",     H5T_IEEE_F32LE, 256);
    bth_sv_          = make_1d(gbth, "sound_speed",       H5T_IEEE_F32LE, 256);
    bth_freq_hz_     = make_1d(gbth, "frequency_hz",      H5T_IEEE_F32LE, 256);
    bth_range_       = make_1d(gbth, "rx_range_m",        H5T_IEEE_F32LE, 256);
    bth_tx_power_    = make_1d(gbth, "tx_power_db",       H5T_IEEE_F32LE, 256);
    bth_tx_pw_       = make_1d(gbth, "tx_pulse_width_s",  H5T_IEEE_F32LE, 256);
    bth_tx_bw_vert_  = make_1d(gbth, "tx_bw_vert_rad",    H5T_IEEE_F32LE, 256);
    bth_tx_bw_horiz_ = make_1d(gbth, "tx_bw_horiz_rad",   H5T_IEEE_F32LE, 256);
    bth_tx_steer_v_  = make_1d(gbth, "tx_steer_vert_rad", H5T_IEEE_F32LE, 256);
    bth_tx_steer_h_  = make_1d(gbth, "tx_steer_horiz_rad",H5T_IEEE_F32LE, 256);
    bth_rx_bw_       = make_1d(gbth, "rx_bandwidth_hz",   H5T_IEEE_F32LE, 256);
    bth_rx_srate_    = make_1d(gbth, "rx_sample_rate_hz", H5T_IEEE_F32LE, 256);
    bth_rx_gain_     = make_1d(gbth, "rx_gain",           H5T_IEEE_F32LE, 256);
    bth_rx_spread_   = make_1d(gbth, "rx_spreading_db",   H5T_IEEE_F32LE, 256);
    bth_rx_absorb_   = make_1d(gbth, "rx_absorption_db_per_km", H5T_IEEE_F32LE, 256);
    bth_rx_tilt_     = make_1d(gbth, "rx_mount_tilt_rad", H5T_IEEE_F32LE, 256);
    bth_proj_z_      = make_1d(gbth, "proj_z_offset_m",   H5T_IEEE_F32LE, 256);
    bth_proj_y_      = make_1d(gbth, "proj_y_offset_m",   H5T_IEEE_F32LE, 256);
    bth_proj_x_      = make_1d(gbth, "proj_x_offset_m",   H5T_IEEE_F32LE, 256);
    bth_gate_min_    = make_1d(gbth, "gate_min_s",         H5T_IEEE_F32LE, 256);
    bth_gate_max_    = make_1d(gbth, "gate_max_s",         H5T_IEEE_F32LE, 256);
    bth_gate_slope_  = make_1d(gbth, "gate_slope_rad",    H5T_IEEE_F32LE, 256);
    bth_n_points_    = make_1d(gbth, "n_points",          H5T_STD_U16LE,  256);
    // per-beam arrays [n_pings × BTH0_MAX_BEAMS]
    bth_angles_      = make_2d(gbth, "beam_angles",       H5T_IEEE_F32LE,  64, BTH0_MAX_BEAMS);
    bth_depths_      = make_2d(gbth, "beam_depths",       H5T_IEEE_F32LE,  64, BTH0_MAX_BEAMS);
    bth_intensity_   = make_2d(gbth, "beam_intensity",    H5T_IEEE_F32LE,  64, BTH0_MAX_BEAMS);
    bth_quality_     = make_2d(gbth, "beam_quality",      H5T_STD_U8LE,    64, BTH0_MAX_BEAMS);
    H5Gclose(gbth);

    // /head_status
    hid_t gsth = H5Gcreate(file_, "/head_status", H5P_DEFAULT, H5P_DEFAULT, H5P_DEFAULT);
    sth_ts_        = make_1d(gsth, "rx_timestamps",   H5T_IEEE_F64LE, 64);
    sth_depth_     = make_1d(gsth, "sensor_depth_m",  H5T_IEEE_F32LE, 64);
    sth_pitch_     = make_1d(gsth, "sensor_pitch_rad",H5T_IEEE_F32LE, 64);
    sth_roll_      = make_1d(gsth, "sensor_roll_rad", H5T_IEEE_F32LE, 64);
    sth_fpgatemp_  = make_1d(gsth, "fpga_temp_c",     H5T_IEEE_F32LE, 64);
    sth_48v_volts_ = make_1d(gsth, "adc_48v_volts",   H5T_IEEE_F32LE, 64);
    sth_48v_amps_  = make_1d(gsth, "adc_48v_amps",    H5T_IEEE_F32LE, 64);
    H5Gclose(gsth);

    // /truepix
    hid_t gtpx = H5Gcreate(file_, "/truepix", H5P_DEFAULT, H5P_DEFAULT, H5P_DEFAULT);
    tpx_ts_       = make_1d(gtpx, "ping_timestamps", H5T_IEEE_F64LE, 64);
    tpx_ping_     = make_1d(gtpx, "ping_numbers",    H5T_STD_U32LE,  64);
    tpx_sv_       = make_1d(gtpx, "sound_speed",     H5T_IEEE_F32LE, 64);
    tpx_range_    = make_1d(gtpx, "rx_range_m",      H5T_IEEE_F32LE, 64);
    tpx_n_smp_    = make_1d(gtpx, "n_samples",       H5T_STD_U32LE,  64);
    tpx_port_mag_ = make_2d(gtpx, "port_magnitude",  H5T_IEEE_F32LE, 16, TPX_H5_MAX_SAMPLES);
    tpx_stbd_mag_ = make_2d(gtpx, "stbd_magnitude",  H5T_IEEE_F32LE, 16, TPX_H5_MAX_SAMPLES);
    H5Gclose(gtpx);

    // /acoustic_image
    hid_t gaid = H5Gcreate(file_, "/acoustic_image", H5P_DEFAULT, H5P_DEFAULT, H5P_DEFAULT);
    aid_ts_     = make_1d(gaid, "ping_timestamps", H5T_IEEE_F64LE, 16);
    aid_ping_   = make_1d(gaid, "ping_numbers",    H5T_STD_U32LE,  16);
    aid_sv_     = make_1d(gaid, "sound_speed",     H5T_IEEE_F32LE, 16);
    aid_range_  = make_1d(gaid, "rx_range_m",      H5T_IEEE_F32LE, 16);
    aid_n_bins_ = make_1d(gaid, "n_bins",          H5T_STD_U16LE,  16);
    // 3-D image: [pings × 256 beams × AID_H5_MAX_BINS bins]
    aid_image_  = make_3d(gaid, "image", H5T_STD_U8LE, 4, 256, AID_H5_MAX_BINS);
    H5Gclose(gaid);

    // /sensors  (auxiliary MQTT sensors: altimeter, SVS, CT)
    hid_t gsen = H5Gcreate(file_, "/sensors", H5P_DEFAULT, H5P_DEFAULT, H5P_DEFAULT);
    sen_laptop_ts_ = make_1d(gsen, "laptop_timestamps",  H5T_IEEE_F64LE, 64);
    sen_sensor_ts_ = make_1d(gsen, "sensor_timestamps",  H5T_IEEE_F64LE, 64);
    sen_alt_m_     = make_1d(gsen, "altimeter_m",        H5T_IEEE_F32LE, 64);
    sen_sv_ms_     = make_1d(gsen, "sound_vel_ms",       H5T_IEEE_F32LE, 64);
    sen_pres_dbar_ = make_1d(gsen, "pressure_dbar",      H5T_IEEE_F32LE, 64);
    sen_temp_c_    = make_1d(gsen, "temperature_c",      H5T_IEEE_F32LE, 64);
    sen_cond_      = make_1d(gsen, "conductivity",       H5T_IEEE_F32LE, 64);
    H5Gclose(gsen);

    std::printf("[hdf5] opened %s\n", path.c_str());
    return true;
}

// ── append methods ────────────────────────────────────────────────────────────

void HDF5Writer::append_nav(const StdbinFrame& f, double rx_time)
{
    std::lock_guard<std::mutex> lk(mtx_);
    if (file_ < 0) return;

#define WF32(dset, expr)  append_scalar_f32(dset, (expr))
#define WF64(dset, expr)  append_scalar_f64(dset, (expr))
#define WU32(dset, expr)  append_scalar_u32(dset, (expr))
#define NF  kNaNf
#define ND  kNaNd

    WF64(nav_ts_, rx_time);
    // Frame header (sempre presenti): contatore + tempo di validità INS
    WU32(nav_counter_, f.counter);
    WU32(nav_valtime_, f.validity_time_100us);

    // AttitudeHeading
    WF32(nav_hdg_,   f.has_attitude ? f.attitude.heading_deg : NF);
    WF32(nav_roll_,  f.has_attitude ? f.attitude.roll_deg    : NF);
    WF32(nav_pitch_, f.has_attitude ? f.attitude.pitch_deg   : NF);
    // AttitudeHeadingDeviation
    WF32(nav_hdg_sd_,   f.has_attitude_dev ? f.attitude_dev.heading_stddev_deg : NF);
    WF32(nav_roll_sd_,  f.has_attitude_dev ? f.attitude_dev.roll_stddev_deg    : NF);
    WF32(nav_pitch_sd_, f.has_attitude_dev ? f.attitude_dev.pitch_stddev_deg   : NF);
    // RealTimeHeaveSurgeSway
    WF32(nav_heave_noBdL_, f.has_rt_heave ? f.rt_heave.rt_heave_noBdL_m : NF);
    WF32(nav_heave_atBdL_, f.has_rt_heave ? f.rt_heave.rt_heave_atBdL_m : NF);
    WF32(nav_surge_atBdL_, f.has_rt_heave ? f.rt_heave.rt_surge_atBdL_m : NF);
    WF32(nav_sway_atBdL_,  f.has_rt_heave ? f.rt_heave.rt_sway_atBdL_m  : NF);
    // SmartHeave
    WF32(nav_smart_heave_, f.has_smart_heave ? f.smart_heave.smart_heave_m : NF);
    // HeaveSurgeSwaySpeed
    WF32(nav_heave_spd_, f.has_heave_speed ? f.heave_speed.heave_speed_ms : NF);
    WF32(nav_surge_spd_, f.has_heave_speed ? f.heave_speed.surge_speed_ms : NF);
    WF32(nav_sway_spd_,  f.has_heave_speed ? f.heave_speed.sway_speed_ms  : NF);
    // HeadingRollPitchRate
    WF32(nav_hdg_rate_,   f.has_hrp_rate ? f.hrp_rate.heading_rate_degs : NF);
    WF32(nav_roll_rate_,  f.has_hrp_rate ? f.hrp_rate.roll_rate_degs    : NF);
    WF32(nav_pitch_rate_, f.has_hrp_rate ? f.hrp_rate.pitch_rate_degs   : NF);
    // RotationRateVesselFrame
    WF32(nav_rot_xv1_, f.has_rot_vessel ? f.rot_vessel.xv1_degsec : NF);
    WF32(nav_rot_xv2_, f.has_rot_vessel ? f.rot_vessel.xv2_degsec : NF);
    WF32(nav_rot_xv3_, f.has_rot_vessel ? f.rot_vessel.xv3_degsec : NF);
    // Position
    WF64(nav_lat_, f.has_position ? f.position.latitude_deg  : ND);
    WF64(nav_lon_, f.has_position ? f.position.longitude_deg : ND);
    WF32(nav_alt_, f.has_position ? f.position.altitude_m    : NF);
    WU32(nav_alt_ref_, f.has_position ? (uint32_t)f.position.altitude_ref : 255u);
    // PositionDeviation
    WF32(nav_lat_sd_,  f.has_pos_dev ? f.pos_dev.north_stddev_m    : NF);
    WF32(nav_lon_sd_,  f.has_pos_dev ? f.pos_dev.east_stddev_m     : NF);
    WF32(nav_ne_corr_, f.has_pos_dev ? f.pos_dev.north_east_corr   : NF);
    WF32(nav_alt_sd_,  f.has_pos_dev ? f.pos_dev.altitude_stddev_m : NF);
    // SpeedGeographicFrame
    WF32(nav_spd_north_, f.has_speed_geo ? f.speed_geo.north_ms : NF);
    WF32(nav_spd_east_,  f.has_speed_geo ? f.speed_geo.east_ms  : NF);
    WF32(nav_spd_up_,    f.has_speed_geo ? f.speed_geo.up_ms    : NF);
    // SpeedGeographicFrameDeviation
    WF32(nav_spd_north_sd_, f.has_speed_geo_dev ? f.speed_geo_dev.north_stddev_ms : NF);
    WF32(nav_spd_east_sd_,  f.has_speed_geo_dev ? f.speed_geo_dev.east_stddev_ms  : NF);
    WF32(nav_spd_up_sd_,    f.has_speed_geo_dev ? f.speed_geo_dev.up_stddev_ms    : NF);
    // CurrentGeographicFrame
    WF32(nav_cur_north_, f.has_current_geo ? f.current_geo.north_ms : NF);
    WF32(nav_cur_east_,  f.has_current_geo ? f.current_geo.east_ms  : NF);
    // CurrentGeographicFrameDeviation
    WF32(nav_cur_north_sd_, f.has_current_geo_dev ? f.current_geo_dev.north_stddev_ms : NF);
    WF32(nav_cur_east_sd_,  f.has_current_geo_dev ? f.current_geo_dev.east_stddev_ms  : NF);
    // SystemDate
    WU32(nav_date_day_,   f.has_sys_date ? (uint32_t)f.sys_date.day   : 0u);
    WU32(nav_date_month_, f.has_sys_date ? (uint32_t)f.sys_date.month : 0u);
    WU32(nav_date_year_,  f.has_sys_date ? (uint32_t)f.sys_date.year  : 0u);
    // SensorStatus
    WU32(nav_sensor_st1_, f.has_sensor_status ? f.sensor_status.status1 : 0u);
    WU32(nav_sensor_st2_, f.has_sensor_status ? f.sensor_status.status2 : 0u);
    // INSAlgorithmStatus
    WU32(nav_ins_alg_st1_, f.has_ins_status ? f.ins_status.status1 : 0u);
    WU32(nav_ins_alg_st2_, f.has_ins_status ? f.ins_status.status2 : 0u);
    WU32(nav_ins_alg_st3_, f.has_ins_status ? f.ins_status.status3 : 0u);
    WU32(nav_ins_alg_st4_, f.has_ins_status ? f.ins_status.status4 : 0u);
    // INSSystemStatus
    WU32(nav_ins_sys_st1_, f.has_ins_sys ? f.ins_sys.status1 : 0u);
    WU32(nav_ins_sys_st2_, f.has_ins_sys ? f.ins_sys.status2 : 0u);
    WU32(nav_ins_sys_st3_, f.has_ins_sys ? f.ins_sys.status3 : 0u);
    // INSUserStatus
    WU32(nav_ins_usr_st_, f.has_ins_user ? f.ins_user.status : 0u);
    // AHRSAlgorithmStatus
    WU32(nav_ahrs_alg_st_, f.has_ahrs_alg ? f.ahrs_alg.status : 0u);
    // AHRSSystemStatus
    WU32(nav_ahrs_sys_st1_, f.has_ahrs_sys ? f.ahrs_sys.status1 : 0u);
    WU32(nav_ahrs_sys_st2_, f.has_ahrs_sys ? f.ahrs_sys.status2 : 0u);
    WU32(nav_ahrs_sys_st3_, f.has_ahrs_sys ? f.ahrs_sys.status3 : 0u);
    // AHRSUserStatus
    WU32(nav_ahrs_usr_st_, f.has_ahrs_user ? f.ahrs_user.status : 0u);
    // SpeedVesselFrame
    WF32(nav_spd_xv1_, f.has_speed_vessel ? f.speed_vessel.xv1_ms : NF);
    WF32(nav_spd_xv2_, f.has_speed_vessel ? f.speed_vessel.xv2_ms : NF);
    WF32(nav_spd_xv3_, f.has_speed_vessel ? f.speed_vessel.xv3_ms : NF);
    // AccelerationVesselFrame
    WF32(nav_acc_xv1_, f.has_accel_vessel ? f.accel_vessel.xv1_ms2 : NF);
    WF32(nav_acc_xv2_, f.has_accel_vessel ? f.accel_vessel.xv2_ms2 : NF);
    WF32(nav_acc_xv3_, f.has_accel_vessel ? f.accel_vessel.xv3_ms2 : NF);
    // AccelerationGeographicFrame
    WF32(nav_acc_north_, f.has_accel_geo ? f.accel_geo.north_ms2 : NF);
    WF32(nav_acc_east_,  f.has_accel_geo ? f.accel_geo.east_ms2  : NF);
    WF32(nav_acc_up_,    f.has_accel_geo ? f.accel_geo.up_ms2    : NF);
    // CourseSpeedOverGround
    WF32(nav_cog_, f.has_course_gnd ? f.course_gnd.course_deg : NF);
    WF32(nav_sog_, f.has_course_gnd ? f.course_gnd.speed_ms   : NF);
    // Temperatures
    WF32(nav_temp_fog_,   f.has_temperatures ? f.temperatures.mean_temp_fog_c : NF);
    WF32(nav_temp_acc_,   f.has_temperatures ? f.temperatures.mean_temp_acc_c : NF);
    WF32(nav_temp_board_, f.has_temperatures ? f.temperatures.board_temp_c    : NF);
    // AttitudeQuaternion
    WF32(nav_quat_q0_, f.has_quat ? f.quat.q0 : NF);
    WF32(nav_quat_q1_, f.has_quat ? f.quat.q1 : NF);
    WF32(nav_quat_q2_, f.has_quat ? f.quat.q2 : NF);
    WF32(nav_quat_q3_, f.has_quat ? f.quat.q3 : NF);
    // AttitudeQuaternionDeviation
    WF32(nav_quat_xi1_sd_, f.has_quat_dev ? f.quat_dev.xi1_stddev : NF);
    WF32(nav_quat_xi2_sd_, f.has_quat_dev ? f.quat_dev.xi2_stddev : NF);
    WF32(nav_quat_xi3_sd_, f.has_quat_dev ? f.quat_dev.xi3_stddev : NF);
    // RawAccelerationVesselFrame
    WF32(nav_racc_xv1_, f.has_raw_accel ? f.raw_accel.xv1_ms2 : NF);
    WF32(nav_racc_xv2_, f.has_raw_accel ? f.raw_accel.xv2_ms2 : NF);
    WF32(nav_racc_xv3_, f.has_raw_accel ? f.raw_accel.xv3_ms2 : NF);
    // AccelerationVesselFrameDeviation
    WF32(nav_acc_xv1_sd_, f.has_accel_dev ? f.accel_dev.xv1_stddev_ms2 : NF);
    WF32(nav_acc_xv2_sd_, f.has_accel_dev ? f.accel_dev.xv2_stddev_ms2 : NF);
    WF32(nav_acc_xv3_sd_, f.has_accel_dev ? f.accel_dev.xv3_stddev_ms2 : NF);
    // RotationRateVesselFrameDeviation
    WF32(nav_rot_xv1_sd_, f.has_rot_rate_dev ? f.rot_rate_dev.xv1_stddev_degs : NF);
    WF32(nav_rot_xv2_sd_, f.has_rot_rate_dev ? f.rot_rate_dev.xv2_stddev_degs : NF);
    WF32(nav_rot_xv3_sd_, f.has_rot_rate_dev ? f.rot_rate_dev.xv3_stddev_degs : NF);

    // Extended navigation
    WF32(nav_rotacc_xv1_, f.has_rot_accel ? f.rot_accel.xv1_degsec2 : NF);
    WF32(nav_rotacc_xv2_, f.has_rot_accel ? f.rot_accel.xv2_degsec2 : NF);
    WF32(nav_rotacc_xv3_, f.has_rot_accel ? f.rot_accel.xv3_degsec2 : NF);
    WF32(nav_rotacc_xv1_sd_, f.has_rot_accel_dev ? f.rot_accel_dev.xv1_stddev_degsec2 : NF);
    WF32(nav_rotacc_xv2_sd_, f.has_rot_accel_dev ? f.rot_accel_dev.xv2_stddev_degsec2 : NF);
    WF32(nav_rotacc_xv3_sd_, f.has_rot_accel_dev ? f.rot_accel_dev.xv3_stddev_degsec2 : NF);
    WF32(nav_rawrot_xv1_, f.has_raw_rot ? f.raw_rot.xv1_degsec : NF);
    WF32(nav_rawrot_xv2_, f.has_raw_rot ? f.raw_rot.xv2_degsec : NF);
    WF32(nav_rawrot_xv3_, f.has_raw_rot ? f.raw_rot.xv3_degsec : NF);
    WF32(nav_veh_hdg_,   f.has_vehicle_att ? f.vehicle_att.heading_deg : NF);
    WF32(nav_veh_roll_,  f.has_vehicle_att ? f.vehicle_att.roll_deg    : NF);
    WF32(nav_veh_pitch_, f.has_vehicle_att ? f.vehicle_att.pitch_deg   : NF);
    WF32(nav_veh_hdg_sd_,   f.has_vehicle_att_dev ? f.vehicle_att_dev.heading_stddev_deg : NF);
    WF32(nav_veh_roll_sd_,  f.has_vehicle_att_dev ? f.vehicle_att_dev.roll_stddev_deg    : NF);
    WF32(nav_veh_pitch_sd_, f.has_vehicle_att_dev ? f.vehicle_att_dev.pitch_stddev_deg   : NF);
    WF64(nav_veh_lat_, f.has_vehicle_pos ? f.vehicle_pos.latitude_deg  : ND);
    WF64(nav_veh_lon_, f.has_vehicle_pos ? f.vehicle_pos.longitude_deg : ND);
    WF32(nav_veh_alt_, f.has_vehicle_pos ? f.vehicle_pos.altitude_m    : NF);
    WF32(nav_veh_lat_sd_, f.has_vehicle_pos_dev ? f.vehicle_pos_dev.north_stddev_m    : NF);
    WF32(nav_veh_lon_sd_, f.has_vehicle_pos_dev ? f.vehicle_pos_dev.east_stddev_m     : NF);
    WF32(nav_veh_alt_sd_, f.has_vehicle_pos_dev ? f.vehicle_pos_dev.altitude_stddev_m : NF);

    // External sensor inputs
    WF32(nav_utc_vt_,  f.has_utc ? (float)f.utc.validity_time_100us * 1e-4f : NF);
    WU32(nav_utc_src_, f.has_utc ? (uint32_t)f.utc.source : 0u);
    WF64(nav_gps1_lat_,    f.has_gnss1 ? f.gnss1.latitude_deg  : ND);
    WF64(nav_gps1_lon_,    f.has_gnss1 ? f.gnss1.longitude_deg : ND);
    WF64(nav_gps1_alt_,    f.has_gnss1 ? (double)f.gnss1.altitude_m : ND);
    WU32(nav_gps1_qual_,   f.has_gnss1 ? (uint32_t)f.gnss1.gnss_quality : 0u);
    WF32(nav_gps1_lat_sd_, f.has_gnss1 ? f.gnss1.lat_stddev_m : NF);
    WF32(nav_gps1_lon_sd_, f.has_gnss1 ? f.gnss1.lon_stddev_m : NF);
    WF32(nav_gps1_alt_sd_, f.has_gnss1 ? f.gnss1.alt_stddev_m : NF);
    WF64(nav_gps2_lat_,    f.has_gnss2 ? f.gnss2.latitude_deg  : ND);
    WF64(nav_gps2_lon_,    f.has_gnss2 ? f.gnss2.longitude_deg : ND);
    WF64(nav_gps2_alt_,    f.has_gnss2 ? (double)f.gnss2.altitude_m : ND);
    WU32(nav_gps2_qual_,   f.has_gnss2 ? (uint32_t)f.gnss2.gnss_quality : 0u);
    WF32(nav_gps2_lat_sd_, f.has_gnss2 ? f.gnss2.lat_stddev_m : NF);
    WF32(nav_gps2_lon_sd_, f.has_gnss2 ? f.gnss2.lon_stddev_m : NF);
    WF32(nav_gps2_alt_sd_, f.has_gnss2 ? f.gnss2.alt_stddev_m : NF);
    WF64(nav_gpsman_lat_, f.has_gnss_man ? f.gnss_man.latitude_deg  : ND);
    WF64(nav_gpsman_lon_, f.has_gnss_man ? f.gnss_man.longitude_deg : ND);
    WF64(nav_gpsman_alt_, f.has_gnss_man ? (double)f.gnss_man.altitude_m : ND);
    WF32(nav_em1_spd_,    f.has_emlog1 ? f.emlog1.xv1_waterSpeed_ms   : NF);
    WF32(nav_em1_spd_sd_, f.has_emlog1 ? f.emlog1.xv1_speed_stddev_ms : NF);
    WF32(nav_em2_spd_,    f.has_emlog2 ? f.emlog2.xv1_waterSpeed_ms   : NF);
    WF32(nav_em2_spd_sd_, f.has_emlog2 ? f.emlog2.xv1_speed_stddev_ms : NF);
    WF64(nav_usbl1_lat_,    f.has_usbl1 ? f.usbl1.latitude_deg    : ND);
    WF64(nav_usbl1_lon_,    f.has_usbl1 ? f.usbl1.longitude_deg   : ND);
    WF32(nav_usbl1_alt_,    f.has_usbl1 ? f.usbl1.altitude_m      : NF);
    WF32(nav_usbl1_lat_sd_, f.has_usbl1 ? f.usbl1.north_stddev_m  : NF);
    WF32(nav_usbl1_lon_sd_, f.has_usbl1 ? f.usbl1.east_stddev_m   : NF);
    WF32(nav_usbl1_alt_sd_, f.has_usbl1 ? f.usbl1.altitude_stddev_m : NF);
    WF64(nav_usbl2_lat_,    f.has_usbl2 ? f.usbl2.latitude_deg    : ND);
    WF64(nav_usbl2_lon_,    f.has_usbl2 ? f.usbl2.longitude_deg   : ND);
    WF32(nav_usbl2_alt_,    f.has_usbl2 ? f.usbl2.altitude_m      : NF);
    WF32(nav_usbl2_lat_sd_, f.has_usbl2 ? f.usbl2.north_stddev_m  : NF);
    WF32(nav_usbl2_lon_sd_, f.has_usbl2 ? f.usbl2.east_stddev_m   : NF);
    WF32(nav_usbl2_alt_sd_, f.has_usbl2 ? f.usbl2.altitude_stddev_m : NF);
    WF64(nav_usbl3_lat_,    f.has_usbl3 ? f.usbl3.latitude_deg    : ND);
    WF64(nav_usbl3_lon_,    f.has_usbl3 ? f.usbl3.longitude_deg   : ND);
    WF32(nav_usbl3_alt_,    f.has_usbl3 ? f.usbl3.altitude_m      : NF);
    WF32(nav_usbl3_lat_sd_, f.has_usbl3 ? f.usbl3.north_stddev_m  : NF);
    WF32(nav_usbl3_lon_sd_, f.has_usbl3 ? f.usbl3.east_stddev_m   : NF);
    WF32(nav_usbl3_alt_sd_, f.has_usbl3 ? f.usbl3.altitude_stddev_m : NF);
    WF32(nav_depth_,    f.has_depth ? f.depth.depth_m         : NF);
    WF32(nav_depth_sd_, f.has_depth ? f.depth.depth_stddev_m  : NF);
    WF32(nav_dvlgs1_xv1_,    f.has_dvl_gs1 ? f.dvl_gs1.xv1_ms        : NF);
    WF32(nav_dvlgs1_xv2_,    f.has_dvl_gs1 ? f.dvl_gs1.xv2_ms        : NF);
    WF32(nav_dvlgs1_xv3_,    f.has_dvl_gs1 ? f.dvl_gs1.xv3_ms        : NF);
    WF32(nav_dvlgs1_sv_,     f.has_dvl_gs1 ? f.dvl_gs1.sound_speed_ms : NF);
    WF32(nav_dvlgs1_alt_,    f.has_dvl_gs1 ? f.dvl_gs1.altitude_m     : NF);
    WF32(nav_dvlgs1_xv1_sd_, f.has_dvl_gs1 ? f.dvl_gs1.xv1_stddev_ms : NF);
    WF32(nav_dvlgs1_xv2_sd_, f.has_dvl_gs1 ? f.dvl_gs1.xv2_stddev_ms : NF);
    WF32(nav_dvlgs1_xv3_sd_, f.has_dvl_gs1 ? f.dvl_gs1.xv3_stddev_ms : NF);
    WF32(nav_dvlws1_xv1_,    f.has_dvl_ws1 ? f.dvl_ws1.xv1_ms        : NF);
    WF32(nav_dvlws1_xv2_,    f.has_dvl_ws1 ? f.dvl_ws1.xv2_ms        : NF);
    WF32(nav_dvlws1_xv3_,    f.has_dvl_ws1 ? f.dvl_ws1.xv3_ms        : NF);
    WF32(nav_dvlws1_sv_,     f.has_dvl_ws1 ? f.dvl_ws1.sound_speed_ms : NF);
    WF32(nav_dvlws1_xv1_sd_, f.has_dvl_ws1 ? f.dvl_ws1.xv1_stddev_ms : NF);
    WF32(nav_dvlws1_xv2_sd_, f.has_dvl_ws1 ? f.dvl_ws1.xv2_stddev_ms : NF);
    WF32(nav_dvlws1_xv3_sd_, f.has_dvl_ws1 ? f.dvl_ws1.xv3_stddev_ms : NF);
    WF32(nav_sv_,          f.has_sv  ? f.sv.speed_ms         : NF);
    WU32(nav_dmi_pulses_,  f.has_dmi ? (uint32_t)f.dmi.pulse_count : 0u);
    WF32(nav_lbl1_range_,    f.has_lbl1 ? f.lbl1.range_m         : NF);
    WF32(nav_lbl1_range_sd_, f.has_lbl1 ? f.lbl1.range_stddev_m  : NF);
    WF32(nav_lbl2_range_,    f.has_lbl2 ? f.lbl2.range_m         : NF);
    WF32(nav_lbl2_range_sd_, f.has_lbl2 ? f.lbl2.range_stddev_m  : NF);
    WF32(nav_lbl3_range_,    f.has_lbl3 ? f.lbl3.range_m         : NF);
    WF32(nav_lbl3_range_sd_, f.has_lbl3 ? f.lbl3.range_stddev_m  : NF);
    WF32(nav_lbl4_range_,    f.has_lbl4 ? f.lbl4.range_m         : NF);
    WF32(nav_lbl4_range_sd_, f.has_lbl4 ? f.lbl4.range_stddev_m  : NF);
    WU32(nav_evta_count_, f.has_evt_a ? f.evt_a.event_count : 0u);
    WU32(nav_evtb_count_, f.has_evt_b ? f.evt_b.event_count : 0u);
    WU32(nav_evtc_count_, f.has_evt_c ? f.evt_c.event_count : 0u);
    WF32(nav_dvlgs2_xv1_, f.has_dvl_gs2 ? f.dvl_gs2.xv1_ms     : NF);
    WF32(nav_dvlgs2_xv2_, f.has_dvl_gs2 ? f.dvl_gs2.xv2_ms     : NF);
    WF32(nav_dvlgs2_xv3_, f.has_dvl_gs2 ? f.dvl_gs2.xv3_ms     : NF);
    WF32(nav_dvlgs2_alt_, f.has_dvl_gs2 ? f.dvl_gs2.altitude_m  : NF);
    WF32(nav_dvlws2_xv1_, f.has_dvl_ws2 ? f.dvl_ws2.xv1_ms     : NF);
    WF32(nav_dvlws2_xv2_, f.has_dvl_ws2 ? f.dvl_ws2.xv2_ms     : NF);
    WF32(nav_dvlws2_xv3_, f.has_dvl_ws2 ? f.dvl_ws2.xv3_ms     : NF);
    WF32(nav_turret_hdg_,   f.has_turret ? f.turret.heading_deg : NF);
    WF32(nav_turret_roll_,  f.has_turret ? f.turret.roll_deg    : NF);
    WF32(nav_turret_pitch_, f.has_turret ? f.turret.pitch_deg   : NF);
    WF32(nav_vtg1_course_, f.has_vtg1 ? f.vtg1.true_course_deg : NF);
    WF32(nav_vtg1_speed_,  f.has_vtg1 ? f.vtg1.speed_ms        : NF);
    WF32(nav_vtg2_course_, f.has_vtg2 ? f.vtg2.true_course_deg : NF);
    WF32(nav_vtg2_speed_,  f.has_vtg2 ? f.vtg2.speed_ms        : NF);
    WU32(nav_logbook_id_,  f.has_logbook ? f.logbook.log_id : 0u);

#undef WF32
#undef WF64
#undef WU32
#undef NF
#undef ND
}

void HDF5Writer::append_bathy(const Bth0Frame& f)
{
    std::lock_guard<std::mutex> lk(mtx_);
    if (file_ < 0) return;

    // write model/serial as HDF5 string attributes on /bathymetry (once per file)
    if (!bth_meta_written_) {
        hid_t grp = H5Gopen(file_, "/bathymetry", H5P_DEFAULT);
        if (grp >= 0) {
            hid_t stype = H5Tcopy(H5T_C_S1);
            H5Tset_size(stype, 13);
            H5Tset_strpad(stype, H5T_STR_NULLTERM);
            hid_t sp = H5Screate(H5S_SCALAR);
            hid_t a1 = H5Acreate(grp, "model_number",  stype, sp, H5P_DEFAULT, H5P_DEFAULT);
            if (a1 >= 0) { H5Awrite(a1, stype, f.model_number);  H5Aclose(a1); }
            hid_t a2 = H5Acreate(grp, "serial_number", stype, sp, H5P_DEFAULT, H5P_DEFAULT);
            if (a2 >= 0) { H5Awrite(a2, stype, f.serial_number); H5Aclose(a2); }
            H5Sclose(sp); H5Tclose(stype); H5Gclose(grp);
        }
        bth_meta_written_ = true;
    }

    // per-ping scalars
    append_scalar_f64(bth_ts_,          f.rx_time);
    append_scalar_f64(bth_sonar_ts_,    f.bth0_time);
    append_scalar_u32(bth_ping_,        f.ping_number);
    append_scalar_f32(bth_period_s_,    f.ping_period_s);
    append_scalar_f32(bth_sv_,          f.sound_speed_ms);
    append_scalar_f32(bth_freq_hz_,     f.frequency_hz);
    append_scalar_f32(bth_range_,       f.rx_range_m);
    append_scalar_f32(bth_tx_power_,    f.tx_power_db);
    append_scalar_f32(bth_tx_pw_,       f.tx_pulse_width_s);
    append_scalar_f32(bth_tx_bw_vert_,  f.tx_bw_vert_rad);
    append_scalar_f32(bth_tx_bw_horiz_, f.tx_bw_horiz_rad);
    append_scalar_f32(bth_tx_steer_v_,  f.tx_steer_vert_rad);
    append_scalar_f32(bth_tx_steer_h_,  f.tx_steer_horiz_rad);
    append_scalar_f32(bth_rx_bw_,       f.rx_bandwidth_hz);
    append_scalar_f32(bth_rx_srate_,    f.rx_sample_rate_hz);
    append_scalar_f32(bth_rx_gain_,     f.rx_gain);
    append_scalar_f32(bth_rx_spread_,   f.rx_spreading_db);
    append_scalar_f32(bth_rx_absorb_,   f.rx_absorption_db_per_km);
    append_scalar_f32(bth_rx_tilt_,     f.rx_mount_tilt_rad);
    append_scalar_f32(bth_proj_z_,      f.has_proj_offsets ? f.proj_z_offset_m : 0.f);
    append_scalar_f32(bth_proj_y_,      f.has_proj_offsets ? f.proj_y_offset_m : 0.f);
    append_scalar_f32(bth_proj_x_,      f.has_proj_offsets ? f.proj_x_offset_m : 0.f);
    append_scalar_f32(bth_gate_min_,    f.has_gate ? f.gate_min_s      : 0.f);
    append_scalar_f32(bth_gate_max_,    f.has_gate ? f.gate_max_s      : 0.f);
    append_scalar_f32(bth_gate_slope_,  f.has_gate ? f.gate_slope_rad  : 0.f);
    append_scalar_u16(bth_n_points_,    f.n_points);

    // per-beam arrays (zero-padded to BTH0_MAX_BEAMS)
    float   angles_row[BTH0_MAX_BEAMS]    = {};
    float   depths_row[BTH0_MAX_BEAMS]    = {};
    float   intens_row[BTH0_MAX_BEAMS]    = {};
    uint8_t qual_row[BTH0_MAX_BEAMS]      = {};
    uint16_t n = f.n_points < BTH0_MAX_BEAMS ? f.n_points : BTH0_MAX_BEAMS;
    for (uint16_t i = 0; i < n; ++i) {
        depths_row[i] = f.beam_depth_m[i];
        angles_row[i] = f.has_angles    ? f.beam_angle_rad[i]  : 0.f;
        intens_row[i] = f.has_intensity ? f.beam_intensity[i]  : 0.f;
        qual_row[i]   = f.has_quality   ? f.beam_quality[i]    : 0;
    }
    append_row_f32(bth_angles_,    angles_row, BTH0_MAX_BEAMS);
    append_row_f32(bth_depths_,    depths_row, BTH0_MAX_BEAMS);
    append_row_f32(bth_intensity_, intens_row, BTH0_MAX_BEAMS);
    append_row_u8 (bth_quality_,   qual_row,   BTH0_MAX_BEAMS);
}

void HDF5Writer::append_sth0(const Sth0Frame& f)
{
    std::lock_guard<std::mutex> lk(mtx_);
    if (file_ < 0) return;
    append_scalar_f64(sth_ts_,        f.rx_time);
    append_scalar_f32(sth_depth_,     f.has_sensor ? f.sensor_pdepth_cal_m : 0.f);
    append_scalar_f32(sth_pitch_,     f.has_sensor ? f.sensor_pitch_rad    : 0.f);
    append_scalar_f32(sth_roll_,      f.has_sensor ? f.sensor_roll_rad     : 0.f);
    append_scalar_f32(sth_fpgatemp_,  f.has_sensor ? f.sensor_fpga_temp_c  : 0.f);
    append_scalar_f32(sth_48v_volts_, f.has_adc    ? f.adc_48v_volts       : 0.f);
    append_scalar_f32(sth_48v_amps_,  f.has_adc    ? f.adc_48v_amps        : 0.f);
}

void HDF5Writer::append_truepix(const TpxPing& ping)
{
    std::lock_guard<std::mutex> lk(mtx_);
    if (file_ < 0) return;

    append_scalar_f64(tpx_ts_,    ping.rx_time);
    append_scalar_u32(tpx_ping_,  ping.h0.ping_number);
    append_scalar_f32(tpx_sv_,    ping.h0.sound_speed_ms);
    append_scalar_f32(tpx_range_, ping.h0.rx_range_m);

    uint32_t n = ping.total_samples;
    append_scalar_u32(tpx_n_smp_, n);

    // Zero-padded rows
    float port_row[TPX_H5_MAX_SAMPLES] = {};
    float stbd_row[TPX_H5_MAX_SAMPLES] = {};
    uint32_t copy = std::min(n, (uint32_t)TPX_H5_MAX_SAMPLES);
    for (uint32_t i = 0; i < copy; ++i) {
        if (i < ping.port_mag.size()) port_row[i] = ping.port_mag[i];
        if (i < ping.stbd_mag.size()) stbd_row[i] = ping.stbd_mag[i];
    }
    append_row_f32(tpx_port_mag_, port_row, TPX_H5_MAX_SAMPLES);
    append_row_f32(tpx_stbd_mag_, stbd_row, TPX_H5_MAX_SAMPLES);
}

void HDF5Writer::append_acoustic(const AidPing& ping)
{
    std::lock_guard<std::mutex> lk(mtx_);
    if (file_ < 0) return;
    if (ping.total_bins == 0 || ping.n_beams == 0) return;

    append_scalar_f64(aid_ts_,    ping.rx_time);
    append_scalar_u32(aid_ping_,  ping.h0.ping_number);
    append_scalar_f32(aid_sv_,    ping.h0.sound_speed_ms);
    append_scalar_f32(aid_range_, ping.h0.rx_range_m);

    uint16_t nc = (uint16_t)std::min((uint32_t)ping.total_bins,
                                     (uint32_t)AID_H5_MAX_BINS);
    uint16_t nb = (uint16_t)std::min((uint32_t)ping.n_beams, (uint32_t)256u);
    append_scalar_u16(aid_n_bins_, nc);

    // Build dense image slice [nb × nc], source may have wider bins
    // Source: ping.image[beam * ping.total_bins + bin]
    std::vector<uint8_t> slice((size_t)nb * nc, 0);
    for (uint16_t beam = 0; beam < nb; ++beam) {
        size_t src_base = (size_t)beam * ping.total_bins;
        size_t dst_base = (size_t)beam * nc;
        if (src_base + nc <= ping.image.size())
            std::memcpy(slice.data() + dst_base,
                        ping.image.data() + src_base, nc);
    }

    // The 3-D append writes nb beams × nc bins at the next ping index
    append_image_u8(aid_image_, slice.data(), nb, nc, 256, AID_H5_MAX_BINS);
}

void HDF5Writer::append_sensors(const MqttSensorFrame& f)
{
    std::lock_guard<std::mutex> lk(mtx_);
    if (file_ < 0) return;
    append_scalar_f64(sen_laptop_ts_, f.laptop_time);
    append_scalar_f64(sen_sensor_ts_, f.sensor_time);
    append_scalar_f32(sen_alt_m_,     f.altimeter_m);
    append_scalar_f32(sen_sv_ms_,     f.sound_vel_ms);
    append_scalar_f32(sen_pres_dbar_, f.pressure_dbar);
    append_scalar_f32(sen_temp_c_,    f.temperature_c);
    append_scalar_f32(sen_cond_,      f.conductivity);
}

// ── close ─────────────────────────────────────────────────────────────────────
void HDF5Writer::close()
{
    std::lock_guard<std::mutex> lk(mtx_);
    if (file_ < 0) return;

    hid_t dsets[] = {
        nav_ts_,
        nav_hdg_, nav_roll_, nav_pitch_,
        nav_hdg_sd_, nav_roll_sd_, nav_pitch_sd_,
        nav_heave_noBdL_, nav_heave_atBdL_, nav_surge_atBdL_, nav_sway_atBdL_,
        nav_smart_heave_,
        nav_heave_spd_, nav_surge_spd_, nav_sway_spd_,
        nav_hdg_rate_, nav_roll_rate_, nav_pitch_rate_,
        nav_rot_xv1_, nav_rot_xv2_, nav_rot_xv3_,
        nav_lat_, nav_lon_, nav_alt_, nav_alt_ref_,
        nav_counter_, nav_valtime_,
        nav_lat_sd_, nav_lon_sd_, nav_ne_corr_, nav_alt_sd_,
        nav_spd_north_, nav_spd_east_, nav_spd_up_,
        nav_spd_north_sd_, nav_spd_east_sd_, nav_spd_up_sd_,
        nav_cur_north_, nav_cur_east_,
        nav_cur_north_sd_, nav_cur_east_sd_,
        nav_date_day_, nav_date_month_, nav_date_year_,
        nav_sensor_st1_, nav_sensor_st2_,
        nav_ins_alg_st1_, nav_ins_alg_st2_, nav_ins_alg_st3_, nav_ins_alg_st4_,
        nav_ins_sys_st1_, nav_ins_sys_st2_, nav_ins_sys_st3_,
        nav_ins_usr_st_,
        nav_ahrs_alg_st_,
        nav_ahrs_sys_st1_, nav_ahrs_sys_st2_, nav_ahrs_sys_st3_,
        nav_ahrs_usr_st_,
        nav_spd_xv1_, nav_spd_xv2_, nav_spd_xv3_,
        nav_acc_xv1_, nav_acc_xv2_, nav_acc_xv3_,
        nav_acc_north_, nav_acc_east_, nav_acc_up_,
        nav_cog_, nav_sog_,
        nav_temp_fog_, nav_temp_acc_, nav_temp_board_,
        nav_quat_q0_, nav_quat_q1_, nav_quat_q2_, nav_quat_q3_,
        nav_quat_xi1_sd_, nav_quat_xi2_sd_, nav_quat_xi3_sd_,
        nav_racc_xv1_, nav_racc_xv2_, nav_racc_xv3_,
        nav_acc_xv1_sd_, nav_acc_xv2_sd_, nav_acc_xv3_sd_,
        nav_rot_xv1_sd_, nav_rot_xv2_sd_, nav_rot_xv3_sd_,
        nav_rotacc_xv1_, nav_rotacc_xv2_, nav_rotacc_xv3_,
        nav_rotacc_xv1_sd_, nav_rotacc_xv2_sd_, nav_rotacc_xv3_sd_,
        nav_rawrot_xv1_, nav_rawrot_xv2_, nav_rawrot_xv3_,
        nav_veh_hdg_, nav_veh_roll_, nav_veh_pitch_,
        nav_veh_hdg_sd_, nav_veh_roll_sd_, nav_veh_pitch_sd_,
        nav_veh_lat_, nav_veh_lon_, nav_veh_alt_,
        nav_veh_lat_sd_, nav_veh_lon_sd_, nav_veh_alt_sd_,
        nav_utc_vt_, nav_utc_src_,
        nav_gps1_lat_, nav_gps1_lon_, nav_gps1_alt_, nav_gps1_qual_,
        nav_gps1_lat_sd_, nav_gps1_lon_sd_, nav_gps1_alt_sd_,
        nav_gps2_lat_, nav_gps2_lon_, nav_gps2_alt_, nav_gps2_qual_,
        nav_gps2_lat_sd_, nav_gps2_lon_sd_, nav_gps2_alt_sd_,
        nav_gpsman_lat_, nav_gpsman_lon_, nav_gpsman_alt_,
        nav_em1_spd_, nav_em1_spd_sd_, nav_em2_spd_, nav_em2_spd_sd_,
        nav_usbl1_lat_, nav_usbl1_lon_, nav_usbl1_alt_,
        nav_usbl1_lat_sd_, nav_usbl1_lon_sd_, nav_usbl1_alt_sd_,
        nav_usbl2_lat_, nav_usbl2_lon_, nav_usbl2_alt_,
        nav_usbl2_lat_sd_, nav_usbl2_lon_sd_, nav_usbl2_alt_sd_,
        nav_usbl3_lat_, nav_usbl3_lon_, nav_usbl3_alt_,
        nav_usbl3_lat_sd_, nav_usbl3_lon_sd_, nav_usbl3_alt_sd_,
        nav_depth_, nav_depth_sd_,
        nav_dvlgs1_xv1_, nav_dvlgs1_xv2_, nav_dvlgs1_xv3_,
        nav_dvlgs1_sv_, nav_dvlgs1_alt_,
        nav_dvlgs1_xv1_sd_, nav_dvlgs1_xv2_sd_, nav_dvlgs1_xv3_sd_,
        nav_dvlws1_xv1_, nav_dvlws1_xv2_, nav_dvlws1_xv3_,
        nav_dvlws1_sv_,
        nav_dvlws1_xv1_sd_, nav_dvlws1_xv2_sd_, nav_dvlws1_xv3_sd_,
        nav_sv_, nav_dmi_pulses_,
        nav_lbl1_range_, nav_lbl1_range_sd_,
        nav_lbl2_range_, nav_lbl2_range_sd_,
        nav_lbl3_range_, nav_lbl3_range_sd_,
        nav_lbl4_range_, nav_lbl4_range_sd_,
        nav_evta_count_, nav_evtb_count_, nav_evtc_count_,
        nav_dvlgs2_xv1_, nav_dvlgs2_xv2_, nav_dvlgs2_xv3_, nav_dvlgs2_alt_,
        nav_dvlws2_xv1_, nav_dvlws2_xv2_, nav_dvlws2_xv3_,
        nav_turret_hdg_, nav_turret_roll_, nav_turret_pitch_,
        nav_vtg1_course_, nav_vtg1_speed_, nav_vtg2_course_, nav_vtg2_speed_,
        nav_logbook_id_,
        bth_ts_, bth_sonar_ts_, bth_ping_, bth_period_s_,
        bth_sv_, bth_freq_hz_, bth_range_,
        bth_tx_power_, bth_tx_pw_, bth_tx_bw_vert_, bth_tx_bw_horiz_,
        bth_tx_steer_v_, bth_tx_steer_h_,
        bth_rx_bw_, bth_rx_srate_, bth_rx_gain_, bth_rx_spread_,
        bth_rx_absorb_, bth_rx_tilt_,
        bth_proj_z_, bth_proj_y_, bth_proj_x_,
        bth_gate_min_, bth_gate_max_, bth_gate_slope_,
        bth_n_points_,
        bth_angles_, bth_depths_, bth_intensity_, bth_quality_,
        sth_ts_, sth_depth_, sth_pitch_, sth_roll_,
        sth_fpgatemp_, sth_48v_volts_, sth_48v_amps_,
        tpx_ts_, tpx_ping_, tpx_sv_, tpx_range_, tpx_n_smp_,
        tpx_port_mag_, tpx_stbd_mag_,
        aid_ts_, aid_ping_, aid_sv_, aid_range_, aid_n_bins_, aid_image_,
        sen_laptop_ts_, sen_sensor_ts_, sen_alt_m_,
        sen_sv_ms_, sen_pres_dbar_, sen_temp_c_, sen_cond_
    };
    for (hid_t d : dsets)
        if (d >= 0) H5Dclose(d);

    H5Fclose(file_);
    file_ = H5I_INVALID_HID;
    std::printf("[hdf5] closed\n");
}

bool HDF5Writer::is_open() const
{
    std::lock_guard<std::mutex> lk(mtx_);
    return file_ >= 0;
}
