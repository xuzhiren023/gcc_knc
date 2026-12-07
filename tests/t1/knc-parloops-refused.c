// S15-96: loops that automatic parallelization must leave serial.
// index_write: the store goes through the index array, so two rows may write
// the same element.
// no_proof: HPCG's row loop as written; nothing shows that y is distinct from
// the arrays that are read (that needs a run-time check, S15-93).
// carried: rho is summed in the x87 registers and stays there, at 80 bits,
// across the second loop.  A fork is a call, and a call would store rho as a
// double: the quotient would differ from the serial program's.  With the
// carry turned off (the debug counter) the loop must be refused.
// used_inside: the same sum is used by the loop itself, so it would reach
// the workers through memory, rounded; refused with or without the carry.
// options: -O3 -march=knc -ftree-parallelize-loops=60 -fopt-info-loop-optimized-missed -fdbg-cnt=parloops_excess_carry:0
// scan-asm-not: GOMP_parallel
// scan-output: knc-parloops-refused\.c:53:\d+: missed: not parallelized: .*excess precision is live across
// scan-output: knc-parloops-refused\.c:65:\d+: missed: not parallelized: .*excess precision is used in
extern double A[100000], P[100000], Q[100000];
extern int R[100001], C[100000];

void
index_write (int n)
{
  for (int j = 0; j < n; j++)
    {
      double sum = 0.0;
      for (int k = R[j]; k < R[j + 1]; k++)
	sum += A[k] * P[C[k]];
      Q[C[j]] = sum;
    }
}

void
no_proof (int n, const int *nnz, const double *const *vals,
	  const int *const *inds, const double *x, double *y)
{
  for (int i = 0; i < n; i++)
    {
      double sum = 0.0;
      const double *v = vals[i];
      const int *c = inds[i];
      for (int k = 0; k < nnz[i]; k++)
	sum += v[k] * x[c[k]];
      y[i] = sum;
    }
}

double
carried (int n, double *restrict x, const double *restrict y,
	 const double *restrict w)
{
  double rho = 0.0;
  for (int i = 0; i < n; i++)
    rho += w[i] * w[i];
  for (int i = 0; i < n; i++)
    x[i] = y[i] + 1.0;
  return rho / w[0];
}

double
used_inside (int n, double *restrict x, const double *restrict y,
	     const double *restrict w)
{
  double rho = 0.0;
  for (int i = 0; i < n; i++)
    rho += w[i] * w[i];
  for (int i = 0; i < n; i++)
    x[i] = y[i] * rho;
  return rho;
}
