// S15-93: a loop that parloops refused only because two pointers may overlap is
// parallelized behind a run-time check of the address ranges, and the serial loop
// stays as the other branch.  A call whose overlap is visible at compile time
// (shifted, inlined) must stay serial with no guard: that dependence is real.
// options: -O3 -march=knc -ftree-parallelize-loops=60 -fopt-info-loop-optimized -fdump-tree-parloops2=stderr
// scan-output: :19:\d+: optimized: parallelizing outer loop \d+ if 1 pair of address ranges does not overlap
// scan-output: :30:\d+: optimized: parallelizing outer loop \d+ if 2 pairs of address ranges do not overlap
// scan-output-not: :41:\d+: optimized: parallelizing
// scan-asm-func stencil: call\s+GOMP_parallel
// scan-asm-func stencil: \bvmulpd\b
// scan-asm-func rows: call\s+GOMP_parallel
// scan-asm-func shifted: \bret\b

/* One pair (a, b); the strides are run-time values, so the range ends are
   computed at run time.  vmulpd in the function itself is the serial copy.  */
void
stencil (double *b, const double *a, long n, long m)
{
  for (long i = 1; i < n - 1; i++)
    for (long j = 1; j < m - 1; j++)
      b[i * m + j] = 0.2 * (a[i * m + j] + a[i * m + j - 1] + a[i * m + j + 1]
			    + a[(i + 1) * m + j] + a[(i - 1) * m + j]);
}

/* Two pairs (y, a) and (y, x): a and x are only read.  The in-order sum of a
   row stays inside one iteration.  */
void
rows (double *y, const double *a, const double *x, long n, long m)
{
  for (long i = 0; i < n; i++)
    {
      double s = 0;
      for (long j = 0; j < m; j++)
	s += a[i * m + j] * x[j];
      y[i] = s;
    }
}

static inline __attribute__ ((always_inline)) void
recur (double *d, const double *s, long n)
{
  for (long i = 0; i < n; i++)
    d[i] = s[i] * 0.5 + 1.0;
}

void
shifted (double *p, long n)
{
  recur (p + 1, p, n);
}

// With reporting, the same serial stencil must supply the vmulpd checked above.
// Parloops dumps the parallel and serial multiplies before outlining. A third
// multiply is a private arithmetic loop that can round differently when timed.
// options: -O3 -march=knc -ftree-parallelize-loops=60 -fopt-info-loop-optimized -fdump-tree-parloops2=stderr -mknc-phinix-region-report
// scan-output-not: ^;; Function stencil \((?:(?:(?!^;; Function )[\s\S])*? \* 2\.\d+e-1;){3}
