#define NOMINMAX           // prevent windows.h min/max macro conflicts
#define _USE_MATH_DEFINES  // enable M_PI on MSVC

#include "dtm_accumulator.h"

#include <algorithm>
#include <cassert>
#include <climits>
#include <cmath>
#include <cstdio>
#include <cstring>
#include <fstream>
#include <limits>
#include <stdexcept>
#include <vector>

#ifdef _WIN32
#  pragma comment(lib, "ws2_32.lib")
#endif

// ── Constructor / Destructor ──────────────────────────────────────────────────

DtmAccumulator::DtmAccumulator(uint16_t notify_port, double export_interval,
                               double resolution_m)
    : resolution_m_(resolution_m > 0.0 ? resolution_m : 0.1)
    , export_interval_(export_interval)
    , notify_port_(notify_port)
{
#ifdef _WIN32
    WSADATA wsa;
    WSAStartup(MAKEWORD(2, 2), &wsa);
    sock_ = (int)(intptr_t)socket(AF_INET, SOCK_DGRAM, IPPROTO_UDP);
    if ((SOCKET)(intptr_t)sock_ != INVALID_SOCKET) sock_valid_ = true;
#else
    sock_ = socket(AF_INET, SOCK_DGRAM, 0);
    if (sock_ >= 0) sock_valid_ = true;
#endif

    last_export_ = std::chrono::steady_clock::now();
}

DtmAccumulator::~DtmAccumulator()
{
    if (sock_valid_) {
#ifdef _WIN32
        closesocket((SOCKET)(intptr_t)sock_);
#else
        closesocket(sock_);
#endif
    }
}

// ── setOutputPath ─────────────────────────────────────────────────────────────

void DtmAccumulator::setOutputPath(const std::string& path)
{
    std::lock_guard<std::mutex> lk(mtx_);
    output_path_ = path;
}

// ── loadBin ───────────────────────────────────────────────────────────────────

bool DtmAccumulator::loadBin(const std::string& path)
{
    std::ifstream f(path, std::ios::binary);
    if (!f.is_open()) {
        std::fprintf(stderr, "[dtm] loadBin: cannot open %s\n", path.c_str());
        return false;
    }

    DtmBinHeader hdr{};
    f.read(reinterpret_cast<char*>(&hdr), sizeof(hdr));
    if (!f.good() || hdr.magic != DTM_MAGIC || hdr.width == 0 || hdr.height == 0) {
        std::fprintf(stderr, "[dtm] loadBin: bad header in %s\n", path.c_str());
        return false;
    }

    uint64_t n_cells = (uint64_t)hdr.width * hdr.height;
    if (n_cells > 16'000'000u) {
        std::fprintf(stderr, "[dtm] loadBin: grid too large (%u×%u)\n", hdr.width, hdr.height);
        return false;
    }

    std::vector<float> buf(n_cells);
    f.read(reinterpret_cast<char*>(buf.data()), (std::streamsize)(n_cells * sizeof(float)));
    if (!f.good()) {
        std::fprintf(stderr, "[dtm] loadBin: truncated data in %s\n", path.c_str());
        return false;
    }

    std::lock_guard<std::mutex> lk(mtx_);
    grid_.clear();
    origin_lat_ = hdr.origin_lat;
    origin_lon_ = hdr.origin_lon;
    dlat_        = hdr.dlat;
    dlon_        = hdr.dlon;
    has_origin_  = true;
    output_path_ = path;

    // Reconstruct sparse grid from dense array (row 0 = iy_max = northernmost)
    for (uint32_t row = 0; row < hdr.height; ++row) {
        for (uint32_t col = 0; col < hdr.width; ++col) {
            float val = buf[row * hdr.width + col];
            if (!std::isfinite(val)) continue;

            int32_t iy = hdr.iy_min + (int32_t)(hdr.height - 1u - row);
            int32_t ix = hdr.ix_min + (int32_t)col;
            uint64_t key = (static_cast<uint64_t>(static_cast<uint32_t>(iy)) << 32)
                         |  static_cast<uint64_t>(static_cast<uint32_t>(ix));

            // count=10 gives loaded mean meaningful weight vs incoming pings
            grid_[key] = Cell{10, val * 10.f};
        }
    }

    last_export_ = std::chrono::steady_clock::now();
    std::printf("[dtm] loaded %zu cells from %s\n", grid_.size(), path.c_str());
    return true;
}

// ── setLeverArm ───────────────────────────────────────────────────────────────

void DtmAccumulator::setLeverArm(float x_m, float y_m, float z_m)
{
    std::lock_guard<std::mutex> lk(mtx_);
    lever_x_ = x_m;
    lever_y_ = y_m;
    lever_z_ = z_m;
}

// ── reset ─────────────────────────────────────────────────────────────────────

void DtmAccumulator::reset()
{
    std::lock_guard<std::mutex> lk(mtx_);
    grid_.clear();
    has_origin_  = false;
    last_export_ = std::chrono::steady_clock::now();
}

// ── addPing ───────────────────────────────────────────────────────────────────

void DtmAccumulator::setPaused(bool paused)
{
    std::lock_guard<std::mutex> lk(mtx_);
    paused_ = paused;
    std::printf("[dtm] accumulation %s\n", paused ? "PAUSED" : "RESUMED");
}

void DtmAccumulator::addPing(const Bth0Frame& bth0, const StdbinFrame* nav)
{
    // Need nav for georeferencing
    if (!nav) return;
    if (!nav->has_position || !nav->has_attitude) return;
    if (paused_) return;

    const double nav_lat = nav->position.latitude_deg;
    const double nav_lon = nav->position.longitude_deg;
    const float  hdg_deg = nav->attitude.heading_deg;

    if (nav_lat == 0.0 && nav_lon == 0.0) return;

    const double heading_rad = hdg_deg * (M_PI / 180.0);
    const double cos_lat     = std::cos(nav_lat * (M_PI / 180.0));

    std::lock_guard<std::mutex> lk(mtx_);

    // Initialise grid origin on first ping
    if (!has_origin_) {
        origin_lat_ = nav_lat;
        origin_lon_ = nav_lon;
        // cell size in degrees
        dlat_ = (float)(resolution_m_ / 111320.0);
        dlon_ = (float)(resolution_m_ / (111320.0 * cos_lat));
        if (dlat_ <= 0.f || dlon_ <= 0.f) return;
        has_origin_ = true;
    }

    const uint16_t n = bth0.n_points;
    for (uint16_t b = 0; b < n; ++b) {
        // beam_depth_m stores SLANT RANGE (R0 two-way travel time × sound_speed / 2)
        const float slant_range = bth0.beam_depth_m[b];
        const float angle       = bth0.beam_angle_rad[b]; // port < 0, starboard > 0

        if (slant_range <= 0.f || !std::isfinite(slant_range) || !std::isfinite(angle)) continue;
        // Clamp extreme angles (>89°) that produce unreliable slant ranges
        if (std::fabs(angle) > 1.553f) continue;

        const float cos_angle     = std::cos(angle);
        const float sin_angle     = std::sin(angle);
        const float vertical_depth = slant_range * std::fabs(cos_angle); // positive down
        const float d_across       = slant_range * sin_angle;             // signed: port<0, stbd>0

        // Flat-earth 2-D georeferencing (roll/pitch already corrected by R2Sonic)
        const float east_m   = d_across * (float)std::cos(heading_rad);
        const float north_m  = d_across * (float)(-std::sin(heading_rad));

        // Rotate lever arm (forward/starboard) with heading into N/E
        const float la_north = lever_x_ * (float)std::cos(heading_rad)
                             - lever_y_ * (float)std::sin(heading_rad);
        const float la_east  = lever_x_ * (float)std::sin(heading_rad)
                             + lever_y_ * (float)std::cos(heading_rad);

        const double beam_lat = nav_lat + (double)(north_m + la_north) / 111320.0;
        const double beam_lon = nav_lon + (double)(east_m  + la_east)  / (111320.0 * cos_lat);

        const int32_t ix = (int32_t)std::round((beam_lon - origin_lon_) / (double)dlon_);
        const int32_t iy = (int32_t)std::round((beam_lat - origin_lat_) / (double)dlat_);

        const uint64_t key = (static_cast<uint64_t>(static_cast<uint32_t>(iy)) << 32)
                           |  static_cast<uint64_t>(static_cast<uint32_t>(ix));

        auto& cell  = grid_[key];
        cell.sum   += vertical_depth;
        cell.count++;
    }
}

// ── maybeExport ───────────────────────────────────────────────────────────────

bool DtmAccumulator::maybeExport()
{
    {
        std::lock_guard<std::mutex> lk(mtx_);
        if (output_path_.empty()) return false;
    }
    auto now = std::chrono::steady_clock::now();
    double elapsed = std::chrono::duration<double>(now - last_export_).count();
    if (elapsed < export_interval_) return false;
    return doExport();
}

bool DtmAccumulator::forceExport()
{
    {
        std::lock_guard<std::mutex> lk(mtx_);
        if (output_path_.empty()) return false;
    }
    return doExport();
}

// ── doExport (private) ────────────────────────────────────────────────────────

bool DtmAccumulator::doExport()
{
    // Snapshot grid + path under lock, then write outside lock
    std::unordered_map<uint64_t, Cell> snap;
    double      origin_lat, origin_lon;
    float       dlat, dlon;
    std::string path;
    {
        std::lock_guard<std::mutex> lk(mtx_);
        if (grid_.empty() || !has_origin_ || output_path_.empty()) return false;
        snap       = grid_;
        origin_lat = origin_lat_;
        origin_lon = origin_lon_;
        dlat       = dlat_;
        dlon       = dlon_;
        path       = output_path_;
        last_export_ = std::chrono::steady_clock::now();
    }

    writeBin(path, snap, origin_lat, origin_lon, dlat, dlon);
    sendNotify(path);
    return true;
}

// ── writeBin (private) ────────────────────────────────────────────────────────

void DtmAccumulator::writeBin(const std::string& path,
                               const std::unordered_map<uint64_t, Cell>& grid,
                               double origin_lat, double origin_lon,
                               float dlat, float dlon)
{
    // Find grid extent
    int32_t ix_min =  std::numeric_limits<int32_t>::max();
    int32_t ix_max =  std::numeric_limits<int32_t>::min();
    int32_t iy_min =  std::numeric_limits<int32_t>::max();
    int32_t iy_max =  std::numeric_limits<int32_t>::min();

    for (const auto& kv : grid) {
        int32_t ix = (int32_t)(uint32_t)(kv.first & 0xFFFFFFFFu);
        int32_t iy = (int32_t)(uint32_t)(kv.first >> 32);
        ix_min = std::min(ix_min, ix);
        ix_max = std::max(ix_max, ix);
        iy_min = std::min(iy_min, iy);
        iy_max = std::max(iy_max, iy);
    }

    if (ix_min > ix_max || iy_min > iy_max) return;

    const uint32_t width  = (uint32_t)(ix_max - ix_min + 1);
    const uint32_t height = (uint32_t)(iy_max - iy_min + 1);

    // Cap to a reasonable size (safety valve)
    if ((uint64_t)width * height > 16'000'000u) {
        std::fprintf(stderr, "[dtm] grid too large (%u×%u), skipping export\n",
                     width, height);
        return;
    }

    // Dense float32 array, NaN = empty; row 0 = northernmost (iy_max)
    const float kNaN = std::numeric_limits<float>::quiet_NaN();
    std::vector<float> buf(width * height, kNaN);

    for (const auto& kv : grid) {
        int32_t ix = (int32_t)(uint32_t)(kv.first & 0xFFFFFFFFu);
        int32_t iy = (int32_t)(uint32_t)(kv.first >> 32);

        uint32_t col = (uint32_t)(ix - ix_min);
        // row 0 = northernmost = iy_max
        uint32_t row = (uint32_t)(iy_max - iy);
        if (col >= width || row >= height) continue;

        const Cell& c = kv.second;
        if (c.count > 0)
            buf[row * width + col] = c.sum / (float)c.count;
    }

    // Write header + dense array
    DtmBinHeader hdr{};
    hdr.magic      = DTM_MAGIC;
    hdr.version    = DTM_VERSION;
    hdr.origin_lat = origin_lat;
    hdr.origin_lon = origin_lon;
    hdr.dlat       = dlat;
    hdr.dlon       = dlon;
    hdr.ix_min     = ix_min;
    hdr.iy_min     = iy_min;
    hdr.width      = width;
    hdr.height     = height;

    std::ofstream f(path, std::ios::binary | std::ios::trunc);
    if (!f.is_open()) {
        std::fprintf(stderr, "[dtm] cannot write %s\n", path.c_str());
        return;
    }
    f.write(reinterpret_cast<const char*>(&hdr), sizeof(hdr));
    f.write(reinterpret_cast<const char*>(buf.data()),
            (std::streamsize)(buf.size() * sizeof(float)));
    f.close();
}

// ── sendNotify (private) ──────────────────────────────────────────────────────

void DtmAccumulator::sendNotify(const std::string& bin_path)
{
    if (!sock_valid_) return;

    // Payload: 0xD7 + path string (no null terminator)
    std::vector<uint8_t> pkt;
    pkt.reserve(1 + bin_path.size());
    pkt.push_back(0xD7);
    pkt.insert(pkt.end(), bin_path.begin(), bin_path.end());

    sockaddr_in dst{};
    dst.sin_family      = AF_INET;
    dst.sin_port        = htons(notify_port_);
    dst.sin_addr.s_addr = htonl(INADDR_LOOPBACK);

#ifdef _WIN32
    sendto((SOCKET)(intptr_t)sock_,
           reinterpret_cast<const char*>(pkt.data()), (int)pkt.size(),
           0, reinterpret_cast<sockaddr*>(&dst), sizeof(dst));
#else
    sendto(sock_,
           reinterpret_cast<const char*>(pkt.data()), (int)pkt.size(),
           0, reinterpret_cast<sockaddr*>(&dst), sizeof(dst));
#endif
}
