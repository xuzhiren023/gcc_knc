/* S15-57: OpenMP API declarations for the GCC 5.1.1 OpenMP builds. The donor toolchain ships libgomp.a
   (.work/_shared/donor-libgomp) but no omp.h. Routine names and signatures are the OpenMP 3.1 C API;
   omp_lock_t has libgomp's Linux layout (4 bytes, 4-byte aligned). Only routines these suites call. */
#ifndef S15_DONOR_OMP_H
#define S15_DONOR_OMP_H
#ifdef __cplusplus
extern "C" {
#endif
typedef struct { unsigned char _x[4] __attribute__((__aligned__(4))); } omp_lock_t;
void omp_set_num_threads(int);
int omp_get_num_threads(void);
int omp_get_max_threads(void);
int omp_get_thread_num(void);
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
