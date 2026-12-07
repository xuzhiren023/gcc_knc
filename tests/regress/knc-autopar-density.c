/* S16-102, full card with default core places. Compile KERNELS at -O3
   -ftree-parallelize-loops -mknc-adaptive-autopar. Compile the driver
   separately without autopar and link with -Wl,--wrap=GOMP_parallel.
   tools/s16_102_green.sh runs the placement and growth cases in fresh processes.  */
static inline unsigned mix (unsigned x)
{
  x = (x * x + 17) ^ (x >> 7);
  x = (x * x + 19) ^ (x >> 9);
  return (x * x + 23) ^ (x >> 11);
}

#ifdef PLACEMENT
#define _GNU_SOURCE
#include <omp.h>
#include <sched.h>
#include <stdio.h>
#include <string.h>
#include "libgomp_g.h"

enum { places = 60, max_workers = 240, items = 4093 };
static unsigned out[items];
static int actual, place[max_workers], cpu[max_workers];

static void placed_compute (void *unused)
{
  unsigned t = omp_get_thread_num (), n = omp_get_num_threads ();
  if (t == 0)
    actual = n;
  place[t] = omp_get_place_num ();
  cpu[t] = sched_getcpu ();
  for (unsigned i = t; i < items; i += n)
    out[i] = mix (i);
}

int main (int argc, char **argv)
{
  /* Alternate equal-sized teams that require different bindings. */
  static const unsigned shapes[][2] = {
    { 15, 1 }, { 15, 2 }, { 30, 1 }, { 15, 3 }, { 15, 4 },
    { 30, 2 }, { 60, 1 }, { 30, 3 }, { 30, 4 }
  };
  int select = argc == 2 && strcmp (argv[1], "selector") == 0;
  int failed = 0;
  if (argc != 1 && !select)
    return 2;
  if (omp_get_partition_num_places () != places)
    {
      puts ("full 60-core default partition required");
      return 2;
    }
  puts (select ? "BEGIN selector placement" : "BEGIN placement");
  unsigned cases = select ? 1 : sizeof shapes / sizeof *shapes;
  for (unsigned k = 0; k < cases; ++k)
    {
      unsigned c = select ? 15 : shapes[k][0], d = select ? 2 : shapes[k][1];
      unsigned n = c * d, workers = n, flags = (c == places ? 0 : c) << 8;
      unsigned occupancy[places] = {0}, occupied = 0, correct_density = 0;
      unsigned errors = 0, bad_cpu = 0;
      if (select)
        {
          /* With a 30-worker limit and no spinning, first create a pool
             using ordinary spread. Price a fixed 750,000 × 10 issue demand. */
          GOMP_parallel (placed_compute, 0, n, 0);
          unsigned long long choice
            = GOMP_knc_autopar_workers_v3 (749999, 0, 10, 1, 0, 0, 0, 0, NULL);
          workers = (unsigned) choice;
          flags = choice >> 32;
          printf ("selector_workers=%u selector_flags=0x%x\n", workers, flags);
          if (workers != n || flags != (c << 8))
            return 1;
        }
      actual = 0;
      for (unsigned i = 0; i < items; ++i)
        out[i] = ~mix (i);
      GOMP_parallel (placed_compute, 0, workers, flags);
      for (int t = 0; t < actual; ++t)
        {
          if ((unsigned) place[t] < places)
            ++occupancy[place[t]];
          bad_cpu += cpu[t] < 0;
          for (int u = 0; u < t; ++u)
            bad_cpu += cpu[t] == cpu[u];
        }
      for (unsigned p = 0; p < places; ++p)
        {
          occupied += occupancy[p] != 0;
          correct_density += occupancy[p] == d;
        }
      for (unsigned i = 0; i < items; ++i)
        errors += out[i] != mix (i);
      int restored = omp_get_partition_num_places ();
      printf ("cores=%u density=%u workers=%d occupied=%u at_density=%u "
              "cpu_errors=%u mismatches=%u restored_places=%d\n",
              c, d, actual, occupied, correct_density, bad_cpu, errors, restored);
      failed |= actual != (int) n || occupied != c || correct_density != c
                || bad_cpu != 0 || errors != 0 || restored != places;
    }
  puts (select ? "END selector placement" : "END placement");
  return failed;
}
#elif defined (KERNELS)
void compute (unsigned *out, unsigned n)
{
  for (unsigned i = 0; i < n; ++i)
    out[i] = mix (i);
}

void heavy (unsigned *out, unsigned n)
{
  for (unsigned i = 0; i < n; ++i)
    {
      unsigned x = i;
      for (unsigned j = 0; j < 65536; ++j) x = mix (x);
      out[i] = x;
    }
}

void unknown (unsigned *restrict out, const unsigned char *length, unsigned n)
{
  for (unsigned i = 0; i < n; ++i)
    {
      unsigned x = i;
      for (unsigned j = 0; j < length[i]; ++j)
        x = mix (x);
      out[i] = x;
    }
}
#else
#include <omp.h>
#include <stdio.h>
#include <string.h>

typedef void body (void *);
extern void __real_GOMP_parallel (body *, void *, unsigned, unsigned);
extern void heavy (unsigned *, unsigned);
extern void compute (unsigned *, unsigned);
extern void unknown (unsigned *, const unsigned char *, unsigned);
static struct { body *fn; void *arg; } call;
static int actual, place[240];
static unsigned requested;

static void observe (void *unused)
{
  if (omp_get_thread_num () == 0)
    actual = omp_get_num_threads ();
  place[omp_get_thread_num ()] = omp_get_place_num ();
  call.fn (call.arg);
}

void __wrap_GOMP_parallel (body *fn, void *arg, unsigned n, unsigned flags)
{
  requested = n;
  call.fn = fn;
  call.arg = arg;
  __real_GOMP_parallel (observe, 0, n, flags);
#ifdef SPECTRAL
  fprintf (stderr, "fork fn=%p requested=%u actual=%d\n", (void *)fn, n, actual);
#endif
}

#ifndef SPECTRAL
static void inactive_compute (void *out) { compute (out, 32768); }

static void warm (void *arg)
{
  if (omp_get_thread_num () == 0)
    *(int *)arg = omp_get_num_threads ();
}

int main (int argc, char **argv)
{
  /* With 180 workers retained both 60 and 120 can shrink the same pool.
     An already matching 120-worker pool would confound v1's compute price. */
  enum { n = 1 << 21, team = 120, retained = 180 };
  static unsigned out[n];
  static unsigned char length[n];
  int failed = 0;
  if (argc == 2)
    {
      int clip = strcmp (argv[1], "clip") == 0;
      int grow = strcmp (argv[1], "grow") == 0;
      int inactive = strcmp (argv[1], "inactive") == 0;
      if (!clip && !grow && !inactive && strcmp (argv[1], "repeat")) return 2;
      unsigned count = clip ? 64 : grow ? n : 32768;
      for (unsigned call = 1; call <= (clip ? 1U : 64U); ++call)
        {
          for (unsigned i = 0; i < count; ++i) out[i] = ~mix (i);
          actual = 0;
          if (inactive) __real_GOMP_parallel (inactive_compute, out, 1, 0);
          else if (clip) heavy (out, count);
          else compute (out, count);
          unsigned errors = 0;
          for (unsigned i = 0; i < count; ++i)
            {
              unsigned x = mix (i);
              if (clip) for (unsigned j = 1; j < 65536; ++j) x = mix (x);
              errors += x != out[i];
            }
          printf ("%s call=%u request=%u outlined_workers=%d mismatches=%u\n", argv[1], call,
                  actual ? requested : 0, actual, errors);
          if (errors || (inactive && actual)
              || (clip && (actual < 2 || requested != (unsigned)actual
                           || requested > count || requested > (unsigned)omp_get_thread_limit ()))
              || (!clip && !grow && call == 1 && actual)) return 1;
          if (grow ? actual == team : actual > 1) return 0;
        }
      return !inactive;
    }
  for (unsigned i = 0; i < n; ++i)
    length[i] = 1 + (i & 3);
  const unsigned trips[] = { 16384, 256, n, n };
  const char *name[] = { "cold", "small", "compute", "unknown" };
  for (int k = 0; k < 4; ++k)
    {
      for (unsigned i = 0; i < trips[k]; ++i)
        out[i] = ~mix (i);
      if (k)
        {
          int warmed = 0;
          __real_GOMP_parallel (warm, &warmed, retained, 0);
          if (warmed != retained || omp_get_num_places () != team / 2)
            { puts ("full 60-core default placement required"); return 2; }
        }
      actual = 0;  /* Remains zero only when the original loop runs. */
      if (k == 3)
        unknown (out, length, trips[k]);
      else
        compute (out, trips[k]);
      unsigned occupancy[60] = {0}, cores = 0, pairs = 0;
      for (int t = 0; t < actual; ++t)
        if ((unsigned)place[t] < 60) ++occupancy[place[t]];
      for (int i = 0; i < 60; ++i)
        {
          cores += occupancy[i] != 0;
          pairs += occupancy[i] == 2;
        }
      unsigned errors = 0;
      for (unsigned i = 0; i < trips[k]; ++i)
        {
          unsigned x = mix (i);
          if (k == 3)
            for (unsigned j = 1; j < length[i]; ++j)
              x = mix (x);
          errors += x != out[i];
        }
      printf ("%s outlined_workers=%d cores=%u two_worker_cores=%u mismatches=%u\n",
              name[k], actual, cores, pairs, errors);
      failed |= errors != 0 || (k < 2 ? actual != 0 : actual != team || pairs != 60);
    }
  return failed;
}
#endif
#endif
