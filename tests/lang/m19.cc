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
void m19_ptr(const float *__restrict a, const float *__restrict b, float *__restrict c) { for (int i = 0; i < 4; ++i) for (int j = 0; j < 4; ++j) { float s = 0; for (int k = 0; k < 4; ++k) s += a[i*4+k] * b[k*4+j]; c[i*4+j] = s; } }
using M4 = std::array<float, 16>;
void m19_stdarray(const M4 &a, const M4 &b, M4 &c) { for (int i = 0; i < 4; ++i) for (int j = 0; j < 4; ++j) { float s = 0; for (int k = 0; k < 4; ++k) s += a[i*4+k] * b[k*4+j]; c[i*4+j] = s; } }
void m19_2d(const float (&a)[4][4], const float (&b)[4][4], float (&c)[4][4]) { for (int i = 0; i < 4; ++i) for (int j = 0; j < 4; ++j) { float s = 0; for (int k = 0; k < 4; ++k) s += a[i][k] * b[k][j]; c[i][j] = s; } }
}
