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
constexpr int N = 512;
void m18_ref(double (&b)[N][N], const double (&a)[N][N]) { for (int t = 0; t < N; t++) for (int r = 0; r < N; r++) for (int s = 0; s < N; s++) b[r][s] += a[r][t] * a[s][t]; }
using Mat = std::array<std::array<double, N>, N>;
void m18_stdarray(Mat &b, const Mat &a) { for (int t = 0; t < N; t++) for (int r = 0; r < N; r++) for (int s = 0; s < N; s++) b[r][s] += a[r][t] * a[s][t]; }
void m18_vecvec(std::vector<std::vector<double>> &b, const std::vector<std::vector<double>> &a) { for (int t = 0; t < N; t++) for (int r = 0; r < N; r++) for (int s = 0; s < N; s++) b[r][s] += a[r][t] * a[s][t]; }
}
