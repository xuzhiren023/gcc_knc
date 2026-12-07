/* S16-271 card check.  Compile tests/t1/knc-short-row.c at -O2 -march=knc
   -mphinix (the product setting) or at -O3 -march=knc, and this driver at
   -O0, then link.
   "check" (default): exact results against the driver's scalar loops for
   n = 1..20 (above one vector takes the original path), rows that straddle
   lines, every array ending at a PROT_NONE page, dest overlapping rhs, dest
   inside lhs, dest on only the last lhs element read (row 0 and row nr-1)
   and dest sharing only rhs's last-read element (the original path must
   run), each also with the rhs rows backwards (fc_rev).  nk is 37 or
   129..131: the prefetch pass versions the c loop on nk >= 128, and the
   unrolled c loop leaves 1, 2 or 3 iterations over; nk 1, 2, 3, 128 and 132
   cover the short exit and no remainder.  fc_int (int indices) runs with
   fc_short, fc_dbl (V8DF, n <= 8 promoted) on its own.  256 rows at nk 131
   and 132 give autopar work to share: run once with OMP_NUM_THREADS=4 and
   GCC_KNC_PHINIX_REPORT=1 to execute the promoted loops in the worker.
   Those sizes stay under the autopar trip guard and cost model, so S16-295
   adds one case of 8192 rows (n = 16, nk = 132; fc_dbl n = 8) that forks.
   All values are small integers, so every product and sum is exact whether
   or not it is contracted.  "time": median TSC ticks per (r, c) for
   n = 1..16, one thread; compare against the same driver built with
   today's compiler.  */
#define _GNU_SOURCE 1
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <unistd.h>

#define KNC_SHORT_ROW_DRIVER 1
#include "../t1/knc-short-row.c"

static long page;

/* SIZE bytes that end where a PROT_NONE page starts.  */
static char *
at_page_end_bytes (long size)
{
  long bytes = (size + page - 1) / page * page;
  char *base = mmap (NULL, bytes + page, PROT_READ | PROT_WRITE,
		     MAP_PRIVATE | MAP_ANONYMOUS, -1, 0);
  if (base == MAP_FAILED || mprotect (base + bytes, page, PROT_NONE) != 0)
    {
      perror ("S16-271 guard page");
      exit (2);
    }
  return base + bytes - size;
}

static float *
at_page_end (long count)
{
  return (float *) at_page_end_bytes (count * (long) sizeof (float));
}

static void
reference (float *dest, const float *lhs, const float *rhs,
	   long nr, long nk, long n)
{
  for (long r = 0; r < nr; ++r)
    for (long c = 0; c < nk; ++c)
      for (long i = 0; i < n; ++i)
	dest[r * n + i] += rhs[c * n + i] * lhs[r * nk + c];
}

/* fc_rev's order: rhs rows last to first.  */
static void
reference_rev (float *dest, const float *lhs, const float *rhs,
	       long nr, long nk, long n)
{
  for (long r = 0; r < nr; ++r)
    for (long c = 0; c < nk; ++c)
      for (long i = 0; i < n; ++i)
	dest[r * n + i] += rhs[(nk - 1 - c) * n + i] * lhs[r * nk + c];
}

static void
reference_d (double *dest, const double *lhs, const double *rhs,
	     long nr, long nk, long n)
{
  for (long r = 0; r < nr; ++r)
    for (long c = 0; c < nk; ++c)
      for (long i = 0; i < n; ++i)
	dest[r * n + i] += rhs[c * n + i] * lhs[r * nk + c];
}

static void
fill (float *p, long count, int salt)
{
  for (long i = 0; i < count; ++i)
    p[i] = (float) ((i * 7 + salt) % 5 - 2);
}

static int
check (void)
{
  int bad = 0, cases = 0;
  const long nr = 3;
  float *want = malloc (64 * 64 * sizeof (float));
  for (long n = 1; n <= FC_LONG_N; ++n)
    for (long skew = 0; skew < 3; ++skew)
      {
	/* skew moves each array's end off the page end by 0, 3 or 13 floats,
	   which also moves rows across 64-byte lines.  */
	long pad = skew == 0 ? 0 : skew == 1 ? 3 : 13;
	long nk = (n + skew) % 4 == 0 ? 37 : 128 + (n + skew) % 4;
	float *dest = at_page_end (nr * n + pad);
	float *lhs = at_page_end (nr * nk + pad);
	float *rhs = at_page_end (nk * n + pad);
	fill (dest, nr * n, 1);
	fill (lhs, nr * nk, 2);
	fill (rhs, nk * n, 3);
	memcpy (want, dest, nr * n * sizeof (float));
	reference (want, lhs, rhs, nr, nk, n);
	fc_short (dest, lhs, rhs, nr, nk, n);
	++cases;
	if (memcmp (want, dest, nr * n * sizeof (float)) != 0)
	  {
	    fprintf (stderr, "S16-271 fc_short n=%ld nk=%ld skew=%ld differs\n",
		     n, nk, skew);
	    ++bad;
	  }
	memcpy (want, dest, nr * n * sizeof (float));
	reference_rev (want, lhs, rhs, nr, nk, n);
	fc_rev (dest, lhs, rhs, nr, nk, n);
	++cases;
	if (memcmp (want, dest, nr * n * sizeof (float)) != 0)
	  {
	    fprintf (stderr, "S16-271 fc_rev n=%ld nk=%ld skew=%ld differs\n",
		     n, nk, skew);
	    ++bad;
	  }
	if (n == FC_LONG_N)
	  {
	    fill (dest, nr * n, 4);
	    memcpy (want, dest, nr * n * sizeof (float));
	    reference (want, lhs, rhs, nr, nk, n);
	    fc_long (dest, lhs, rhs, nr, nk);
	    ++cases;
	    if (memcmp (want, dest, nr * n * sizeof (float)) != 0)
	      {
		fprintf (stderr, "S16-271 fc_long skew=%ld differs\n", skew);
		++bad;
	      }
	  }
      }

  /* nk 1, 2, 3 (the c loop's short exit), 36 (a multiple of 4 below the
     prefetch split: no remainder, no versioning), 128 and 132 (no remainder after
     the unrolled c loop), fc_int beside fc_short, and 256 rows at nk 131 and
     132 for autopar's worker.  */
  static const long nks[] = { 1, 2, 3, 36, 128, 132, 131, 132 };
  for (int k = 0; k < 8; ++k)
    for (long n = 1; n <= 17; ++n)
      {
	long rows = k < 6 ? nr : 256, nk = nks[k];
	float *dest = at_page_end (rows * n), *lhs = at_page_end (rows * nk);
	float *rhs = at_page_end (nk * n);
	float *wants = malloc (rows * n * sizeof (float));
	fill (dest, rows * n, 1);
	fill (lhs, rows * nk, 2);
	fill (rhs, nk * n, 3);
	for (int f = 0; f < 3; ++f)
	  {
	    memcpy (wants, dest, rows * n * sizeof (float));
	    (f == 1 ? reference_rev : reference) (wants, lhs, rhs, rows, nk, n);
	    if (f == 0)
	      fc_short (dest, lhs, rhs, rows, nk, n);
	    else if (f == 1)
	      fc_rev (dest, lhs, rhs, rows, nk, n);
	    else
	      fc_int (dest, lhs, rhs, rows, nk, n);
	    ++cases;
	    if (memcmp (wants, dest, rows * n * sizeof (float)) != 0)
	      {
		fprintf (stderr, "S16-271 %s rows=%ld n=%ld nk=%ld differs\n",
			 f == 0 ? "fc_short" : f == 1 ? "fc_rev" : "fc_int",
			 rows, n, nk);
		++bad;
	      }
	  }
	free (wants);
      }

  /* fc_dbl: n 1..9 (above 8 takes the original path) at page ends, then dest
     overlapping rhs by one element at either end of the rows read.  */
  static const long dnks[] = { 1, 2, 3, 37, 128, 129, 131, 132 };
  for (int k = 0; k < 8; ++k)
    for (long n = 1; n <= 9; ++n)
      for (int kind = 0; kind < 3; ++kind)
	{
	  /* Room for dest before rhs (kind 2), then rhs, dest, lhs.  */
	  long nk = dnks[k], dn = nr * n, rn = nk * n;
	  long size = dn + rn + dn + nr * nk;
	  double *a = (double *) at_page_end_bytes (size * (long) sizeof (double));
	  double *copy = malloc (size * sizeof (double));
	  long rhs = dn, dest = rhs + rn, lhs = dest + dn;
	  if (kind == 1)
	    dest = rhs + rn - 1;
	  else if (kind == 2)
	    dest = rhs - dn + 1;
	  for (long i = 0; i < size; ++i)
	    a[i] = (double) (i % 3 + 1);
	  memcpy (copy, a, size * sizeof (double));
	  reference_d (copy + dest, copy + lhs, copy + rhs, nr, nk, n);
	  fc_dbl (a + dest, a + lhs, a + rhs, nr, nk, n);
	  ++cases;
	  if (memcmp (copy, a, size * sizeof (double)) != 0)
	    {
	      fprintf (stderr, "S16-271 fc_dbl kind=%d n=%ld nk=%ld differs\n",
		       kind, n, nk);
	      ++bad;
	    }
	  free (copy);
	}

  /* Large enough for the autopar runtime to fork at 4 workers (the cases
     above stay under its trip guard and cost model): 8192 rows at nk 132,
     n = 16 (n = 8 in double), the promoted loops running in the workers.  */
  {
    const long rows = 8192, bnk = 132, bn = 16;
    float *dest = malloc (rows * bn * sizeof (float));
    float *lhs = malloc (rows * bnk * sizeof (float));
    float *rhs = malloc (bnk * bn * sizeof (float));
    float *wants = malloc (rows * bn * sizeof (float));
    fill (dest, rows * bn, 1);
    fill (lhs, rows * bnk, 2);
    fill (rhs, bnk * bn, 3);
    for (int f = 0; f < 3; ++f)
      {
	memcpy (wants, dest, rows * bn * sizeof (float));
	(f == 1 ? reference_rev : reference) (wants, lhs, rhs, rows, bnk, bn);
	if (f == 0)
	  fc_short (dest, lhs, rhs, rows, bnk, bn);
	else if (f == 1)
	  fc_rev (dest, lhs, rhs, rows, bnk, bn);
	else
	  fc_int (dest, lhs, rhs, rows, bnk, bn);
	++cases;
	if (memcmp (wants, dest, rows * bn * sizeof (float)) != 0)
	  {
	    fprintf (stderr, "S16-295 big %s rows=%ld differs\n",
		     f == 0 ? "fc_short" : f == 1 ? "fc_rev" : "fc_int", rows);
	    ++bad;
	  }
      }
    double *dd = malloc (rows * 8 * sizeof (double));
    double *dl = malloc (rows * bnk * sizeof (double));
    double *dr = malloc (bnk * 8 * sizeof (double));
    double *dw = malloc (rows * 8 * sizeof (double));
    for (long i = 0; i < rows * 8; ++i)
      dd[i] = (double) (i % 3 + 1);
    for (long i = 0; i < rows * bnk; ++i)
      dl[i] = (double) (i % 5 - 2);
    for (long i = 0; i < bnk * 8; ++i)
      dr[i] = (double) (i % 7 - 3);
    memcpy (dw, dd, rows * 8 * sizeof (double));
    reference_d (dw, dl, dr, rows, bnk, 8);
    fc_dbl (dd, dl, dr, rows, bnk, 8);
    ++cases;
    if (memcmp (dw, dd, rows * 8 * sizeof (double)) != 0)
      {
	fprintf (stderr, "S16-295 big fc_dbl rows=%ld differs\n", rows);
	++bad;
      }
    free (dest); free (lhs); free (rhs); free (wants);
    free (dd); free (dl); free (dr); free (dw);
  }

  /* dest overlaps rhs: dest row r is rhs row r + shift (or part of two rows
     when shift is fractional), so later c read rows the nest has written.  */
  for (long n = 1; n <= 16; ++n)
    for (long shift = 0; shift < 3; ++shift)
      {
	const long anr = 4, ank = shift == 0 ? 6 : 128 + shift * 2 - 1;
	long offset = shift * n + (shift == 2 ? 1 : 0);
	float *a = at_page_end (ank * n + offset + anr * n);
	float *lhs = at_page_end (anr * ank);
	float *copy = malloc ((ank * n + offset + anr * n) * sizeof (float));
	fill (a, ank * n + offset + anr * n, 5);
	for (long i = 0; i < anr * ank; ++i)
	  lhs[i] = (float) (i % 2);
	memcpy (copy, a, (ank * n + offset + anr * n) * sizeof (float));
	reference (copy + offset, lhs, copy, anr, ank, n);
	fc_short (a + offset, lhs, a, anr, ank, n);
	++cases;
	if (memcmp (copy, a, (ank * n + offset + anr * n) * sizeof (float)) != 0)
	  {
	    fprintf (stderr, "S16-271 overlap n=%ld shift=%ld differs\n", n, shift);
	    ++bad;
	  }
	/* Again with the rhs rows backwards (negative step over c).  */
	fill (a, ank * n + offset + anr * n, 6);
	memcpy (copy, a, (ank * n + offset + anr * n) * sizeof (float));
	reference_rev (copy + offset, lhs, copy, anr, ank, n);
	fc_rev (a + offset, lhs, a, anr, ank, n);
	++cases;
	if (memcmp (copy, a, (ank * n + offset + anr * n) * sizeof (float)) != 0)
	  {
	    fprintf (stderr, "S16-271 fc_rev overlap n=%ld shift=%ld differs\n", n, shift);
	    ++bad;
	  }
	free (copy);
      }

  /* dest inside lhs row 0 (an alias check that skips lhs promotes it), and
     dest sharing one element with rhs: the last one read, which fc_short
     reads last at rhs's high end, in dest row 0, and fc_rev reads last at
     rhs's low end, in dest row nr - 1 (rows 0 .. nr - 2 lie before rhs).  */
  for (int rev = 0; rev < 2; ++rev)
    for (long n = 1; n <= 16; n *= 4)
      for (long nk = 6; nk <= 131; nk += 125)
	for (int kind = 0; kind < 4; ++kind)
	  {
	    const long anr = 4, before = anr * n;
	    const long rhs = before + anr * nk + anr * n, size = rhs + nk * n + anr * n;
	    float *a = at_page_end (size);
	    float *copy = malloc (size * sizeof (float));
	    long lhs = before, dest = before + 1;
	    if (kind == 1)
	      {
		dest = rev ? rhs - anr * n + 1 : rhs + nk * n - 1;
		lhs = 0;
	      }
	    else if (kind == 2)
	      /* dest row 0 starts on lhs row 0's last element.  */
	      dest = lhs + nk - 1;
	    else if (kind == 3)
	      /* dest row nr-1 starts on lhs row nr-1's last element.  At nk
		 131 the rows before it lie in lhs row nr-1, which they do not
		 read; at nk 6 they also overlap the lhs they read.  */
	      dest = lhs + anr * nk - 1 - (anr - 1) * n;
	    /* Positive values: no sum cancels the change through the shared
	       element.  */
	    for (long i = 0; i < size; ++i)
	      a[i] = (float) (i % 3 + 1);
	    for (long i = 0; i < anr * nk; ++i)
	      a[lhs + i] = (float) (i % 2 + 1);
	    memcpy (copy, a, size * sizeof (float));
	    (rev ? reference_rev : reference) (copy + dest, copy + lhs, copy + rhs, anr, nk, n);
	    (rev ? fc_rev : fc_short) (a + dest, a + lhs, a + rhs, anr, nk, n);
	    ++cases;
	    if (memcmp (copy, a, size * sizeof (float)) != 0)
	      {
		fprintf (stderr, "S16-271 %s %s n=%ld nk=%ld differs\n",
			 rev ? "fc_rev" : "fc_short",
			 kind == 1 ? "rhs-end" : kind == 2 ? "lhs-row0-end"
			 : kind == 3 ? "lhs-last" : "in-lhs", n, nk);
		++bad;
	      }
	    free (copy);
	  }
  printf ("S16-271 check %s cases=%d bad=%d\n", bad ? "FAIL" : "PASS", cases, bad);
  return bad != 0;
}

static unsigned long
ticks (void)
{
  unsigned lo, hi;
  __asm__ volatile ("rdtsc" : "=a" (lo), "=d" (hi) : : "memory");
  return ((unsigned long) hi << 32) | lo;
}

static int
by_value (const void *a, const void *b)
{
  unsigned long x = *(const unsigned long *) a, y = *(const unsigned long *) b;
  return x < y ? -1 : x > y;
}

static int
time_all (void)
{
  const long nr = 256, nk = 256, reps = 21;
  float *dest, *lhs, *rhs;
  if (posix_memalign ((void **) &dest, 64, nr * 16 * sizeof (float))
      || posix_memalign ((void **) &lhs, 64, nr * nk * sizeof (float))
      || posix_memalign ((void **) &rhs, 64, nk * 16 * sizeof (float)))
    return 2;
  fill (lhs, nr * nk, 2);
  for (long n = 1; n <= 16; ++n)
    {
      unsigned long t[21];
      fill (rhs, nk * n, 3);
      for (long k = 0; k < reps; ++k)
	{
	  memset (dest, 0, nr * n * sizeof (float));
	  unsigned long start = ticks ();
	  fc_short (dest, lhs, rhs, nr, nk, n);
	  t[k] = ticks () - start;
	}
      qsort (t, reps, sizeof t[0], by_value);
      printf ("S16-271 time n=%ld ticks_per_c=%.2f min=%.2f\n", n,
	      (double) t[reps / 2] / (nr * nk), (double) t[0] / (nr * nk));
    }
  return 0;
}

int
main (int argc, char **argv)
{
  page = sysconf (_SC_PAGESIZE);
  if (argc > 1 && strcmp (argv[1], "time") == 0)
    return time_all ();
  return check ();
}
