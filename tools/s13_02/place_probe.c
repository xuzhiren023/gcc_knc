/* S13-02 phase 1: show where one configuration really puts its threads.
   One line: threads, cores used, fewest and most threads on a used core,
   distinct CPUs, threads that changed CPU during 20 ms of work, and whether
   consecutive team members share a core (CPU of thread 0, 1, 2, 3, 4).  */
#define _GNU_SOURCE
#include <omp.h>
#include <sched.h>
#include <stdio.h>
#include <string.h>

static int core_of (int cpu)
{
  char path[128];
  int id = -1;
  FILE *f;
  snprintf (path, sizeof path, "/sys/devices/system/cpu/cpu%d/topology/core_id", cpu);
  f = fopen (path, "r");
  if (f) { if (fscanf (f, "%d", &id) != 1) id = -1; fclose (f); }
  return id;
}

int main (void)
{
  static int cpu[1024], after[1024], per_core[1024], per_cpu[1024];
  int n = 0, i, cores = 0, distinct = 0, low = 1 << 30, high = 0, moved = 0;
#pragma omp parallel
  {
    int me = omp_get_thread_num ();
    double end = omp_get_wtime () + 0.02;
#pragma omp single
    n = omp_get_num_threads ();
    if (me < 1024) cpu[me] = sched_getcpu ();
    while (omp_get_wtime () < end);
    if (me < 1024) after[me] = sched_getcpu ();
  }
  if (n > 1024) n = 1024;
  for (i = 0; i < n; i++)
    {
      int core = core_of (cpu[i]);
      if (core < 0 || core >= 1024 || cpu[i] >= 1024) return 2;
      per_core[core]++; per_cpu[cpu[i]]++;
      moved += cpu[i] != after[i];
    }
  for (i = 0; i < 1024; i++)
    {
      distinct += per_cpu[i] != 0;
      if (!per_core[i]) continue;
      cores++;
      if (per_core[i] < low) low = per_core[i];
      if (per_core[i] > high) high = per_core[i];
    }
  printf ("S13_PLACE {\"threads\":%d,\"cores\":%d,\"min_per_core\":%d,\"max_per_core\":%d,"
	  "\"cpus\":%d,\"moved\":%d,\"first\":[%d,%d,%d,%d,%d]}\n", n, cores, low, high,
	  distinct, moved, cpu[0], cpu[1], cpu[2], cpu[3], cpu[4]);
  return 0;
}
