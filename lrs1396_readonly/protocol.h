#pragma once

#include <stddef.h>
#include <stdint.h>

namespace protocol {
constexpr uint8_t kVersion = 1;
constexpr uint8_t kMagic[] = {'L', 'R', 'S', '1'};
constexpr size_t kHeaderSize = 20;
constexpr size_t kCrcSize = 4;
constexpr size_t kMaxPayload = 4096;
constexpr size_t kMaxRequestPayload = 16;
enum Command : uint8_t { kInfo = 1, kRead = 2, kPins = 3, kIdle = 4 };
enum Status : uint16_t {
  kOk = 0, kBadRequest = 1, kBadCrc = 2, kUnconfigured = 3,
  kRange = 4, kUnsupported = 5, kUnstable = 6, kWrongMode = 7
};
inline uint16_t get16(const uint8_t* p) {
  return uint16_t(p[0]) | (uint16_t(p[1]) << 8);
}
inline uint32_t get32(const uint8_t* p) {
  return uint32_t(p[0]) | (uint32_t(p[1]) << 8) |
         (uint32_t(p[2]) << 16) | (uint32_t(p[3]) << 24);
}
inline void put16(uint8_t* p, uint16_t x) {
  p[0] = x; p[1] = x >> 8;
}
inline void put32(uint8_t* p, uint32_t x) {
  p[0] = x; p[1] = x >> 8; p[2] = x >> 16; p[3] = x >> 24;
}
// Standard CRC-32/ISO-HDLC (same result as Python zlib.crc32).
inline uint32_t crc32(const uint8_t* data, size_t size) {
  uint32_t crc = 0xffffffffu;
  for (size_t i = 0; i < size; ++i) {
    crc ^= data[i];
    for (uint8_t bit = 0; bit < 8; ++bit)
      crc = (crc >> 1) ^ ((crc & 1) ? 0xedb88320u : 0u);
  }
  return crc ^ 0xffffffffu;
}
}  // namespace protocol
