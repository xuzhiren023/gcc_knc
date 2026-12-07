#include "SparseMatrix.hpp"
#include "CGData.hpp"
#include "symgs_levels.hpp"

#include <cstdio>
#include <cstdlib>
#include <cinttypes>
#include <time.h>

double probe_seconds() {
  timespec ts;
  if (clock_gettime(CLOCK_MONOTONIC, &ts) != 0) {
    std::perror("clock_gettime");
    std::exit(1);
  }
  return ts.tv_sec + ts.tv_nsec * 1.e-9;
}

struct SweepTime {
  int calls = 0;
  double total = 0, shortest = 0, longest = 0;

  void add(double seconds) {
    if (!calls || seconds < shortest) shortest = seconds;
    longest = std::max(longest, seconds);
    total += seconds;
    ++calls;
  }
};

// Frozen serial HPCG constructs four matrices and keeps them until cleanup.
struct GridTime {
  const SparseMatrix *matrix = nullptr;
  SweepTime sweep[2];
};
static GridTime timings[4];

void record_sweeps(const SparseMatrix &matrix, double forward, double backward) {
  for (auto &grid : timings) {
    if (!grid.matrix || grid.matrix == &matrix) {
      grid.matrix = &matrix;
      grid.sweep[0].add(forward);
      grid.sweep[1].add(backward);
      return;
    }
  }
  std::fprintf(stderr, "Unexpected fifth multigrid matrix\n");
  std::exit(1);
}

void inspect_hierarchy(const SparseMatrix &fine) {
  for (const SparseMatrix *a = &fine; a; a = a->Ac) {
    const int n = a->localNumberOfRows;
    for (int sweep = 0; sweep < 2; ++sweep) {
      const char *direction = sweep ? "backward" : "forward";
      const double begin = probe_seconds();
      const SymgsSchedule schedule(n, a->nonzerosInRow, a->mtxIndL, sweep != 0);
      const double elapsed = probe_seconds() - begin;
      const auto &offsets = schedule.offsets;
      const auto &ordered = schedule.ordered;
      const int depth = offsets.size() - 1;

      // All statistics and output are outside the timed inspector.
      std::printf("GRAPH side=%d sweep=%s W=%d D=%d inspect_ms=%.6f widths=",
                  a->geom->nx, direction, n, depth, elapsed * 1.e3);
      for (int k = 0; k < depth; ++k)
        std::printf("%s%d", k ? "," : "", offsets[k+1] - offsets[k]);
      std::printf("\n");
      const int workers[] = {15, 30, 60, 240};
      for (int p : workers) {
        int steps = 0;
        for (int k = 0; k < depth; ++k)
          steps += (offsets[k+1] - offsets[k] + p - 1) / p;
        std::printf("BOUND side=%d sweep=%s P=%d lower=%d level_steps=%d\n",
                    a->geom->nx, direction, p, std::max(depth, (n+p-1)/p), steps);
      }
      long long total_nnz = 0;
      int peak_nnz = 0;
      for (int k = 0; k < depth; ++k) {
        int work = 0;
        for (int j = offsets[k]; j < offsets[k + 1]; ++j)
          work += a->nonzerosInRow[ordered[j]];
        total_nnz += work;
        peak_nnz = std::max(peak_nnz, work);
      }
      std::printf("WORK side=%d sweep=%s nnz=%lld peak_level_nnz=%d\n",
                  a->geom->nx, direction, total_nnz, peak_nnz);
      for (const auto &grid : timings) {
        if (grid.matrix != a) continue;
        const auto &s = grid.sweep[sweep];
        std::printf("SERIAL side=%d sweep=%s calls=%d total_s=%.9f min_s=%.9f max_s=%.9f\n",
                    a->geom->nx, direction, s.calls, s.total, s.shortest, s.longest);
      }
    }
  }
}

void report_serial_pairs() {
  for (const auto &grid : timings) {
    if (grid.matrix)
      std::printf("PAIR side=%d mode=serial calls=%d work_s=%.9f inspect_s=0\n",
                  grid.matrix->geom->nx, grid.sweep[0].calls,
                  grid.sweep[0].total + grid.sweep[1].total);
  }
}

#ifdef MEASURE_COMPILED_SWEEPS
using SweepBody = void(void *, const int *, size_t);
static unsigned sweep_workers;
extern "C" unsigned __real_GOMP_knc_sweep(const void *, SweepBody *, SweepBody *, void *);
extern "C" unsigned __wrap_GOMP_knc_sweep(const void *input, SweepBody *f, SweepBody *b, void *data) {
  return sweep_workers = __real_GOMP_knc_sweep(input, f, b, data);
}
extern "C" int __real__Z16ComputeSYMGS_refRK19SparseMatrix_STRUCTRK13Vector_STRUCTRS2_(
    const SparseMatrix &, const Vector &, Vector &);
extern "C" int __wrap__Z16ComputeSYMGS_refRK19SparseMatrix_STRUCTRK13Vector_STRUCTRS2_(
    const SparseMatrix &a, const Vector &r, Vector &x) {
  const double start = probe_seconds();
  sweep_workers = 0;
  int rc = __real__Z16ComputeSYMGS_refRK19SparseMatrix_STRUCTRK13Vector_STRUCTRS2_(a, r, x);
  double elapsed = probe_seconds() - start;
  std::printf("SWEEP %d %u %.9f\n", a.localNumberOfRows, sweep_workers, elapsed);
  return rc;
}
#endif

// Compare the native double representations across jobs using stdout alone.
void report_final_vectors(int side, const Vector &x, const CGData &cg) {
  const Vector *vectors[] = {&x, &cg.r, &cg.z, &cg.p, &cg.Ap};
  const char *names[] = {"x", "r", "z", "p", "Ap"};
  for (size_t i = 0; i < sizeof(vectors) / sizeof(vectors[0]); ++i) {
    const Vector &v = *vectors[i];
    const size_t length = static_cast<size_t>(v.localLength) * sizeof(double);
    const auto *bytes = reinterpret_cast<const unsigned char *>(v.values);
    if (std::getenv("SYMGS_COMPARE_BYTES")) {
      FILE *out = std::fopen(names[i], "wb");
      if (!out || std::fwrite(bytes, 1, length, out) != length || std::fclose(out))
        std::exit(1);
      std::printf("VECTOR side=%d name=%s bytes=%zu\n", side, names[i], length);
      continue;
    }
    uint64_t hash = UINT64_C(0xcbf29ce484222325);
    for (size_t j = 0; j < length; ++j) {
      hash ^= bytes[j];
      hash *= UINT64_C(0x100000001b3);
    }
    std::printf("VECTOR side=%d name=%s bytes=%zu fnv1a64=%016" PRIx64 "\n",
                side, names[i], length, hash);
  }
}
