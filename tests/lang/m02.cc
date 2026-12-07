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
void m02_ptr(unsigned *out, unsigned n, unsigned seed) { for (unsigned i = 0; i < n; ++i) out[i] = seed ^ (3u * i); }
void m02_vecidx(std::vector<unsigned> &out, unsigned seed) { for (std::size_t i = 0; i < out.size(); ++i) out[i] = seed ^ (3u * (unsigned) i); }
void m02_rangefor(std::vector<unsigned> &out, unsigned seed) { unsigned i = 0; for (auto &o : out) { o = seed ^ (3u * i); ++i; } }
void m02_generate(std::vector<unsigned> &out, unsigned seed) { unsigned i = 0; std::generate(out.begin(), out.end(), [&] { return seed ^ (3u * i++); }); }
void m02_iota(std::vector<unsigned> &out, unsigned seed) { std::iota(out.begin(), out.end(), 0u); for (auto &o : out) o = seed ^ (3u * o); }
}
