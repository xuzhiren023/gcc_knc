#include <vector>
#include <algorithm>
#include <array>
#include <cstdint>
#include <cstddef>
#include <memory>
#include <iterator>
constexpr long N = 1L << 20;
float sa[N], sb[N];
std::array<float, N> aa, ab;
extern "C" {
void m16_global(void) { for (long i = 0; i < N; ++i) sb[i] = 2.0f * sa[i]; }
void m16_stdarray(void) { for (std::size_t i = 0; i < aa.size(); ++i) ab[i] = 2.0f * aa[i]; }
void m16_ptr(float *__restrict yy, const float *__restrict xx, float a, unsigned long n) {
  float *__restrict y = std::assume_aligned<64>(yy); const float *__restrict x = std::assume_aligned<64>(xx);
  for (unsigned long i = 0; i < n; ++i) y[i] = a * x[i]; }
void m16_vecidx(std::vector<float> &y, const std::vector<float> &x, float a) { for (std::size_t i = 0; i < y.size(); ++i) y[i] = a * x[i]; }
}
