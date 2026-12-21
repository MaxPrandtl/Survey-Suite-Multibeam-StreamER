#pragma once
#include <atomic>
#include <cstdint>
#include <functional>
#include <string>
#include <thread>

// Recording command codes (1 byte, ASCII-mnemonic)
enum class RecCmd : uint8_t {
    START        = 'S',   // payload: base path (no extension)
    SPLIT        = 'Q',   // payload: NEW base path — roll raw/h5/wc, keep DTM & threads
    PAUSE        = 'P',   // no payload
    RESUME       = 'R',   // no payload
    STOP         = 'T',   // no payload
    SET_LEVER    = 'L',   // payload: 3 × little-endian float32 (x_m, y_m, z_m)
    NEW_DTM      = 'N',   // payload: path to grid.bin (reset grid, write there)
    APPEND_DTM   = 'A',   // payload: path to grid.bin (load existing, continue)
    PAUSE_DTM    = 'X',   // no payload — stop accumulating, keep grid in memory
    RESUME_DTM   = 'Y',   // no payload — restart accumulating
};

struct RecMessage {
    RecCmd      cmd;
    std::string base_path;           // START
    float       lever_x_m = 0.f;    // SET_LEVER
    float       lever_y_m = 0.f;
    float       lever_z_m = 0.f;
    std::string dtm_path;            // NEW_DTM, APPEND_DTM
};

// UDP listener on localhost:port for recording control commands.
//
// Python sends:
//   START  →  b'S' + path_bytes  (null-terminated or length-prefixed)
//   PAUSE  →  b'P'
//   RESUME →  b'R'
//   STOP   →  b'T'
//
// The callback is invoked from the receive thread.
class ControlChannel {
public:
    explicit ControlChannel(uint16_t port = 9880);
    ~ControlChannel() { stop(); }

    void start(std::function<void(const RecMessage&)> cb);
    void stop();

    bool is_running() const { return running_.load(); }

private:
    void run(std::function<void(const RecMessage&)> cb);

    uint16_t           port_;
    std::thread        thread_;
    std::atomic<bool>  running_{false};
};
