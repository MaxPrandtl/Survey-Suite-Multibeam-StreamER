#pragma once
#include <atomic>
#include <cmath>
#include <cstdint>
#include <functional>
#include <string>
#include <thread>
#include <vector>

// One sensor sample.  Both timestamps stored for post-processing alignment:
//   laptop_time  — wall clock at the moment the MQTT message arrived in surveydriver
//                  (same reference as BTH0 / STDBIN rx_time → direct sync)
//   sensor_time  — timestamp field from the MQTT payload "value sensor_ts qos"
//                  (drone clock; may have drift vs laptop but records exact measurement time)
//
// NaN = sensor not yet received.
struct MqttSensorFrame {
    double   laptop_time;     // Unix seconds, laptop clock
    double   sensor_time;     // Unix seconds, drone clock (NaN if payload has no ts field)
    float    altimeter_m;     // pa200/range
    float    sound_vel_ms;    // miniSVS/soundSpeed
    float    pressure_dbar;   // miniSVS/pressure
    float    temperature_c;   // miniCT/temperature
    float    conductivity;    // miniCT/conductivity
};

// Minimal MQTT v3.1.1 subscribe-only client built on WinSock2.
// No SSL, no QoS > 0 publish, no persistent session.
// Reconnects automatically on disconnect.
//
// Usage:
//   MqttSensorReceiver rx("192.168.x.x", 1883);
//   rx.start([](const MqttSensorFrame& f){ /* log f */ });
//   // ... later ...
//   rx.stop();
class MqttSensorReceiver {
public:
    explicit MqttSensorReceiver(std::string broker_host = "localhost",
                                int         broker_port = 1883);
    ~MqttSensorReceiver() { stop(); }

    void start(std::function<void(const MqttSensorFrame&)> cb);
    void stop();

    bool is_running() const { return running_.load(); }

private:
    void run(std::function<void(const MqttSensorFrame&)> cb);

    // TCP helpers
    int  tcp_connect();
    bool mqtt_connect(int sock);
    bool mqtt_subscribe(int sock);
    void mqtt_pingreq(int sock);
    // Returns false on disconnect/error
    bool recv_loop(int sock, std::function<void(const MqttSensorFrame&)>& cb);
    // Parse one complete MQTT packet from buf[0..len-1]
    void handle_packet(uint8_t type_flags, const uint8_t* payload, uint32_t plen,
                       std::function<void(const MqttSensorFrame&)>& cb);

    std::string       host_;
    int               port_;
    std::thread       thread_;
    std::atomic<bool> running_{false};

    // Sample-and-hold: updated on each PUBLISH, sent to callback
    MqttSensorFrame   state_{};
};
