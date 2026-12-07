#include "../../tools/s16_79/symgs_levels.hpp"

#include <cstdio>
#include <vector>

#ifdef TEST_RUNTIME_SWEEPS
#include <algorithm>
#include <cstring>
#include <fenv.h>
#include <omp.h>
#include <unistd.h>

struct SweepInput {
  size_t n;
  const char *counts;
  const int *const *columns;
  const double *const *values, *const *diagonal;
  const double *rhs;
  double *x;
  unsigned max_workers;
  unsigned short control;
  unsigned long long *inspection_ticks;
};

using Rows = void(void *, const int *, size_t);
// Weak only in the fixture so the baseline library can exercise the serial fallback.
extern "C" unsigned GOMP_knc_sweep(const SweepInput *, Rows *, Rows *, void *)
  __attribute__((weak));
extern "C" Rows GOMP_knc_sweep_absent __attribute__((weak));

struct Trial {
  SweepInput in;
  double *forward;
  unsigned char *off_primary;
  size_t rows[2];
  unsigned workers[2];
  int witness, owner[2];
};

static omp_lock_t witness_lock;

#ifdef TEST_COMPILED_SWEEPS
using Kernel = void(int, const char *, const int *const *, const double *const *,
                    const double *const *, const double *, double *);
extern "C" Kernel sweep_forward, sweep_backward, sweep_pair;
extern "C" Kernel serial_forward, serial_backward, serial_sweeps;
extern "C" unsigned __real_GOMP_knc_sweep(const SweepInput *, Rows *, Rows *, void *);
static unsigned calls, actual_team;
extern "C" unsigned __wrap_GOMP_knc_sweep(const SweepInput *a, Rows *f, Rows *b, void *data) {
  ++calls;
  return actual_team = __real_GOMP_knc_sweep(a, f, b, data);
}

static bool compiled_cases(SweepInput a, double *expected) {
  Kernel *candidate[] = {sweep_forward, sweep_backward, sweep_pair};
  Kernel *serial[] = {serial_forward, serial_backward, serial_sweeps};
  bool ok = true;
  for (unsigned team : {4u, 8u}) {
    omp_set_num_threads(team);
    for (int k = 0; k < 3; ++k) {
      for (size_t i = 0; i < a.n; ++i) expected[i] = a.x[i] = (i % 23) / 8.0;
      calls = actual_team = 0;
      // The first call can build the schedule and fall back.
      for (int rep = 0; rep < 2; ++rep) {
        serial[k](a.n, a.counts, a.columns, a.values, a.diagonal, a.rhs, expected);
        candidate[k](a.n, a.counts, a.columns, a.values, a.diagonal, a.rhs, a.x);
        bool equal = !std::memcmp(a.x, expected, a.n * sizeof(double));
        ok &= equal && calls == unsigned(rep + 1) && (rep == 0 || actual_team == team);
        std::printf("kernel=%d rep=%d requested=%u actual=%u calls=%u bytes_equal=%d\n",
                    k, rep, team, actual_team, calls, equal);
      }
    }
  }
  return ok;
}
#endif

static __attribute__((noinline)) double row_value(const SweepInput &a, int i) {
  double sum = a.rhs[i], d = *a.diagonal[i];
  for (int j = 0; j < a.counts[i]; ++j)
    sum -= a.values[i][j] * a.x[a.columns[i][j]];
  return (sum + a.x[i] * d) / d;
}

static void serial_pair(const SweepInput &a, double *forward, unsigned directions) {
  if (directions & 1)
    for (size_t i = 0; i < a.n; ++i) a.x[i] = row_value(a, i);
  std::memcpy(forward, a.x, a.n * sizeof(double));
  if (directions & 2)
    for (size_t i = a.n; i != 0; --i) a.x[i-1] = row_value(a, i-1);
}

template<int direction>
static void run_rows(void *data, const int *ids, size_t count) {
  auto &t = *static_cast<Trial *>(data);
  if (!count) return;
  bool other = omp_get_thread_num() != 0;
  __atomic_fetch_add(&t.rows[direction], count, __ATOMIC_RELAXED);
  __atomic_fetch_or(&t.workers[direction], other ? 2u : 1u, __ATOMIC_RELAXED);
  for (size_t j = 0; j < count; ++j) {
    int row = ids[j];
    bool witness = row == t.witness;
    if (witness) omp_set_lock(&witness_lock);
    double value = row_value(t.in, row);
    if (witness && direction == 0) {
      // Give the backward owner time to read the old value if the
      // direction barrier is missing. Protect the witness even in that case.
      omp_unset_lock(&witness_lock);
      usleep(200000);
      omp_set_lock(&witness_lock);
    }
    t.in.x[row] = value;
    if (direction == 0) t.forward[row] = t.in.x[row];
    if (other) t.off_primary[row] |= 1u << direction;
    if (witness) {
      t.owner[direction] = omp_get_thread_num();
      omp_unset_lock(&witness_lock);
    }
  }
}

static bool check_runtime(const int columns[][3], const char *counts) {
  const int n = 6 * 8192;
  std::vector<char> lengths(n);
  std::vector<int> cols(3*n);
  std::vector<double> vals(3*n), rhs(n), oracle(n+1), x(n+1), forward(n), expected(n);
  std::vector<unsigned char> off_primary(n);
  std::vector<const int *> indices(n);
  std::vector<const double *> values(n), diagonal(n);
  for (int i = 0; i < n; ++i) {
    int point = i % 6;
    lengths[i] = i < n / 2 ? counts[point] : 1;
    indices[i] = &cols[3*i];
    values[i] = diagonal[i] = &vals[3*i];
    for (int j = 0; j < lengths[i]; ++j) {
      cols[3*i+j] = i - point + columns[point][j];
      vals[3*i+j] = j == 0 ? 3.25 : -0.375 * j;
    }
    rhs[i] = 1.0 + (i % 17) / 16.0;
  }

  SweepInput input{n, lengths.data(), indices.data(), values.data(), diagonal.data(),
                   rhs.data(), x.data(), 0, 0, nullptr};
  if (!GOMP_knc_sweep) std::puts("GOMP_knc_sweep absent");
  auto pair = [&](const char *name, bool schedule, int zero_row = -1,
                  int preset = 0, int witness = -1, unsigned directions = 3) {
    asm volatile ("fnstcw %0" : "=m"(input.control));
    for (int i = 0; i <= n; ++i) oracle[i] = x[i] = (i % 23) / 8.0;
    std::fill(off_primary.begin(), off_primary.end(), 0);
    SweepInput ref = input;
    ref.x = oracle.data();
    if (input.rhs == x.data() + 1) ref.rhs = oracle.data() + 1;
    feclearexcept(FE_ALL_EXCEPT);
    if (preset) feraiseexcept(preset);
    serial_pair(ref, expected.data(), directions);
    int ref_flags = fetestexcept(FE_ALL_EXCEPT);

    Trial t{input, forward.data(), off_primary.data(), {}, {}, witness, {-1, -1}};
    feclearexcept(FE_ALL_EXCEPT);
    if (preset) feraiseexcept(preset);
    Rows *f = directions & 1 ? run_rows<0> : GOMP_knc_sweep_absent;
    Rows *b = directions & 2 ? run_rows<1> : GOMP_knc_sweep_absent;
    unsigned team = GOMP_knc_sweep ? GOMP_knc_sweep(&t.in, f, b, &t) : 0;
    if (!team) serial_pair(input, forward.data(), directions);
    int flags = fetestexcept(FE_ALL_EXCEPT);
    bool fwd = !(directions & 1) || !std::memcmp(expected.data(), forward.data(), n * sizeof(double));
    bool back = !std::memcmp(oracle.data(), x.data(), n * sizeof(double));
    bool dispatched = schedule ? team > 1 : team == 0;
    for (unsigned d = 0; d < 2; ++d) {
      bool active = schedule && (directions & (1u << d));
      dispatched &= t.rows[d] == (active ? n : 0) && t.workers[d] == (active ? 3u : 0u);
    }
    if (witness >= 0) {
      dispatched &= t.owner[0] >= 0 && t.owner[1] >= 0 && t.owner[0] != t.owner[1];
      std::printf("boundary owners=%d/%d forward=%a backward=%a\n",
                  t.owner[0], t.owner[1], forward[witness], x[witness]);
    }
    bool fp = flags == ref_flags && (flags & preset) == preset && (zero_row < 0 ||
              ((ref_flags & FE_DIVBYZERO) && off_primary[zero_row] == 3));
    std::printf("%s team=%u rows=%zu/%zu forward=%d backward=%d flags=%x/%x pass=%d\n",
                name, team, t.rows[0], t.rows[1], fwd, back, flags, ref_flags,
                dispatched && fwd && back && fp);
    return dispatched && fwd && back && fp;
  };

  bool ok = pair("first sighting", false);
  ok &= pair("reuse", true);
  ok &= pair("forward only", true, -1, 0, -1, 1);
  ok &= pair("backward only", true, -1, 0, -1, 2);
  int original_round = fegetround();
  if (fesetround(FE_UPWARD)) return false;
  ok &= pair("upward with overflow preset", true, -1, FE_OVERFLOW);
  if (fesetround(original_round)) return false;
  // Row 3 used to read a later writer (4). Its new earlier writer (2)
  // is later than row 3 in the old forward schedule.
  cols[3*3+1] = 2;
  ok &= pair("column edited", false);
  ok &= pair("edited reuse", true);
  // Pick an actual non-primary row from both directions of the last pair.
  auto it = std::find(off_primary.begin(), off_primary.end(), 3);
  int zero_row = it == off_primary.end() ? n - 1 : int(it - off_primary.begin());
  vals[3*zero_row] = 0.0;
  ok &= pair("worker divide by zero", true, zero_row);
  vals[3*zero_row] = 3.25;
  cols[3*3+1] = n; // x[n] exists for serial, but is outside the local sweep.
  ok &= pair("nonlocal column", false);
  cols[3*3+1] = 2;

  // The isolated second half belongs to backward level zero. It shifts
  // this last forward sink to a different worker at the direction change.
  const int witness = n / 2 - 1;
  const double one = 1;
  diagonal[witness] = &one;
  vals[3*witness] = vals[3*witness+1] = 0;
  rhs[witness] = 1; // Each direction must publish one distinct increment.
  omp_init_lock(&witness_lock);
  ok &= pair("direction boundary after restoring column", true, -1, 0, witness);
  omp_destroy_lock(&witness_lock);
  input.rhs = x.data() + 1;
  ok &= pair("overlapping rhs", false);
#ifdef TEST_COMPILED_SWEEPS
  input.rhs = rhs.data();
  lengths[n-1] = 0;
  ok &= compiled_cases(input, oracle.data());
#endif
  return ok;
}
#endif

int main() {
  // Two rows of three grid points, numbered left to right, top to bottom.
  // Each point reads itself, its right neighbor and its neighbor above.
  // In the forward sweep, horizontal edges are WAR and vertical edges RAW.
  // Reversing the sweep reverses both edge families and their hazard types.
  const int columns[][3] = {{0, 1}, {1, 2}, {2},
                            {3, 4, 0}, {4, 5, 1}, {5, 2}};
  const int *indices[] = {columns[0], columns[1], columns[2],
                          columns[3], columns[4], columns[5]};
  const char counts[] = {2, 2, 1, 3, 3, 2};
  const int n = 6;
  for (int sweep = 0; sweep < 2; ++sweep) {
    const bool backward = sweep != 0;
    const std::vector<int> levels = symgs_levels(n, counts, indices, backward);
    if (levels.size() != n) {
      std::fprintf(stderr, "Expected a level for each of the six points\n");
      return 1;
    }
    for (int i = 0; i < n; ++i) {
      const int distance = i % 3 + i / 3;
      const int expected = backward ? 3 - distance : distance;
      if (levels[i] != expected) {
        std::fprintf(stderr, "%s row %d: expected %d, got %d\n",
                     backward ? "backward" : "forward", i, expected, levels[i]);
        return 1;
      }
    }
  }
#ifdef TEST_RUNTIME_SWEEPS
  return !check_runtime(columns, counts);
#else
  return 0;
#endif
}
