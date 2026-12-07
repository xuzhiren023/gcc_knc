#include <fenv.h>
#include <stddef.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include <unistd.h>
#include "gomp-knc-autopar.h"

extern unsigned unknown_work (unsigned *, const unsigned char *, unsigned, unsigned long);
extern void measured_work (unsigned *, unsigned);
extern double ordered_sum (const double *, unsigned);
extern double serial_ordered_sum (const double *, unsigned);
extern void __real___knc_GOMP_parallel (void (*) (void *), void *, unsigned, unsigned);
extern unsigned long long __knc_autopar_choose_v4 (unsigned long long, unsigned,
  unsigned, unsigned, unsigned, unsigned long long, unsigned, unsigned,
  unsigned long long, struct knc_autopar_site *);

_Static_assert (sizeof (struct knc_autopar_site) == 224
                && offsetof (struct knc_autopar_site, reason) == 0
                && offsetof (struct knc_autopar_site, sample_token) == 8
                && offsetof (struct knc_autopar_site, sample_ticks) == 16,
                "compiler-accessed v4 site layout");

enum { rows = 1 << 20, max_prefix = 256 };
static unsigned out[rows], launches, prefix;
static unsigned char count[rows];
static int check_prefix, dirty_tail;

unsigned rotate_word (unsigned x) { return x; }

void
__wrap___knc_GOMP_parallel (void (*body) (void *), void *data,
                            unsigned workers, unsigned flags)
{
  if (workers > 1 && ++launches == 1 && check_prefix)
    {
      while (prefix < rows && out[prefix])
        ++prefix;
      for (unsigned i = prefix; i < rows; ++i)
        dirty_tail |= out[i] != 0;
    }
  __real___knc_GOMP_parallel (body, data, workers, flags);
}

static int
measured (void)
{
  struct knc_autopar_site site = {0};
  unsigned picks[3], observations = 0;
  /* At 15 workers, two 10M-tick samples save over 13.45 ms in total
     at both reported clock rates. One cannot repay the first team. */
  for (unsigned i = 0; i < 3; ++i)
    {
      picks[i] = (unsigned) __knc_autopar_choose_v4
        (65535, 4, 8, 0, KNC_COMPUTE, 0, 0, 1, 0, &site);
      if (i < 2 && picks[i] == 1 && site.sample_token)
        {
          site.sample_ticks = 10000000;
          ++observations;
        }
      if (i == 0) usleep (1000); /* Allow the selector to calibrate its TSC. */
    }
  printf ("serial observations=%u (10000000 ticks each) workers=%u,%u,%u\n",
          observations, picks[0], picks[1], picks[2]);
  return observations != 2 || picks[0] != 1 || picks[1] != 1 || picks[2] <= 1;
}

static int
amortized (void)
{
  struct knc_autopar_site sites[2] = {0};
  /* A 1M-tick visit takes 0.75-0.81 ms. The 15-worker quote is 0.560 ms.
     At 13.45 ms fixed cost raw time crosses in 17-18 observations, net
     savings in 54-71, and either site alone takes over 105 visits. */
  for (unsigned i = 0; i < 90; ++i)
    {
      struct knc_autopar_site *s = &sites[i % 2];
      unsigned n = __knc_autopar_choose_v4 (16383, 4, 295, 0, KNC_COMPUTE,
					    0, 0, 1, 0, s);
      if (n > 1)
	{
	  printf ("first fork on visit %u across two sites, workers=%u\n", i+1, n);
	  return i < 49;
	}
      if (!s->sample_token) return 1;
      s->sample_ticks = 1000000;
      if (i == 0) usleep (1000);
    }
  puts ("neither site forked in 90 visits");
  return 1;
}

static int
selector_cost (void)
{
  struct knc_autopar_site site = {0};
  struct timespec a, b;
  clock_gettime (CLOCK_MONOTONIC, &a);
  for (unsigned i = 0; i < 1000; ++i)
    {
      if ((unsigned) __knc_autopar_choose_v4
	  (8191, 4, 4, 0, KNC_COMPUTE, 0, 0, 1, 0, &site) != 1)
	return 1;
      if (site.sample_token) site.sample_ticks = 64;
    }
  clock_gettime (CLOCK_MONOTONIC, &b);
  printf ("cold selector ns/visit=%.1f price searches=%u\n",
	  ((b.tv_sec-a.tv_sec)*1e9 + b.tv_nsec-a.tv_nsec) / 1000, site.prices);
  return !site.prices || site.prices >= 100;
}

static int
integer_result (unsigned visits)
{
  unsigned expected[8];
  for (unsigned k = 0; k < 8; ++k)
    {
      unsigned v = 192 + k;
      for (unsigned j = 0; j < 192; ++j) v = v * 33u + 1;
      expected[k] = v;
    }
  for (unsigned i = 0; i < rows; ++i) count[i] = 192 + i % 8;
  for (unsigned visit = 1; visit <= visits; ++visit)
    {
      unsigned sum = unknown_work (out, count, rows, 192), reference = 17;
      for (unsigned i = 0; i < rows; ++i)
        {
          unsigned want = visit * ((expected[i % 8] ^ i) | 1u);
          if (out[i] != want)
            {
              printf ("visit=%u row=%u got=%u expected=%u\n", visit, i, out[i], want);
              return 1;
            }
          reference += want;
        }
      if (sum != reference)
        {
          printf ("visit=%u sum=%u expected=%u\n", visit, sum, reference);
          return 1;
        }
    }
  printf ("integer visits=%u rows=%u exact\n", visits, rows);
  return 0;
}

static int __attribute__ ((optimize ("rounding-math", "no-associative-math")))
ordered (void)
{
  static double x[rows];
  if (fesetround (FE_UPWARD)) return 2;
  for (unsigned i = 0; i < rows; ++i) x[i] = 1;
  x[0] = 0x1p100;
  x[rows - 1] = -0x1p100;
  double reference = serial_ordered_sum (x, rows);
  double got = ordered_sum (x, rows);
  printf ("upward FP sum=%a serial=%a\n", got, reference);
  return memcmp (&got, &reference, sizeof got) != 0;
}

int
main (int argc, char **argv)
{
  if (argc != 2) return 2;
  if (!strcmp (argv[1], "selector-cost")) return selector_cost ();
  if (setenv ("OMP_NUM_THREADS", "15", 1)) return 2;
  if (!strcmp (argv[1], "measured")) return measured ();
  if (!strcmp (argv[1], "amortized")) return amortized ();
  if (!strcmp (argv[1], "abi"))
    {
      int wrong = integer_result (3);
      printf ("mixed-version forks=%u\n", launches);
      return wrong || !launches;
    }
  if (!strcmp (argv[1], "legacy-compute"))
    {
      /* The baseline compiler emits this saturated count for an unknown
	 row loop containing a UINT_MAX-trip inner loop. Expect a full sample. */
      struct knc_autopar_site saturated = {0};
      if (__knc_autopar_choose_v4 (1023, 8, 10, 0, KNC_UNKNOWN, 0, ~0U, 2,
				   3, &saturated) != 1 || !saturated.sample_token)
	return 1;
      unsigned visits = 0;
      while (!launches && visits < 64)
	{ measured_work (out, rows / 8); ++visits; }
      for (unsigned i = 0; i < rows / 8; ++i)
	if (out[i] != visits * (i+1)) return 1;
      printf ("old compute caller visits=%u forks=%u exact\n", visits, launches);
      return !launches || visits < 2;
    }
  if (strcmp (argv[1], "bounded")) return 2;
  check_prefix = 1;
  int wrong = integer_result (1);
  printf ("fork-calls=%u rows-before-fork=%u bound=%u dirty-tail=%d\n",
          launches, launches ? prefix : rows, max_prefix, dirty_tail);
  wrong |= launches != 1 || dirty_tail || !prefix || prefix > max_prefix;
  return ordered () || wrong;
}
