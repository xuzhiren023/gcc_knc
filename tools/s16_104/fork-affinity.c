/* Reproduce the first ready fork and the 60-to-120 team resize on the card.  */
#define _GNU_SOURCE
#include <omp.h>
#include <sched.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>

enum { cores = 60, contexts = 4, capacity = cores * contexts };
static unsigned results[6][capacity];
static int cpus[cores][contexts];
static struct { int cpu, mask, place, partition; } workers[capacity];

static unsigned long long
now (void)
{
  struct timespec ts;
  if (clock_gettime (CLOCK_MONOTONIC, &ts))
    exit (2);
  return ts.tv_sec * 1000000000ULL + ts.tv_nsec;
}

static unsigned long long
fork_team (int call, int team, int trace)
{
  unsigned long long start = now ();
  #pragma omp parallel num_threads(team)
  {
    int t = omp_get_thread_num ();
    if (omp_get_num_threads () != team)
      exit (2);
    for (int i = t; i < capacity; i += team)
      results[call][i] = (unsigned) i * i + 1;
    if (trace)
      {
	cpu_set_t mask;
	if (sched_getaffinity (0, sizeof mask, &mask))
	  exit (2);
	workers[t].cpu = sched_getcpu ();
	workers[t].mask = CPU_COUNT (&mask);
	workers[t].place = omp_get_place_num ();
	workers[t].partition = -1;
	if (omp_get_partition_num_places () == 1)
	  omp_get_partition_place_nums (&workers[t].partition);
      }
  }
  return now () - start;
}

/* A negative rank denotes all CPUs of the place.  */
static void
check_mask (int size, int place, int rank)
{
  cpu_set_t mask, want;
  CPU_ZERO (&want);
  for (int k = 0; k < contexts; ++k)
    if (rank < 0 || k == rank)
      CPU_SET (cpus[place][k], &want);
  if (sched_getaffinity (0, sizeof mask, &mask) || !CPU_EQUAL (&mask, &want)
      || omp_get_place_num () != place || omp_get_num_threads () != size)
    {
      fprintf (stderr, "mask mismatch: level=%d thread=%d team=%d want place=%d rank=%d\n",
	       omp_get_level (), omp_get_thread_num (), size, place, rank);
      exit (1);
    }
  if (rank >= 0)
    {
      char have[32], expected[32];
      snprintf (expected, sizeof expected, "%d", cpus[place][rank]);
      omp_capture_affinity (have, sizeof have, "%A");
      if (strcmp (have, expected))
	{
	  fprintf (stderr, "displayed affinity %s, expected %s\n", have, expected);
	  exit (1);
	}
    }
}

static void
sequence (void)
{
  const int sizes[] = {240, 60, 240, 90};
  for (unsigned j = 0; j < sizeof sizes / sizeof sizes[0]; ++j)
    {
      int n = sizes[j];
      #pragma omp parallel num_threads(n) proc_bind(spread)
      {
	int t = omp_get_thread_num ();
	int p = n == 240 ? t / 4 : t % cores;
	int rank = n == 240 ? t % 4 : n == 90 && p < 30 ? t / cores : -1;
	check_mask (n, p, rank);
      }
      check_mask (1, 0, n == cores ? -1 : 0);
      if (j == 2)
	{
	  #pragma omp parallel num_threads(1)
	  check_mask (1, 0, -1);
	  check_mask (1, 0, -1);
	}
    }
  #pragma omp parallel num_threads(4) proc_bind(primary)
  check_mask (4, 0, omp_get_thread_num ());
  check_mask (1, 0, 0);

  #pragma omp parallel
  {
    int outer = omp_get_thread_num (), p = outer / 2, rank = outer % 2;
    check_mask (120, p, rank);
    #pragma omp parallel num_threads(1)
    {
      check_mask (1, p, rank);
      #pragma omp parallel
      check_mask (2, p, rank + 2 * omp_get_thread_num ());
      check_mask (1, p, rank);
    }
    check_mask (120, p, rank);
  }
  check_mask (1, 0, 0);
  puts ("PASS masks inside each team and after each join");
}

int
main (int argc, char **argv)
{
  if (argc < 2 || omp_get_num_places () != cores
      || omp_get_proc_bind () != omp_proc_bind_spread)
    return 2;
  for (int p = 0; p < cores; ++p)
    {
      if (omp_get_place_num_procs (p) != contexts)
	return 2;
      omp_get_place_proc_ids (p, cpus[p]);
    }

  if (strcmp (argv[1], "sequence") == 0)
    {
      sequence ();
      return 0;
    }
  int density = atoi (argv[1]);
  if (density < 1 || density > contexts)
    return 2;
  int team = cores * density;
  unsigned long long first = fork_team (0, team, 0);
  unsigned long long ready = fork_team (1, team, 0);
  if (density == 1)
    team *= 2;
  unsigned long long next = fork_team (2, team, 0);
  unsigned long long steady[2];
  if (density > 1)
    for (int i = 0; i < 2; ++i)
      steady[i] = fork_team (4 + i, team, 0);
  fork_team (3, team, 1);

  int exact = 1, wrong = 0, stacked = 0, seen[CPU_SETSIZE] = {0};
  for (int call = 0; call < (density == 1 ? 4 : 6); ++call)
    for (int i = 0; i < capacity; ++i)
      exact &= results[call][i] == (unsigned) i * i + 1;

  int per_place = team / cores;
  for (int t = 0; t < team; ++t)
    {
      int p = t / per_place, cpu = workers[t].cpu;
      if ((unsigned) cpu >= CPU_SETSIZE)
	return 2;
      stacked += seen[cpu]++ != 0;
      wrong += workers[t].place != p || workers[t].partition != p
	       || workers[t].mask != 1 || cpu != cpus[p][t % per_place];
    }
  printf ("density=%d first_ns=%llu ready_ns=%llu %s_ns=%llu "
	  "stacked=%d wrong_placement=%d exact=%d\n",
	  density, first, ready, density == 1 ? "resize_60_to_120" : "next_ready",
	  next, stacked, wrong, exact);
  if (!exact)
    return 2;
  if (density > 1)
    printf ("steady_ready_ns=%llu steady_next_ready_ns=%llu\n", steady[0], steady[1]);
  if (argc == 3 && strcmp (argv[2], "baseline") == 0)
    return 0;
  /* The resize creates 60 threads. Allow 25 ms for creation and dispatch.  */
  return wrong || stacked || (density != 1 && (ready >= 1000000
			      || steady[0] >= 1000000 || steady[1] >= 1000000))
         || next >= (density == 1 ? 25000000 : 1000000);
}
