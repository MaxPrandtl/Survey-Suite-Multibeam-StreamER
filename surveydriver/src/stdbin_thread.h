#pragma once
#include "stdbin_parser.h"
#include <atomic>
#include <functional>
#include <mutex>
#include <thread>

// Binds a UDP socket to udp_port (all interfaces) and receives STDBIN V3
// datagrams from the Phins C3.  Each successfully parsed frame is:
//   1. stored in latest_ (mutex-protected, for polling)
//   2. forwarded to the callback passed to start()
//
// Usage:
//   StdbinThread t;
//   t.start(1886, [](const StdbinFrame& f){ ... });
//   // later:
//   t.stop();

class StdbinThread {
public:
    StdbinThread() = default;
    ~StdbinThread() { stop(); }

    // Start the receive loop.  Both callbacks are called from the receive thread.
    // raw_cb (optional) receives every UDP datagram byte-for-byte before parsing:
    //   raw_cb(rx_time, src_port, payload_ptr, payload_len)
    // This matches the RawWriter interface so the caller can dump to a raw file.
    void start(uint16_t udp_port,
               std::function<void(const StdbinFrame&)> callback,
               std::function<void(double, uint16_t, const uint8_t*, uint16_t)> raw_cb = nullptr);

    // Signal the loop to exit and join the thread.
    void stop();

    // Thread-safe copy of the most recently parsed frame.
    // Returns false if no frame has been received yet.
    bool latest(StdbinFrame& out) const;

    uint64_t packets_received() const { return rx_count_.load(); }
    uint64_t packets_ok()       const { return ok_count_.load(); }
    uint64_t packets_bad()      const { return bad_count_.load(); }

private:
    void run(uint16_t port,
             std::function<void(const StdbinFrame&)> cb,
             std::function<void(double, uint16_t, const uint8_t*, uint16_t)> raw_cb);

    std::thread              thread_;
    std::atomic<bool>        running_{false};

    mutable std::mutex       mtx_;
    StdbinFrame              latest_;
    bool                     has_frame_{false};

    std::atomic<uint64_t>    rx_count_{0};
    std::atomic<uint64_t>    ok_count_{0};
    std::atomic<uint64_t>    bad_count_{0};
};
