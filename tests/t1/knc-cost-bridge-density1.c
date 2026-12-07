// S15-75: the memory bridge (vec_to_scalar, scalar_to_vec) costs the same
// at every thread density.  At --param=knc-threads-per-core=1 an in-order
// FP reduction and a stride-2 store stay vectorized, as they are at the
// default density 4 (S15-44, docs/research/s15-44-density-param.md).
// s += x[i] * x[i] alone stays scalar at density 4 too, so the reduction
// carries one more operation (a norm of a difference).
// options: -mphinix --param=knc-threads-per-core=1 -fopt-info-vec-optimized
// scan-output: knc-cost-bridge-density1\.c:17:\d+: optimized: loop vectorized
// scan-output: knc-cost-bridge-density1\.c:30:\d+: optimized: loop vectorized

double
sum_squared_difference (const double *x, const double *y, int n)
{
  /* No -ffast-math: the sum is in order, so the vector loop adds its lanes
     one by one through the memory bridge.  */
  double s = 0;
  for (int i = 0; i < n; i++)
    {
      double d = x[i] - y[i];
      s += d * d;
    }
  return s;
}

void
store_stride2 (double *restrict y, const double *restrict x, double a,
               double b, int n)
{
  /* Each lane of the vector result is stored on its own.  */
  for (int i = 0; i < n; i++)
    y[2 * i] = a * x[i] + b;
}
