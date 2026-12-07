/* S16-95. Compile the rows twice at -O3 -ffp-contract=fast -fno-math-errno, defining
   ADD and RESID as serial_add and serial_resid or parallel_add and
   parallel_resid. Add -ftree-parallelize-loops to the parallel build.
   Compile the driver separately and link with -lm -fopenmp -Wl,--wrap=GOMP_parallel.
   Run with OMP_DYNAMIC=FALSE and OMP_NUM_THREADS=OMP_THREAD_LIMIT set to
   each of 1, 2, 8, 15 and 60. */

enum { count = 1561 };
_Alignas (64) extern double triad_in[count], triad_out[count];
struct neighbors
{
  double u[count], mid[count], left[count], right[count];
};

#ifdef ADD
#define SUFFIX_(name, suffix) name##suffix
#define SUFFIX(name, suffix) SUFFIX_(name, suffix)

__attribute__ ((optimize ("fp-contract=off"))) void
ADD (double *restrict out, const double *in, int n)
{
  for (int i = 0; i < n; ++i)
    out[i] = (in[i] + 0x1p-53) - 1.0;
}

void
RESID (double *restrict out, const struct neighbors *in, const double *a, int n)
{
  for (int i = 0; i < n; ++i)
    out[i] = 0.0 - a[0] * in->u[i]
                 - a[2] * ((in->mid[i] + in->left[i]) + in->right[i])
                 - a[3] * (in->left[i] + in->right[i]);
}

/* Each worker owns whole rows.  The additions within a row are ordered.  */
void
SUFFIX (ADD, _rows) (double *restrict out, const double *in,
		    const double *delta, int columns, int n)
{
  for (int i = 0; i < n; ++i)
    {
      double value = in[i];
      int j = 0;
      do
	value += delta[j++];
      while (j < columns);
      out[i] = value - 1.0;
    }
}

/* If-conversion can predicate this store, but its extended-precision
   expression requires scalar instructions.  The original conditional
   loop still has independent iterations.  */
void
SUFFIX (ADD, _selected) (double *restrict out, const double *in,
			long double scale, int n)
{
  for (int i = 0; i < n; ++i)
    {
      double value = (long double) in[i] * scale + in[i];
      if (value > 0.0)
	out[i] = value;
    }
}

void
SUFFIX (ADD, _exp) (double *restrict out, const double *in, int n)
{
  for (int i = 0; i < n; ++i)
    out[i] = __builtin_exp (in[i]);
}

void
SUFFIX (ADD, _triad) (double c)
{
  for (int i = 0; i < count; ++i)
    triad_out[i] = triad_in[i] * c + 1.0;
}

void
SUFFIX (ADD, _iv) (double *out, double x0, double h, int n)
{
  for (int i = 0; i < n; ++i)
    out[i] = x0 + h * (double) i;
}

void
SUFFIX (ADD, _slp) (double *restrict out, const double *in, double scale, int n)
{
  for (int i = 0; i < n; ++i)
    {
      double t = __builtin_fmod (in[8*i], 1.0);
      /* The call needs a scalar loop.  The eight stores can still use SLP.  */
#define LANE(k) out[8*i + k] = in[8*i + k] * scale + t
      LANE (0); LANE (1); LANE (2); LANE (3);
      LANE (4); LANE (5); LANE (6); LANE (7);
#undef LANE
    }
}
#else
#include <omp.h>
#include <stdio.h>
#include <string.h>

typedef void add_row (double *, const double *, int);
typedef void resid_row (double *, const struct neighbors *, const double *, int);
extern add_row serial_add, parallel_add;
extern resid_row serial_resid, parallel_resid;
typedef void outer_rows (double *, const double *, const double *, int, int);
typedef void selected_row (double *, const double *, long double, int);
extern outer_rows serial_add_rows, parallel_add_rows;
extern selected_row serial_add_selected, parallel_add_selected;
extern add_row serial_add_exp, parallel_add_exp;
extern void serial_add_triad (double), parallel_add_triad (double);
extern void parallel_add_iv (double *, double, double, int);
typedef void slp_row (double *, const double *, double, int);
extern slp_row serial_add_slp, parallel_add_slp;
_Alignas (64) double triad_in[count], triad_out[count];

/* Observe the team inside the actual outlined row. Only worker zero writes
   observed, and the driver reads it after the implicit join. */
static int observed;
struct fork_args
{
  void (*body) (void *);
  void *data;
};

static void
observe (void *arg)
{
  struct fork_args *call = arg;
  if (omp_get_thread_num () == 0)
    observed = omp_get_num_threads ();
  call->body (call->data);
}

extern void __real_GOMP_parallel (void (*) (void *), void *, unsigned, unsigned);
void
__wrap_GOMP_parallel (void (*body) (void *), void *data, unsigned n, unsigned flags)
{
  struct fork_args call = { body, data };
  __real_GOMP_parallel (observe, &call, n, flags);
}

_Alignas (64) static double reference[count], actual[count];

static int
compare (const char *row, int workers, const double *want, const double *got, int n)
{
  if (observed != workers)
    {
      fprintf (stderr, "%s requested %d workers, observed %d\n",
               row, workers, observed);
      return 2;
    }
  for (int i = 0; i < n; ++i)
    if (memcmp (&want[i], &got[i], sizeof (double)) != 0)
      {
        printf ("%s workers=%d index=%d serial=%a parallel=%a\n",
                row, observed, i, want[i], got[i]);
        return 1;
      }
  printf ("%s workers=%d all %d elements identical\n", row, observed, n);
  return 0;
}

int
main (void)
{
  _Alignas (64) static double ones[count];
  static struct neighbors in;
  const double a[] = { -8.0/3.0, 0.0, 1.0/6.0, 1.0/12.0 };
  int workers = omp_get_max_threads ();

  /* Repeat the four values from the first differing Class A cell so its
     cancellation is observable at the boundaries for every team size. */
  for (int i = 0; i < count; ++i)
    {
      ones[i] = 1.0;
      in.u[i] = -0x1.3e89a0285b0a0p-12;
      in.mid[i] = -0x1.3e89a0285b0a0p-10;
      in.left[i] = -0x1.457cc07747c88p-10;
      in.right[i] = -0x1.37967fd96e4b9p-10;
    }
  serial_add (reference, ones, count);
  memset (actual, 0xff, sizeof actual);
  observed = 1;
  parallel_add (actual, ones, count);
  int status = compare ("add", workers, reference, actual, count);

  serial_resid (reference, &in, a, count);
  memset (actual, 0xff, sizeof actual);
  observed = 1;
  parallel_resid (actual, &in, a, count);
  status |= compare ("resid", workers, reference, actual, count);

  const double delta[] = { 0x1p-53, 0x1p-53 };
  serial_add_rows (reference, ones, delta, 2, count);
  memset (actual, 0xff, sizeof actual);
  observed = 1;
  parallel_add_rows (actual, ones, delta, 2, count);
  status |= compare ("outer", workers, reference, actual, count);

  for (int i = 0; i < count; i += 2)
    ones[i] = -1.0;
  memset (reference, 0, sizeof reference);
  memset (actual, 0, sizeof actual);
  serial_add_selected (reference, ones, 0x1.000000000000001p0L, count);
  observed = 1;
  parallel_add_selected (actual, ones, 0x1.000000000000001p0L, count);
  status |= compare ("selected", workers, reference, actual, count);

  for (int i = 0; i < count; ++i)
    triad_in[i] = ((i * 7919 % 32749) - 16374) * 0x1p-5;
  serial_add_exp (reference, triad_in, count);
  observed = 1;
  parallel_add_exp (actual, triad_in, count);
  status |= compare ("exp", workers, reference, actual, count);

  serial_add_triad (0.125);
  memcpy (reference, triad_out, sizeof reference);
  memset (triad_out, 0xff, sizeof triad_out);
  observed = 1;
  parallel_add_triad (0.125);
  status |= compare ("global-triad", workers, reference, triad_out, count);

  /* Compare the same prefix across the profitability threshold.  x0 lies
     just above half a binary64 ulp at 5, exposing x87 double rounding.  */
  const int prefix = 32;
  const double x0 = 0x1.0000000000001p-51;
  observed = 0;
  parallel_add_iv (reference, x0, 1.0, prefix);
  if (observed != 0)
    {
      fprintf (stderr, "data-iv short loop unexpectedly forked\n");
      status |= 2;
    }
  observed = 1;
  parallel_add_iv (actual, x0, 1.0, count);
  status |= compare ("data-iv", workers, reference, actual, prefix);

  _Alignas (64) static double blocks[8*count], serial[8*count], parallel[8*count];
  for (int i = 0; i < 8*count; ++i)
    blocks[i] = i % 8 == 0 ? 0x1.0000000000001p-53 : 1.0;
  serial_add_slp (serial, blocks, 1.0, count);
  observed = 1;
  parallel_add_slp (parallel, blocks, 1.0, count);
  status |= compare ("scalar-loop-slp", workers, serial, parallel, 8*count);
  return status;
}
#endif
