#ifndef S16_79_SYMGS_LEVELS_HPP
#define S16_79_SYMGS_LEVELS_HPP

#include <algorithm>
#include <numeric>
#include <vector>

// A row writes only x[row]. A halo column has no writer in a local sweep.
inline std::vector<int> symgs_levels(int rows, const char *counts,
                                     const int *const *columns, bool backward) {
  std::vector<int> level(rows, 0);
  for (int step = 0; step < rows; ++step) {
    const int row = backward ? rows - 1 - step : step;
    // Earlier readers have already pushed their WAR constraints to this row.
    // Gather its remaining constraints from the earlier writers (RAW).
    for (int j = 0; j < counts[row]; ++j) {
      const int col = columns[row][j];
      if (col < rows && (backward ? col > row : col < row))
        level[row] = std::max(level[row], level[col] + 1);
    }
    // The row's level is final. Later writers must wait for this read.
    for (int j = 0; j < counts[row]; ++j) {
      const int col = columns[row][j];
      if (col < rows && (backward ? col < row : col > row))
        level[col] = std::max(level[col], level[row] + 1);
    }
  }
  return level;
}

struct SymgsSchedule {
  std::vector<int> offsets;
  std::vector<int> ordered;

  SymgsSchedule(int rows, const char *counts, const int *const *columns, bool backward) {
    const auto levels = symgs_levels(rows, counts, columns, backward);
    const int depth = *std::max_element(levels.begin(), levels.end()) + 1;
    offsets.resize(depth + 1);
    for (int k : levels) ++offsets[k + 1];
    std::partial_sum(offsets.begin(), offsets.end(), offsets.begin());
    auto next = offsets;
    ordered.resize(rows);
    for (int i = 0; i < rows; ++i) ordered[next[levels[i]]++] = i;
  }
};

#endif
