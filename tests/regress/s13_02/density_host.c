/* S13-02 host test of libgomp's default team size on KNC (libgomp/config/linux/knc/card.h):
   four threads on every core of the default core places (one per logical CPU), and
   GOMP_KNC_THREADS_PER_CORE (1 to 4) to change it.  tests/tools/test_s13_02.py compiles this
   with the Cygwin GCC against the lane's card.h.

   Expected:
   - the default density is 4 (S13-02 decision rule, confirming batch 2026-11-18: two per core
     was slower on long compute-bound runs);
   - GOMP_KNC_THREADS_PER_CORE: unset gives the default; 1, 2, 3, 4 (blanks around them
     allowed) give themselves; anything else is invalid and keeps the default;
   - the team is the sum over the cores of min (density, CPUs of the core in the mask):
     120, 112 and 118 for a full 7120, 3120 and 5110P; a core with fewer CPUs than the density
     gives what it has; never 0.  */
#include "card.h"

static int failed;

static void
density (const char *env, unsigned int want, bool want_invalid)
{
  bool invalid = !want_invalid;
  unsigned int got = gomp_knc_density (env, &invalid);
  bool ok = got == want && invalid == want_invalid;

  printf ("%s GOMP_KNC_THREADS_PER_CORE %s%s%s: %u%s (want %u%s)\n", ok ? "ok  " : "FAIL",
	  env ? "'" : "", env ? env : "unset", env ? "'" : "", got, invalid ? " invalid" : "",
	  want, want_invalid ? " invalid" : "");
  failed += !ok;
}

static void
team (const char *what, const unsigned long *core_cpus, unsigned long ncores,
      unsigned int k, unsigned long want)
{
  unsigned long got = gomp_knc_default_team (core_cpus, ncores, k);

  printf ("%s %s, %u per core: team of %lu (want %lu)\n", got == want ? "ok  " : "FAIL",
	  what, k, got, want);
  failed += got != want;
}

int
main (void)
{
  static const char *const bad[] = { "", " ", "0", "5", "240", "-1", "+2", "2x", "2.5", "two",
				     "18446744073709551618" };
  static const unsigned long ragged[] = { 4, 4, 1, 2, 3 };
  unsigned long full[61];
  unsigned int i;

  for (i = 0; i < 61; i++)
    full[i] = GOMP_KNC_THREADS_PER_CORE;

  failed += GOMP_KNC_DENSITY_DEFAULT != 4;
  printf ("%s default density %d (want 4)\n", GOMP_KNC_DENSITY_DEFAULT == 4 ? "ok  " : "FAIL",
	  GOMP_KNC_DENSITY_DEFAULT);
  density (NULL, 4, false);
  density ("1", 1, false);
  density ("2", 2, false);
  density ("3", 3, false);
  density ("4", 4, false);
  density (" 4\t", 4, false);
  for (i = 0; i < sizeof bad / sizeof bad[0]; i++)
    density (bad[i], 4, true);

  team ("7120, 60 cores", full, 60, 2, 120);
  team ("3120, 56 cores", full, 56, 2, 112);
  team ("5110P, 59 cores", full, 59, 2, 118);
  team ("7120, 60 cores", full, 60, 1, 60);
  team ("7120, 60 cores", full, 60, 3, 180);
  team ("7120, 60 cores", full, 60, 4, 240);
  team ("cores with 4, 4, 1, 2, 3 CPUs", ragged, 5, 2, 9);
  team ("cores with 4, 4, 1, 2, 3 CPUs", ragged, 5, 4, 14);
  team ("cores with 4, 4, 1, 2, 3 CPUs", ragged, 5, 1, 5);
  team ("no core", full, 0, 2, 1);

  printf ("%s density: %d failed\n", failed ? "FAIL" : "PASS", failed);
  return failed != 0;
}
