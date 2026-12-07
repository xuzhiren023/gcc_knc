/* S16-289: range-proved loop versioning (a) and the alias-point split (b).
   knc-range-version.py has the C++ and Fortran forms.  */
// options: -O2 -march=knc -fopt-info-optimized

void abort (void);

struct grid { int nx, ny; double *v; };

/* (a) A bounds trap guards each row update; the copy without it vectorizes.  */
void
smooth (struct grid *out, const struct grid *in, int i)
{
  for (int j = 1; j < out->ny - 1; j++)
    {
      if (j + 1 >= in->ny || i >= in->nx)
	abort ();
      out->v[i * out->ny + j]
	= 0.5 * (in->v[i * in->ny + j - 1] + in->v[i * in->ny + j + 1]);
    }
}
// scan-output: knc-range-version\.c:13:\d+: optimized: loop versioned on a range check of 1 exit
// scan-output: knc-range-version\.c:13:\d+: optimized: loop vectorized

/* (b) A min-plus relaxation: d[i][k] is written at j == k only.  Head vectorizes it behind an overlap check with d[i][k] that always fails; the pieces before and after j == k each vectorize.  */
void
relax (int n, int *d, int i, int k)
{
  for (int j = 0; j < n; j++)
    if (d[i * n + k] + d[k * n + j] < d[i * n + j])
      d[i * n + j] = d[i * n + k] + d[k * n + j];
}
// scan-output: knc-range-version\.c:28:\d+: optimized: loop split at the iteration
// scan-output: knc-range-version\.c:28:\d+: optimized: loop vectorized using(.|\n)*knc-range-version\.c:28:\d+: optimized: loop vectorized using

/* A store without a known step is not split.  */
void
scatter (int n, int *d, const int *idx, int i)
{
  for (int j = 0; j < n; j++)
    d[idx[j]] += d[i];
}
// scan-output-not: knc-range-version\.c:39:\d+: optimized: loop split
