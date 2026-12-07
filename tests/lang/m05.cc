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
void m05_ptr(float *__restrict y, const float *__restrict x, const int *__restrict idx, unsigned long n) { for (unsigned long i = 0; i < n; ++i) y[i] = x[idx[i]]; }
void m05_vecidx(std::vector<float> &y, const std::vector<float> &x, const std::vector<int> &idx) { for (std::size_t i = 0; i < idx.size(); ++i) y[i] = x[idx[i]]; }
void m05_transform(std::vector<float> &y, const std::vector<float> &x, const std::vector<int> &idx) { std::transform(idx.begin(), idx.end(), y.begin(), [&](int k) { return x[k]; }); }
}
