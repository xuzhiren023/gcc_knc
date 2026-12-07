#ifdef TEST_LAZY_SWEEPS
#include <dlfcn.h>
#include <stdio.h>
#include <string.h>

enum { n = 65536, width = 16, matrices = 5 };
static char counts[matrices][n];
static const int *cols[n];
static const double *vals[n], *diag[n];
static double rhs[n], x[n], one = 1, weights[width] = {1};
static int numbers[width], entered;
extern void sweep_forward (int, const char *, const int *const *,
                           const double *const *, const double *const *,
                           const double *, double *);
static void nested (void *unused)
{
  if (!__atomic_exchange_n (&entered, 1, __ATOMIC_RELAXED))
    sweep_forward (n, counts[0], cols, vals, diag, rhs, x);
}

int main (int argc, char **argv)
{
  if (argc != 2) return 2;
  int alternating = !strcmp (argv[1], "alternating");
  for (int i = 0; i < n; ++i)
    {
      for (int matrix = 0; matrix < matrices; ++matrix)
        counts[matrix][i] = width;
      cols[i] = numbers; vals[i] = weights; diag[i] = &one;
      rhs[i] = 1;
    }
  void *so = dlopen ("libgomp.so.1", RTLD_NOW | RTLD_NOLOAD);
  if (so) return 2;
  if (!alternating)
    {
      so = dlopen ("libgomp.so.1", RTLD_NOW | RTLD_LOCAL);
      if (!so) return 2;
      if (!strcmp (argv[1], "nested"))
        {
          void (*fork_team)(void (*)(void *), void *, unsigned, unsigned)
            = dlsym (so, "GOMP_parallel");
          if (!fork_team) return 2;
          fork_team (nested, NULL, 2, 0);
          return !entered;
        }
      void (*set_threads)(int) = dlsym (so, "omp_set_num_threads");
      if (!set_threads || strcmp (argv[1], "mapped")) return 2;
      set_threads (15); /* The harness starts this process with OMP_NUM_THREADS=1. */
    }
  for (unsigned visit = 0; visit < 64; ++visit)
    sweep_forward (n, counts[alternating ? visit % matrices : 0], cols, vals, diag, rhs, x);
  return 0; /* The harness checks the compiler's parallel and nesting counters. */
}
#else
/* Link two builds of these kernels with the runtime fixture.  */
#ifdef SERIAL_SWEEPS
#define sweep_forward serial_forward
#define sweep_backward serial_backward
#define sweep_pair serial_sweeps
#endif
#include "../t1/knc-symgs-levels.c"
#endif
