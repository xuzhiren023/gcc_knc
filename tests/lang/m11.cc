#include <vector>
#include <algorithm>
#include <array>
#include <cstdint>
#include <cstddef>
#include <memory>
#include <iterator>
constexpr long N = 1L << 24;
double a[N], c[N];
std::array<double, N> sa, sc;
std::vector<double> va, vc;
extern "C" {
void m11_ptr(void) { for (long j = 0; j < N; j++) c[j] = a[j]; }
void m11_rangefor(void) { long j = 0; for (double v : a) c[j++] = v; }
void m11_copy(void) { std::copy(std::begin(a), std::end(a), std::begin(c)); }
void m11_stdarray(void) { for (std::size_t j = 0; j < sa.size(); j++) sc[j] = sa[j]; }
void m11_arraycopy(void) { sc = sa; }
void m11_vecidx(void) { for (std::size_t j = 0; j < va.size(); j++) vc[j] = va[j]; }
void m11_assign(void) { vc = va; }
}
