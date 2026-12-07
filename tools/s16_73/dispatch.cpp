#include "ComputeSPMV_ref.hpp"
#include "measure.hpp"
#ifdef GUARDED_SPMV
#include "guard.hpp"
#endif
#include <cstdio>
#include <cstdlib>
#include <ctime>
#ifdef COMPILER_SPMV
#include <omp.h>
#include <cstring>
#include <vector>

// GNU ld wraps the entry to the unchanged C++ translation unit. Both timing
// arms call their linked copy, including its own guard and serial fallback.
#define SPMV_SYMBOL "_Z15ComputeSPMV_refRK19SparseMatrix_STRUCTR13Vector_STRUCTS3_"
int real_spmv(const SparseMatrix &, Vector &, Vector &) asm("__real_" SPMV_SYMBOL);
int ComputeSPMV_ref(const SparseMatrix &, Vector &, Vector &) asm("__wrap_" SPMV_SYMBOL);
struct Sample {
  int rows;
  const char *path;
  long long kernel_ns, guard_ns;
  unsigned inspectors;
};
static std::vector<Sample> samples;
#ifdef ADAPTIVE_SPMV
static long long guard_end, guard_to_fork_ns;
extern "C" bool __real_GOMP_knc_autopar_inspect(size_t,
    const void *, const void *, const void *, const void *, const void *, unsigned, unsigned *, unsigned long long *);
extern "C" bool __wrap_GOMP_knc_autopar_inspect(size_t n,
    const void *counts, const void *vals, const void *cols, const void *x,
    const void *y, unsigned requested, unsigned *team_size, unsigned long long *total) {
  Sample &s = samples.back();
  const long long start = spmv_now_ns();
  bool allowed = __real_GOMP_knc_autopar_inspect(
      n, counts, vals, cols, x, y, requested, &s.inspectors, total);
  guard_end = spmv_now_ns();
  s.guard_ns = guard_end - start;
  if (team_size) *team_size = s.inspectors;
  s.path = n ? (allowed ? "allowed" : "guard") : (omp_in_parallel() ? "nested" : "size");
  return allowed;
}
#else
extern "C" bool __real_GOMP_knc_indirect_row_guard_team(size_t, const void *,
    const void *, const void *, const void *, const void *, unsigned, unsigned *);
extern "C" bool __wrap_GOMP_knc_indirect_row_guard_team(size_t n, const void *counts,
    const void *vals, const void *cols, const void *x, const void *y,
    unsigned requested, unsigned *team_size) {
  Sample &s = samples.back();
  const long long start = spmv_now_ns();
  bool ok = __real_GOMP_knc_indirect_row_guard_team(n, counts, vals, cols, x, y,
                                                    requested, &s.inspectors);
  s.guard_ns = spmv_now_ns() - start;
  if (team_size) *team_size = s.inspectors;
  s.path = n ? (ok ? "allowed" : "range") : (omp_in_parallel() ? "nested" : "size");
  return ok;
}
#endif
extern "C" void __real_GOMP_parallel(void (*)(void *), void *, unsigned, unsigned);
struct ComputeBody {
  void (*run)(void *);
  void *data;
};
static int first_compute_workers;
static void observe_compute_team(void *arg) {
  ComputeBody &body = *static_cast<ComputeBody *>(arg);
  if (omp_get_thread_num() == 0) first_compute_workers = omp_get_num_threads();
  body.run(body.data);
}
extern "C" void __wrap_GOMP_parallel(void (*body)(void *), void *data,
                                    unsigned threads, unsigned flags) {
  if (samples.empty() || std::strcmp(samples.back().path, "allowed")) std::abort();
#ifdef ADAPTIVE_SPMV
  guard_to_fork_ns += spmv_now_ns() - guard_end;
  unsigned request = threads ? threads : omp_get_max_threads();
  if (samples.back().inspectors && samples.back().inspectors != request) std::abort();
#endif
  samples.back().path = "parallel";
  if (first_compute_workers) {
    __real_GOMP_parallel(body, data, threads, flags);
  } else {
    ComputeBody call = {body, data};
    __real_GOMP_parallel(observe_compute_team, &call, threads, flags);
  }
}
#endif

int serial_spmv(const SparseMatrix &, Vector &, Vector &);
int parallel_spmv(const SparseMatrix &, Vector &, Vector &);

long long spmv_now_ns() {
  timespec t;
  if (clock_gettime(CLOCK_MONOTONIC, &t)) std::abort();
  return t.tv_sec * 1000000000LL + t.tv_nsec;
}

struct Level {
  int rows, calls, teams;
  long long kernel_ns, setup_ns;
};
static Level levels[4];

static Level &level(int rows) {
  for (Level &entry : levels) {
    if (!entry.rows) entry.rows = rows;
    if (entry.rows == rows) return entry;
  }
  std::abort(); // This experiment runs HPCG's four prescribed grid levels.
}

void spmv_record_setup(int rows, long long ns) {
  level(rows).setup_ns += ns;
}

int ComputeSPMV_ref(const SparseMatrix &a, Vector &x, Vector &y) {
  Level &entry = level(a.localNumberOfRows);
#ifdef COMPILER_SPMV
  samples.push_back({a.localNumberOfRows, "serial", 0, 0, 0});
  Sample &s = samples.back();
  const long long start = spmv_now_ns();
  int rc = real_spmv(a, x, y);
  s.kernel_ns = spmv_now_ns() - start;
  if (std::strcmp(s.path, "allowed") == 0) s.path = "cost";
  entry.kernel_ns += s.kernel_ns;
  if (std::strcmp(s.path, "parallel") == 0) ++entry.teams;
#else
  const long long start = spmv_now_ns();
  int rc;
#ifdef GUARDED_SPMV
  if (spmv::allowed(a, x, y)) {
    rc = parallel_spmv(a, x, y);
    ++entry.teams;
  } else
#endif
    rc = serial_spmv(a, x, y);
  entry.kernel_ns += spmv_now_ns() - start;
#endif
  ++entry.calls;
  return rc;
}

static void write_vector(const char *name, const Vector &v) {
  FILE *f = std::fopen(name, "wb");
  if (!f || std::fwrite(v.values, sizeof(double), v.localLength, f) !=
            static_cast<size_t>(v.localLength) || std::fclose(f)) std::abort();
}

void spmv_finish(const SparseMatrix &a, Vector &input, Vector &output,
                 const Vector &solution) {
  for (const Level &entry : levels) {
    if (entry.rows)
      std::printf("S73_LEVEL rows=%d calls=%d teams=%d kernel_ns=%lld halo_ns=%lld\n",
                  entry.rows, entry.calls, entry.teams, entry.kernel_ns, entry.setup_ns);
  }
  write_vector("product.bin", output);
  write_vector("solution.bin", solution);
#ifdef ADAPTIVE_SPMV
  std::printf("S102_GUARD_TO_FORK ns=%lld\n", guard_to_fork_ns);
#endif
#ifdef COMPILER_SPMV
  std::printf("S73_FIRST_COMPUTE workers=%d\n", first_compute_workers);
  FILE *f = std::fopen("calls.tsv", "w");
  if (!f) std::abort();
  for (const Sample &s : samples)
    if (std::fprintf(f, "%d %s %lld %lld %u\n", s.rows, s.path, s.kernel_ns,
                     s.guard_ns, s.inspectors) < 0)
      std::abort();
  if (std::fclose(f)) std::abort();
#endif
#ifdef GUARDED_SPMV
  const unsigned repeats = 4096;
  unsigned passes = 0;
  const long long start = spmv_now_ns();
  for (unsigned i = 0; i < repeats; ++i)
    asm volatile ("" ::: "memory");
  const long long middle = spmv_now_ns();
  for (unsigned i = 0; i < repeats; ++i) {
    asm volatile ("" ::: "memory");
    passes += spmv::allowed(a, input, output);
  }
  const long long end = spmv_now_ns();
  std::printf("S73_GUARD rows=%d calls=%u passed=%u batch_ns=%lld empty_ns=%lld\n",
              a.localNumberOfRows, repeats, passes, end-middle, middle-start);
#endif
}
