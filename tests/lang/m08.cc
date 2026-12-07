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
void m08_ptr(float *__restrict y, const float *__restrict x, float a, unsigned long n) { for (unsigned long i = 0; i < n; ++i) y[i] = a * x[i]; }
void m08_vecidx(std::vector<float> &y, const std::vector<float> &x, float a) { for (std::size_t i = 0; i < y.size(); ++i) y[i] = a * x[i]; }
void m08_transform(std::vector<float> &y, const std::vector<float> &x, float a) { std::transform(x.begin(), x.end(), y.begin(), [a](float v) { return a * v; }); }
}
