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
void m03_ptr(float *__restrict y, const float *__restrict x, const float *__restrict b, float a, unsigned long n) { for (unsigned long i = 0; i < n; ++i) y[i] = a * x[i] + b[i]; }
void m03_vecidx(std::vector<float> &y, const std::vector<float> &x, const std::vector<float> &b, float a) { for (std::size_t i = 0; i < y.size(); ++i) y[i] = a * x[i] + b[i]; }
void m03_vecit(std::vector<float> &y, const std::vector<float> &x, const std::vector<float> &b, float a) { auto xi = x.begin(); auto bi = b.begin(); for (auto yi = y.begin(); yi != y.end(); ++yi, ++xi, ++bi) *yi = a * *xi + *bi; }
void m03_transform(std::vector<float> &y, const std::vector<float> &x, const std::vector<float> &b, float a) { std::transform(x.begin(), x.end(), b.begin(), y.begin(), [a](float xv, float bv) { return a * xv + bv; }); }
void m03_array(std::array<float, 4096> &y, const std::array<float, 4096> &x, const std::array<float, 4096> &b, float a) { for (std::size_t i = 0; i < y.size(); ++i) y[i] = a * x[i] + b[i]; }
}
