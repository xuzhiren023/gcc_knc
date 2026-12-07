#pragma once
#include <stddef.h>
#include <stdint.h>

namespace spmv {
struct Range {
  uintptr_t first, end;

  bool overlaps(Range other) const {
    return first < other.end && other.first < end;
  }

  void include(Range row) {
    if (end == 0 || row.first < first) first = row.first;
    if (row.end > end) end = row.end;
  }
};

// Compute byte endpoints without C++ pointer arithmetic across allocations.
template<class T>
bool extent(const T *p, size_t count, Range &r) {
  const uintptr_t base = reinterpret_cast<uintptr_t>(p);
  if (!p || !count || count > (UINTPTR_MAX - base) / sizeof(T)) return false;
  r = {base, base + count * sizeof(T)};
  return true;
}

struct Proof {
  const void *owner;
  int rows, columns;
  const void *counts, *indices, *values;
  Range counts_table, index_table, value_table, index_rows, value_rows;
  bool ready;
};
}
