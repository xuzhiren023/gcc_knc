#include <vector>
#include <algorithm>
#include <array>
#include <cstdint>
#include <cstddef>
#include <memory>
#include <iterator>
alignas(64) std::uint8_t u8[1024];
alignas(64) std::int8_t s8[1024];
alignas(64) int i32[1024];
alignas(64) float f[1024];
alignas(64) std::array<std::uint8_t, 1024> au8;
alignas(64) std::array<float, 1024> af;
extern "C" {
void m15_ptr(void) { for (int i = 0; i < 1024; ++i) f[i] = u8[i]; }
void m15_s8(void) { for (int i = 0; i < 1024; ++i) i32[i] = s8[i]; }
void m15_rangefor(void) { int i = 0; for (std::uint8_t v : u8) f[i++] = v; }
void m15_copy(void) { std::copy(std::begin(u8), std::end(u8), std::begin(f)); }
void m15_stdarray(void) { for (std::size_t i = 0; i < au8.size(); ++i) af[i] = au8[i]; }
void m15_transform(void) { std::transform(au8.begin(), au8.end(), af.begin(), [](std::uint8_t v) { return (float) v; }); }
}
