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
void m09_ptr(float *__restrict y, const float *__restrict x, unsigned long n) { for (unsigned long i = 0; i < n; ++i) y[i] = std::sin(x[i]); }
void m09_vecidx(std::vector<float> &y, const std::vector<float> &x) { for (std::size_t i = 0; i < y.size(); ++i) y[i] = std::sin(x[i]); }
void m09_transform(std::vector<float> &y, const std::vector<float> &x) { std::transform(x.begin(), x.end(), y.begin(), [](float v) { return std::sin(v); }); }
}
