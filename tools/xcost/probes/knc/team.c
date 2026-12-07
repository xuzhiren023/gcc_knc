#include <omp.h>
#include "probe.h"

int main(int argc, char **argv)
{
  require(argc == 2, "expected team size");
  int threads = atoi(argv[1]), actual = 0;
  #pragma omp parallel num_threads(threads)
  #pragma omp masked
  actual = omp_get_num_threads();
  require(actual == threads, "unexpected team size");

  double fork_join[repeats], barrier[repeats];
  for (int r = 0; r < repeats; ++r) {
    double start = now_ns();
    for (int i = 0; i < 32; ++i) {
      #pragma omp parallel num_threads(threads)
      __asm__ volatile ("" ::: "memory");
    }
    fork_join[r] = (now_ns() - start) / 32;
    double longest = 0;
    #pragma omp parallel num_threads(threads) reduction(max:longest)
    {
      #pragma omp barrier
      double begin = now_ns();
      for (int i = 0; i < 128; ++i) {
        #pragma omp barrier
      }
      longest = now_ns() - begin;
    }
    barrier[r] = longest / 128;
  }
  char key[64];
  snprintf(key, sizeof key, "omp.fork_join.%d", threads);
  report(key, fork_join);
  snprintf(key, sizeof key, "omp.barrier.%d", threads);
  report(key, barrier);
  return 0;
}
