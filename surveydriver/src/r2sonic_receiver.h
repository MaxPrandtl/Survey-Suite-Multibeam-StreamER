#pragma once
#include "bth0_parser.h"
#include "sth0_parser.h"
#include "truepix_assembler.h"
#include "acoustic_assembler.h"
#include <atomic>
#include <cstdint>
#include <functional>
#include <memory>
#include <mutex>
#include <thread>

// R2Sonic packet magic words (big-endian 4-byte ASCII)
static constexpr uint32_t R2S_BTH0 = 0x42544830u; // 'BTH0'
static constexpr uint32_t R2S_TPX0 = 0x54505830u; // 'TPX0'
static constexpr uint32_t R2S_STH0 = 0x53544830u; // 'STH0'
static constexpr uint32_t R2S_AID0 = 0x41494430u; // 'AID0'
static constexpr uint32_t R2S_SNI0 = 0x534E4930u; // 'SNI0'
static constexpr uint32_t R2S_WCD0 = 0x57434430u; // 'WCD0'

// Callback type for raw UDP packet writing.
// Signature: (rx_time_unix, udp_port, payload_ptr, payload_len)
using RawWriteFn = std::function<void(double, uint16_t, const uint8_t*, uint16_t)>;

// R2Sonic UDP port layout (BasePort = gui.Baseport from SonicControl, default 4000):
//
//   BasePort + 0 = 4000  → BTH0  (Bathy)          ← start()
//   BasePort + 1 = 4001  → TPX0  (TruePix)         ← start_tpx()
//   BasePort + 2 = 4002  → STH0  (Head Status)     ← start_sth()
//   BasePort + 3 = 4003  → AID0  (Acoustic Image)  ← start_aid()
//   BasePort + 5 = 4005  → WCD0  (Water Column)    ← start_wcd()
//   BasePort + 6 = 4006  → SNI0  (Snippets)        ← start_sni()
//
// Each start_*() opens its own socket on its own port in a dedicated thread.
// raw_fn is optional (nullptr = skip). Use lambdas capturing the live RawWriter*
// so recording start/stop is reflected without restarting the receivers.

class R2SonicReceiver {
public:
    R2SonicReceiver() = default;
    ~R2SonicReceiver() { stop(); }

    // ── per-port start methods ────────────────────────────────────────────────

    // BTH0 (BasePort+0, default 4000)
    void start(uint16_t bthy_port,
               std::function<void(const Bth0Frame&)> bth0_cb,
               RawWriteFn raw_fn = nullptr);

    // TPX0 (BasePort+1, default 4001): fragmented, uses TruePixAssembler
    void start_tpx(uint16_t tpx_port,
                   std::function<void(const TpxPing&)> tpx_cb,
                   RawWriteFn raw_fn = nullptr);

    // STH0 (BasePort+2, default 4002): ~1 Hz head status
    void start_sth(uint16_t sth_port,
                   std::function<void(const Sth0Frame&)> sth_cb,
                   RawWriteFn raw_fn = nullptr);

    // AID0 (BasePort+3, default 4003): fragmented, uses AcousticAssembler
    void start_aid(uint16_t aid_port,
                   std::function<void(const AidPing&)> aid_cb,
                   RawWriteFn raw_fn = nullptr);

    // WCD0 (BasePort+5, default 4005): raw-only capture
    void start_wcd(uint16_t wcd_port, RawWriteFn raw_wc_fn = nullptr);

    // SNI0 (BasePort+6, default 4006): raw-only capture (no parsing)
    void start_sni(uint16_t sni_port, RawWriteFn raw_fn = nullptr);

    // Stop all receiver threads (blocks until joined)
    void stop();

    // Retrieve latest parsed BTH0 frame (thread-safe)
    bool latest(Bth0Frame& out) const;

    // ── counters ─────────────────────────────────────────────────────────────
    uint64_t packets_received() const { return rx_count_.load(); }
    uint64_t bth0_ok()          const { return bth0_ok_.load();  }
    uint64_t bth0_bad()         const { return bth0_bad_.load(); }
    uint64_t wcd0_count()       const { return wcd0_.load();     }
    uint64_t other_count()      const { return other_.load();    }

private:
    // ── thread functions ──────────────────────────────────────────────────────
    void run_bthy(uint16_t port,
                  std::function<void(const Bth0Frame&)> cb, RawWriteFn raw);
    void run_tpx (uint16_t port,
                  std::function<void(const TpxPing&)> cb, RawWriteFn raw);
    void run_sth (uint16_t port,
                  std::function<void(const Sth0Frame&)> cb, RawWriteFn raw);
    void run_aid (uint16_t port,
                  std::function<void(const AidPing&)> cb, RawWriteFn raw);
    void run_wcd (uint16_t port, RawWriteFn raw);
    void run_sni (uint16_t port, RawWriteFn raw);

    std::thread  thread_;       // BTH0
    std::thread  tpx_thread_;
    std::thread  sth_thread_;
    std::thread  aid_thread_;
    std::thread  wcd_thread_;
    std::thread  sni_thread_;

    std::atomic<bool> running_{false};

    mutable std::mutex mtx_;
    Bth0Frame     latest_;
    bool          has_frame_{false};

    std::atomic<uint64_t> rx_count_{0};
    std::atomic<uint64_t> bth0_ok_{0};
    std::atomic<uint64_t> bth0_bad_{0};
    std::atomic<uint64_t> wcd0_{0};
    std::atomic<uint64_t> other_{0};
};
