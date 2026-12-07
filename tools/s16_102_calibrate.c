/* Fixed work and binding across exact, warm and diagnostic calls. */
#include <omp.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>

enum { N = 1 << 22, width = 16, rows = N / width, tile = 1024, tiles = 2880, samples = 11 };
static _Alignas(64) double a[N], b[N], y[N];
static unsigned integers[tiles * tile];
static unsigned char expected[sizeof y];
static int lengths[rows], indices[N];
static const int *columns[rows];
static const double *values[rows];
static _Alignas(64) struct stamp { uint64_t start, end; int place; char pad[44]; } stamps[240];
extern void stream_add (double *, const double *, const double *, unsigned);
extern void compute (unsigned *, unsigned);
extern void hpcg_shape (int, const int *, const double *const *,
                        const int *const *, const double *, double *);

static uint64_t ns (void)
{
  struct timespec t;
  if (clock_gettime (CLOCK_MONOTONIC, &t)) exit (2);
  return (uint64_t)t.tv_sec * 1000000000 + t.tv_nsec;
}

static void slice (int kind, int t, int team)
{
  unsigned count = kind == 0 ? N : kind == 1 ? tiles : rows;
  unsigned lo = (uint64_t)count * t / team, hi = (uint64_t)count * (t + 1) / team;
  if (kind == 0)
    stream_add (y + lo, a + lo, b + lo, hi - lo);
  else if (kind == 1)
    for (unsigned i = lo; i < hi; ++i) compute (integers + i * tile, tile);
  else
    hpcg_shape (hi - lo, lengths + lo, values + lo, columns + lo, b, y + lo);
}

static void run (int kind, int team, int diagnostic)
{
  if (team == 1) { slice (kind, 0, 1); return; }
  #pragma omp parallel num_threads(team)
  {
    int t = omp_get_thread_num ();
    if (diagnostic) stamps[t].start = ns ();
    slice (kind, t, team);
    if (diagnostic) stamps[t].end = ns ();
  }
}

static uint64_t binding (int cores, int team, int timed)
{
  unsigned occupancy[60] = {0};
  uint64_t start = timed ? ns () : 0;
  #pragma omp parallel num_threads(team)
  {
    int place = omp_get_place_num ();
    if (omp_get_num_threads () != team || (unsigned)place >= (unsigned)cores) exit (2);
    stamps[omp_get_thread_num ()].place = place;
  }
  uint64_t elapsed = timed ? ns () - start : 0;
  for (int t = 0; t < team; ++t) ++occupancy[stamps[t].place];
  for (int i = 0; i < cores; ++i)
    if (occupancy[i] != team / cores) exit (2);
  return elapsed;
}

static int compare (const void *a, const void *b)
{
  uint64_t x = *(const uint64_t *)a, y = *(const uint64_t *)b;
  return (x > y) - (x < y);
}

int main (int argc, char **argv)
{
  if (argc != 4) return 2;
  int cores = atoi (argv[1]), density = atoi (argv[2]), team = cores * density;
  int round = atoi (argv[3]);
  if (cores < 1 || cores > 60 || density < 1 || density > 4
      || omp_get_num_places () != cores || omp_get_proc_bind () != omp_proc_bind_spread) return 2;
  for (int i = 0; i < cores; ++i)
    if (omp_get_place_num_procs (i) != 4) return 2;
  int sizes[] = {team, team, 120, 180, 120};
  int forks = cores == 60 && density == 1 ? 5 : 2;
  uint64_t elapsed[5];
  for (int i = 0; i < forks; ++i)
    elapsed[i] = binding (cores, sizes[i], round);
  for (int i = 2; i < forks; ++i)
    printf ("resize round=%d from=%d to=%d ns=%llu\n", round,
            sizes[i-1], sizes[i], (unsigned long long)elapsed[i]);
  for (unsigned i = 0; i < N; ++i)
    {
      a[i] = (i % 7) + 1;
      b[i] = (i % 251) + 1;
      indices[i] = (i * 2654435761U) & (N - 1);
    }
  for (int r = 0; r < rows; ++r)
    {
      lengths[r] = width;
      columns[r] = indices + width * r;
      values[r] = a + width * r;
    }
  for (int kind = 0; kind != 3; ++kind)
    {
      void *out = kind == 1 ? (void *)integers : (void *)y;
      size_t bytes = kind == 0 ? sizeof y : kind == 1 ? sizeof integers : rows * sizeof *y;
      slice (kind, 0, 1);
      memcpy (expected, out, bytes);
      memset (out, 0xff, bytes);
      run (kind, team, 0);
      if (memcmp (expected, out, bytes)) return 3;
      if (!round) continue;
      run (kind, team, 0);  /* Rewarm workers after the exact comparison. */
      uint64_t wall[samples];
      for (int i = 0; i < samples; ++i)
        {
          uint64_t begin = ns ();
          run (kind, team, 0);
          wall[i] = ns () - begin;
        }
      if (memcmp (expected, out, bytes)) return 3;
      if (cores == 60 && density == 3)
        for (int i = 0; i < samples; ++i)
          printf ("warm %d %d %d %llu\n", round, kind, i, (unsigned long long)wall[i]);
      qsort (wall, samples, sizeof *wall, compare);
      printf ("row round=%d cores=%d density=%d kind=%d min_ns=%llu median_ns=%llu max_ns=%llu exact=1\n",
              round, cores, density, kind, (unsigned long long)wall[0],
              (unsigned long long)wall[samples/2], (unsigned long long)wall[samples-1]);
      if (cores == 60 && density == 3)
        {
          run (kind, team, 0);
          run (kind, team, 1);
          if (memcmp (expected, out, bytes)) return 3;
          for (int i = 0; i < team; ++i)
            printf ("worker %d %d %d %llu %llu\n", round, kind, i,
                    (unsigned long long)stamps[i].start, (unsigned long long)stamps[i].end);
        }
    }
  if (round == 5 && team > 1)
    {
      /* Match S16-67's 32-fork batches after the placement has settled. */
      uint64_t wall[samples];
      for (int i = -1; i < samples; ++i)
        {
          uint64_t start = ns ();
          for (int j = 0; j < 32; ++j)
            {
              #pragma omp parallel num_threads(team)
              { __asm__ volatile ("" ::: "memory"); }
            }
          if (i >= 0) wall[i] = (ns () - start) / 32;
        }
      qsort (wall, samples, sizeof *wall, compare);
      printf ("parked round=%d cores=%d density=%d min_ns=%llu median_ns=%llu max_ns=%llu\n",
              round, cores, density, (unsigned long long)wall[0],
              (unsigned long long)wall[samples/2], (unsigned long long)wall[samples-1]);
    }
  printf ("placement round=%d cores=%d density=%d actual=%d first_ns=%llu ready_ns=%llu exact=1\n",
          round, cores, density, team, (unsigned long long)elapsed[0], (unsigned long long)elapsed[1]);
  return 0;
}
