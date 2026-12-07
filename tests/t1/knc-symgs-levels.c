// options: -O3 -march=knc -ftree-parallelize-loops=4 -fvect-cost-model=unlimited -fdump-tree-optimized=stderr -DSTORE_BETWEEN_SWEEPS
// scan-output: ^;; Function sweep_forward \((?:(?!^;; Function)[\s\S])*?\bGOMP_knc_sweep \(
// scan-output: ^;; Function sweep_backward \((?:(?!^;; Function)[\s\S])*?\bGOMP_knc_sweep \(
// scan-output: GOMP_knc_sweep \([^,]+, sweep_pair\._loopfn\.\d+, GOMP_knc_sweep_absent,[\s\S]*?GOMP_knc_sweep \([^,]+, GOMP_knc_sweep_absent, sweep_pair\._loopfn\.\d+,
// scan-output-not: GOMP_knc_sweep \([^,]+, sweep_pair\._loopfn\.\d+, sweep_pair\._loopfn\.
// scan-asm-not: ^sweep_\w+\._loopfn\.\d+:(?:(?!^[ \t]*\.size\b)[\s\S])*?^[ \t]+v\w*(?:pd|ps)\b

static inline void
update (int i, const char *counts, const int *const *cols,
        const double *const *vals, const double *const *diag,
        const double *rhs, double *x)
{
  const int *indices = cols[i];
  const double *values = vals[i];
  int count = counts[i];
  double d = *diag[i], sum = rhs[i];
  for (int j = 0; j < count; ++j)
    sum -= values[j] * x[indices[j]];
  x[i] = (sum + x[i] * d) / d;
}

void
sweep_forward (int n, const char *counts, const int *const *cols,
               const double *const *vals, const double *const *diag,
               const double *rhs, double *x)
{
  for (int i = 0; i < n; ++i)
    update (i, counts, cols, vals, diag, rhs, x);
}

void
sweep_backward (int n, const char *counts, const int *const *cols,
                const double *const *vals, const double *const *diag,
                const double *rhs, double *x)
{
  for (int i = n - 1; i >= 0; --i)
    update (i, counts, cols, vals, diag, rhs, x);
}

void
sweep_pair (int n, const char *counts, const int *const *cols,
            const double *const *vals, const double *const *diag,
            const double *rhs, double *x)
{
  for (int i = 0; i < n; ++i)
    update (i, counts, cols, vals, diag, rhs, x);
#ifdef STORE_BETWEEN_SWEEPS
  if (n > 0)
    x[0] = 1.0;
#endif
  for (int i = n - 1; i >= 0; --i)
    update (i, counts, cols, vals, diag, rhs, x);
}
