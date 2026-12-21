#pragma once
#include <cstdint>
#include <cstring>

// Parsed fields from a R2Sonic STH0 (Head Status) packet.
// STH0 is sent at ~1 Hz from the sonar head. Useful fields:
//   sensor_pdepth_cal_m — calibrated pressure depth
//   sensor_pitch_rad / sensor_roll_rad — MRU attitude
//   adc_48v_volts / adc_48v_amps — power-supply health
struct Sth0Frame {
    double   rx_time;

    // SENa: sensor data forwarded from SIM
    bool     has_sensor;
    uint32_t gps_time_sec;
    uint32_t gps_time_nsec;
    float    sensor_pitch_rad;
    float    sensor_roll_rad;
    float    sensor_heave_m;
    float    sensor_heading_rad;    // typically 0 (not implemented in R2Sonic)
    float    sensor_velocity_ms;    // sound velocity
    float    sensor_pdepth_uncal_m;
    float    sensor_pdepth_cal_m;
    float    sensor_fpga_temp_c;

    // ADC3: power-supply voltages / currents
    bool     has_adc;
    float    adc_48v_volts;
    float    adc_48v_amps;
    float    adc_tx_volts;

    // OPT1: option bits
    bool     has_options;
    uint32_t options;   // bit 0=truepix, 1=snippets, 2=depth_rating, 3=forward_looking,
                        // 4:5=water_column, 6:7=high_res, 8:9=wc_rx_chan, 10:11=lowfreq

    // SER3: head serial number (12 char ASCII, null-terminated)
    char     serial_number[13];
};

// Returns true when outer magic 'STH0' matches and at least one section parsed.
bool sth0_parse(const uint8_t* buf, size_t len, Sth0Frame& out);
