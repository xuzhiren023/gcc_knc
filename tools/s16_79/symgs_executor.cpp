#include "SparseMatrix.hpp"
#include "symgs_levels.hpp"

#include <cstdio>
#include <omp.h>

double probe_seconds();
void report_serial_pairs();

struct ScheduledPair {
  SymgsSchedule sweeps[2];
  double inspection = 0, execution = 0;
  int calls = 0, workers = 0;

  explicit ScheduledPair(const SparseMatrix &a)
    : sweeps{{a.localNumberOfRows, a.nonzerosInRow, a.mtxIndL, false},
             {a.localNumberOfRows, a.nonzerosInRow, a.mtxIndL, true}} {}
};

void prepare_symgs(SparseMatrix &fine, bool enable) {
  for (auto a = &fine; a; a = a->Ac) {
    a->optimizationData = nullptr;
    if (enable && a->localNumberOfRows >= 4096) {
      const double start = probe_seconds();
      auto *pair = new ScheduledPair(*a);
      pair->inspection = probe_seconds() - start;
      a->optimizationData = pair;
    }
  }
}

static inline void update_row(const SparseMatrix &A, const double *rv, double *xv, int i) {
  double **matrixDiagonal = A.matrixDiagonal;
  // stage.py extracts this row body from the frozen ComputeSYMGS_ref.cpp.
#include "symgs_row.inc"
}

int execute_symgs(const SparseMatrix &a, const Vector &r, Vector &x) {
  auto &pair = *static_cast<ScheduledPair *>(a.optimizationData);
  const double start = probe_seconds();
  #pragma omp parallel
  {
    if (omp_get_thread_num() == 0) pair.workers = omp_get_num_threads();
    for (int d = 0; d < 2; ++d) {
      const auto &s = pair.sweeps[d];
      const int depth = s.offsets.size() - 1;
      for (int k = 0; k < depth; ++k) {
        #pragma omp for schedule(static) nowait
        for (int j = s.offsets[k]; j < s.offsets[k+1]; ++j)
          update_row(a, r.values, x.values, s.ordered[j]);
        // The parallel-region join completes the last backward level.
        if (d == 0 || k + 1 < depth) {
          #pragma omp barrier
        }
      }
    }
  }
  pair.execution += probe_seconds() - start;
  ++pair.calls;
  return 0;
}

void finish_symgs(SparseMatrix &fine) {
  for (auto a = &fine; a; a = a->Ac) {
    auto *pair = static_cast<ScheduledPair *>(a->optimizationData);
    if (!pair) continue;
    std::printf("PAIR side=%d mode=scheduled calls=%d workers=%d work_s=%.9f inspect_s=%.9f\n",
                a->geom->nx, pair->calls, pair->workers, pair->execution, pair->inspection);
    delete pair;
    a->optimizationData = nullptr;
  }
  report_serial_pairs();
}
