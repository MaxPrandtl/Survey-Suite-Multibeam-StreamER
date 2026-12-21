#pragma once
#include "bth0_parser.h"
#include "stdbin_parser.h"
#include <chrono>
#include <cstdint>
#include <mutex>
#include <string>
#include <unordered_map>

#ifdef _WIN32
#  include <winsock2.h>
#  include <ws2tcpip.h>
#else
#  include <sys/socket.h>
#  include <netinet/in.h>
#  include <arpa/inet.h>
#  include <unistd.h>
#  define closesocket close
#  define INVALID_SOCKET (-1)
   typedef int SOCKET;
#endif

// ── DtmBinHeader ──────────────────────────────────────────────────────────────
// Written at the start of every exported binary file.
// Python format string: '<IIddffiiII'  calcsize = 48 bytes
#pragma pack(push, 1)
struct DtmBinHeader {
    uint32_t magic;        // 0xD7D7D7D7
    uint32_t version;      // 1
    double   origin_lat;   // decimal degrees, grid origin
    double   origin_lon;
    float    dlat;         // degrees per cell (N-S)
    float    dlon;         // degrees per cell (E-W)
    int32_t  ix_min;       // grid extent (cells from origin)
    int32_t  iy_min;
    uint32_t width;        // columns (E-W)
    uint32_t height;       // rows (N-S)
    // Followed by height×width float32, row-major.
    // Row 0 = iy_max (northernmost).  NaN = empty cell.
};
#pragma pack(pop)
static_assert(sizeof(DtmBinHeader) == 48, "DtmBinHeader layout mismatch");

static constexpr uint32_t DTM_MAGIC   = 0xD7D7D7D7u;
static constexpr uint32_t DTM_VERSION = 1u;

// ── DtmAccumulator ────────────────────────────────────────────────────────────
// Georeferences BTH0 beams and accumulates depth means in a sparse grid.
// addPing() is called from the BTH0 receive thread.
// maybeExport() is called from the main loop every 100 ms.
// Thread-safe via internal mutex.
class DtmAccumulator {
public:
    explicit DtmAccumulator(uint16_t notify_port    = 9881,
                            double   export_interval = 5.0,
                            double   resolution_m    = 0.1);
    ~DtmAccumulator();

    // Feed one BTH0 ping.  nav may be nullptr (no STDBIN data yet).
    void addPing(const Bth0Frame& bth0, const StdbinFrame* nav);

    // Set the output path for exported binary files.
    // maybeExport / forceExport are no-ops until a path is set.
    void setOutputPath(const std::string& path);
    const std::string& outputPath() const { return output_path_; }

    // Load an existing grid.bin, restoring the accumulated grid.
    // Also sets output_path_ to the loaded file path.
    // Returns true on success.
    bool loadBin(const std::string& path);

    // If export_interval has elapsed and output_path_ is set, export. Returns true on export.
    bool maybeExport();

    // Force an immediate export (e.g. after loadBin, or on STOP).
    bool forceExport();

    // Reset grid (call on new recording session START).
    void reset();

    // Pause / resume DTM accumulation without losing the grid.
    // addPing() is a no-op while paused.  Thread-safe.
    void setPaused(bool paused);
    bool isPaused() const { return paused_; }

    // Set lever arm: offset from Phins reference to transducer (metres).
    // x = forward, y = starboard, z = down.  Thread-safe.
    void setLeverArm(float x_m, float y_m, float z_m);

    bool is_notify_open() const { return sock_valid_; }

private:
    struct Cell { uint32_t count; float sum; };

    // Sparse grid keyed by packed (iy<<32)|ix
    std::unordered_map<uint64_t, Cell> grid_;
    std::mutex mtx_;

    double resolution_m_ = 0.1;  // grid cell size in metres (set at construction)

    bool   paused_      = false;
    bool   has_origin_ = false;
    double origin_lat_ = 0.0;
    double origin_lon_ = 0.0;
    float  dlat_       = 0.f;
    float  dlon_       = 0.f;

    // Lever arm: transducer offset from Phins reference (metres)
    float  lever_x_    = 0.f;   // forward
    float  lever_y_    = 0.f;   // starboard
    float  lever_z_    = 0.f;   // down (added to beam depth)

    std::string output_path_;   // path passed to writeBin / sendNotify; empty = no export

    std::chrono::steady_clock::time_point last_export_{};
    double export_interval_;

    int      sock_       = -1;
    bool     sock_valid_ = false;
    uint16_t notify_port_;

    bool doExport();
    void writeBin(const std::string& path,
                  const std::unordered_map<uint64_t, Cell>& grid,
                  double origin_lat, double origin_lon,
                  float dlat, float dlon);
    void sendNotify(const std::string& bin_path);
};
