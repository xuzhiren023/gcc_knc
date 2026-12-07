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
float m04_ptr(const float *x, unsigned long n) { float s = 0; for (unsigned long i = 0; i < n; ++i) s += x[i]; return s; }
float m04_vecidx(const std::vector<float> &x) { float s = 0; for (std::size_t i = 0; i < x.size(); ++i) s += x[i]; return s; }
float m04_rangefor(const std::vector<float> &x) { float s = 0; for (float v : x) s += v; return s; }
float m04_accumulate(const std::vector<float> &x) { return std::accumulate(x.begin(), x.end(), 0.0f); }
float m04_reduce(const std::vector<float> &x) { return std::reduce(x.begin(), x.end(), 0.0f); }
}
