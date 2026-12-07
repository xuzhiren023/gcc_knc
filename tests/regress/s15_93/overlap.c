/* S15-93 card test: loops parallelized behind a run-time overlap check give the
   serial answer on every call, and a call whose arguments overlap runs the
   serial loop (no team is started).

   One source, three objects (tools/s15_93.py card):
     -DS93_KERNELS=par -O3 -march=knc -ftree-parallelize-loops=60   the code under test
     -DS93_KERNELS=ser -O3 -march=knc                               the serial reference
     (no macro)                                                     this driver
   linked with -Wl,--wrap=GOMP_parallel, so the driver counts the teams each call
   starts.  A call passes when the whole pool has the serial reference's bytes
   and it forked exactly when its ranges are disjoint.  Prints one line per call
   and "S15-93 overlap: PASS" or "FAIL n"; the exit status is 1 on any failure.
   Runs well under a second; one process, the kernels use the 60 threads
   -ftree-parallelize-loops gives them.  */

#ifdef S93_KERNELS
#define CAT2(a, b) a##_##b
#define CAT(a, b) CAT2 (a, b)
#define K(name) CAT (S93_KERNELS, name)

/* Five-point stencil from A into B; rows 1 .. n-2, columns 1 .. m-2.  */
__attribute__ ((noinline)) void
K (stencil) (double *b, const double *a, long n, long m)
{
  for (long i = 1; i < n - 1; i++)
    for (long j = 1; j < m - 1; j++)
      b[i * m + j] = 0.2 * (a[i * m + j] + a[i * m + j - 1] + a[i * m + j + 1]
			    + a[(i + 1) * m + j] + a[(i - 1) * m + j]);
}

/* y = A x with an in-order sum per row.  */
__attribute__ ((noinline)) void
K (rows) (double *y, const double *a, const double *x, long n, long m)
{
  for (long i = 0; i < n; i++)
    {
      double s = 0;
      for (long j = 0; j < m; j++)
	s += a[i * m + j] * x[j];
      y[i] = s;
    }
}

/* Rows of S copied to D in reverse order: the source address decreases.  */
__attribute__ ((noinline)) void
K (back) (double *d, const double *s, long n, long m)
{
  for (long i = 0; i < n; i++)
    for (long j = 0; j < m; j++)
      d[i * m + j] = s[(n - 1 - i) * m + j] + 1.0;
}

#else
#include <stdio.h>
#include <string.h>

#define N 240	/* rows: above the 2 x 60 iterations parloops asks of an outer loop */
#define M 64
#define NM (N * M)
#define POOL (4 * NM)

void par_stencil (double *, const double *, long, long);
void ser_stencil (double *, const double *, long, long);
void par_rows (double *, const double *, const double *, long, long);
void ser_rows (double *, const double *, const double *, long, long);
void par_back (double *, const double *, long, long);
void ser_back (double *, const double *, long, long);

static long forks;
void __real_GOMP_parallel (void (*) (void *), void *, unsigned, unsigned);
void
__wrap_GOMP_parallel (void (*fn) (void *), void *data, unsigned threads,
		      unsigned flags)
{
  forks++;
  __real_GOMP_parallel (fn, data, threads, flags);
}

static double first[POOL], ser[POOL], par[POOL];
static int failures;

/* KERNEL: 0 stencil, 1 rows, 2 back.  The read array starts at pool + NM, the
   written one SHIFT elements after it; rows reads x at pool + XAT.  FORK says
   whether the ranges the guard compares are disjoint.  */
static void
call (int kernel, const char *what, long shift, long xat, int fork)
{
  static const char *const name[] = { "stencil", "rows", "back" };
  memcpy (ser, first, sizeof first);
  memcpy (par, first, sizeof first);
  long before = forks;
  if (kernel == 0)
    {
      ser_stencil (ser + NM + shift, ser + NM, N, M);
      par_stencil (par + NM + shift, par + NM, N, M);
    }
  else if (kernel == 1)
    {
      ser_rows (ser + NM + shift, ser + NM, ser + xat, N, M);
      par_rows (par + NM + shift, par + NM, par + xat, N, M);
    }
  else
    {
      ser_back (ser + NM + shift, ser + NM, N, M);
      par_back (par + NM + shift, par + NM, N, M);
    }
  long forked = forks - before;
  int same = memcmp (ser, par, sizeof ser) == 0;
  int changed = memcmp (ser, first, sizeof ser) != 0;
  int ok = same && changed && forked == fork;
  failures += !ok;
  printf ("S15-93 %-7s %-28s %s forks=%ld (want %d) %s\n", name[kernel], what,
	  same ? "bytes equal serial" : "BYTES DIFFER", forked, fork,
	  ok ? "ok" : "FAIL");
}

int
main (void)
{
  unsigned long long seed = 20261122;
  for (long i = 0; i < POOL; i++)
    {
      seed = seed * 6364136223846793005ULL + 1442695040888963407ULL;
      first[i] = (double) (long long) (seed >> 20) / 1048576.0 - 3.0e6;
    }

  /* Stencil: reads elements 1 .. NM-2 of A, writes M+1 .. NM-M-2 of B.  */
  call (0, "apart, after", NM, 0, 1);
  call (0, "apart, before", -NM, 0, 1);
  call (0, "touching (end == start)", NM - M - 2, 0, 1);
  call (0, "one element shared", NM - M - 3, 0, 0);
  call (0, "in place", 0, 0, 0);
  call (0, "one row down", M, 0, 0);
  call (0, "one row up", -M, 0, 0);
  /* Rows: reads A (NM elements) and x (M elements), writes N elements of y.  */
  call (1, "apart", 2 * NM, 0, 1);
  call (1, "y touching the end of A", NM, 3 * NM, 1);
  call (1, "y inside A", 5, 0, 0);
  call (1, "y is x", -NM, 0, 0);
  call (1, "y one element into x", -NM + M - 1, 0, 0);
  call (1, "y touching the end of x", -NM + M, 0, 1);
  /* Back: reads all of S downwards, writes all of D upwards.  */
  call (2, "apart, after", NM, 0, 1);
  call (2, "apart, before", -NM, 0, 1);
  call (2, "one element shared", NM - 1, 0, 0);
  call (2, "in place", 0, 0, 0);

  if (failures)
    printf ("S15-93 overlap: FAIL %d\n", failures);
  else
    printf ("S15-93 overlap: PASS\n");
  return failures != 0;
}
#endif
