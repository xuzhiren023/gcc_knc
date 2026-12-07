/* S15-57: one-thread OpenMP runtime routines for serial builds. */
#include <time.h>
#include "omp.h"
void (omp_set_num_threads)(int n) { (void)n; }
int (omp_get_num_threads)(void) { return 1; }
int (omp_get_max_threads)(void) { return 1; }
int (omp_get_thread_num)(void) { return 0; }
int omp_get_num_procs(void) { return 1; }
int omp_in_parallel(void) { return 0; }
int omp_in_final(void) { return 1; }
void omp_init_lock(omp_lock_t *l) { l->s15_unused = 0; }
void omp_destroy_lock(omp_lock_t *l) { (void)l; }
void omp_set_lock(omp_lock_t *l) { l->s15_unused = 1; }
void omp_unset_lock(omp_lock_t *l) { l->s15_unused = 0; }
int omp_test_lock(omp_lock_t *l) { l->s15_unused = 1; return 1; }
double omp_get_wtime(void)
{
  struct timespec t;
  clock_gettime(CLOCK_MONOTONIC, &t);
  return t.tv_sec + 1e-9 * t.tv_nsec;
}
