#pragma once
#include "SparseMatrix.hpp"

namespace spmv {
// Called only after the reference generator has installed its own allocations.
inline void generated(SparseMatrix &a) {
  Proof &p = a.spmv_proof;
  p = {};
  p.rows = a.localNumberOfRows;
  p.columns = a.localNumberOfColumns;
  p.counts = a.nonzerosInRow;
  p.indices = a.mtxIndL;
  p.values = a.matrixValues;
  if (p.rows > 0 && p.columns > 0 &&
      extent(a.nonzerosInRow, p.rows, p.counts_table) &&
      extent(a.mtxIndL, p.rows, p.index_table) &&
      extent(a.matrixValues, p.rows, p.value_table))
    p.owner = &a;
}

inline bool same_storage(const SparseMatrix &a) {
  const Proof &p = a.spmv_proof;
  return p.owner == &a && p.rows == a.localNumberOfRows &&
         p.columns == a.localNumberOfColumns && p.counts == a.nonzerosInRow &&
         p.indices == a.mtxIndL && p.values == a.matrixValues;
}

inline bool record_row(SparseMatrix &a, int row, int count) {
  Range indices, values;
  if (count <= 0 || count > 27 ||
      !extent(a.mtxIndL[row], count, indices) ||
      !extent(a.matrixValues[row], count, values)) return false;
  a.spmv_proof.index_rows.include(indices);
  a.spmv_proof.value_rows.include(values);
  return true;
}

// The only structural writers in this build are generation, setup and deletion.
// Any serial call whose destination might write that structure retires the proof.
inline bool allowed(const SparseMatrix &a, const Vector &x, const Vector &y) {
  Proof &p = a.spmv_proof;
  if (!p.ready) return false;
  Range out, matrix;
  if (!same_storage(a) || y.localLength < p.rows ||
      !extent(y.values, p.rows, out) || !extent(&a, 1, matrix) ||
      out.overlaps(matrix) || out.overlaps(p.counts_table) ||
      out.overlaps(p.index_table) || out.overlaps(p.value_table) ||
      out.overlaps(p.index_rows)) {
    p.owner = nullptr;
    p.ready = false;
    return false;
  }
  // The source loop captures both vector bases before the row loop.
  Range input;
  return x.localLength >= p.columns && extent(x.values, p.columns, input) &&
         !out.overlaps(input) && !out.overlaps(p.value_rows);
}
}
