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
void m10_ptr(float *__restrict z, const float *__restrict x, const float *__restrict y, unsigned long n) { for (unsigned long i = 0; i < n; ++i) z[i] = std::max(x[i], y[i]); }
void m10_fmax(float *__restrict z, const float *__restrict x, const float *__restrict y, unsigned long n) { for (unsigned long i = 0; i < n; ++i) z[i] = std::fmax(x[i], y[i]); }
void m10_vecidx(std::vector<float> &z, const std::vector<float> &x, const std::vector<float> &y) { for (std::size_t i = 0; i < z.size(); ++i) z[i] = std::max(x[i], y[i]); }
void m10_transform(std::vector<float> &z, const std::vector<float> &x, const std::vector<float> &y) { std::transform(x.begin(), x.end(), y.begin(), z.begin(), [](float a, float b) { return std::max(a, b); }); }
}
