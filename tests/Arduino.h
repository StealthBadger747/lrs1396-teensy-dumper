#pragma once
#include <stddef.h>
#include <stdint.h>

constexpr int INPUT = 0;
constexpr int OUTPUT = 1;
constexpr int LOW = 0;
constexpr int HIGH = 1;
void pinMode(uint8_t pin, int mode);
void digitalWrite(uint8_t pin, int value);
void digitalWriteFast(uint8_t pin, int value);
int digitalRead(uint8_t pin);
void delayMicroseconds(uint32_t us);
uint32_t millis();
void yield();
struct FakeSerial {
  explicit operator bool() const {
#ifdef SIM_USB_WARMUP
    return millis() >= 75;
#else
    return true;
#endif
  }
  int available();
  int read();
  int availableForWrite() { return 4096; }
  size_t write(const uint8_t* bytes, size_t count);
};
extern FakeSerial Serial;
