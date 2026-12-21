#include "raw_writer.h"
#include <cstring>

bool RawWriter::open(const std::string& path)
{
    std::lock_guard<std::mutex> lk(mtx_);
    if (file_) { std::fclose(file_); file_ = nullptr; }
    file_ = std::fopen(path.c_str(), "wb");
    bytes_ = 0;
    if (!file_) {
        std::perror(("[raw_writer] fopen " + path).c_str());
        return false;
    }
    std::printf("[raw_writer] opened %s\n", path.c_str());
    return true;
}

bool RawWriter::write(double rx_time, uint16_t src_port,
                      const uint8_t* payload, uint16_t payload_len)
{
    std::lock_guard<std::mutex> lk(mtx_);
    if (!file_) return false;

    // Header: timestamp(8) + port(2) + len(2) = 12 bytes
    uint8_t hdr[12];
    std::memcpy(hdr,     &rx_time,     8);
    std::memcpy(hdr + 8, &src_port,    2);
    std::memcpy(hdr +10, &payload_len, 2);

    if (std::fwrite(hdr,     1, 12,          file_) != 12)          return false;
    if (std::fwrite(payload, 1, payload_len, file_) != payload_len) return false;

    bytes_ += 12 + payload_len;
    return true;
}

void RawWriter::close()
{
    std::lock_guard<std::mutex> lk(mtx_);
    if (file_) {
        std::fflush(file_);
        std::fclose(file_);
        file_ = nullptr;
        std::printf("[raw_writer] closed (%.1f MB written)\n",
                    (double)bytes_ / 1048576.0);
    }
}

bool RawWriter::is_open() const
{
    std::lock_guard<std::mutex> lk(mtx_);
    return file_ != nullptr;
}

uint64_t RawWriter::bytes_written() const
{
    std::lock_guard<std::mutex> lk(mtx_);
    return bytes_;
}
