/* S15-57: serial builds (no -fopenmp) of OpenMP programs; one thread, as the OpenMP spec's stub routines.
   Each declaration is skipped when the program already defines that name as a macro (BOTS does). */
#ifndef S15_OMP_STUB_H
#define S15_OMP_STUB_H
#ifdef __cplusplus
extern "C" {
#endif
typedef struct { int s15_unused; } omp_lock_t;
#ifndef omp_set_num_threads
void omp_set_num_threads(int);
#endif
#ifndef omp_get_num_threads
int omp_get_num_threads(void);
#endif
#ifndef omp_get_max_threads
int omp_get_max_threads(void);
#endif
#ifndef omp_get_thread_num
int omp_get_thread_num(void);
#endif
int omp_get_num_procs(void);
int omp_in_parallel(void);
int omp_in_final(void);
double omp_get_wtime(void);
void omp_init_lock(omp_lock_t *);
void omp_destroy_lock(omp_lock_t *);
void omp_set_lock(omp_lock_t *);
void omp_unset_lock(omp_lock_t *);
int omp_test_lock(omp_lock_t *);
#ifdef __cplusplus
}
#endif
#endif
