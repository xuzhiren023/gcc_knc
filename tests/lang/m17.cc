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
void m17_ptr(float *__restrict y, const float *__restrict x, unsigned long n) { for (unsigned long i = 0; i < n; ++i) y[i] = x[n - 1 - i]; }
void m17_vecidx(std::vector<float> &y, const std::vector<float> &x) { std::size_t n = x.size(); for (std::size_t i = 0; i < n; ++i) y[i] = x[n - 1 - i]; }
void m17_revcopy(std::vector<float> &y, const std::vector<float> &x) { std::reverse_copy(x.begin(), x.end(), y.begin()); }
void m17_reverse(std::vector<float> &x) { std::reverse(x.begin(), x.end()); }
}
