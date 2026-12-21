#define NOMINMAX
#define _USE_MATH_DEFINES

#include "mqtt_sensor_receiver.h"

#ifdef _WIN32
#  include <winsock2.h>
#  include <ws2tcpip.h>
#  pragma comment(lib, "ws2_32.lib")
   typedef int socklen_t;
#  define sock_close closesocket
#  define SOCK_INVALID INVALID_SOCKET
#else
#  include <sys/socket.h>
#  include <netinet/in.h>
#  include <netdb.h>
#  include <unistd.h>
#  define sock_close  close
#  define SOCK_INVALID (-1)
   typedef int SOCKET;
#endif

#include <cassert>
#include <chrono>
#include <cstdio>
#include <cstring>
#include <limits>
#include <string>
#include <thread>
#include <vector>

// ── MQTT topic → field mapping ────────────────────────────────────────────────
static const char* kTopics[] = {
    "pa200/range",
    "miniSVS/soundSpeed",
    "miniSVS/pressure",
    "miniCT/temperature",
    "miniCT/conductivity",
};
static constexpr int kNumTopics = 5;
static constexpr int kKeepalive = 60;  // seconds

// ── Utility: encode MQTT remaining length (variable-length encoding) ──────────
static int encode_remlen(uint8_t* buf, uint32_t len)
{
    int i = 0;
    do {
        buf[i] = (uint8_t)(len & 0x7Fu);
        len >>= 7;
        if (len) buf[i] |= 0x80u;
        ++i;
    } while (len && i < 4);
    return i;
}

// ── Write 2-byte big-endian length + string ───────────────────────────────────
static void push_str(std::vector<uint8_t>& v, const char* s)
{
    uint16_t len = (uint16_t)std::strlen(s);
    v.push_back((uint8_t)(len >> 8));
    v.push_back((uint8_t)(len & 0xFF));
    v.insert(v.end(), s, s + len);
}

// ── TCP helpers ───────────────────────────────────────────────────────────────
static double wall_time()
{
    using namespace std::chrono;
    return duration<double>(system_clock::now().time_since_epoch()).count();
}

static bool sock_send_all(int sock, const uint8_t* buf, int n)
{
    int sent = 0;
    while (sent < n) {
        int r = (int)send(sock, reinterpret_cast<const char*>(buf + sent), n - sent, 0);
        if (r <= 0) return false;
        sent += r;
    }
    return true;
}

// ── Constructor ───────────────────────────────────────────────────────────────
MqttSensorReceiver::MqttSensorReceiver(std::string host, int port)
    : host_(std::move(host)), port_(port)
{
    const float kNaN = std::numeric_limits<float>::quiet_NaN();
    state_ = { 0.0, std::numeric_limits<double>::quiet_NaN(),
               kNaN, kNaN, kNaN, kNaN, kNaN };

#ifdef _WIN32
    WSADATA wsa;
    WSAStartup(MAKEWORD(2, 2), &wsa);
#endif
}

// ── Public API ────────────────────────────────────────────────────────────────
void MqttSensorReceiver::start(std::function<void(const MqttSensorFrame&)> cb)
{
    if (running_.load()) return;
    running_.store(true);
    thread_ = std::thread(&MqttSensorReceiver::run, this, std::move(cb));
}

void MqttSensorReceiver::stop()
{
    running_.store(false);
    if (thread_.joinable()) thread_.join();
}

// ── Main thread ───────────────────────────────────────────────────────────────
void MqttSensorReceiver::run(std::function<void(const MqttSensorFrame&)> cb)
{
    std::printf("[mqtt] receiver thread started (%s:%d)\n", host_.c_str(), port_);

    while (running_.load()) {
        int sock = tcp_connect();
        if (sock == -1) {
            std::printf("[mqtt] connection failed, retrying in 5s\n");
            for (int i = 0; i < 50 && running_.load(); ++i)
                std::this_thread::sleep_for(std::chrono::milliseconds(100));
            continue;
        }

        if (!mqtt_connect(sock)) {
            std::printf("[mqtt] CONNECT failed\n");
            sock_close(sock);
            std::this_thread::sleep_for(std::chrono::seconds(5));
            continue;
        }

        if (!mqtt_subscribe(sock)) {
            std::printf("[mqtt] SUBSCRIBE failed\n");
            sock_close(sock);
            std::this_thread::sleep_for(std::chrono::seconds(5));
            continue;
        }

        std::printf("[mqtt] connected and subscribed\n");
        recv_loop(sock, cb);
        sock_close(sock);
        std::printf("[mqtt] disconnected\n");

        if (running_.load())
            std::this_thread::sleep_for(std::chrono::seconds(3));
    }

    std::printf("[mqtt] receiver thread stopped\n");
}

// ── TCP connect ───────────────────────────────────────────────────────────────
int MqttSensorReceiver::tcp_connect()
{
    struct addrinfo hints{}, *res = nullptr;
    hints.ai_family   = AF_INET;
    hints.ai_socktype = SOCK_STREAM;
    char port_str[8];
    std::snprintf(port_str, sizeof(port_str), "%d", port_);

    if (getaddrinfo(host_.c_str(), port_str, &hints, &res) != 0 || !res)
        return -1;

    SOCKET s = socket(res->ai_family, res->ai_socktype, res->ai_protocol);
    if (s == INVALID_SOCKET) { freeaddrinfo(res); return -1; }

    // 3-second connect timeout via select
#ifdef _WIN32
    u_long nb = 1;
    ioctlsocket(s, FIONBIO, &nb);
    connect(s, res->ai_addr, (int)res->ai_addrlen);
    fd_set wset; FD_ZERO(&wset); FD_SET(s, &wset);
    timeval tv{3, 0};
    int ok = select(0, nullptr, &wset, nullptr, &tv);
    nb = 0; ioctlsocket(s, FIONBIO, &nb);
#else
    int flags = fcntl(s, F_GETFL, 0);
    fcntl(s, F_SETFL, flags | O_NONBLOCK);
    connect(s, res->ai_addr, res->ai_addrlen);
    fd_set wset; FD_ZERO(&wset); FD_SET(s, &wset);
    timeval tv{3, 0};
    int ok = select(s + 1, nullptr, &wset, nullptr, &tv);
    fcntl(s, F_SETFL, flags);
#endif
    freeaddrinfo(res);
    if (ok <= 0) { sock_close(s); return -1; }

    // 5-second recv timeout for blocking reads
#ifdef _WIN32
    DWORD rtv = 5000;
    setsockopt(s, SOL_SOCKET, SO_RCVTIMEO, (const char*)&rtv, sizeof(rtv));
#else
    timeval rtv{5, 0};
    setsockopt(s, SOL_SOCKET, SO_RCVTIMEO, &rtv, sizeof(rtv));
#endif

    return (int)s;
}

// ── MQTT CONNECT ──────────────────────────────────────────────────────────────
bool MqttSensorReceiver::mqtt_connect(int sock)
{
    // Build CONNECT payload
    std::vector<uint8_t> vh = {
        0x00, 0x04, 'M', 'Q', 'T', 'T',  // protocol name
        0x04,                              // protocol level (3.1.1)
        0x02,                              // connect flags: clean session
        (uint8_t)(kKeepalive >> 8),
        (uint8_t)(kKeepalive & 0xFF),
    };
    std::vector<uint8_t> pl;
    push_str(pl, "surveydriver");  // client id

    uint32_t remlen = (uint32_t)(vh.size() + pl.size());
    uint8_t  rl[4];
    int      rl_n = encode_remlen(rl, remlen);

    std::vector<uint8_t> pkt;
    pkt.push_back(0x10);  // CONNECT fixed header
    pkt.insert(pkt.end(), rl, rl + rl_n);
    pkt.insert(pkt.end(), vh.begin(), vh.end());
    pkt.insert(pkt.end(), pl.begin(), pl.end());

    if (!sock_send_all(sock, pkt.data(), (int)pkt.size())) return false;

    // Wait for CONNACK (4 bytes)
    uint8_t ack[4];
    int n = recv(sock, (char*)ack, 4, 0);
    if (n != 4) return false;
    if (ack[0] != 0x20 || ack[1] != 0x02) return false;
    if (ack[3] != 0x00) {
        std::fprintf(stderr, "[mqtt] CONNACK error code %u\n", ack[3]);
        return false;
    }
    return true;
}

// ── MQTT SUBSCRIBE ────────────────────────────────────────────────────────────
bool MqttSensorReceiver::mqtt_subscribe(int sock)
{
    std::vector<uint8_t> pl;
    pl.push_back(0x00); pl.push_back(0x01);  // packet id = 1
    for (int i = 0; i < kNumTopics; ++i) {
        push_str(pl, kTopics[i]);
        pl.push_back(0x00);  // QoS 0
    }

    uint8_t rl[4];
    int rl_n = encode_remlen(rl, (uint32_t)pl.size());

    std::vector<uint8_t> pkt;
    pkt.push_back(0x82);  // SUBSCRIBE
    pkt.insert(pkt.end(), rl, rl + rl_n);
    pkt.insert(pkt.end(), pl.begin(), pl.end());

    if (!sock_send_all(sock, pkt.data(), (int)pkt.size())) return false;

    // Wait for SUBACK
    uint8_t buf[32];
    int n = recv(sock, (char*)buf, sizeof(buf), 0);
    if (n < 4) return false;
    if (buf[0] != 0x90) return false;
    return true;
}

// ── PINGREQ ───────────────────────────────────────────────────────────────────
void MqttSensorReceiver::mqtt_pingreq(int sock)
{
    const uint8_t ping[2] = {0xC0, 0x00};
    sock_send_all(sock, ping, 2);
}

// ── Receive loop ──────────────────────────────────────────────────────────────
bool MqttSensorReceiver::recv_loop(int sock, std::function<void(const MqttSensorFrame&)>& cb)
{
    std::vector<uint8_t> buf;
    buf.reserve(1024);

    auto last_ping = std::chrono::steady_clock::now();

    while (running_.load()) {
        // PINGREQ every 30 seconds
        auto now = std::chrono::steady_clock::now();
        if (std::chrono::duration_cast<std::chrono::seconds>(now - last_ping).count() >= 30) {
            mqtt_pingreq(sock);
            last_ping = now;
        }

        // Read fixed header byte
        uint8_t hdr;
        int n = recv(sock, (char*)&hdr, 1, 0);
        if (n <= 0) {
#ifdef _WIN32
            if (WSAGetLastError() == WSAETIMEDOUT) continue;  // no data yet, loop
#else
            if (errno == EAGAIN || errno == EWOULDBLOCK) continue;
#endif
            return false;  // real disconnect
        }

        // Read remaining length (variable, 1-4 bytes)
        uint32_t remlen = 0;
        for (int i = 0; i < 4; ++i) {
            uint8_t b;
            if (recv(sock, (char*)&b, 1, 0) <= 0) return false;
            remlen |= (uint32_t)(b & 0x7Fu) << (7 * i);
            if (!(b & 0x80u)) break;
        }

        // Read payload
        buf.resize(remlen);
        uint32_t received = 0;
        while (received < remlen) {
            int r = recv(sock, (char*)buf.data() + received,
                         (int)(remlen - received), 0);
            if (r <= 0) return false;
            received += (uint32_t)r;
        }

        handle_packet(hdr, buf.data(), remlen, cb);
    }
    return true;
}

// ── Handle one MQTT packet ────────────────────────────────────────────────────
void MqttSensorReceiver::handle_packet(uint8_t type_flags,
                                        const uint8_t* payload, uint32_t plen,
                                        std::function<void(const MqttSensorFrame&)>& cb)
{
    uint8_t ptype = (type_flags >> 4) & 0x0F;

    if (ptype == 3) {
        // PUBLISH: topic length (2 bytes BE) + topic + [packet id if QoS>0] + message
        if (plen < 2) return;
        uint16_t topic_len = (uint16_t)((payload[0] << 8) | payload[1]);
        if (plen < (uint32_t)(2 + topic_len)) return;

        std::string topic((const char*)payload + 2, topic_len);

        uint32_t msg_offset = 2 + topic_len;
        uint8_t  qos = (type_flags >> 1) & 0x03;
        if (qos > 0) msg_offset += 2;  // skip packet identifier
        if (msg_offset >= plen) return;

        std::string msg((const char*)payload + msg_offset, plen - msg_offset);

        // Parse payload: "value [sensor_ts [qos]]"
        float  value      = std::numeric_limits<float>::quiet_NaN();
        double sensor_ts  = std::numeric_limits<double>::quiet_NaN();
        try {
            size_t pos = 0;
            value = std::stof(msg, &pos);
            // optional sensor timestamp
            while (pos < msg.size() && msg[pos] == ' ') ++pos;
            if (pos < msg.size())
                sensor_ts = std::stod(msg.substr(pos));
        } catch (...) {}

        // Update state sample-and-hold
        state_.laptop_time  = wall_time();
        state_.sensor_time  = sensor_ts;
        if      (topic == "pa200/range")          state_.altimeter_m    = value;
        else if (topic == "miniSVS/soundSpeed")   state_.sound_vel_ms   = value;
        else if (topic == "miniSVS/pressure")     state_.pressure_dbar  = value;
        else if (topic == "miniCT/temperature")   state_.temperature_c  = value;
        else if (topic == "miniCT/conductivity")  state_.conductivity   = value;

        cb(state_);
        return;
    }

    if (ptype == 13) {
        // PINGRESP — nothing to do
        return;
    }
}
