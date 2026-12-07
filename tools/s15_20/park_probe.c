/* S15-20 card probe: what a change of team size costs, and whether the threads of every team are
   where OpenMP says after it.  Written for GCC-KNC; runs under tools/s15_17/launch.c, once per
   staged libgomp build, so that every line can be compared between the builds.

     park_probe check   team sizes up and down; one line per region and a verdict
     park_probe time    entry times of shrinking and growing regions, and work beside parked threads

   Output: S20 case=NAME key=value ... for check, and S15 case=NAME key=value ... for time, which
   tools/s15_17/analyze.py reads; times are microseconds seen by the master.

   check, for the largest team M (omp_get_max_threads) and each size n of a fixed sequence:
     got        omp_get_num_threads in the region (must be n: OMP_DYNAMIC is false)
     sig        a hash of omp_get_place_num by thread number: equal between libgomp builds
     mask_bad   threads whose affinity mask is not exactly the CPUs of their place
     cpu_bad    threads running on a CPU outside their place
     sum_bad    1 if a reduction over the team gave a wrong sum
     tp_bad     threads that did not find their threadprivate value in the next region of the same
                size and binding (the specification makes it persist there)
     tids       distinct kernel thread IDs seen so far: threads the run has created
   time:
     shrink_grow_quarter, shrink_grow_half
                            M, then M/r (shrink_us), then M (grow_us); r = 4 and 2
     grow_after_gap_300ms   the same grow after 300 ms of serial work at the small size
     small_work_after_shrink / small_work_steady
                            a compute loop on M/4 threads right after the shrink (in a libgomp that
                            parks, the surplus threads spin beside it) and again after 400 ms
     small_empty_after_shrink  an empty region of M/4 threads right after the shrink  */
#define _GNU_SOURCE
#include <omp.h>
#include <sched.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/syscall.h>
#include <time.h>
#include <unistd.h>

#define MAXT 1024
#define MAXTID (1 << 16)
#define TRIALS 15

static int tp_value;
#pragma omp threadprivate (tp_value)

static struct seen
{
  int place, cpu, tid, mask_ok, cpu_ok, tp_ok;
} __attribute__ ((aligned (64))) seen[MAXT];
static int tids[MAXTID], ntids;
static volatile double sink;

static double
now_us (void)
{
  struct timespec t;
  clock_gettime (CLOCK_MONOTONIC, &t);
  return t.tv_sec * 1e6 + t.tv_nsec * 1e-3;
}

static int
cmp (const void *x, const void *y)
{
  double p = *(const double *) x, q = *(const double *) y;
  return (p > q) - (p < q);
}

static void
stats (const char *name, int big, int small, const char *key, double *v, int n)
{
  qsort (v, n, sizeof *v, cmp);
  printf ("S15 case=%s threads=%d small=%d %s=%.1f min=%.1f max=%.1f n=%d\n", name, big, small, key,
	  v[n / 2], v[0], v[n - 1], n);
  fflush (stdout);
}

static void
busy_us (double us)
{
  double end = now_us () + us;
  while (now_us () < end)
    ;
}

/* What the calling thread can tell about where it is.  */
static void
look (int check_tp)
{
  struct seen *s = &seen[omp_get_thread_num ()];
  int place = omp_get_place_num (), n, i, ids[1024], cpu = sched_getcpu ();
  cpu_set_t mask, want;

  s->place = place;
  s->cpu = cpu;
  s->tid = (int) syscall (SYS_gettid);
  s->mask_ok = s->cpu_ok = 1;
  if (place >= 0)
    {
      n = omp_get_place_num_procs (place);
      CPU_ZERO (&want);
      s->cpu_ok = 0;
      if (n > 0 && n <= 1024)
	{
	  omp_get_place_proc_ids (place, ids);
	  for (i = 0; i < n; i++)
	    {
	      CPU_SET (ids[i], &want);
	      if (ids[i] == cpu)
		s->cpu_ok = 1;
	    }
	}
      s->mask_ok = !sched_getaffinity (0, sizeof mask, &mask) && CPU_EQUAL (&mask, &want);
    }
  s->tp_ok = !check_tp || tp_value == omp_get_thread_num () + 1;
  tp_value = omp_get_thread_num () + 1;
}

/* One region of N threads; CHECK_TP if the region before it had the same size.  Returns 1 if
   everything that must hold did.  */
static int
region (int index, int n, int check_tp)
{
  int got = 0, i, j, mask_bad = 0, cpu_bad = 0, tp_bad = 0;
  long sum = 0, k;
  unsigned long sig = 1469598103934665603UL;

  if (n > MAXT)
    n = MAXT;
#pragma omp parallel num_threads (n) reduction (+ : sum)
  {
#pragma omp single
    got = omp_get_num_threads ();
    look (check_tp);
#pragma omp for schedule (static)
    for (k = 0; k < 100000; k++)
      sum += k;
  }
  for (i = 0; i < got && i < MAXT; i++)
    {
      sig = (sig ^ (unsigned long) (seen[i].place + 2)) * 1099511628211UL;
      mask_bad += !seen[i].mask_ok;
      cpu_bad += !seen[i].cpu_ok;
      tp_bad += !seen[i].tp_ok;
      for (j = 0; j < ntids && tids[j] != seen[i].tid; j++)
	;
      if (j == ntids && ntids < MAXTID)
	tids[ntids++] = seen[i].tid;
    }
  printf ("S20 case=seq i=%d n=%d got=%d sig=%016lx mask_bad=%d cpu_bad=%d sum_bad=%d tp_bad=%d tids=%d\n",
	  index, n, got, sig, mask_bad, cpu_bad, sum != 4999950000L, tp_bad, ntids);
  return got == n && !mask_bad && !cpu_bad && sum == 4999950000L && !tp_bad;
}

static int
check (int m)
{
  int fixed[] = { m, m / 4, m, m / 2, m / 4, 3 * m / 4, m, 2, m, m / 4 + 1, m / 2 + 3, m, 1, m,
		  m / 4, m / 4, m, m };
  unsigned long seed = 20261119;
  int i, index = 0, ok = 1, last = 0, n;

  for (i = 0; i < (int) (sizeof fixed / sizeof fixed[0]); i++, last = n)
    {
      n = fixed[i] < 1 ? 1 : fixed[i];
      ok &= region (index++, n, n == last);
    }
  for (i = 0; i < 40; i++, last = n)
    {
      seed = seed * 6364136223846793005UL + 1442695040888963407UL;
      n = i % 4 == 3 ? last : 1 + (int) ((seed >> 33) % (unsigned) m);
      ok &= region (index++, n, n == last);
    }
  ok &= region (index++, m, 0);
  printf ("S20 case=check ok=%d regions=%d max=%d tids=%d\n", ok, index, m, ntids);
  fflush (stdout);
  return !ok;
}

static double
empty_region (int n)
{
  double t0 = now_us ();
#pragma omp parallel num_threads (n)
  {
    sink = 0;
  }
  return now_us () - t0;
}

/* Compute-bound work in each thread's cache: about 5 ms a region on the card.  */
static double
work_region (int n)
{
  double t0 = now_us (), total = 0;
#pragma omp parallel num_threads (n) reduction (+ : total)
  {
    double x = 1.0 + omp_get_thread_num (), acc = 0;
    int i;
    for (i = 0; i < 150000; i++)
      {
	x = x * 1.0000001 + 1e-9;
	acc += x;
      }
    total += acc;
  }
  sink = total;
  return now_us () - t0;
}

static void
timing (int m)
{
  double shrink[TRIALS], grow[TRIALS], v[64];
  int r, i, ratio, small;

  empty_region (m);
  for (ratio = 4; ratio >= 2; ratio -= 2)
    {
      small = m / ratio;
      if (small < 1)
	continue;
      for (r = 0; r < TRIALS; r++)
	{
	  empty_region (m);
	  shrink[r] = empty_region (small);
	  grow[r] = empty_region (m);
	}
      printf ("S15 case=shrink_grow_%s threads=%d small=%d ", ratio == 4 ? "quarter" : "half", m, small);
      qsort (shrink, TRIALS, sizeof shrink[0], cmp);
      qsort (grow, TRIALS, sizeof grow[0], cmp);
      printf ("shrink_us=%.1f grow_us=%.1f grow_min=%.1f grow_max=%.1f n=%d\n", shrink[TRIALS / 2],
	      grow[TRIALS / 2], grow[0], grow[TRIALS - 1], TRIALS);
      fflush (stdout);
    }
  small = m / 4 < 1 ? 1 : m / 4;
  for (r = 0; r < 5; r++)
    {
      empty_region (m);
      empty_region (small);
      busy_us (300000);
      v[r] = empty_region (m);
    }
  stats ("grow_after_gap_300ms", m, small, "grow_us", v, 5);

  /* Work beside parked threads: 16 regions of about 5 ms, inside their spin time.  */
  for (r = 0; r < 3; r++)
    {
      work_region (small);
      empty_region (m);
      empty_region (small);
      for (i = 0; i < 16; i++)
	v[r * 16 + i] = work_region (small);
    }
  stats ("small_work_after_shrink", m, small, "us", v, 48);
  for (r = 0; r < 3; r++)
    {
      empty_region (m);
      empty_region (small);
      for (i = 0; i < 20; i++)
	v[r * 20 + i] = empty_region (small);
    }
  stats ("small_empty_after_shrink", m, small, "us", v, 60);
  empty_region (m);
  empty_region (small);
  busy_us (400000);
  for (i = 0; i < 48; i++)
    v[i] = work_region (small);
  stats ("small_work_steady", m, small, "us", v, 48);
  empty_region (m);
}

int
main (int argc, char **argv)
{
  int m = omp_get_max_threads ();

  if (argc == 2 && !strcmp (argv[1], "check"))
    return check (m);
  if (argc == 2 && !strcmp (argv[1], "time"))
    {
      timing (m);
      return 0;
    }
  fprintf (stderr, "usage: park_probe check|time\n");
  return 2;
}
