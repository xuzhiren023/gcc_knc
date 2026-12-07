/* S15-72 reproducer driver.  Usage: s15-72-<build> [reps-scale]
   For each N in 1..24 and 64, times calls of step() (kern.c) and prints
   "N ns_per_call checksum"; the median of 7 timed blocks.  */
#include <stdio.h>
#include <stdlib.h>
#include <time.h>

double step (int, int, double *, int, double *, double *, double *,
	     double, double, double, double);

static double
now (void)
{
  struct timespec t;
  clock_gettime (CLOCK_MONOTONIC, &t);
  return t.tv_sec * 1e9 + t.tv_nsec;
}

static int
cmp (const void *a, const void *b)
{
  double x = *(const double *) a, y = *(const double *) b;
  return (x > y) - (x < y);
}

#define NQ 3
#define MAXN 64

static double yh[(NQ + 1) * MAXN + 8], y[MAXN + 8], acor[MAXN + 8], ewt[MAXN + 8];

int
main (int argc, char **argv)
{
  double scale = argc > 1 ? atof (argv[1]) : 1.0;
  /* Offset the arrays by one double so that no access is 64-byte
     aligned, as for a slice of a work array.  */
  double *pyh = yh + 1, *py = y + 1, *pacor = acor + 1, *pewt = ewt + 1;
  static const int ns[] = { 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14,
			    15, 16, 17, 18, 19, 20, 21, 22, 23, 24, 64 };
  for (unsigned k = 0; k < sizeof ns / sizeof ns[0]; k++)
    {
      int n = ns[k];
      for (int i = 0; i < (NQ + 1) * n; i++)
	pyh[i] = 1.0 / (i + 1);
      for (int i = 0; i < n; i++)
	{
	  py[i] = 0.5 + i;
	  pacor[i] = 1e-3 * (i + 1);
	}
      long reps = (long) (20000 * scale);
      double t[7], sum = 0.0;
      for (int b = 0; b < 7; b++)
	{
	  double t0 = now ();
	  for (long r = 0; r < reps; r++)
	    sum += step (n, NQ, pyh, n, py, pacor, pewt, 1.25, 0.5, 1e-6, 1e-9);
	  t[b] = (now () - t0) / reps;
	}
      qsort (t, 7, sizeof t[0], cmp);
      double check = 0.0;
      for (int i = 0; i < (NQ + 1) * n; i++)
	check += pyh[i];
      for (int i = 0; i < n; i++)
	check += py[i] + pacor[i] + pewt[i];
      printf ("%d %.2f %.9e %.9e\n", n, t[3], sum / (7.0 * reps), check);
    }
  return 0;
}
