// Runs the ACTUAL .ino with simulated GPIO/USB. Fails on data outputs or unsafe
// bus sequencing. stdin/stdout carry unmodified protocol frames.
#include <chrono>
#include <cstdlib>
#include <cstdio>
#include <poll.h>
#include <sys/ioctl.h>
#include <unistd.h>
#include "Arduino.h"
#include "../lrs1396_readonly/lrs1396_readonly.ino"

FakeSerial Serial;
int modes[42] = {};
int levels[42] = {};
unsigned samples = 0;
bool defaultTouched = false;
auto started = std::chrono::steady_clock::now();

void check(bool condition, const char* error) {
  if (!condition) { fprintf(stderr, "%s\n", error); std::exit(3); }
}
void pinMode(uint8_t pin, int mode) {
  check(pin < 42, "invalid GPIO");
  defaultTouched = true;
  for (uint8_t data : wiring::kData)
    if (pin == data) check(mode == INPUT, "DATA BUS DRIVEN AS OUTPUT");
  if (mode == OUTPUT && (pin == wiring::kCeN || pin == wiring::kOeN))
    check(levels[pin] == HIGH, "control enabled before inactive latch preload");
  modes[pin] = mode;
}
void digitalWrite(uint8_t pin, int value) {
  // Match the real Teensy 4 core: INPUT-mode digitalWrite changes pulls only.
  check(pin < 42, "invalid GPIO");
  defaultTouched = true;
  if (modes[pin] == OUTPUT) digitalWriteFast(pin, value);
}
void digitalWriteFast(uint8_t pin, int value) {
  check(pin < 42, "invalid GPIO");
  defaultTouched = true;
  for (uint8_t data : wiring::kData)
    check(pin != data, "DATA BUS OUTPUT LATCH TOUCHED");
  for (uint8_t address : wiring::kAddress)
    if (pin == address)
      check(levels[wiring::kCeN] == HIGH && levels[wiring::kOeN] == HIGH,
            "address changed while flash selected");
  if (pin == wiring::kOeN && value == LOW) samples = 0;
  levels[pin] = value;
}
int digitalRead(uint8_t pin) {
  check(modes[pin] == INPUT, "sample of output pin");
  uint32_t address = 0;
  for (size_t bit = 0; bit < wiring::kAddressBits; ++bit)
    address |= uint32_t(levels[wiring::kAddress[bit]] != 0) << bit;
  uint16_t value = 0xa55a;
  if (levels[wiring::kCeN] == LOW && levels[wiring::kOeN] == LOW)
    value = uint16_t((address * 40503u) ^ (address >> 7) ^ 0x5aa5u);
#ifdef SIM_UNSTABLE
  if (samples >= 16) value ^= 1;
#endif
  ++samples;
  for (size_t bit = 0; bit < 16; ++bit)
    if (wiring::kData[bit] == pin) return (value >> bit) & 1;
  check(false, "sample of non-data pin");
  return 0;
}
void delayMicroseconds(uint32_t) {}
uint32_t millis() {
  return std::chrono::duration_cast<std::chrono::milliseconds>(
      std::chrono::steady_clock::now() - started).count();
}
void yield() {}
int FakeSerial::available() {
  int count = 0;
  ioctl(STDIN_FILENO, FIONREAD, &count);
  return count;
}
int FakeSerial::read() {
  uint8_t byte = 0;
  return ::read(STDIN_FILENO, &byte, 1) == 1 ? byte : -1;
}
size_t FakeSerial::write(const uint8_t* bytes, size_t count) {
  if (wiring::kVerified)
    check(levels[wiring::kCeN] == HIGH && levels[wiring::kOeN] == HIGH,
          "USB output while chip selected");
  auto result = ::write(STDOUT_FILENO, bytes, count);
  return result > 0 ? size_t(result) : 0;
}
int main() {
  setup();
  if (!(wiring::kVerified || wiring::kDiagnostics))
    check(!defaultTouched, "default firmware touched bus GPIOs");
  for (;;) {
    loop();
    if (wiring::kDiagnostics &&
        uint32_t(millis() - diagnosticLastMs) >= wiring::kDiagnosticLeaseMs)
      check(levels[wiring::kCeN] == HIGH && levels[wiring::kOeN] == HIGH,
            "diagnostic lease expired with bus still selected");
    pollfd fd{STDIN_FILENO, POLLIN, 0};
    poll(&fd, 1, 0);
    if ((fd.revents & POLLHUP) && !Serial.available()) break;
    usleep(50);
  }
  if (!(wiring::kVerified || wiring::kDiagnostics))
    check(!defaultTouched, "default firmware touched bus GPIOs");
  return 0;
}
