/* S15-40: how much time does the card's OS take from a pinned worker?
   One thread per CPU in the affinity mask reads the time-stamp counter in a
   tight loop.  A step much longer than the shortest step is time the thread
   did not run (timer tick, interrupt, another task).  Reports, per CPU and for
   the card, the fraction of time lost and the number of interruptions.
   It measures lost CPU time only, not cache or TLB damage done by the OS.  */
#define _GNU_SOURCE
#include <pthread.h>
#include <sched.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>

#define BUCKETS 40
typedef struct {
  int cpu;
  uint64_t steps, shortest, gaps, gap_ticks, longest, hist[BUCKETS];
} Worker;

static Worker workers[CPU_SETSIZE];
static pthread_barrier_t start;
static uint64_t run_ticks, threshold = 2000;

static inline uint64_t ticks (void)
{
  uint32_t lo, hi;
  __asm__ volatile ("rdtsc" : "=a" (lo), "=d" (hi));
  return ((uint64_t) hi << 32) | lo;
}

static void *work (void *arg)
{
  Worker *w = arg;
  cpu_set_t set;
  CPU_ZERO (&set);
  CPU_SET (w->cpu, &set);
  if (pthread_setaffinity_np (pthread_self (), sizeof set, &set))
    { fprintf (stderr, "cannot pin to cpu %d\n", w->cpu); exit (2); }
  w->shortest = ~(uint64_t) 0;
  pthread_barrier_wait (&start);
  uint64_t begin = ticks (), prev = begin, now;
  do
    {
      now = ticks ();
      uint64_t step = now - prev;
      prev = now;
      w->steps++;
      if (step < w->shortest)
	w->shortest = step;
      if (step > threshold)
	{
	  int b = 63 - __builtin_clzll (step);
	  w->gaps++;
	  w->gap_ticks += step;
	  w->hist[b < BUCKETS ? b : BUCKETS - 1]++;
	  if (step > w->longest)
	    w->longest = step;
	}
    }
  while (now - begin < run_ticks);
  return 0;
}

static int by_loss (const void *a, const void *b)
{
  double x = *(const double *) a, y = *(const double *) b;
  return (x > y) - (x < y);
}

int main (int argc, char **argv)
{
  double seconds = 10;
  for (int i = 1; i + 1 < argc; i += 2)
    if (!strcmp (argv[i], "--seconds")) seconds = atof (argv[i + 1]);
    else if (!strcmp (argv[i], "--threshold")) threshold = strtoull (argv[i + 1], 0, 0);
    else { fprintf (stderr, "usage: noise [--seconds S] [--threshold TICKS]\n"); return 2; }

  struct timespec a, b, nap = { 0, 200000000 };
  clock_gettime (CLOCK_MONOTONIC, &a);
  uint64_t t0 = ticks ();
  nanosleep (&nap, 0);
  uint64_t t1 = ticks ();
  clock_gettime (CLOCK_MONOTONIC, &b);
  double hz = (t1 - t0) / ((b.tv_sec - a.tv_sec) + 1e-9 * (b.tv_nsec - a.tv_nsec));
  run_ticks = (uint64_t) (seconds * hz);

  cpu_set_t mask;
  if (sched_getaffinity (0, sizeof mask, &mask)) { perror ("sched_getaffinity"); return 2; }
  int n = 0;
  for (int c = 0; c < CPU_SETSIZE; c++)
    if (CPU_ISSET (c, &mask)) workers[n++].cpu = c;
  pthread_t th[CPU_SETSIZE];
  pthread_barrier_init (&start, 0, n);
  for (int i = 0; i < n; i++)
    if (pthread_create (&th[i], 0, work, &workers[i])) { perror ("pthread_create"); return 2; }
  for (int i = 0; i < n; i++) pthread_join (th[i], 0);

  static double loss[CPU_SETSIZE];
  uint64_t hist[BUCKETS] = { 0 }, gaps = 0;
  double sum = 0;
  printf ("NOISE tsc_hz %.0f seconds %.1f threshold_ticks %llu cpus %d\n", hz, seconds,
	  (unsigned long long) threshold, n);
  for (int i = 0; i < n; i++)
    {
      Worker *w = &workers[i];
      /* Time in long steps, less the work one normal step would have done.  */
      loss[i] = (double) (w->gap_ticks - w->gaps * w->shortest) / run_ticks;
      sum += loss[i];
      gaps += w->gaps;
      for (int k = 0; k < BUCKETS; k++) hist[k] += w->hist[k];
      printf ("CPU %d steps %llu shortest %llu gaps %llu gaps_per_s %.1f longest_us %.1f lost_ppm %.1f\n",
	      w->cpu, (unsigned long long) w->steps, (unsigned long long) w->shortest,
	      (unsigned long long) w->gaps, w->gaps / seconds, w->longest / hz * 1e6, loss[i] * 1e6);
    }
  for (int k = 0; k < BUCKETS; k++)
    if (hist[k])
      printf ("HIST from_us %.2f count %llu\n", (double) ((uint64_t) 1 << k) / hz * 1e6,
	      (unsigned long long) hist[k]);
  qsort (loss, n, sizeof loss[0], by_loss);
  printf ("SUMMARY cpus %d mean_lost_pct %.4f median_lost_pct %.4f worst_lost_pct %.4f gaps_per_cpu_s %.1f\n",
	  n, 100 * sum / n, 100 * loss[n / 2], 100 * loss[n - 1], gaps / seconds / n);
  return 0;
}
