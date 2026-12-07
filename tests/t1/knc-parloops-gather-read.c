// S15-96: row loops whose only unanalyzable accesses are reads must be
// parallelized as outer loops, each row's sum left serial and in order.
// hpcg_shape: the first two reads may overlap each other (no restrict), which
// is harmless; the only write goes through a restrict pointer.
// descriptor_shape: every base pointer is loaded from a restrict-qualified
// field of a global descriptor (what gfortran builds for module allocatable
// arrays); the loads that PRE moves out of the loops must stay distinguishable.
// carried: rho is summed in the x87 registers and is live across the second
// loop; it must cross the fork in XFmode (fstpt, fldt), not as a double.
// options: -O3 -march=knc -ftree-parallelize-loops=60 -fopt-info-loop-optimized
// scan-output: knc-parloops-gather-read\.c:21:\d+: optimized: parallelizing outer loop
// scan-output: knc-parloops-gather-read\.c:47:\d+: optimized: parallelizing outer loop
// scan-output: knc-parloops-gather-read\.c:67:\d+: optimized: parallelizing inner loop
// scan-asm-func carried: ^[ \t]*fstpt[ \t]+(-?\d*\(%r(?:sp|bp)\))[ \t]*$[\s\S]*?^[ \t]*call[ \t]+GOMP_parallel[ \t]*$[\s\S]*?^[ \t]*fldt[ \t]+\1[ \t]*$
// scan-asm-func hpcg_shape: call\s+GOMP_parallel
// scan-asm-func descriptor_shape: call\s+GOMP_parallel
void
hpcg_shape (int n, const int *nnz, const double *const *vals,
	    const int *const *inds, const double *x, double *restrict y)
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

struct dvec { double *restrict data; long n; };
struct ivec { int *restrict data; long n; };
extern struct dvec val, p, q, r;
extern struct ivec rowstr, colidx;

void
descriptor_shape (int n, int m)
{
  for (int j = 0; j < m; j++)
    {
      q.data[j] = 0.0;
      p.data[j] = r.data[j];
    }
  for (int it = 0; it < 4; it++)
    {
      for (int j = 0; j < n; j++)
	{
	  double sum = 0.0;
	  for (int k = rowstr.data[j]; k < rowstr.data[j + 1]; k++)
	    sum += val.data[k] * p.data[colidx.data[k]];
	  q.data[j] = sum;
	}
      for (int j = 0; j < n; j++)
	p.data[j] = q.data[j] + r.data[j];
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
