// S15-117: tile gram's output loops under a run-time disjoint-range check.
// Each output cell keeps the original arithmetic and reduction order.
// rowsub and fwd exercise the scalar reduction nests reserved for S15-125.
// observed stores partial sums and inplace reads other cells of its output.
// The pass leaves those four nests alone.
// The tiling diagnostic points at gram's step loop.
// Check the diagnostic and assemble the resulting code for KNC.
// options: -O3 -march=knc -fopt-info-loop-optimized
// scan-output: :20:\d+: optimized: column walk: loop nest tiled over its outputs behind a check of 1 address range pair
// scan-output-not: :(5[6-9]|6[0-9]|7[0-9]):\d+: optimized: column walk
// scan-output-not: :(3[0-9]|4[0-9]):\d+: optimized: column walk
// scan-asm-func observed: \bfsubr?p?l?\b
// scan-asm-func inplace: \bret\b
#define N 512

/* Input build: each b[r][s] is one sum over t; the s loop walks a column of a.  */
void
gram (double b[N][N], const double a[N][N])
{
  for (int t = 0; t < N; t++)
    for (int r = 0; r < N; r++)
      for (int s = 0; s < N; s++)
	b[r][s] += a[r][t] * a[s][t];
}

/* Rectangular: every output of row i takes the same i steps.  */
void
rowsub (double a[N][N], int i, int n)
{
  for (int j = i; j < n; j++)
    {
      double w = a[i][j];
      for (int k = 0; k < i; k++)
	w -= a[i][k] * a[k][j];
      a[i][j] = w;
    }
}

/* Triangular: output j takes j steps and its multipliers are earlier outputs.  */
void
fwd (double a[N][N], int i)
{
  for (int j = 0; j < i; j++)
    {
      double w = a[i][j];
      for (int k = 0; k < j; k++)
	w -= a[i][k] * a[k][j];
      a[i][j] = w / a[j][j];
    }
}

/* Observable intermediate: every partial sum is stored.  */
void
observed (double a[N][N], double *trace, int i, int n)
{
  for (int j = i; j < n; j++)
    {
      double w = a[i][j];
      for (int k = 0; k < i; k++)
	{
	  w -= a[i][k] * a[k][j];
	  trace[k] = w;
	}
      a[i][j] = w;
    }
}

/* Real dependence: the cells read are cells the nest writes.  */
void
inplace (double a[N][N])
{
  for (int t = 0; t < N; t++)
    for (int r = 0; r < N; r++)
      for (int s = 0; s < N; s++)
	a[r][s] += a[r][t] * a[s][t];
}
