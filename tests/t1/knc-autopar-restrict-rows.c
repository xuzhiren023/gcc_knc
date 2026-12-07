// options: -O2 -march=knc -ftree-parallelize-loops -mknc-adaptive-autopar -fopt-info-vec-optimized
// scan-asm-func restrict_rows: __knc_autopar_choose_v4[\s\S]*?__knc_autopar_choose_v4
// scan-asm-func restrict_rows: (?:\bvfmadd\w*pd\b[^\n]*\{%k[1-7]\}[\s\S]*?){2}
// scan-asm-func restrict_rows._loopfn.0: \bvfmadd\w*pd\b[^\n]*\{%k[1-7]\}
// scan-output-not: loop versioned for vectorization because of possible aliasing

#ifndef NATIVE_DRIVER

/* With out four doubles after in and m = 4, the accesses are disjoint.
   The prefix and serial/suffix bodies and the worker must all reach the
   masked FMA for this row.  An alias fallback only in the worker rounds
   differently using x87.  */
unsigned
restrict_rows (double (*restrict out)[1024], const double (*restrict in)[1024],
               const unsigned *restrict k, unsigned n, unsigned long m,
               double a, double b)
{
  unsigned sum = 5;
  for (unsigned i = 0; i < n; ++i)
    {
      unsigned long j = 0;
      do
        out[i][j] = in[i][j] * a + b;
      while (++j < m);
      sum += k[i];
    }
  return sum;
}

#else

#include <omp.h>
#include <stdbool.h>
#include <stdio.h>
#include <string.h>
#include "gomp-knc-autopar.h"

extern unsigned restrict_rows (double (*)[1024], const double (*)[1024],
                               const unsigned *, unsigned, unsigned long,
                               double, double);
extern bool __knc_autopar_icv_ready (void);
extern void __real___knc_GOMP_parallel (void (*) (void *), void *, unsigned,
                                       unsigned);

enum { rows = 1024, columns = 1024, active = 4 };
static double input[2][rows * columns + active];
static unsigned weights[rows];
static unsigned requested_workers = 1, actual_workers, launches, resumes;

/* Exercise the compiler's cold prefix on the forked call without depending
   on the runtime cost estimate.  The launch itself still runs through libgomp.  */
unsigned long long
__wrap___knc_autopar_choose_v4 (unsigned long long latch, unsigned bytes,
                              unsigned insns, unsigned repeats, unsigned kind,
                              unsigned long long inner, unsigned inner_insns,
                              unsigned chain, unsigned long long min_latch,
                              struct knc_autopar_site *site)
{
  if (requested_workers > 1 && kind == KNC_PREFIX_CAPABLE)
    return KNC_PREFIX_PICK;
  if (kind == KNC_PREFIX_TIMED)
    ++resumes;
  return requested_workers;
}

struct outlined_call
{
  void (*body) (void *);
  void *data;
};

static void
observe_team (void *argument)
{
  const struct outlined_call *call = argument;
  if (omp_get_thread_num () == 0)
    actual_workers = omp_get_num_threads ();
  call->body (call->data);
}

void
__wrap___knc_GOMP_parallel (void (*body) (void *), void *data,
                            unsigned workers, unsigned flags)
{
  struct outlined_call call = {body, data};
  ++launches;
  __real___knc_GOMP_parallel (observe_team, &call, workers, flags);
}

int
main (void)
{
  unsigned sums[2];
  omp_set_dynamic (0);
  for (unsigned mode = 0; mode < 2; ++mode)
    {
      for (unsigned i = 0; i < rows; ++i)
        {
          weights[i] = 1;
          for (unsigned j = 0; j < active; ++j)
            input[mode][i * columns + j] = 0x1.c7d87dab4881dp+2;
        }
      requested_workers = mode + 1;
      if (mode && !__knc_autopar_icv_ready ())
	{
	  puts ("OpenMP runtime unavailable for the forked call");
	  return 1;
	}
      sums[mode] = restrict_rows ((double (*)[columns]) (input[mode] + active),
                                 (const double (*)[columns]) input[mode],
                                 weights, rows, active, 1.1, 0.3);
      if (launches != mode || sums[mode] != rows + 5)
        {
          printf ("mode=%u launches=%u sum=%u\n", mode, launches, sums[mode]);
          return 1;
        }
    }

  unsigned wrong_outputs = 0;
  for (unsigned i = 0; i < rows; ++i)
    for (unsigned j = 0; j < active; ++j)
      wrong_outputs += input[0][i * columns + active + j] != 0x1.0450ab849b143p+3;
  int rows_match = memcmp (input[0], input[1], sizeof input[0]) == 0;
  printf ("rows=%u workers=%u prefix-resumes=%u equal=%d wrong-outputs=%u\n",
          rows, actual_workers, resumes, rows_match, wrong_outputs);
  return actual_workers != 2 || resumes != 1 || !rows_match || wrong_outputs != 0;
}

#endif
