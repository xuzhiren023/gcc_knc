// options: -O2 -march=knc -fno-tree-vectorize -ftree-parallelize-loops -mknc-adaptive-autopar -mknc-phinix-region-report -fdump-tree-optimized=stderr
// scan-output: ^;; Function adaptive_fill(?:\.knc_parallel\.\d+)? \((?:(?!^;; Function)[\s\S])*?^  (\w+) = __knc_autopar_choose_v4 \([^;]*\);[\s\S]*?^  (\w+) = \(unsigned int\) \1;[\s\S]*?if \(\2 (?:>|<=) 1\)
// scan-output: \w*[Pp]arallel \(adaptive_fill(?:\.knc_parallel\.\d+)?\._loopfn\.\d+,
// scan-output-not: ^;; Function adaptive_fill \((?:(?!^;; Function)[\s\S])*?__knc_autopar_choose_v4
// scan-output: ^;; Function adaptive_fill \((?:(?!^;; Function)[\s\S])*?adaptive_fill\.knc_parallel\.\d+
// scan-output: ^  # (\w+) = PHI <[^>\n]+>[\s\S]*?\b\w*phinix_serial \([^,\n]+, \1,
// scan-output: ^;; Function unknown_rows \((?:(?!^;; Function)[\s\S])*?__knc_autopar_choose_v4 \([^,\n]+, \d+, \d+, 0, 5,
// scan-output: ^;; Function unknown_rows \((?:(?!^;; Function)[\s\S])*?__builtin_ia32_rdtsc \(\)(?:(?!^;; Function)[\s\S])*?__builtin_ia32_rdtsc \(\)
// scan-output: ^;; Function csr_cross \((?:(?!^;; Function)[\s\S])*?__knc_autopar_choose_v4 \([^,\n]+, \d+, \d+, 0, 5, 0, \d+, \d+, 3,
// scan-output: ^;; Function proven_fill \((?:(?!^;; Function)[\s\S])*?__knc_autopar_choose_v4 \([^,]+, \d+, \d+, \w*_\d+,

#define TLS_PRESSURE_BYTES 512
#if defined(TEST_IE_DSO) /* Build with -shared -fPIC. The TLS driver uses -DTEST_TLS_DRIVER -ldl. */
static __thread unsigned char pressure[TLS_PRESSURE_BYTES] __attribute__ ((tls_model ("initial-exec")));
unsigned char *tls_pressure (void) { return pressure; }
#elif defined(TEST_EXPLICIT)
#include <omp.h>
int explicit_work (void)
{
  int sum = 0, workers = 0;
#pragma omp parallel for reduction(+:sum) reduction(max:workers)
  for (int i = 0; i < 16; ++i)
    { sum += i; workers = omp_get_num_threads (); }
  return sum == 120 && workers > 1;
}
#elif defined(TEST_ROW_SUM)
#include <stdbool.h>
#include <stddef.h>
#include <stdio.h>
#include "gomp-knc-phinix.h"

extern bool __knc_autopar_inspect (size_t, const void *, const void *, const void *,
                                   const void *, const void *, unsigned, unsigned *,
                                   unsigned long long *);
extern __typeof__ (__knc_autopar_inspect) __knc_autopar_inspect_report;
extern bool __knc_autopar_icv_ready (void);
extern void __knc_GOMP_parallel (void (*)(void *), void *, unsigned, unsigned);
extern int __knc_omp_get_num_threads (void);

enum { n = 256 };
static signed char counts[n];
static const int *columns[n];
static const double *values[n];
static double x = 1, y[n], weight = 1;

static void record_team (void *arg)
{
  __atomic_store_n ((int *)arg, __knc_omp_get_num_threads (), __ATOMIC_RELAXED);
}

static int guarded_team (void)
{
  unsigned reason;
  /* This small region would be declined by pricing.  Pass the same
     arguments as an ICV reduction, with no work total or explicit team.  */
  if (!__knc_autopar_inspect (n, counts, values, columns, &x, y, 0, NULL, NULL)
      || !__knc_autopar_inspect_report (n, counts, values, columns, &x, y, 0, &reason, NULL)
      || reason != GOMP_KNC_PHINIX_GUARD_SERIAL || !__knc_autopar_icv_ready ())
    return 0;
  int team;
  __knc_GOMP_parallel (record_team, &team, 0, 0);
  return team;
}

static void explicit_team (void *unused) {}

int main (void)
{
  static int col;
  for (int i = 0; i < n; ++i)
    { counts[i] = 1; columns[i] = &col; values[i] = &weight; }
  /* The inspector test covers admission. The fixture supplies the ICV fork.  */
  int first_team = guarded_team ();
  if (!__knc_autopar_icv_ready ()) return 2;
  __knc_GOMP_parallel (explicit_team, NULL, 2, 0);
  int warm_team = guarded_team ();
  printf ("first workers=%d warm workers=%d\n", first_team, warm_team);
  return first_team <= 1 || warm_team != first_team;
}
#elif defined(TEST_POLICY) || defined(TEST_RACE)
#include <omp.h>
#include <unistd.h>
#include "gomp-knc-autopar.h"
#include "gomp-knc-phinix.h"
extern unsigned long long __knc_autopar_choose_v4 (unsigned long long, unsigned,
  unsigned, unsigned, unsigned, unsigned long long, unsigned, unsigned,
  unsigned long long, struct knc_autopar_site *);
#define STREAM(s, latch, repeats) ((unsigned)__knc_autopar_choose_v4 \
  (latch, 8, 2, repeats, KNC_STREAM, 0, 0, 1, 0, s))

#ifdef TEST_RACE
#include <dlfcn.h>
#include <pthread.h>
#include <stdio.h>
#include <string.h>
#include <sys/wait.h>
static pthread_barrier_t loading;
static pthread_t opener;
static int fork_test, child_failed;
extern void *__real_dlopen (const char *, int);
void *__wrap_dlopen (const char *name, int flags)
{
  if (pthread_equal (pthread_self (), opener) && !strcmp (name, "libgomp.so.1")
      && !(flags & RTLD_NOLOAD))
    {
      pthread_barrier_wait (&loading);
      pthread_barrier_wait (&loading);
    }
  return __real_dlopen (name, flags);
}
static void *contend (void *arg)
{
  pthread_barrier_wait (&loading);
  if (fork_test)
    {
      pid_t child = fork ();
      if (child == 0)
        {
          alarm (5);
          _exit (STREAM (arg, 1048575, 4096) > 1 ? 0 : 1);
        }
      pthread_barrier_wait (&loading);
      int status;
      child_failed = child < 0 || waitpid (child, &status, 0) != child
                     || !WIFEXITED (status) || WEXITSTATUS (status);
    }
  else
    {
      STREAM (arg, 1048575, 4096);
      pthread_barrier_wait (&loading);
    }
  return NULL;
}
int main (int argc, char **argv)
{
  struct knc_autopar_site first = {0}, second = {0};
  pthread_t other;
  fork_test = argc == 2 && !strcmp (argv[1], "fork");
  alarm (15);
  opener = pthread_self ();
  if (pthread_barrier_init (&loading, NULL, 2)
      || pthread_create (&other, NULL, contend, &second)) return 2;
  unsigned workers = STREAM (&first, 1048575, 4096);
  if (workers < 2) return 2;
  if (pthread_join (other, NULL)) return 2;
  if (fork_test)
    {
      printf ("first workers=%u child failed=%d\n", workers, child_failed);
      return child_failed;
    }
  printf ("first workers=%u concurrent reason=%u\n", workers, second.reason);
  return second.reason != GOMP_KNC_PHINIX_GUARD_SERIAL;
}
#else
/* 7,027 eight-byte stores save 500 ps per visit after the 15-worker dispatch. */
static int boundary (struct knc_autopar_site *s, unsigned equal)
{
  return STREAM (s, 7026, equal) == 1 && STREAM (s, 7026, equal + 1) == 15;
}

int main (int argc, char **argv)
{
  static __thread struct knc_autopar_site site, second, cheap;
  if (argc > 1) /* GOMP_KNC_PARK=0. */
    {
      for (unsigned i = 0; i < 128; ++i)
        if (STREAM (&site, 1048575, 4096) != 1) return 8;
      return 0;
    }
  if (!boundary (&site, 23340000)) return 9; /* Init + growth + exit. */
  for (unsigned i = 0; i < 1025; ++i)
    if (STREAM (&site, 7026, 1) != 1) return 10;
  if (site.uses != 1024 || STREAM (&site, 1048575, 0) != 1 || site.uses != 1) return 11;

  unsigned team = 0;
#pragma omp parallel reduction(+:team)
  team += 1;
  /* At this crossover a retained team wins only at the awake price.  */
  if (team != 15 || STREAM (&second, 7026, 1) != 15) return 15;
  if (omp_pause_resource_all (omp_pause_hard)) return 12;
  if (!boundary (&second, 5780000)) return 13; /* Only 15-worker growth is unpaid. */

#define QUERY(n) ((unsigned)__knc_autopar_choose_v4 (n, 0, 1000000, 4096, KNC_COMPUTE, \
                                                     0, 0, 1, 99, &site))
  if (QUERY (0) != 1 || site.reason != GOMP_KNC_PHINIX_GUARD_SERIAL) return 14;
  if (QUERY (98) != 1 || site.reason != GOMP_KNC_PHINIX_GUARD_SERIAL) return 1;
  if (QUERY (99) != 15) return 2;
  unsigned prices = site.prices;
  if (QUERY (99) != 15 || site.prices != prices) return 3;
  omp_set_num_threads (14);
  if (QUERY (99) != 14 || site.prices != prices + 1) return 4;

  unsigned probes = 0;
  for (unsigned i = 0; i <= 20; ++i)
    {
      if (__knc_autopar_choose_v4 (99, 0, 2, 0, KNC_UNKNOWN, 0, 0, 1, 3, &cheap) != 1
          || cheap.reason != GOMP_KNC_PHINIX_COST_SERIAL) return 5;
      if (cheap.sample_token)
        {
          probes |= 1u << i;
          cheap.sample_ticks = i == 0 ? 3 : 1;
          if (!i) usleep (1000); /* Allow monotonic/TSC calibration. */
        }
      if (i == 2 && cheap.serial_ticks != 1) return 6;
    }
  /* Paired probes separated by 2, 4 and 8 serial visits. */
  return probes == (3u | (3u << 4) | (3u << 10) | (1u << 20)) ? 0 : 7;
}
#endif
#else
#ifdef TEST_DRIVER
#define ROW_LOOP serial_rows
#else
#define ROW_LOOP unknown_rows
#endif
void ROW_LOOP (unsigned long long *out, unsigned n, unsigned seed)
{
  for (unsigned i = 0; i < n; ++i)
    {
      unsigned v = seed;
      for (unsigned j = 0; j < i * 256; ++j)
	v = (v ^ j) * 1664525u + 1013904223u;
      out[i] = v;
    }
}

#ifndef TEST_DRIVER
double fp_sum (const double *x, unsigned n)
{
  double sum = 0;
  for (unsigned i = 0; i < n; ++i) sum += x[i];
  return sum;
}
void rows (int n, const signed char *counts, const double **values,
	   const int **columns, const double *x, double *y)
{
  for (int i = 0; i < n; ++i)
    {
      double sum = 0;
      const double *v = values[i];
      const int *col = columns[i];
      int count = counts[i];
      for (int j = 0; j < count; ++j) sum += v[j] * x[col[j]];
      y[i] = sum;
    }
}
void csr_cross (unsigned *off, unsigned *next, const unsigned *restrict col, unsigned n)
{
  for (unsigned r = 0; r < n; ++r)
    {
      unsigned sum = 0;
      for (unsigned j = off[r]; j < off[r + 1]; ++j) sum += col[col[j]];
      next[r] = off[r + 1] + (sum & 1);
    }
}
void proven_fill (unsigned long long *out, unsigned n, unsigned rounds, void (*observe)(unsigned))
{
  for (unsigned r = 0; r < rounds; ++r)
    {
      for (unsigned i = 0; i < n; ++i) out[i] = i + r + 1;
      observe (r);
    }
}

void
adaptive_fill (unsigned long long *out, unsigned n, unsigned seed)
{
  for (unsigned i = 0; i < n; ++i)
    out[i] = i + seed;
}
#else
#define _GNU_SOURCE
#if defined(TEST_TLS_DRIVER) || defined(TEST_MISSING)
#include <dlfcn.h>
#endif
#include <link.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>

extern void adaptive_fill (unsigned long long *, unsigned, unsigned);
extern void csr_cross (unsigned *, unsigned *, const unsigned *, unsigned);
extern void proven_fill (unsigned long long *, unsigned, unsigned, void (*)(unsigned));
extern void unknown_rows (unsigned long long *, unsigned, unsigned);

static unsigned launches, icv_forks;
#ifdef COUNT_LAUNCHES /* The card driver links with --wrap=__knc_GOMP_parallel. */
void __real___knc_GOMP_parallel (void (*)(void *), void *, unsigned, unsigned);
void __wrap___knc_GOMP_parallel (void (*fn)(void *), void *data, unsigned n, unsigned flags)
{
  launches += n > 1;
  icv_forks += n == 0 && flags == 0;
  __real___knc_GOMP_parallel (fn, data, n, flags);
}
#endif

/* Offsets from nm on the staged libgomp. Inspecting the mapping must not
   itself resolve an OpenMP entry or initialize the card. */
static unsigned long init_offset, team_offset;
static unsigned mapped, initialized, started;
#ifdef TEST_TLS_DRIVER
static size_t runtime_tls, tls_align;
#endif

static int
inspect_gomp (struct dl_phdr_info *so, size_t size, void *arg)
{
  if (strcmp (basename (so->dlpi_name), "libgomp.so.1"))
    return 0;
#ifdef TEST_TLS_DRIVER
  for (unsigned i = 0; i < so->dlpi_phnum; ++i)
    if (so->dlpi_phdr[i].p_type == PT_TLS)
      {
        runtime_tls = so->dlpi_phdr[i].p_memsz;
        tls_align = so->dlpi_phdr[i].p_align;
      }
#endif
  initialized = *(const int *)(so->dlpi_addr + init_offset);
  started = *(const unsigned *)(so->dlpi_addr + team_offset);
  return 1;
}

static void observe_first (unsigned r) { if (!r) mapped = dl_iterate_phdr (inspect_gomp, NULL); }

#ifdef TEST_MISSING
extern void *__real_dlopen (const char *, int);
static unsigned attempts;
void *__wrap_dlopen (const char *name, int flags)
{
  if (name && !strcmp (name, "libgomp.so.1") && !(flags & RTLD_NOLOAD))
    { ++attempts; return NULL; }
  return __real_dlopen (name, flags);
}
#endif

int
main (int argc, char **argv)
{
  enum { rows_count = 1 << 20 };
#ifdef TEST_MIXED
  extern int explicit_work (void);
  extern double fp_sum (const double *, unsigned);
  static const double values[200] = { [0 ... 199] = 1 };
  if (!explicit_work () || fp_sum (values, 199) != 199 || launches || icv_forks) return 1;
  for (unsigned visit = 0; visit < 128; ++visit)
    if (fp_sum (values, 200) != 200 || launches || icv_forks != visit + 1) return 1;
  printf ("explicit-worksharing=exact adaptive-forks=%u exact\n", icv_forks);
#elif defined(TEST_MISSING)
  static unsigned long long out[rows_count];
  proven_fill (out, rows_count, 128, observe_first);
  for (unsigned i = 0; i < rows_count; ++i) if (out[i] != i + 128) return 1;
  printf ("load-attempts=%u exact\n", attempts);
  return attempts != 1;
#elif defined(TEST_OVERLAP)
  extern void rows (int, const signed char *, const double **, const int **, const double *, double *);
  extern _Bool __knc_autopar_inspect (size_t, const void *, const void *, const void *,
				      const void *, const void *, unsigned, unsigned *, unsigned long long *);
  static signed char counts[rows_count];
  static const double *values[rows_count];
  static const int *columns[rows_count];
  static int indices[rows_count + 64];
  static double x[rows_count + 1], weights[64] = { 1 };
  for (unsigned i = 0; i < rows_count; ++i)
    {
      counts[i] = 64; values[i] = weights; indices[i] = i;
      columns[i] = indices + i; x[i] = i + 7;
    }
  rows (rows_count, counts, values, columns, x, x + 1);
  for (unsigned i = 0; i <= rows_count; ++i) if (x[i] != 7) return 1;
  unsigned long long total;
  int mapped_now = dl_iterate_phdr (inspect_gomp, NULL);
  int allowed = __knc_autopar_inspect (rows_count, counts, values, columns, x, x+1, 0, NULL, &total);
  printf ("cold-overlap mapped=%d admitted=%d exact\n", mapped_now, allowed);
  return mapped_now || allowed;
#else
  int unknown = argc == 4 && !strcmp (argv[1], "unknown");
  int proven = argc == 4 && !strcmp (argv[1], "proven");
  int unloaded = argc == 4 && !strcmp (argv[1], "unloaded-repeat");
  if (argc != 4 || (!unloaded && !unknown && !proven && strcmp (argv[1], "cold") && strcmp (argv[1], "prelinked")
		    && strcmp (argv[1], "repeat")))
    return 2;
  init_offset = strtoul (argv[2], NULL, 16);
  team_offset = strtoul (argv[3], NULL, 16);
  if (!init_offset || !team_offset) return 2;
#ifdef TEST_TLS_DRIVER
  if (!proven) return 2;
  void *handle = dlopen ("./tls-pressure.so", RTLD_NOW | RTLD_LOCAL);
  unsigned char *(*storage) (void) = handle ? dlsym (handle, "tls_pressure") : NULL;
  if (!storage)
    { fprintf (stderr, "loading TLS pressure DSO failed: %s\n", dlerror ()); return 2; }
  unsigned char *pressure = storage ();
  pressure[0] = 17;
  pressure[TLS_PRESSURE_BYTES - 1] = 93;
  if (dl_iterate_phdr (inspect_gomp, NULL))
    { puts ("libgomp already mapped before the first adaptive call"); return 1; }
#endif
  /* 65,536 word stores clear the inline admission threshold.  One visit
     cannot repay startup.  The repeat case gives one site a longer horizon. */
  if (unloaded && dl_iterate_phdr (inspect_gomp, NULL)) return 1;
  unsigned visits = unloaded || unknown || !strcmp (argv[1], "repeat") ? 256 : 1, first = 0;
  unsigned long long reference[101];
  unsigned n = unknown ? 101 : visits == 1 && !proven ? 65536 : 1048576;
  unsigned long long *out = calloc (n, sizeof (*out));
  if (!out) return 2;
  for (unsigned visit = 1; visit <= visits; ++visit)
    {
      if (unknown)
	{
	  /* Establish a first fork, then vary trips within its band.  */
	  n = 100 + (first ? (visit - first) % 2 : 0);
	  if (first && visit == first + 2) usleep (350000);
	  unknown_rows (out, n, visit);
	  serial_rows (reference, n, visit);
	}
      else if (proven)
	{
	  proven_fill (out, n, 128, observe_first);
      if (!started)
        { puts ("proven_fill did not start a team on its first visit"); return 1; }
	  unsigned offsets[130] = {0, 1}, columns[128] = { [0 ... 127] = 1 };
	  csr_cross (offsets, offsets + 2, columns, 128);
	  for (unsigned i = 0; i < 130; ++i) if (offsets[i] != i) return 1;
	}
      else adaptive_fill (out, n, visit);
      observe_first (first);
      if (initialized && !started) return 1;
      if (!first && started) first = visit;
      for (unsigned i = 0; i < n; ++i)
        if (out[i] != (unknown ? reference[i] : i + (proven ? 128 : visit)))
          return 1;
    }
  free (out);
#ifdef TEST_TLS_DRIVER
  if (!runtime_tls || pressure[0] != 17 || pressure[TLS_PRESSURE_BYTES - 1] != 93)
    return 1;
  printf ("libgomp TLS=%zu align=%zu other initial-exec TLS=%u bytes\n",
          runtime_tls, tls_align, (unsigned) TLS_PRESSURE_BYTES);
#endif
  printf ("mapped=%u initialized=%u first-fork=%u\n", mapped, initialized, first);
  if (!proven && visits == 1 && (initialized || mapped != !strcmp (argv[1], "prelinked")))
    return 1;
  /* Fill has no proven repeats. Its first visit declines, then measured
     rent must beat the old five-cost crossover (including the lazy loader). */
  if (visits > 1 && (!initialized || (unknown ? first < 3
				      : first < 2 || first >= (unloaded ? 107u : 101u))))
    return 1;
  unsigned expected = visits - first + 1;
  if (unknown) printf ("serial-after-first=%u\n", expected - launches);
  if (unknown && (expected < 3 || launches != expected)) return 1;
  puts ("exact");
#endif
  return 0;
}
#endif
#endif
