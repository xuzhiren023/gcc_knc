/* S16-239. Build the kernel twice from this file so only autopar differs. */
#ifdef KERNEL
void
KERNEL (unsigned *out, unsigned width, unsigned visits)
{
  for (unsigned v = 0; v < visits; ++v)
    {
      /* Each visit consumes a result of the previous one. Only the inner
         loop is independent, and its trip count is invariant across visits. */
      unsigned seed = out[width - 1] + v;
      for (unsigned i = 0; i < width; ++i)
        out[i] = (out[i] ^ seed) + i + 1;
    }
}
#define ROWS_NAME(k) k##_rows
#define ROWS(k) ROWS_NAME(k)
void
ROWS (KERNEL) (unsigned *out, unsigned n, unsigned long rounds)
{
  for (unsigned i = 0; i < n; ++i)
    {
      unsigned v = out[i];
      unsigned long j = rounds;
      do v = v * 33 + 1; while (--j);
      out[i] = v;
    }
}
#else
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include "gomp-knc-autopar.h"

typedef unsigned long long u64;
typedef void kernel (unsigned *, unsigned, unsigned);
extern kernel serial, adaptive;
extern void serial_rows (unsigned *, unsigned, unsigned long);
extern void adaptive_rows (unsigned *, unsigned, unsigned long);
extern u64 __real___knc_autopar_choose_v4 (u64, unsigned, unsigned, unsigned,
                                          unsigned, u64, unsigned, unsigned,
                                          u64, struct knc_autopar_site *);
extern void __real___knc_GOMP_parallel (void (*) (void *), void *, unsigned, unsigned);
static unsigned choices, samples, forks;

u64
__wrap___knc_autopar_choose_v4 (u64 latch, unsigned bytes, unsigned insns,
                               unsigned repeats, unsigned kind, u64 inner,
                               unsigned weight, unsigned chain, u64 floor,
                               struct knc_autopar_site *site)
{
  ++choices;
  u64 pick = __real___knc_autopar_choose_v4 (latch, bytes, insns, repeats, kind,
                                            inner, weight, chain, floor, site);
  samples += site->sample_token != 0;
  return pick;
}

void
__wrap___knc_GOMP_parallel (void (*body) (void *), void *data, unsigned n,
                           unsigned flags)
{
  ++forks;
  __real___knc_GOMP_parallel (body, data, n, flags);
}

enum { tiny_width = 3, admitted_width = 3456 };

static double
timed (kernel *run, unsigned *out, unsigned width, unsigned visits)
{
  for (unsigned i = 0; i < width; ++i) out[i] = 7 + 13 * i;
  struct timespec a, b;
  if (clock_gettime (CLOCK_MONOTONIC, &a)) exit (2);
  if (width == tiny_width)
    run (out, width, visits);
  else
    /* Keep the selector's repeats argument identical on every visit. */
    for (unsigned i = 0; i < visits; ++i) run (out, width, 1);
  if (clock_gettime (CLOCK_MONOTONIC, &b)) exit (2);
  return (b.tv_sec - a.tv_sec) + (b.tv_nsec - a.tv_nsec) * 1e-9;
}

static unsigned c[admitted_width] __attribute__ ((aligned (64)));
static unsigned f[admitted_width] __attribute__ ((aligned (64)));

static int
singleton_sequence (unsigned first_choices)
{
  const unsigned widths[] = { 1, 32, 1 };
  for (unsigned i = 0; i < 3; ++i)
    {
      choices = samples = forks = 0;
      serial_rows (c, widths[i], 7);
      adaptive_rows (f, widths[i], 7);
      int exact = !memcmp (c, f, sizeof c);
      printf ("prefix_width=%u choices=%u samples=%u forks=%u exact=%d\n",
              widths[i], choices, samples, forks, exact);
      if (!exact || forks || choices != (i ? 1 : first_choices)) return 1;
    }
  return 0;
}

static int
compare (unsigned width, unsigned visits)
{
  double ratios[4];
  int failed = 0;
  /* Warm both copies and allow the runtime to take genuine samples. */
  timed (serial, c, width, 64);
  timed (adaptive, f, width, 64);
  if (memcmp (c, f, width * sizeof *c) || forks) failed = 1;
  for (unsigned round = 0; round < 4; ++round)
    {
      double tc, tf;
      choices = samples = forks = 0;
      if (round == 1 || round == 2)
        {
          tf = timed (adaptive, f, width, visits);
          tc = timed (serial, c, width, visits);
        }
      else
        {
          tc = timed (serial, c, width, visits);
          tf = timed (adaptive, f, width, visits);
        }
      int exact = memcmp (c, f, width * sizeof *c) == 0;
      if (!(tc > 0 && tf > 0)) return 1;
      double ratio = tf / tc;
      printf ("width=%u round=%u visits=%u C_visits/s=%.1f F_visits/s=%.1f "
              "F/C_time=%.4f chooser_calls=%u samples=%u forks=%u exact=%d\n",
              width, round, visits, visits / tc, visits / tf, ratio, choices, samples, forks, exact);
      failed |= !exact || forks;
      if (width == tiny_width) failed |= choices != 0;
      else failed |= samples < 2 || choices > visits / 2;
      unsigned j = round;
      while (j && ratio < ratios[j-1]) { ratios[j] = ratios[j-1]; --j; }
      ratios[j] = ratio;
    }
  double median = (ratios[1] + ratios[2]) / 2;
  printf ("width=%u paired_median_F/C_time=%.4f\n", width, median);
  return failed || (width == tiny_width && median > 1.02);
}

int
main (void)
{
  int tiny = compare (tiny_width, 1000000);
  int cached = compare (admitted_width, 512);
  return singleton_sequence (0) || tiny || cached;
}
#endif
