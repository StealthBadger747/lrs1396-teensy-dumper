#pragma once

#include <stddef.h>
#include <stdint.h>

// These are TEENSY GPIO numbers, NOT TSOP or adapter-header pin numbers.
// The provisional allocation becomes usable only after the two continuity maps
// in ../README.md have been measured. All bus GPIOs stay inputs in the default
// build. INFO over USB still works, allowing a safe first upload without a chip.
// build.sh selects these mode macros explicitly. Do not enable acquisition by
// editing a default macro: fill/check pinmap.csv, then use build.sh --acquire.
#ifndef LRS_PINMAP_VERIFIED
#define LRS_PINMAP_VERIFIED 0
#endif
#ifndef LRS_EMPTY_SOCKET_DIAGNOSTICS
#define LRS_EMPTY_SOCKET_DIAGNOSTICS 0
#endif
#ifndef LRS_PINMAP_ID
#define LRS_PINMAP_ID "UNVERIFIED-RT-TSOP56-A-V1.1"
#endif

namespace wiring {
constexpr bool kVerified = LRS_PINMAP_VERIFIED;
constexpr bool kDiagnostics = LRS_EMPTY_SOCKET_DIAGNOSTICS;
constexpr char kMapId[] = LRS_PINMAP_ID;
constexpr char kBuildId[] = "lrs1396-readonly-1.2.1";

// Arrays are in flash bit order. See ../WIRING.md for physical header order.
constexpr uint8_t kAddress[] = {
    33, 31, 30, 29, 28, 27, 26, 25, 8, 7, 6, 5, 4, 3, 2, 1, 0, 24, 11, 10, 9};
constexpr uint8_t kData[] = {
    36, 38, 40, 14, 16, 18, 20, 22, 37, 39, 41, 15, 17, 19, 21, 23};
constexpr uint8_t kCeN = 34;
constexpr uint8_t kOeN = 35;
// Deliberately NO write-enable pin. Hold WE# inactive in hardware.

constexpr size_t kAddressBits = sizeof(kAddress) / sizeof(kAddress[0]);
constexpr uint32_t kCapacityLimit = uint32_t(1) << (kAddressBits + 1);
constexpr uint32_t kAddressSettleUs = 2;
constexpr uint32_t kAccessUs = 2;
constexpr uint32_t kSecondSampleUs = 1;
constexpr uint32_t kRecoveryUs = 2;
constexpr uint32_t kDiagnosticLeaseMs = 1500;

constexpr bool pinsValid() {
  bool used[42] = {};
  for (uint8_t p : kAddress) {
    if (p >= 42 || used[p]) return false;
    used[p] = true;
  }
  for (uint8_t p : kData) {
    if (p >= 42 || used[p]) return false;
    used[p] = true;
  }
  if (kCeN >= 42 || kOeN >= 42 || used[kCeN] || used[kOeN]) return false;
  return kCeN != kOeN;
}
constexpr bool hasVerifiedId() {
  constexpr char prefix[] = "UNVERIFIED";
  for (size_t i = 0; i < sizeof(prefix) - 1; ++i) {
    if (kMapId[i] != prefix[i]) return true;
  }
  return false;
}
template <size_t N> constexpr bool validIdentifier(const char (&value)[N]) {
  if (N < 2 || N > 97) return false;
  for (size_t i = 0; i < N - 1; ++i) {
    if (value[i] < 32 || value[i] > 126 || value[i] == '"' || value[i] == '\\') return false;
  }
  return true;
}
static_assert(kAddressBits >= 1 && kAddressBits <= 23, "Use 1..23 word address bits");
static_assert(sizeof(kData) == 16, "Exactly 16 data inputs are required");
static_assert(pinsValid(), "Duplicate or invalid Teensy GPIO in pinmap.h");
static_assert(!(kVerified && kDiagnostics), "Acquisition and empty-socket modes are exclusive");
static_assert(!kVerified || hasVerifiedId(), "Record a measured pin-map ID before enabling reads");
static_assert(validIdentifier(kMapId) && validIdentifier(kBuildId), "Use 1..95 printable ID characters without quotes/backslashes");
static_assert(kAddressSettleUs >= 1 && kAddressSettleUs <= 1000 &&
              kAccessUs >= 1 && kAccessUs <= 1000 &&
              kSecondSampleUs >= 1 && kSecondSampleUs <= 1000 &&
              kRecoveryUs >= 1 && kRecoveryUs <= 1000, "Timing intervals must be 1..1000 us");
}  // namespace wiring
