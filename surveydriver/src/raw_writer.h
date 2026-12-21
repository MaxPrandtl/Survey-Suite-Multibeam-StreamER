#pragma once
#include <cstdint>
#include <cstdio>
#include <mutex>
#include <string>

// Thread-safe raw UDP packet dump.
//
// Record format per packet (all packet types):
//   [8 B]  double   rx_time       Unix seconds (laptop clock)
//   [2 B]  uint16   src_port      UDP source port (identifies packet type)
//   [2 B]  uint16   payload_len   bytes that follow
//   [N B]  uint8[]  payload       raw UDP payload
//
// One RawWriter instance per file.  Main .raw file gets all types except WCD0;
// a separate _wc.raw instance gets WCD0 only (if water-column is enabled).

class RawWriter {
public:
    RawWriter()  = default;
    ~RawWriter() { close(); }

    // Open (or truncate) file at path.  Returns true on success.
    bool open(const std::string& path);

    // Append one packet record.  Thread-safe.  Returns true on success.
    bool write(double rx_time, uint16_t src_port,
               const uint8_t* payload, uint16_t payload_len);

    // Flush and close.
    void close();

    bool     is_open()       const;
    uint64_t bytes_written() const;

private:
    mutable std::mutex mtx_;
    FILE*              file_  = nullptr;
    uint64_t           bytes_ = 0;
};
