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
unsigned m13_ptr(const unsigned *x, unsigned long n) { unsigned s = 0; for (unsigned long i = 0; i < n; ++i) s += x[i]; return s; }
unsigned m13_vecidx(const std::vector<unsigned> &x) { unsigned s = 0; for (std::size_t i = 0; i < x.size(); ++i) s += x[i]; return s; }
unsigned m13_rangefor(const std::vector<unsigned> &x) { unsigned s = 0; for (unsigned v : x) s += v; return s; }
unsigned m13_accumulate(const std::vector<unsigned> &x) { return std::accumulate(x.begin(), x.end(), 0u); }
}
