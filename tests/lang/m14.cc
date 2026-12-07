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
void m14_ptr(double *c, int rows, int stride, int extent) { for (int i = 0; i < rows; ++i) for (int j = 0; j < extent; ++j) c[i * stride + j] = (double) i; }
void m14_vecflat(std::vector<double> &c, int rows, int stride, int extent) { for (int i = 0; i < rows; ++i) for (int j = 0; j < extent; ++j) c[i * stride + j] = (double) i; }
void m14_vecvec(std::vector<std::vector<double>> &c, int rows, int extent) { for (int i = 0; i < rows; ++i) for (int j = 0; j < extent; ++j) c[i][j] = (double) i; }
void m14_rangefor(std::vector<std::vector<double>> &c) { int i = 0; for (auto &row : c) { for (auto &v : row) v = (double) i; ++i; } }
}
