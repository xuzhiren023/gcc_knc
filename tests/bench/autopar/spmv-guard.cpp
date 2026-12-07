// Link HPCG's serial ComputeSPMV_ref under the name serial_spmv for the oracle.
#include "ComputeSPMV_ref.hpp"
#include "GenerateProblem_ref.hpp"
#include "SetupHalo_ref.hpp"
#include <omp.h>
#include <cstdio>
#include <cstring>
#ifdef PHINIX_CANARY
#include <unistd.h>
#endif
#ifdef __k1om__
#include <cstdint>
#include <vector>
#endif

int serial_spmv(const SparseMatrix &, Vector &, Vector &);

static unsigned dispatches;
static bool overlapping;
static int expected_workers, actual_workers;
#ifdef ADAPTIVE_SPMV
static unsigned inspectors, compute_request;
static unsigned long long inspected_entries;
static double inspection_seconds, compute_seconds;
extern "C" bool __real_GOMP_knc_autopar_inspect(
    size_t, const void *, const void *, const void *, const void *, const void *, unsigned, unsigned *, unsigned long long *);
extern "C" bool __wrap_GOMP_knc_autopar_inspect(
    size_t rows, const void *counts, const void *values, const void *indices,
    const void *x, const void *y, unsigned requested, unsigned *team, unsigned long long *total) {
  unsigned actual;
  double start = omp_get_wtime();
  bool allowed = __real_GOMP_knc_autopar_inspect(
      rows, counts, values, indices, x, y, requested, &actual, total);
  if (team) *team = actual;
  if (!overlapping) {
    inspectors = actual;
    inspected_entries = allowed ? *total : 0;
    compute_request = 0;
    inspection_seconds = omp_get_wtime() - start;
  }
  return allowed;
}
#endif
struct Body {
  void (*run)(void *);
  void *data;
};
static void count_workers(void *arg) {
  Body &body = *static_cast<Body *>(arg);
  if (omp_get_thread_num() == 0) actual_workers = omp_get_num_threads();
  body.run(body.data);
}
extern "C" void __real_GOMP_parallel(void (*)(void *), void *, unsigned, unsigned);
extern "C" void __wrap_GOMP_parallel(void (*body)(void *), void *data,
                                    unsigned threads, unsigned flags) {
  ++dispatches;
  // An unexpected dispatch must fail the test without racing on the fixture.
#ifdef ADAPTIVE_SPMV
  const bool observe = true;
#else
  const bool observe = expected_workers != 0;
#endif
  if (observe && !overlapping) {
    Body call = {body, data};
#ifdef ADAPTIVE_SPMV
    compute_request = threads ? threads : omp_get_max_threads();
    double start = omp_get_wtime();
#endif
    __real_GOMP_parallel(count_workers, &call, threads, flags);
#ifdef ADAPTIVE_SPMV
    compute_seconds = omp_get_wtime() - start;
#endif
  } else {
    __real_GOMP_parallel(body, data, overlapping ? 1 : threads, flags);
  }
}

#ifdef __k1om__
extern "C" bool GOMP_knc_indirect_row_guard_team(size_t, const void *, const void *,
                                                const void *, const void *, const void *,
                                                unsigned, unsigned *);

#ifdef PHINIX_CANARY
extern "C" decltype(GOMP_knc_indirect_row_guard_team) __real_GOMP_knc_indirect_row_guard_team;
extern "C" unsigned long long GOMP_knc_phinix_begin();
extern "C" bool __wrap_GOMP_knc_indirect_row_guard_team(
    size_t n, const void *counts, const void *values, const void *indices,
    const void *x, const void *y, unsigned workers, unsigned *actual) {
  unsigned inspectors = 0;
  if (!actual) actual = &inspectors;
  const auto start = GOMP_knc_phinix_begin();
  const bool pass = __real_GOMP_knc_indirect_row_guard_team(
      n, counts, values, indices, x, y, workers, actual);
  const auto inspection = GOMP_knc_phinix_begin() - start;
  // Make omitted guard time distinguishable from compute time on both paths.
  usleep(100000);
  std::printf("S100_GUARD %s %llu %llu %u\n", pass ? "parallel" : "guard-serial",
              inspection, GOMP_knc_phinix_begin() - start, *actual);
  return pass;
}
#endif

static bool overlap_exact(const char *name, const Vector &out, const Vector &oracle) {
  const bool exact = std::memcmp(out.values, oracle.values,
                                 out.localLength * sizeof(double)) == 0;
  std::printf("overlap %s teams=%u exact=%d\n", name, dispatches, exact);
  return dispatches == 0 && exact;
}

static bool check_partial_overlaps(SparseMatrix &matrix, Vector &input) {
  const int rows = matrix.localNumberOfRows;
  std::vector<double> trial(rows + 1), reference(rows + 1);
  std::memcpy(trial.data(), input.values, rows * sizeof(double));
  reference = trial;
  Vector x = input, serial_x = input;
  x.values = trial.data();
  serial_x.values = reference.data();
  Vector y{rows, x.values + 1, nullptr}, serial_y{rows, serial_x.values + 1, nullptr};
  serial_spmv(matrix, serial_x, serial_y);
  dispatches = 0;
  ComputeSPMV_ref(matrix, x, y);
  const bool shifted = overlap_exact("shifted-x", y, serial_y);

  // The last row reads both halves of its value span after earlier rows fill Y.
  // Put X after Y and use positive dyadic values so swapping the row tables
  // cannot reject on the values' bit patterns when they are read as columns.
  for (int i = 0; i < rows; ++i)
    for (int j = 0; j < matrix.nonzerosInRow[i]; ++j) {
      double &value = matrix.matrixValues[i][j];
      if (value < 0) value = -value;
    }
  const int count = matrix.nonzerosInRow[rows - 1];
  const int half = (count + 1) / 2;
  double *&last = matrix.matrixValues[rows - 1];
  double *saved = last;
  trial.resize(2 * rows + half);
  std::memcpy(trial.data(), saved, count * sizeof(double));
  std::memcpy(trial.data() + rows + half, input.values, rows * sizeof(double));
  reference = trial;
  y.values = trial.data() + half;
  serial_y.values = reference.data() + half;
  x.values = y.values + rows;
  serial_x.values = serial_y.values + rows;
  last = reference.data();
  serial_spmv(matrix, serial_x, serial_y);
  last = trial.data();
  dispatches = 0;
  ComputeSPMV_ref(matrix, x, y);
  last = saved;
  return overlap_exact("row-values", y, serial_y) && shifted;
}

static bool rejected(const char *name, size_t rows, const int8_t *counts,
                     const double *const *values, const int32_t *const *indices,
                     const double *x, const void *y, unsigned workers) {
  unsigned actual = 0;
  const bool accepted = GOMP_knc_indirect_row_guard_team(rows, counts, values, indices,
                                                         x, y, workers, &actual);
  std::printf("guard %s accepted=%d inspectors=%u\n", name, accepted, actual);
  return !accepted && actual == (workers == 1 ? 0 : workers);
}

static bool check_inspection() {
  alignas(double) int8_t count[sizeof(double)] = {2};
  alignas(double) int32_t columns[2] = {};
  const double x = 0, row[2] = {};
  const double *values[] = {row};
  const int32_t *indices[] = {columns};
  bool ok = rejected("counts", 1, count, values, indices, &x, count, 1);
  ok = rejected("value-table", 1, count, values, indices, &x, values, 1) && ok;
  ok = rejected("index-table", 1, count, values, indices, &x, indices, 1) && ok;
  ok = rejected("row-indices", 1, count, values, indices, &x, columns, 1) && ok;

  // Worker zero owns 4097 rows. Only the last of those rows reads in Y.
  const size_t rows = 15 * 4096 + 1;
  const int32_t late_column = 1;
  const std::vector<int8_t> all_counts(rows, 1);
  const std::vector<const double *> all_values(rows, row);
  std::vector<const int32_t *> all_indices(rows, columns);
  all_indices[4096] = &late_column;
  const std::vector<double> buffer(rows + 1);
  return rejected("remainder-tail", rows, all_counts.data(), all_values.data(),
                  all_indices.data(), buffer.data(), buffer.data() + 1, 15) && ok;
}
#endif

int main(int argc, char **argv) {
#ifdef ADAPTIVE_SPMV
  const int small_side = 16;
  const bool fine = argc >= 2 && std::strcmp(argv[1], "104") == 0;
  if (argc == 3 && fine) {
    if (std::strcmp(argv[2], "60") == 0) expected_workers = 60;
    if (std::strcmp(argv[2], "120") == 0) expected_workers = 120;
    if (std::strcmp(argv[2], "180") == 0) expected_workers = 180;
    if (std::strcmp(argv[2], "240") == 0) expected_workers = 240;
  }
  if (argc != 1 && (!fine || (argc != 2 && !expected_workers))) return 2;
#else
  const bool fine = argc == 2 && std::strcmp(argv[1], "104") == 0;
#ifdef PHINIX_CANARY
  const int small_side = 32;
  const char *small_arg = "32";
#else
  const int small_side = 16;
  const char *small_arg = "16";
#endif
  if (argc == 3 && std::strcmp(argv[1], small_arg) == 0) {
    if (std::strcmp(argv[2], "3") == 0) expected_workers = 3;
    if (std::strcmp(argv[2], "15") == 0) expected_workers = 15;
    if (std::strcmp(argv[2], "60") == 0) expected_workers = 60;
  }
  if (argc != 1 && !fine && !expected_workers) return 2;
#endif
  const int side = fine ? 104 : small_side;
  omp_set_dynamic(0);
#ifdef ADAPTIVE_SPMV
  if (expected_workers) omp_set_num_threads(expected_workers);
#else
  if (!fine) omp_set_num_threads(expected_workers ? expected_workers : 2);
#endif
  Geometry *geometry = new Geometry();
  geometry->size = geometry->npx = geometry->npy = geometry->npz = 1;
  geometry->nx = geometry->ny = geometry->nz = side;
  geometry->gnx = geometry->gny = geometry->gnz = side;
  SparseMatrix matrix;
  InitializeSparseMatrix(matrix, geometry);
  GenerateProblem_ref(matrix, 0, 0, 0);
  SetupHalo_ref(matrix);

  const int rows = matrix.localNumberOfRows;
  Vector input, result, expected;
  InitializeVector(input, rows);
  InitializeVector(result, rows);
  InitializeVector(expected, rows);
  for (int i = 0; i < rows; ++i) {
    input.values[i] = (i % 19 - 7) / 13.0;
    result.values[i] = -1000.0;
    // Keep the in-place recurrence bounded in both implementations.
    for (int j = 0; j < matrix.nonzerosInRow[i]; ++j)
      matrix.matrixValues[i][j] /= 64.0;
  }
  const size_t bytes = rows * sizeof(double);
  double start = omp_get_wtime();
  serial_spmv(matrix, input, expected);
  double serial_seconds = omp_get_wtime() - start;
  dispatches = 0;
  start = omp_get_wtime();
  ComputeSPMV_ref(matrix, input, result);
  double candidate_seconds = omp_get_wtime() - start;
  const bool exact_disjoint = std::memcmp(result.values, expected.values, bytes) == 0;
  const unsigned disjoint_teams = dispatches;
#ifdef ADAPTIVE_SPMV
  const bool matching = compute_request == static_cast<unsigned>(actual_workers)
                        && (!fine || (inspectors > 1 && inspectors == compute_request
                                      && inspected_entries == (unsigned long long)matrix.localNumberOfNonzeros))
                        && (!expected_workers || actual_workers == expected_workers);
  std::printf("rows=%d inspectors=%u compute_request=%u compute_actual=%d inspected_entries=%llu\n",
              rows, inspectors, compute_request, actual_workers, inspected_entries);
#endif

  std::memcpy(expected.values, input.values, bytes);
  serial_spmv(matrix, expected, expected);
  overlapping = true;
  dispatches = 0;
  ComputeSPMV_ref(matrix, input, input);
  const bool exact_in_place = std::memcmp(input.values, expected.values, bytes) == 0;
  std::printf("disjoint teams=%u exact=%d; in-place teams=%u exact=%d\n",
              disjoint_teams, exact_disjoint, dispatches, exact_in_place);
  if (fine)
    std::printf("rows=%d workers=%d serial_s=%.9f guarded_s=%.9f\n",
                rows, omp_get_max_threads(), serial_seconds, candidate_seconds);
  if (expected_workers)
    std::printf("rows=%d expected_workers=%d actual_workers=%d\n",
                rows, expected_workers, actual_workers);
  bool ok = dispatches == 0 && exact_disjoint && exact_in_place;
#ifdef ADAPTIVE_SPMV
  ok = ok && matching && disjoint_teams == (compute_request != 0);
  if (ok && expected_workers) {
    double guard = 0, compute = 0;
    overlapping = false;
    Vector trial = expected;
    std::memcpy(input.values, result.values, bytes);
    serial_spmv(matrix, input, trial);
    for (int i = 0; i < 3; ++i) {
      dispatches = 0;
      ComputeSPMV_ref(matrix, input, result);
      ok = ok && dispatches == 1 && inspectors == compute_request
           && actual_workers == expected_workers
           && std::memcmp(trial.values, result.values, bytes) == 0;
      guard += inspection_seconds;
      compute += compute_seconds;
    }
    if (ok)
      std::printf("S101_DENSITY workers=%d samples=3 exact=1 guard_s=%.9f compute_s=%.9f\n",
                  expected_workers, guard / 3, compute / 3);
  }
#else
  ok = ok && disjoint_teams == 1 && actual_workers == expected_workers;
#ifdef __k1om__
  if (expected_workers)
    ok = check_partial_overlaps(matrix, input) && ok;
  if (expected_workers == 15)
    ok = check_inspection() && ok;
#endif
#endif
  DeleteVector(input);
  DeleteVector(result);
  DeleteVector(expected);
  DeleteMatrix(matrix);
  return !ok;
}
