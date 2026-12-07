/* Link two separately compiled copies of knc-parloops-row-scratch.f90.
   Compile one with -cpp -Dsmooth_rows=serial_rows and the other with
   -ftree-parallelize-loops (runtime team size).  Link with -fopenmp
   -Wl,--wrap=GOMP_parallel.  Each candidate call must dispatch the outer
   loop once and deliver identical bits at every destination.  */
#include <omp.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>

enum { width = 256, rows = 129 };
static double source[rows][width + 2] __attribute__ ((aligned (64)));
static double reference[rows][width] __attribute__ ((aligned (64)));
static double result[rows][width] __attribute__ ((aligned (64)));

extern void serial_rows_ (const double *, double *, const int *);
extern void smooth_rows_ (const double *, double *, const int *);
extern void __real_GOMP_parallel (void (*) (void *), void *, unsigned, unsigned);

struct dispatch
{
  void (*worker) (void *);
  void *data;
};

static int launches, team_size;

static void
observe_team (void *arg)
{
  struct dispatch *job = arg;
  if (omp_get_thread_num () == 0)
    __atomic_store_n (&team_size, omp_get_num_threads (), __ATOMIC_RELAXED);
  job->worker (job->data);
}

void
__wrap_GOMP_parallel (void (*worker) (void *), void *data,
		      unsigned threads, unsigned flags)
{
  struct dispatch job = { worker, data };
  __atomic_add_fetch (&launches, 1, __ATOMIC_RELAXED);
  __real_GOMP_parallel (observe_team, &job, threads, flags);
}

int
main (void)
{
  const int count = rows;
  uint64_t state = 1;
  for (int row = 0; row < rows; ++row)
    for (int i = 0; i < width + 2; ++i)
      {
	state = state * UINT64_C (6364136223846793005) + 1;
	uint64_t bits = UINT64_C (0x3ff0000000000000) | (state >> 12);
	memcpy (&source[row][i], &bits, sizeof bits);
      }

  serial_rows_ (&source[0][0], &reference[0][0], &count);
  omp_set_dynamic (0);
  const int team_sizes[] = { 2, 3, 4, 15 };
  for (size_t i = 0; i < sizeof team_sizes / sizeof team_sizes[0]; ++i)
    {
      int workers = team_sizes[i];
      omp_set_num_threads (workers);
      launches = team_size = 0;
      memset (result, 0, sizeof result);
      smooth_rows_ (&source[0][0], &result[0][0], &count);
      if (launches != 1 || team_size != workers)
	{
	  fprintf (stderr, "requested %d workers, saw %d launches, team %d\n",
		   workers, launches, team_size);
	  return 1;
	}
      for (int row = 0; row < rows; ++row)
	for (int i = 0; i < width; ++i)
	  if (memcmp (&reference[row][i], &result[row][i], sizeof (double)))
	    {
	      fprintf (stderr, "%d workers, row %d column %d: %a versus %a\n",
		       workers, row, i, reference[row][i], result[row][i]);
	      return 1;
	    }
      printf ("%d workers: %d binary64 outputs matched serial\n",
	      workers, rows * width);
    }
  return 0;
}
