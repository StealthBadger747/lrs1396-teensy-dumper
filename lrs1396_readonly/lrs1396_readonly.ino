// Off-board, asynchronous x16 NOR reader. No chip write operations exist here.
#include <Arduino.h>
#include <stdio.h>
#include <string.h>
#include "pinmap.h"
#include "protocol.h"

#if !defined(ARDUINO_TEENSY41)
#error "This reader requires a Teensy 4.1"
#endif
#if !defined(USB_SERIAL)
#error "Select USB Type: Serial"
#endif

namespace {
uint8_t request[protocol::kHeaderSize + protocol::kMaxRequestPayload + 4];
uint8_t response[protocol::kHeaderSize + protocol::kMaxPayload + 4];
size_t received = 0;
uint32_t lastRxMs = 0;
bool diagnosticActive = false;
uint32_t diagnosticLastMs = 0;

void idleBus() {
  if (!(wiring::kVerified || wiring::kDiagnostics)) return;
  digitalWrite(wiring::kOeN, HIGH);
  digitalWrite(wiring::kCeN, HIGH);
  diagnosticActive = false;
}

void setAddress(uint32_t wordAddress) {
  for (size_t i = 0; i < wiring::kAddressBits; ++i)
    digitalWrite(wiring::kAddress[i], (wordAddress >> i) & 1);
}

uint16_t sampleData() {
  uint16_t value = 0;
  for (size_t bit = 0; bit < 16; ++bit)
    if (digitalRead(wiring::kData[bit])) value |= uint16_t(1u << bit);
  return value;
}

bool readWord(uint32_t address, uint16_t& value) {
  idleBus();
  setAddress(address);
  delayMicroseconds(wiring::kAddressSettleUs);
  digitalWrite(wiring::kCeN, LOW);
  digitalWrite(wiring::kOeN, LOW);
  delayMicroseconds(wiring::kAccessUs);
  value = sampleData();
  delayMicroseconds(wiring::kSecondSampleUs);
  const uint16_t second = sampleData();
  idleBus();
  delayMicroseconds(wiring::kRecoveryUs);
  return value == second;
}

// Controls are inactive before this function. Never hold the flash selected
// while blocked on the computer. Diagnostics alone deliberately hold a level.
bool sendResponse(uint8_t command, uint16_t status, uint32_t id,
                  uint32_t offset, size_t length) {
  memcpy(response, protocol::kMagic, 4);
  response[4] = protocol::kVersion;
  response[5] = command;
  protocol::put16(response + 6, status);
  protocol::put32(response + 8, id);
  protocol::put32(response + 12, offset);
  protocol::put32(response + 16, length);
  protocol::put32(response + 20 + length, protocol::crc32(response, 20 + length));
  const size_t total = 24 + length;
  size_t sent = 0;
  uint32_t lastProgress = millis();
  while (sent < total) {
    if (!Serial || uint32_t(millis() - lastProgress) >= 2000) {
      idleBus();
      return false;
    }
    const int available = Serial.availableForWrite();
    if (available > 0) {
      const size_t pending = total - sent;
      const size_t count = Serial.write(response + sent,
          pending < size_t(available) ? pending : size_t(available));
      if (count) { sent += count; lastProgress = millis(); }
    }
    if (diagnosticActive &&
        uint32_t(millis() - diagnosticLastMs) >= wiring::kDiagnosticLeaseMs)
      idleBus();
    yield();
  }
  return true;
}

size_t infoPayload() {
  // The ID is a simple identifier, not arbitrary JSON: forbid quotes/backslashes
  // when editing pinmap.h. Actual GPIO arrays are included for reproducibility.
  char* out = reinterpret_cast<char*>(response + 20);
  int n = snprintf(out, protocol::kMaxPayload,
      "{\"firmware\":\"%s\",\"compiled\":\"%s %s\","
      "\"board\":\"Teensy 4.1\",\"pinmap_id\":\"%s\","
      "\"mode\":\"%s\",\"pinmap_verified\":%s,"
      "\"address_bits\":%u,\"addressable_bytes\":%lu,"
      "\"physical_capacity_detected\":false,\"max_read_bytes\":4096,"
      "\"serialization\":\"word-msb-first\",\"data_samples_per_word\":2,"
      "\"address_settle_us\":%lu,\"access_us\":%lu,"
      "\"second_sample_us\":%lu,\"recovery_us\":%lu,"
      "\"diagnostic_lease_ms\":%lu,\"ce_n_gpio\":%u,\"oe_n_gpio\":%u,"
      "\"address_gpios\":[",
      wiring::kBuildId, __DATE__, __TIME__, wiring::kMapId,
      wiring::kVerified ? "acquire" : (wiring::kDiagnostics ? "empty-socket" : "unconfigured"),
      wiring::kVerified ? "true" : "false", unsigned(wiring::kAddressBits),
      static_cast<unsigned long>(wiring::kCapacityLimit),
      static_cast<unsigned long>(wiring::kAddressSettleUs),
      static_cast<unsigned long>(wiring::kAccessUs),
      static_cast<unsigned long>(wiring::kSecondSampleUs),
      static_cast<unsigned long>(wiring::kRecoveryUs),
      static_cast<unsigned long>(wiring::kDiagnosticLeaseMs), wiring::kCeN, wiring::kOeN);
  for (size_t i = 0; i < wiring::kAddressBits; ++i)
    n += snprintf(out + n, protocol::kMaxPayload - n, "%s%u", i ? "," : "", wiring::kAddress[i]);
  n += snprintf(out + n, protocol::kMaxPayload - n, "],\"data_gpios\":[");
  for (size_t i = 0; i < 16; ++i)
    n += snprintf(out + n, protocol::kMaxPayload - n, "%s%u", i ? "," : "", wiring::kData[i]);
  n += snprintf(out + n, protocol::kMaxPayload - n, "]}");
  return size_t(n);
}

void handleRequest() {
  const uint8_t cmd = request[5];
  const uint32_t id = protocol::get32(request + 8);
  const uint32_t offset = protocol::get32(request + 12);
  const uint32_t length = protocol::get32(request + 16);
  uint16_t status = protocol::kOk;
  size_t payloadSize = 0;
  idleBus();
  if (request[4] != protocol::kVersion || protocol::get16(request + 6) != 0 || id == 0) {
    status = protocol::kBadRequest;
  } else if (protocol::get32(request + 20 + length) !=
             protocol::crc32(request, 20 + length)) {
    status = protocol::kBadCrc;
  } else if (cmd == protocol::kInfo && length == 0 && offset == 0) {
    payloadSize = infoPayload();
  } else if (cmd == protocol::kIdle && length == 0 && offset == 0) {
    if (wiring::kVerified || wiring::kDiagnostics) setAddress(0);
  } else if (cmd == protocol::kRead && length == 4) {
    const uint32_t count = protocol::get32(request + 20);
    if (!wiring::kVerified) status = protocol::kUnconfigured;
    else if ((offset & 1) || (count & 1) || count == 0 || count > 4096 ||
             offset >= wiring::kCapacityLimit || count > wiring::kCapacityLimit - offset)
      status = protocol::kRange;
    else {
      for (uint32_t i = 0; i < count; i += 2) {
        uint16_t value;
        if (!readWord((offset + i) >> 1, value)) {
          status = protocol::kUnstable;
          protocol::put32(response + 20, offset + i);
          payloadSize = 4;
          break;
        }
        response[20 + i] = value >> 8;
        response[20 + i + 1] = value & 0xff;
      }
      if (status == protocol::kOk) payloadSize = count;
    }
  } else if (cmd == protocol::kPins && length == 6 && offset == 0) {
    // Only a separately built EMPTY-SOCKET firmware can hold test levels.
    const uint32_t address = protocol::get32(request + 20);
    const uint8_t ce = request[24], oe = request[25];
    if (!wiring::kDiagnostics) status = protocol::kWrongMode;
    else if (address >= (wiring::kCapacityLimit >> 1) || ce > 1 || oe > 1)
      status = protocol::kRange;
    else {
      setAddress(address);
      digitalWrite(wiring::kCeN, ce);
      digitalWrite(wiring::kOeN, oe);
      delayMicroseconds(wiring::kAccessUs);
      diagnosticActive = true;
      diagnosticLastMs = millis();
      protocol::put16(response + 20, sampleData());
      payloadSize = 2;
    }
  } else {
    status = (cmd >= 1 && cmd <= 4) ? protocol::kBadRequest : protocol::kUnsupported;
  }
  sendResponse(cmd, status, id, offset, payloadSize);
}
}  // namespace

void setup() {
  // No Serial.begin()/while(!Serial) before GPIO safety. In the default USB-only
  // build no bus pin is touched at all. INPUT in the Teensy core disables pulls.
  if (wiring::kVerified || wiring::kDiagnostics) {
    for (uint8_t pin : wiring::kData) pinMode(pin, INPUT);
    // Teensy 4's digitalWrite() on an INPUT changes pulls, not the output
    // latch. digitalWriteFast() writes the latch even before pinMode(OUTPUT).
    digitalWriteFast(wiring::kCeN, HIGH);
    digitalWriteFast(wiring::kOeN, HIGH);
    pinMode(wiring::kCeN, OUTPUT);
    pinMode(wiring::kOeN, OUTPUT);
    for (uint8_t pin : wiring::kAddress) {
      digitalWriteFast(pin, LOW);
      pinMode(pin, OUTPUT);
    }
    idleBus();
  }
  // USB Serial initializes in the Teensy core; no unsolicited console text.
}

void loop() {
  // Teensy's Serial bool deliberately stays false for 15 ms after DTR rises.
  // Leave incoming bytes queued until ready; otherwise an immediate first
  // request is consumed but sendResponse() discards its reply as disconnected.
  if (!Serial) {
    idleBus();
    received = 0;
    return;
  }
  if (diagnosticActive && (!Serial ||
      uint32_t(millis() - diagnosticLastMs) >= wiring::kDiagnosticLeaseMs))
    idleBus();
  if (received && uint32_t(millis() - lastRxMs) >= 1000) {
    received = 0;
    idleBus();
  }
  while (Serial.available()) {
    if (diagnosticActive &&
        uint32_t(millis() - diagnosticLastMs) >= wiring::kDiagnosticLeaseMs)
      idleBus();
    const uint8_t byte = Serial.read();
    lastRxMs = millis();
    if (received < 4) {
      if (byte == protocol::kMagic[received]) request[received++] = byte;
      else received = (byte == protocol::kMagic[0]) ? (request[0] = byte, 1) : 0;
      continue;
    }
    request[received++] = byte;
    if (received == protocol::kHeaderSize &&
        protocol::get32(request + 16) > protocol::kMaxRequestPayload) {
      idleBus();
      sendResponse(request[5], protocol::kBadRequest,
                   protocol::get32(request + 8), protocol::get32(request + 12), 0);
      received = 0;
      idleBus();
    } else if (received >= protocol::kHeaderSize &&
               received == protocol::kHeaderSize + protocol::get32(request + 16) + 4) {
      handleRequest();
      received = 0;
    }
  }
}
