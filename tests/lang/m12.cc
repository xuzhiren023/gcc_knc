#include <vector>
#include <algorithm>
#include <numeric>
#include <cmath>
#include <array>
#include <string>
#include <string_view>
#include <cstdint>
#include <cstddef>
extern "C" {
void m12_ptr(unsigned *h, const unsigned char *d, unsigned long n) { for (unsigned long i = 0; i < n; ++i) h[d[i]]++; }
void m12_vecidx(std::vector<unsigned> &h, const std::vector<unsigned char> &d) { for (std::size_t i = 0; i < d.size(); ++i) h[d[i]]++; }
void m12_rangefor(std::vector<unsigned> &h, const std::vector<unsigned char> &d) { for (unsigned char c : d) ++h[c]; }
void m12_array(std::array<unsigned, 256> &h, const std::vector<unsigned char> &d) { for (unsigned char c : d) ++h[c]; }
}
