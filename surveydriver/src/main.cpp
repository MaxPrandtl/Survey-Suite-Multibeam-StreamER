#include "stdbin_thread.h"
#include "nav_ipc_server.h"
#include "r2sonic_receiver.h"
#include "bathy_ipc_server.h"
#include "truepix_ipc_server.h"
#include "acoustic_ipc_server.h"
#include "raw_writer.h"
#include "hdf5_writer.h"
#include "control_channel.h"
#include "dtm_accumulator.h"
#include "mqtt_sensor_receiver.h"
#include "write_queue.h"

#include <filesystem>

#ifdef _WIN32
#  include <winsock2.h>
#  include <ws2tcpip.h>
#endif

#include <atomic>
#include <chrono>
#include <cstdio>
#include <cstdlib>
#include <csignal>
#include <mutex>
#include <string>
#include <thread>
#include <type_traits>

static std::atomic<bool>     g_stop{false};
static void on_signal(int) { g_stop.store(true); }

// ── Writer queue: sole owner of HDF5 + raw files ──────────────────────────────
// Receive threads push frames here (<1 µs, no disk I/O).
// A dedicated writer thread drains the queue and does all file I/O.
static WriteQueue g_wq;

// Exposed so the stats loop can read raw file size without touching the files.
static std::atomic<uint64_t> g_raw_bytes_written{0};

// ── Dedicated water-column sink ───────────────────────────────────────────────
// WCD0 (~70 MB/s when enabled from R2Sonic Control) is written STRAIGHT from its
// receive thread to its own file, completely outside the shared write queue, so
// it can never stall or OOM the nav/bathymetry/HDF5 writer.  Best-effort: if the
// disk can't keep up the OS drops WC datagrams at the socket — nothing else is
// affected.  File lifecycle (open/close) follows the same START/STOP/PAUSE as the
// other files, driven by the writer thread; the 70 MB/s writes happen here.
struct WcSink {
    std::mutex             mtx;
    RawWriter*             file = nullptr;   // owned; opened on START, closed on STOP
    std::atomic<bool>      paused{false};
    std::atomic<uint64_t>  bytes{0};

    void start(const std::string& base_path) {
        std::lock_guard<std::mutex> lk(mtx);
        if (file) { delete file; file = nullptr; }
        paused.store(false);
        bytes.store(0);
        RawWriter* f = new RawWriter();
        if (f->open(base_path + "_wc.raw")) {
            file = f;
            std::printf("[wc] water-column capture → %s_wc.raw\n", base_path.c_str());
        } else {
            delete f;
            std::fprintf(stderr, "[wc] failed to open %s_wc.raw\n", base_path.c_str());
        }
    }
    void stop() {
        std::lock_guard<std::mutex> lk(mtx);
        if (file) { delete file; file = nullptr; }   // RawWriter dtor flushes+closes
        paused.store(false);
    }
    void setPaused(bool p) { paused.store(p); }
    // Called ONLY from the WCD receive thread, up to ~70 MB/s.
    void write(double rt, uint16_t port, const uint8_t* b, uint16_t n) {
        if (paused.load(std::memory_order_relaxed)) return;
        std::lock_guard<std::mutex> lk(mtx);
        if (!file) return;                            // not recording → silently skip
        file->write(rt, port, b, n);
        bytes.store(file->bytes_written(), std::memory_order_relaxed);
    }
};
static WcSink g_wc;

// ── Writer thread ─────────────────────────────────────────────────────────────
static void writer_thread_fn(DtmAccumulator* dtm_acc)
{
    RawWriter*  raw_main = nullptr;
    HDF5Writer* hdf5     = nullptr;
    bool        paused   = false;

    WriteTask task;
    while (g_wq.pop(task)) {
        std::visit([&](auto&& t) {
            using T = std::decay_t<decltype(t)>;

            if constexpr (std::is_same_v<T, WqNav>) {
                if (!paused && hdf5) hdf5->append_nav(t.frame, t.rx_time);
            }
            else if constexpr (std::is_same_v<T, WqBathy>) {
                if (!paused && hdf5) hdf5->append_bathy(t.frame);
            }
            else if constexpr (std::is_same_v<T, WqSth0>) {
                if (!paused && hdf5) hdf5->append_sth0(t.frame);
            }
            else if constexpr (std::is_same_v<T, WqTruePix>) {
                if (!paused && hdf5) hdf5->append_truepix(t.ping);
            }
            else if constexpr (std::is_same_v<T, WqAcoustic>) {
                if (!paused && hdf5) hdf5->append_acoustic(t.ping);
            }
            else if constexpr (std::is_same_v<T, WqSensors>) {
                if (!paused) {
                    if (hdf5) hdf5->append_sensors(t.frame);
                    if (raw_main) {
                        // Compact raw layout for MQTT sensor frames
#pragma pack(push, 1)
                        struct RawMqtt {
                            double laptop_time, sensor_time;
                            float  alt, sv, pres, temp, cond;
                        } rm;
#pragma pack(pop)
                        const MqttSensorFrame& f = t.frame;
                        rm.laptop_time = f.laptop_time;
                        rm.sensor_time = f.sensor_time;
                        rm.alt  = f.altimeter_m;
                        rm.sv   = f.sound_vel_ms;
                        rm.pres = f.pressure_dbar;
                        rm.temp = f.temperature_c;
                        rm.cond = f.conductivity;
                        // Port 9882 is the synthetic tag for MQTT frames in the raw file
                        raw_main->write(f.laptop_time, 9882,
                                        reinterpret_cast<const uint8_t*>(&rm), sizeof(rm));
                        g_raw_bytes_written.store(raw_main->bytes_written());
                    }
                }
            }
            else if constexpr (std::is_same_v<T, WqRaw>) {
                // Water column no longer flows through this queue (it has its own
                // dedicated sink); is_wc should always be false here.
                if (!paused && !t.is_wc && raw_main) {
                    raw_main->write(t.rx_time, t.port, t.bytes.data(), (uint16_t)t.bytes.size());
                    g_raw_bytes_written.store(raw_main->bytes_written());
                }
            }
            else if constexpr (std::is_same_v<T, WqStart>) {
                if (raw_main) { delete raw_main; raw_main = nullptr; }
                if (hdf5)     { delete hdf5;      hdf5     = nullptr; }
                paused = false;
                g_raw_bytes_written.store(0);
                if (dtm_acc) dtm_acc->reset();

                raw_main = new RawWriter();
                if (!raw_main->open(t.base_path + ".raw")) {
                    delete raw_main; raw_main = nullptr;
                    std::fprintf(stderr, "[rec] failed to open raw file\n");
                    return;
                }
                hdf5 = new HDF5Writer();
                if (!hdf5->open(t.base_path + ".h5")) {
                    delete hdf5; hdf5 = nullptr;
                    std::fprintf(stderr, "[rec] failed to open HDF5 file\n");
                }
                g_wc.start(t.base_path);   // dedicated WC file (own thread writes to it)
                std::printf("[rec] recording started → %s\n", t.base_path.c_str());
            }
            else if constexpr (std::is_same_v<T, WqSplit>) {
                // Roll to a new part: close current raw/h5/wc and reopen at the new
                // base path. Does NOT touch the DTM accumulator or the paused state,
                // so the live map keeps building across parts.
                if (raw_main) { delete raw_main; raw_main = nullptr; }
                if (hdf5)     { delete hdf5;      hdf5     = nullptr; }
                g_raw_bytes_written.store(0);

                raw_main = new RawWriter();
                if (!raw_main->open(t.base_path + ".raw")) {
                    delete raw_main; raw_main = nullptr;
                    std::fprintf(stderr, "[rec] split: failed to open raw file\n");
                    return;
                }
                hdf5 = new HDF5Writer();
                if (!hdf5->open(t.base_path + ".h5")) {
                    delete hdf5; hdf5 = nullptr;
                    std::fprintf(stderr, "[rec] split: failed to open HDF5 file\n");
                }
                g_wc.start(t.base_path);
                std::printf("[rec] split → %s\n", t.base_path.c_str());
            }
            else if constexpr (std::is_same_v<T, WqStop>) {
                if (raw_main) { delete raw_main; raw_main = nullptr; }
                if (hdf5)     { delete hdf5;      hdf5     = nullptr; }
                g_wc.stop();
                paused = false;
                g_raw_bytes_written.store(0);
                std::printf("[rec] recording stopped\n");
            }
            else if constexpr (std::is_same_v<T, WqPause>) {
                paused = true;
                g_wc.setPaused(true);
                std::printf("[rec] paused\n");
            }
            else if constexpr (std::is_same_v<T, WqResume>) {
                paused = false;
                g_wc.setPaused(false);
                std::printf("[rec] resumed\n");
            }
            else if constexpr (std::is_same_v<T, WqSetLever>) {
                if (dtm_acc) dtm_acc->setLeverArm(t.x, t.y, t.z);
            }
            else if constexpr (std::is_same_v<T, WqNewDtm>) {
                if (dtm_acc) {
                    dtm_acc->reset();
                    dtm_acc->setOutputPath(t.path);
                    std::printf("[dtm] new session → %s\n", t.path.c_str());
                }
            }
            else if constexpr (std::is_same_v<T, WqAppendDtm>) {
                if (dtm_acc) {
                    if (dtm_acc->loadBin(t.path)) {
                        dtm_acc->forceExport();
                        std::printf("[dtm] append session → %s\n", t.path.c_str());
                    } else {
                        dtm_acc->reset();
                        dtm_acc->setOutputPath(t.path);
                        std::printf("[dtm] append (new) → %s\n", t.path.c_str());
                    }
                }
            }
            else if constexpr (std::is_same_v<T, WqPauseDtm>) {
                if (dtm_acc) dtm_acc->setPaused(true);
            }
            else if constexpr (std::is_same_v<T, WqResumeDtm>) {
                if (dtm_acc) dtm_acc->setPaused(false);
            }
        }, task);
    }

    // Drain any last tasks and flush files on exit
    if (raw_main) delete raw_main;
    if (hdf5)     delete hdf5;
    g_wc.stop();   // flush + close the water-column file if still open
}

// ── Recording control: just push to queue, writer thread handles everything ───
static void on_rec_command(const RecMessage& msg)
{
    switch (msg.cmd) {
    case RecCmd::START:       g_wq.push(WqStart{msg.base_path}); break;
    case RecCmd::SPLIT:       g_wq.push(WqSplit{msg.base_path}); break;
    case RecCmd::PAUSE:       g_wq.push(WqPause{}); break;
    case RecCmd::RESUME:      g_wq.push(WqResume{}); break;
    case RecCmd::STOP:        g_wq.push(WqStop{}); break;
    case RecCmd::SET_LEVER:   g_wq.push(WqSetLever{msg.lever_x_m, msg.lever_y_m, msg.lever_z_m}); break;
    case RecCmd::NEW_DTM:     g_wq.push(WqNewDtm{msg.dtm_path}); break;
    case RecCmd::APPEND_DTM:  g_wq.push(WqAppendDtm{msg.dtm_path}); break;
    case RecCmd::PAUSE_DTM:   g_wq.push(WqPauseDtm{}); break;
    case RecCmd::RESUME_DTM:  g_wq.push(WqResumeDtm{}); break;
    }
}

// ── Usage ─────────────────────────────────────────────────────────────────────
static void print_usage(const char* prog) {
    std::printf(
        "Usage: %s [options]\n"
        "  --stdbin-port   <port>  STDBIN V3 input (Phins C3)     (default: 1886)\n"
        "  --ipc-port      <port>  NavSummary IPC out              (default: 9876)\n"
        "  --bthy-port     <port>  R2Sonic BTH0 input              (default: 4000)\n"
        "  --tpx-port      <port>  R2Sonic TPX0 input              (default: 4001)\n"
        "  --sth-port      <port>  R2Sonic STH0 input              (default: 4002)\n"
        "  --aid-port      <port>  R2Sonic AID0 input              (default: 4003)\n"
        "  --wcd-port      <port>  R2Sonic WCD0 input              (default: 4005)\n"
        "  --sni-port      <port>  R2Sonic SNI0 input              (default: 4006)\n"
        "  --bathy-port    <port>  BathySummary IPC out            (default: 9877)\n"
        "  --truepix-port  <port>  TruePixRow IPC out              (default: 9878)\n"
        "  --acoustic-port <port>  AcousticImg IPC out             (default: 9879)\n"
        "  --control-port  <port>  Recording control in            (default: 9880)\n"
        "  --dtm-port      <port>  DTM live notify out             (default: 9881)\n"
        "  --mqtt-host     <host>  MQTT broker host                (default: disabled)\n"
        "  --mqtt-port     <port>  MQTT broker port                (default: 1883)\n"
        "  --dtm-resolution <m>   DTM grid cell size in metres    (default: 0.1)\n"
        "  --no-r2sonic            Disable all R2Sonic receivers\n"
        "  --no-wcd                Disable WCD0 receiver\n"
        "  --no-truepix            Disable TPX0 receiver\n"
        "  --no-aid                Disable AID0 receiver\n"
        "  --no-sni                Disable SNI0 receiver\n"
        "  --verbose               Print stats every second\n"
        "  --help\n",
        prog);
}

// ── main ──────────────────────────────────────────────────────────────────────
int main(int argc, char* argv[]) {
#ifdef _WIN32
    WSADATA wsa;
    if (WSAStartup(MAKEWORD(2, 2), &wsa) != 0) {
        std::fprintf(stderr, "WSAStartup failed\n");
        return 1;
    }
#endif

    uint16_t stdbin_port   = 1886;
    uint16_t ipc_port      = 9876;
    uint16_t bthy_port     = 4000;
    uint16_t tpx_port      = 4001;
    uint16_t sth_port      = 4002;
    uint16_t aid_port      = 4003;
    uint16_t wcd_port      = 4005;
    uint16_t sni_port      = 4006;
    uint16_t bathy_port    = 9877;
    uint16_t truepix_port  = 9878;
    uint16_t acoustic_port = 9879;
    uint16_t control_port     = 9880;
    uint16_t dtm_notify_port  = 9881;
    std::string mqtt_host;
    int         mqtt_port = 1883;
    double      dtm_resolution_m = 0.1;
    bool verbose      = false;
    bool use_r2sonic  = true;
    bool use_wcd      = true;
    bool use_tpx      = true;
    bool use_aid      = true;
    bool use_sni      = true;

    for (int i = 1; i < argc; ++i) {
        std::string arg = argv[i];
        if      (arg == "--help")          { print_usage(argv[0]); return 0; }
        else if (arg == "--verbose")       { verbose     = true; }
        else if (arg == "--no-r2sonic")    { use_r2sonic = false; }
        else if (arg == "--no-wcd")        { use_wcd     = false; }
        else if (arg == "--no-truepix")    { use_tpx     = false; }
        else if (arg == "--no-aid")        { use_aid     = false; }
        else if (arg == "--no-sni")        { use_sni     = false; }
        else if (i + 1 < argc) {
            if      (arg == "--stdbin-port")   stdbin_port   = (uint16_t)std::atoi(argv[++i]);
            else if (arg == "--ipc-port")      ipc_port      = (uint16_t)std::atoi(argv[++i]);
            else if (arg == "--bthy-port")     bthy_port     = (uint16_t)std::atoi(argv[++i]);
            else if (arg == "--tpx-port")      tpx_port      = (uint16_t)std::atoi(argv[++i]);
            else if (arg == "--sth-port")      sth_port      = (uint16_t)std::atoi(argv[++i]);
            else if (arg == "--aid-port")      aid_port      = (uint16_t)std::atoi(argv[++i]);
            else if (arg == "--wcd-port")      wcd_port      = (uint16_t)std::atoi(argv[++i]);
            else if (arg == "--sni-port")      sni_port      = (uint16_t)std::atoi(argv[++i]);
            else if (arg == "--bathy-port")    bathy_port    = (uint16_t)std::atoi(argv[++i]);
            else if (arg == "--truepix-port")  truepix_port  = (uint16_t)std::atoi(argv[++i]);
            else if (arg == "--acoustic-port") acoustic_port = (uint16_t)std::atoi(argv[++i]);
            else if (arg == "--control-port")  control_port      = (uint16_t)std::atoi(argv[++i]);
            else if (arg == "--dtm-port")      dtm_notify_port   = (uint16_t)std::atoi(argv[++i]);
            else if (arg == "--mqtt-host")       mqtt_host         = argv[++i];
            else if (arg == "--mqtt-port")       mqtt_port         = std::atoi(argv[++i]);
            else if (arg == "--dtm-resolution")  dtm_resolution_m  = std::atof(argv[++i]);
        }
    }

    std::signal(SIGINT,  on_signal);
    std::signal(SIGTERM, on_signal);

    // ── DTM accumulator (used from BTH0 receive thread) ───────────────────────
    DtmAccumulator dtm_acc(dtm_notify_port, 5.0, dtm_resolution_m);
    std::printf("[dtm] accumulator ready, notify → localhost:%u, resolution %.2f m\n",
                dtm_notify_port, dtm_resolution_m);

    // ── Writer thread: sole owner of HDF5 + raw files ─────────────────────────
    std::thread writer_th(writer_thread_fn, &dtm_acc);

    // ── NavSummary IPC ────────────────────────────────────────────────────────
    NavIpcServer ipc(ipc_port);
    if (!ipc.is_open()) {
        std::fprintf(stderr, "Failed to open NavSummary IPC on port %u\n", ipc_port);
        g_wq.stop(); writer_th.join();
        return 1;
    }
    std::printf("[ipc] NavSummary → localhost:%u\n", ipc_port);

    // ── STDBIN thread ─────────────────────────────────────────────────────────
    StdbinThread stdbin;
    stdbin.start(
        stdbin_port,
        [&ipc](const StdbinFrame& frame) {
            ipc.onFrame(frame);
            g_wq.push(WqNav{frame, frame.rx_time});
        },
        [](double rt, uint16_t port, const uint8_t* b, uint16_t n) {
            g_wq.push(WqRaw{rt, port, false, {b, b + n}});
        }
    );

    // ── R2Sonic receivers + IPC servers ──────────────────────────────────────
    BathyIpcServer    bathy_ipc(bathy_port);
    TruePixIpcServer  truepix_ipc(truepix_port);
    AcousticIpcServer acoustic_ipc(acoustic_port);
    R2SonicReceiver   r2sonic;

    if (use_r2sonic) {
        if (!bathy_ipc.is_open()) {
            std::fprintf(stderr, "Failed to open BathySummary IPC on port %u\n", bathy_port);
        } else {
            std::printf("[ipc] BathySummary → localhost:%u\n", bathy_port);

            // BTH0 — BasePort+0
            r2sonic.start(
                bthy_port,
                [&bathy_ipc, &stdbin, &dtm_acc](const Bth0Frame& bth0) {
                    StdbinFrame nav{};
                    const StdbinFrame* nav_ptr = stdbin.latest(nav) ? &nav : nullptr;
                    bathy_ipc.onPing(bth0, nav_ptr);
                    dtm_acc.addPing(bth0, nav_ptr);
                    g_wq.push(WqBathy{bth0});
                },
                [](double rt, uint16_t port, const uint8_t* b, uint16_t n) {
                    g_wq.push(WqRaw{rt, port, false, {b, b + n}});
                }
            );

            // TPX0 — BasePort+1
            if (use_tpx && truepix_ipc.is_open()) {
                std::printf("[ipc] TruePixRow → localhost:%u\n", truepix_port);
                r2sonic.start_tpx(
                    tpx_port,
                    [&truepix_ipc, &stdbin](const TpxPing& ping) {
                        StdbinFrame nav{};
                        double lat = 0, lon = 0; float hdg = 0;
                        if (stdbin.latest(nav) && nav.has_position) {
                            lat = nav.position.latitude_deg;
                            lon = nav.position.longitude_deg;
                        }
                        if (nav.has_attitude) hdg = nav.attitude.heading_deg;
                        truepix_ipc.onPing(ping, lat, lon, hdg);
                        g_wq.push(WqTruePix{ping});
                    },
                    [](double rt, uint16_t port, const uint8_t* b, uint16_t n) {
                        g_wq.push(WqRaw{rt, port, false, {b, b + n}});
                    }
                );
            }

            // STH0 — BasePort+2
            r2sonic.start_sth(
                sth_port,
                [](const Sth0Frame& frame) {
                    if (frame.has_sensor)
                        std::printf("[sth0] depth=%.2f m  pitch=%.2f°  roll=%.2f°  fpga=%.1f°C\n",
                            frame.sensor_pdepth_cal_m,
                            frame.sensor_pitch_rad * 57.2958f,
                            frame.sensor_roll_rad  * 57.2958f,
                            frame.sensor_fpga_temp_c);
                    g_wq.push(WqSth0{frame});
                },
                [](double rt, uint16_t port, const uint8_t* b, uint16_t n) {
                    g_wq.push(WqRaw{rt, port, false, {b, b + n}});
                }
            );

            // AID0 — BasePort+3
            if (use_aid && acoustic_ipc.is_open()) {
                std::printf("[ipc] AcousticImg → localhost:%u\n", acoustic_port);
                r2sonic.start_aid(
                    aid_port,
                    [&acoustic_ipc, &stdbin](const AidPing& ping) {
                        StdbinFrame nav{};
                        double lat = 0, lon = 0; float hdg = 0;
                        if (stdbin.latest(nav) && nav.has_position) {
                            lat = nav.position.latitude_deg;
                            lon = nav.position.longitude_deg;
                        }
                        if (nav.has_attitude) hdg = nav.attitude.heading_deg;
                        acoustic_ipc.onPing(ping, lat, lon, hdg);
                        g_wq.push(WqAcoustic{ping});
                    },
                    [](double rt, uint16_t port, const uint8_t* b, uint16_t n) {
                        g_wq.push(WqRaw{rt, port, false, {b, b + n}});
                    }
                );
            }

            // WCD0 — BasePort+5 (separate wc file, optional)
            if (use_wcd) {
                r2sonic.start_wcd(
                    wcd_port,
                    // Direct write to the dedicated sink — bypasses g_wq entirely so
                    // 70 MB/s of water column can never stall nav/bathy/HDF5.
                    [](double rt, uint16_t port, const uint8_t* b, uint16_t n) {
                        g_wc.write(rt, port, b, n);
                    }
                );
                std::printf("[r2sonic] WCD0 raw capture on UDP :%u\n", wcd_port);
            }

            // SNI0 — BasePort+6
            if (use_sni) {
                r2sonic.start_sni(
                    sni_port,
                    [](double rt, uint16_t port, const uint8_t* b, uint16_t n) {
                        g_wq.push(WqRaw{rt, port, false, {b, b + n}});
                    }
                );
                std::printf("[r2sonic] SNI0 raw capture on UDP :%u\n", sni_port);
            }
        }
    }

    // ── Control channel ───────────────────────────────────────────────────────
    ControlChannel ctrl(control_port);
    ctrl.start(on_rec_command);
    std::printf("[control] recording control on localhost:%u\n", control_port);

    // ── MQTT auxiliary sensors (optional) ─────────────────────────────────────
    MqttSensorReceiver mqtt_rx(mqtt_host.empty() ? "localhost" : mqtt_host, mqtt_port);
    if (!mqtt_host.empty()) {
        mqtt_rx.start([](const MqttSensorFrame& f) {
            g_wq.push(WqSensors{f});
        });
        std::printf("[mqtt] sensor receiver → %s:%d\n", mqtt_host.c_str(), mqtt_port);
    } else {
        std::printf("[mqtt] disabled (pass --mqtt-host to enable)\n");
    }

    // ── Stats loop ────────────────────────────────────────────────────────────
    auto last_stats = std::chrono::steady_clock::now();
    StdbinFrame last_frame{};

    while (!g_stop.load()) {
        std::this_thread::sleep_for(std::chrono::milliseconds(100));
        dtm_acc.maybeExport();
        if (!verbose) continue;

        auto now = std::chrono::steady_clock::now();
        if (std::chrono::duration_cast<std::chrono::seconds>(
                now - last_stats).count() < 1) continue;
        last_stats = now;

        bool has = stdbin.latest(last_frame);
        std::printf("[stats] stdbin rx=%llu ok=%llu bad=%llu",
            (unsigned long long)stdbin.packets_received(),
            (unsigned long long)stdbin.packets_ok(),
            (unsigned long long)stdbin.packets_bad());
        if (has && last_frame.has_attitude && last_frame.has_position)
            std::printf("  hdg=%.1f° lat=%.6f lon=%.6f",
                last_frame.attitude.heading_deg,
                last_frame.position.latitude_deg,
                last_frame.position.longitude_deg);

        if (use_r2sonic)
            std::printf(" | bth0 rx=%llu ok=%llu bad=%llu | wcd0=%llu",
                (unsigned long long)r2sonic.packets_received(),
                (unsigned long long)r2sonic.bth0_ok(),
                (unsigned long long)r2sonic.bth0_bad(),
                (unsigned long long)r2sonic.wcd0_count());

        uint64_t rb = g_raw_bytes_written.load();
        if (rb > 0)
            std::printf(" | raw %.1f MB | q=%zu",
                (double)rb / 1048576.0, g_wq.size());

        uint64_t wcb = g_wc.bytes.load();
        if (wcb > 0)
            std::printf(" | wc %.1f MB", (double)wcb / 1048576.0);

        std::printf("\n");
    }

    // ── Shutdown ──────────────────────────────────────────────────────────────
    std::printf("\nShutting down...\n");
    ctrl.stop();
    if (use_r2sonic) r2sonic.stop();
    stdbin.stop();

    // Signal writer thread to finish after draining any remaining tasks
    g_wq.stop();
    writer_th.join();

#ifdef _WIN32
    WSACleanup();
#endif
    return 0;
}
