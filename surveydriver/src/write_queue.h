#pragma once
#include "stdbin_parser.h"
#include "bth0_parser.h"
#include "sth0_parser.h"
#include "truepix_assembler.h"
#include "acoustic_assembler.h"
#include "mqtt_sensor_receiver.h"

#include <atomic>
#include <condition_variable>
#include <mutex>
#include <queue>
#include <string>
#include <variant>
#include <vector>

// ── Parsed-frame tasks (HDF5 writes) ─────────────────────────────────────────
struct WqNav      { StdbinFrame      frame; double rx_time; };
struct WqBathy    { Bth0Frame        frame; };
struct WqSth0     { Sth0Frame        frame; };
struct WqTruePix  { TpxPing          ping;  };
struct WqAcoustic { AidPing          ping;  };
struct WqSensors  { MqttSensorFrame  frame; };

// ── Raw-bytes task (raw file writes) ─────────────────────────────────────────
struct WqRaw {
    double               rx_time;
    uint16_t             port;
    bool                 is_wc;   // true → write to WCD0 file
    std::vector<uint8_t> bytes;
};

// ── Control tasks (mirror RecMessage / RecCmd) ────────────────────────────────
struct WqStart      { std::string base_path; };
struct WqSplit      { std::string base_path; };
struct WqStop       {};
struct WqPause      {};
struct WqResume     {};
struct WqSetLever   { float x, y, z; };
struct WqNewDtm     { std::string path; };
struct WqAppendDtm  { std::string path; };
struct WqPauseDtm   {};
struct WqResumeDtm  {};

using WriteTask = std::variant<
    WqNav, WqBathy, WqSth0, WqTruePix, WqAcoustic, WqSensors,
    WqRaw,
    WqStart, WqSplit, WqStop, WqPause, WqResume,
    WqSetLever, WqNewDtm, WqAppendDtm, WqPauseDtm, WqResumeDtm
>;

// ── Thread-safe FIFO ──────────────────────────────────────────────────────────
class WriteQueue {
public:
    void push(WriteTask t) {
        { std::lock_guard<std::mutex> lk(mtx_); q_.push(std::move(t)); }
        cv_.notify_one();
    }

    // Blocks until a task is available or stop() is called.
    // Returns false only when stopped AND queue is empty.
    bool pop(WriteTask& out) {
        std::unique_lock<std::mutex> lk(mtx_);
        cv_.wait(lk, [this]{ return !q_.empty() || stopped_.load(); });
        if (q_.empty()) return false;
        out = std::move(q_.front());
        q_.pop();
        return true;
    }

    void stop() {
        stopped_.store(true);
        cv_.notify_all();
    }

    size_t size() const {
        std::lock_guard<std::mutex> lk(mtx_);
        return q_.size();
    }

private:
    mutable std::mutex      mtx_;
    std::condition_variable cv_;
    std::queue<WriteTask>   q_;
    std::atomic<bool>       stopped_{false};
};
