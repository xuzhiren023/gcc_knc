// S16-12: an autopar loop runs serially inside an active OpenMP team.
// options: -O3 -march=knc -fopenmp -ftree-parallelize-loops=2
// scan-asm-autopar-guard fill:
// For the card, link with -Wl,--wrap=GOMP_parallel and run with
// OMP_MAX_ACTIVE_LEVELS=2 OMP_DYNAMIC=FALSE OMP_THREAD_LIMIT=8.

/* Use libgomp's C ABI directly for the build-tree compiler.  */
extern int omp_get_active_level (void);
extern int omp_get_max_active_levels (void);
extern int omp_get_num_threads (void);
extern int omp_get_thread_num (void);

enum { count = 1024 };
static unsigned results[3][count];
static _Thread_local int *watched;

struct observation
{
  void (*body) (void *);
  void *data;
  int level;
  int *active;
};

static void
observe (void *data)
{
  struct observation *call = data;
  if (omp_get_active_level () > call->level)
    __atomic_store_n (call->active, 1, __ATOMIC_RELAXED);
  call->body (call->data);
}

extern void __real_GOMP_parallel (void (*) (void *), void *, unsigned,
				 unsigned);

void
__wrap_GOMP_parallel (void (*body) (void *), void *data, unsigned workers,
		      unsigned flags)
{
  if (watched)
    {
      struct observation call = { body, data, omp_get_active_level (), watched };
      __real_GOMP_parallel (observe, &call, workers, flags);
    }
  else
    __real_GOMP_parallel (body, data, workers, flags);
}

__attribute__ ((noipa)) void
fill (unsigned *out, unsigned n, unsigned seed)
{
  for (unsigned i = 0; i < n; ++i)
    out[i] = seed ^ (3u * i);
}

int
main (void)
{
  int top_active = 0, auto_nested_active = 0, user_nested_active = 0;
  int outer_size = 0;
  if (omp_get_max_active_levels () != 2)
    return 1;

  watched = &top_active;
  fill (results[2], count, 2);
  watched = 0;

  #pragma omp parallel num_threads(2)
  {
    unsigned row = omp_get_thread_num ();
    watched = &auto_nested_active;
    fill (results[row], count, row);
    watched = 0;

    #pragma omp master
    {
      outer_size = omp_get_num_threads ();
      #pragma omp parallel num_threads(2) reduction(|:user_nested_active)
      user_nested_active |= omp_get_active_level () == 2;
    }
  }

  if (!top_active || outer_size != 2 || !user_nested_active)
    return 2;
  if (auto_nested_active)
    return 3;
  for (unsigned row = 0; row < 3; ++row)
    for (unsigned i = 0; i < count; ++i)
      if (results[row][i] != (row ^ (3u * i)))
	return 4;
  return 0;
}
