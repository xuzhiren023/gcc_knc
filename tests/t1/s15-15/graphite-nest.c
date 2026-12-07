/* S15-15: -floop-nest-optimize (graphite, isl) must compile a dense nest for -march=knc.
   Without isl the driver stops with "isl is not available".  This is the S15-10 gemm
   nest (i-k-j, j contiguous) over fixed-size arrays, so dependences are known.
   Built by tools/check.py --graphite with -O3 -floop-nest-optimize -fopt-info-optimized.  */
#define N 512
static double A[N][N], B[N][N], C[N][N];

void
gemm (double alpha, double beta)
{
  for (int i = 0; i < N; i++)
    {
      for (int j = 0; j < N; j++)
        C[i][j] *= beta;
      for (int k = 0; k < N; k++)
        for (int j = 0; j < N; j++)
          C[i][j] += alpha * A[i][k] * B[k][j];
    }
}
