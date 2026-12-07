/* S15-17 libgomp cost probe: what each OpenMP construct costs at one team size, and where the
   time of a fork/join goes.  Written for GCC-KNC; the construct list follows knc-boinc S13-16's
   micro-benchmark (read-only evidence for this ticket) so the numbers compare, and adds the
   per-thread timeline that splits a region into fork and join.

     omp_cost all      every section below
     omp_cost first    init, first region and the steady timeline only (placement runs)
     omp_cost inregion init, first region, steady timeline, then only the constructs inside one
                       region (barrier, loops, critical, single)

   Run under tools/s15_17/launch.c, which sets the OpenMP environment and S15_T0.  Output: one
   line per measurement,
     S15 case=NAME threads=T key=value ...
   Times are microseconds.  "us" is the median over 7 trials of the per-operation time seen by
   the master (each trial K operations); min and max are over the trials.

   Timeline: every thread reads the TSC on entry to and exit from an empty region body.  With C
   the master's TSC before the construct and R after it,
     fork_first / fork_last  min / max over the other threads of (entry - C)
     slope_ns                least-squares slope of (entry - C) over team_id, from the median
                             entry offset of each team_id over the sampled regions: the cost of
                             each further thread if the master starts them one after another
     join                    R - (last exit of any thread)
   The TSC is calibrated against CLOCK_MONOTONIC; the card's TSCs are one clock.  */
#include <omp.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>

#define N 40000
#define TRIALS 7
#define MAXT 256
#define SAMPLES 64

static double a[N], b[N];
static volatile double sink;
static double tick_per_us;
static int team;			/* Team size of the default region.  */

struct slot
{
  unsigned long long s, e;
} __attribute__ ((aligned (64)));
static struct slot slots[MAXT];

static unsigned long long
tsc (void)
{
  unsigned int lo, hi;
  __asm__ volatile ("rdtsc" : "=a" (lo), "=d" (hi));
  return ((unsigned long long) hi << 32) | lo;
}

static double
mono_us (void)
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

static double
median (double *v, int n)
{
  qsort (v, n, sizeof *v, cmp);
  return n % 2 ? v[n / 2] : 0.5 * (v[n / 2 - 1] + v[n / 2]);
}

static void
report (const char *name, double *t, int ops)
{
  qsort (t, TRIALS, sizeof *t, cmp);
  printf ("S15 case=%s threads=%d us=%.3f min=%.3f max=%.3f ops=%d\n", name, team,
	  t[TRIALS / 2], t[0], t[TRIALS - 1], ops);
  fflush (stdout);
}

/* Operations per trial: about 40 ms of work at EST_US each, within [LO, HI].  */
static int
ops_for (double est_us, int lo, int hi)
{
  double k = est_us > 0 ? 40000.0 / est_us : hi;
  return k < lo ? lo : k > hi ? hi : (int) k;
}

#define MEASURE(name, lo, hi, body) do {					\
    double t_[TRIALS], e_ = mono_us ();					\
    int r_, k_, ops_;							\
    { body; }								\
    ops_ = ops_for (mono_us () - e_, (lo), (hi));			\
    for (r_ = 0; r_ < TRIALS; ++r_)					\
      {									\
	double t0_ = omp_get_wtime ();					\
	for (k_ = 0; k_ < ops_; ++k_) { body; }				\
	t_[r_] = (omp_get_wtime () - t0_) * 1e6 / ops_;			\
      }									\
    report (name, t_, ops_);						\
  } while (0)

static void
busy_us (double us)
{
  double end = mono_us () + us;
  while (mono_us () < end)
    ;
}

static void
calibrate (void)
{
  double u0 = mono_us (), u1;
  unsigned long long t0 = tsc (), t1;
  busy_us (20000);
  u1 = mono_us ();
  t1 = tsc ();
  tick_per_us = (double) (t1 - t0) / (u1 - u0);
}

/* One empty region of NT threads (0: the default team) with the timeline recorded.  Fills
   OFF[t] (entry - C, us) and returns R - C; *JOIN gets R - last exit, *NT_OUT the team.  */
static double
timed_region (int nt, double *off, double *join, int *nt_out)
{
  unsigned long long c, r, last = 0;
  int n = 0, t;
  if (nt <= 0)
    nt = omp_get_max_threads ();
  c = tsc ();
#pragma omp parallel num_threads (nt)
  {
    int id = omp_get_thread_num ();
    slots[id].s = tsc ();
    if (id == 0)
      n = omp_get_num_threads ();
    slots[id].e = tsc ();
  }
  r = tsc ();
  for (t = 0; t < n && t < MAXT; t++)
    {
      off[t] = (double) (slots[t].s - c) / tick_per_us;
      if (slots[t].e > last)
	last = slots[t].e;
    }
  *join = (double) (r - last) / tick_per_us;
  *nt_out = n < MAXT ? n : MAXT;
  return (double) (r - c) / tick_per_us;
}

/* Summarise S sampled regions of N threads: OFFS[s * MAXT + t].  */
static void
timeline_report (const char *name, double *offs, double *totals, double *joins, int s, int n)
{
  static double col[SAMPLES], med[MAXT], first[SAMPLES], last[SAMPLES];
  double sx = 0, sy = 0, sxx = 0, sxy = 0, slope = 0;
  int t, k, m = n - 1;
  for (k = 0; k < s; k++)
    {
      first[k] = 1e30;
      last[k] = -1e30;
      for (t = 1; t < n; t++)
	{
	  double v = offs[k * MAXT + t];
	  if (v < first[k]) first[k] = v;
	  if (v > last[k]) last[k] = v;
	}
    }
  for (t = 0; t < n; t++)
    {
      for (k = 0; k < s; k++)
	col[k] = offs[k * MAXT + t];
      med[t] = median (col, s);
    }
  for (t = 1; t < n; t++)
    {
      sx += t;
      sy += med[t];
      sxx += (double) t * t;
      sxy += t * med[t];
    }
  if (m > 1)
    slope = (m * sxy - sx * sy) / (m * sxx - sx * sx);
  printf ("S15 case=%s threads=%d samples=%d total_us=%.2f master_entry_us=%.2f "
	  "fork_first_us=%.2f fork_last_us=%.2f slope_ns=%.1f join_us=%.2f "
	  "id_q1_us=%.2f id_q2_us=%.2f id_q3_us=%.2f\n",
	  name, n, s, median (totals, s), med[0], n > 1 ? median (first, s) : 0,
	  n > 1 ? median (last, s) : 0, slope * 1e3, median (joins, s),
	  med[n / 4], med[n / 2], med[(3 * n) / 4]);
  fflush (stdout);
}

static double offs[SAMPLES * MAXT], totals[SAMPLES], joins[SAMPLES];

/* S regions of NT threads, each after GAP_US of serial work, as one timeline.  */
static void
timeline (const char *name, int nt, int s, double gap_us)
{
  int k, n = 0;
  for (k = 0; k < s; k++)
    {
      if (gap_us > 0)
	busy_us (gap_us);
      totals[k] = timed_region (nt, offs + k * MAXT, joins + k, &n);
    }
  timeline_report (name, offs, totals, joins, s, n);
}

int
main (int argc, char **argv)
{
  const char *mode = argc > 1 ? argv[1] : "all";
  const char *t0 = getenv ("S15_T0");
  double main_us = mono_us ();
  int i, k, n;

  for (i = 0; i < N; ++i)
    {
      a[i] = i * 1e-3;
      b[i] = 1.0 / (i + 1);
    }
  calibrate ();
  team = omp_get_max_threads ();
  /* CLOCK_MONOTONIC is one clock for the launcher and this process.  */
  printf ("S15 case=init threads=%d exec_to_main_us=%.0f procs=%d tsc_mhz=%.1f\n", team,
	  t0 ? main_us - atof (t0) : -1.0, omp_get_num_procs (), tick_per_us);

  /* The first region creates the threads.  */
  totals[0] = timed_region (0, offs, joins, &n);
  timeline_report ("first_region", offs, totals, joins, 1, n);
  team = n;
  timeline ("timeline_steady", 0, SAMPLES, 0);
  if (!strcmp (mode, "first"))
    return 0;

  if (!strcmp (mode, "inregion"))
    goto in_region;
  MEASURE ("parallel_empty", 20, 2000, _Pragma ("omp parallel") { sink = 0; });
  MEASURE ("parallel_for_static_n40000", 20, 2000,
	   _Pragma ("omp parallel for schedule(static)")
	   for (i = 0; i < N; ++i) a[i] = a[i] * 0.5 + b[i]);
  MEASURE ("parallel_for_dynamic4_n40000", 10, 500,
	   _Pragma ("omp parallel for schedule(dynamic, 4)")
	   for (i = 0; i < N; ++i) a[i] = a[i] * 0.5 + b[i]);
  MEASURE ("parallel_for_guided4_n40000", 5, 500,
	   _Pragma ("omp parallel for schedule(guided, 4)")
	   for (i = 0; i < N; ++i) a[i] = a[i] * 0.5 + b[i]);

  /* Chunks a guided loop hands out, counted once (the count is not timed).  */
  {
    long chunks = 0;
#pragma omp parallel reduction(+: chunks)
    {
      long last = -2;
#pragma omp for schedule(guided, 4)
      for (i = 0; i < N; ++i)
	{
	  if (i != last + 1)
	    chunks++;
	  last = i;
	  a[i] = a[i] * 0.5 + b[i];
	}
    }
    printf ("S15 case=guided4_n40000_chunks threads=%d chunks=%ld\n", team, chunks);
  }

  /* Guided loops hand out every iteration once: long and unsigned long long, up and down.  */
  {
    static unsigned char hit[N];
    static const int chunks[] = {1, 4, 7}, lens[] = {0, 1, 239, N}, steps[] = {1, 3, -1, -5};
    int bad = 0, cases = 0, c, l, s;
    for (c = 0; c < 3; c++)
      for (l = 0; l < 4; l++)
	for (s = 0; s < 4; s++)
	  {
	    int ch = chunks[c], len = lens[l], st = steps[s], u;
	    for (u = 0; u < 2; u++)
	      {
		memset (hit, 0, sizeof hit);
		if (!u)
		  {
		    long lo = 1000, j;
		    long hi = lo + (long) len * st;
		    if (st > 0)
		      {
#pragma omp parallel for schedule(guided, ch)
			for (j = lo; j < hi; j += st)
			  __atomic_add_fetch (&hit[(j - lo) / st], 1, __ATOMIC_RELAXED);
		      }
		    else
		      {
#pragma omp parallel for schedule(guided, ch)
			for (j = lo; j > hi; j += st)
			  __atomic_add_fetch (&hit[(lo - j) / -st], 1, __ATOMIC_RELAXED);
		      }
		  }
		else
		  {
		    unsigned long long lo = 1ULL << 40, j, hi;
		    if (st > 0)
		      {
			hi = lo + (unsigned long long) len * st;
#pragma omp parallel for schedule(guided, ch)
			for (j = lo; j < hi; j += st)
			  __atomic_add_fetch (&hit[(j - lo) / st], 1, __ATOMIC_RELAXED);
		      }
		    else
		      {
			hi = lo - (unsigned long long) len * -st;
#pragma omp parallel for schedule(guided, ch)
			for (j = lo; j > hi; j -= -st)
			  __atomic_add_fetch (&hit[(lo - j) / -st], 1, __ATOMIC_RELAXED);
		      }
		  }
		for (i = 0; i < len; i++)
		  bad += hit[i] != 1;
		for (; i < N; i++)
		  bad += hit[i] != 0;
		cases++;
	      }
	  }
    printf ("S15 case=guided_check threads=%d cases=%d bad_iterations=%d ok=%d\n", team, cases, bad,
	    bad == 0);
    fflush (stdout);
  }

  /* Constructs inside one region: no fork or join per operation.  */
 in_region:
  {
    static const char *names[] = {"barrier", "for_static_n40000_in_region",
				  "for_dynamic4_n40000_in_region",
				  "for_guided4_n40000_in_region", "critical_in_region",
				  "single_in_region"};
    int c;
    for (c = 0; c < 6; ++c)
      {
	double t[TRIALS];
	int r, ops = c == 2 || c == 3 ? 20 : 400;
	for (r = 0; r < TRIALS; ++r)
	  {
	    double start = 0;
#pragma omp parallel private(k, i)
	    {
#pragma omp barrier
#pragma omp masked
	      start = omp_get_wtime ();
	      for (k = 0; k < ops; ++k)
		switch (c)
		  {
		  case 0:
		    {
#pragma omp barrier
		    }
		    break;
		  case 1:
#pragma omp for schedule(static)
		    for (i = 0; i < N; ++i) a[i] = a[i] * 0.5 + b[i];
		    break;
		  case 2:
#pragma omp for schedule(dynamic, 4)
		    for (i = 0; i < N; ++i) a[i] = a[i] * 0.5 + b[i];
		    break;
		  case 3:
#pragma omp for schedule(guided, 4)
		    for (i = 0; i < N; ++i) a[i] = a[i] * 0.5 + b[i];
		    break;
		  case 4:
#pragma omp critical
		    sink = sink + 1;
		    break;
		  default:
#pragma omp single
		    sink = k;
		    break;
		  }
#pragma omp barrier
#pragma omp masked
	      t[r] = (omp_get_wtime () - start) * 1e6 / ops;
	    }
	  }
	report (names[c], t, ops);
      }
  }

  if (!strcmp (mode, "inregion"))
    return 0;

  /* A team that shrinks to a quarter and grows back: the grow region's time.  */
  if (team >= 8)
    {
      double shrink[TRIALS], grow[TRIALS];
      int r, dummy;
      double j;
      for (r = 0; r < TRIALS; ++r)
	{
	  timed_region (team, offs, &j, &dummy);
	  shrink[r] = timed_region (team / 4, offs, &j, &dummy);
	  grow[r] = timed_region (team, offs, &j, &dummy);
	}
      printf ("S15 case=shrink_grow threads=%d small=%d shrink_us=%.1f grow_us=%.1f\n", team,
	      team / 4, median (shrink, TRIALS), median (grow, TRIALS));
      fflush (stdout);
      timed_region (team, offs, &j, &dummy);
    }

  /* After serial work: below the spin time the team still spins, above it sleeps.  */
  timeline ("timeline_after_gap_10ms", 0, TRIALS, 10000);
  timeline ("timeline_after_gap_300ms", 0, TRIALS, 300000);
  return 0;
}
