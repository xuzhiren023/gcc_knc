// S16-118: the outer loop needs a row bound when extent and stride differ.
// options: -O3 -march=knc -ftree-parallelize-loops=60 -fdump-tree-parloops2-details=stderr
// scan-output-not: knc-parloops-flat-rows\.c:\d+:\d+: optimized: parallelizing outer loop \d+$
// scan-output: equal-rows\.c:\d+:\d+: optimized: parallelizing outer loop
// scan-output-not: repeated-rows\.c:100:\d+: optimized: parallelizing

enum { mark_rows = 2000000, table_rows = 32000, ld = 128 };
enum { capacity = mark_rows * 4 + 4 };
extern double table[capacity];

#ifndef DRIVER
/* n2_35 uses a pointer and gv01 uses a global array.  Compile these
   separately from the caller so the strides and bounds stay run-time values. */
void
rows_mark (double *c, int rows, int stride, int extent)
{
  for (int i = 0; i < rows; ++i)
    for (int j = 0; j < extent; ++j)
      c[i * stride + j] = (double) i;
}

void
gv01 (int rows, int cols, int stride)
{
  for (int i = 0; i < rows; ++i)
    for (int j = 0; j < cols; ++j)
      table[i * stride + j] = (double) i;
}

void
columns_mark (double *c, int rows, int stride, int extent)
{
  for (int i = 0; i < rows; ++i)
    for (int j = 0; j < extent; ++j)
      c[i + j * stride] = (double) i;
}

void
columns_global (int rows, int cols, int stride)
{
  for (int i = 0; i < rows; ++i)
    for (int j = 0; j < cols; ++j)
      table[i + j * stride] = (double) i;
}

/* Every iteration of t visits exactly the same cells.  A bound on the
   flattened i and j dimensions cannot make t independent.  */
void
rows_repeat (double *c, int times, int rows, int n, int m)
{
#line 100 "repeated-rows.c"
  for (int t = 0; t < times; ++t)
    for (int i = 0; i < rows; ++i)
      for (int j = 0; j < m; ++j)
	c[i * n + j] += 1.0;
}

#line 1 "equal-rows.c"
void
rows_exact (double *c, int rows, int n)
{
  for (int i = 0; i < rows; ++i)
    for (int j = 0; j < n; ++j)
      c[i * n + j] += 1.0;
}
#else
#include <stdio.h>
#include <string.h>
#include <omp.h>

double table[capacity];
static double expected[capacity];
void rows_mark (double *, int, int, int);
void gv01 (int, int, int);
void columns_mark (double *, int, int, int);
void columns_global (int, int, int);
void rows_exact (double *, int, int);

/* Observe the team in the compiler-generated fork, including the case
   where a correct result was obtained by taking the serial version.  */
struct outlined { void (*fn) (void *); void *data; };
static int team;
void __real_GOMP_parallel (void (*) (void *), void *, unsigned, unsigned);

static void
worker (void *data)
{
  struct outlined *call = data;
  if (omp_get_thread_num () == 0)
    {
      int workers = omp_get_num_threads ();
      if (workers > team)
	team = workers;
    }
  call->fn (call->data);
}

void
__wrap_GOMP_parallel (void (*fn) (void *), void *data, unsigned n, unsigned flags)
{
  struct outlined call = {fn, data};
  __real_GOMP_parallel (worker, &call, n, flags);
}

enum kernel { mark, global, column_mark, column_global, equal };

/* The driver is compiled without autopar.  Compare even the untouched
   elements and report the first differing element for each kernel. */
static int
check (enum kernel kernel, int rows, int stride, int extent, int wanted_team)
{
  static const char *const names[] =
    {"n2_35", "gv01", "columns_mark", "columns_global", "rows_exact"};
  int column_major = kernel == column_mark || kernel == column_global;
  /* Put the first row at the high end for the descending-stride case.  */
  int origin = stride < 0 ? (rows - 1) * -stride : 0;
  memset (table, 0, sizeof table);
  memset (expected, 0, sizeof expected);
  for (int i = 0; i < rows; ++i)
    for (int j = 0; j < extent; ++j)
      {
	int index = origin + (column_major ? i + j * stride : i * stride + j);
	if (kernel == equal)
	  expected[index] += 1.0;
	else
	  expected[index] = (double) i;
      }
  team = 1;
  if (kernel == equal)
    rows_exact (table, rows, stride);
  else if (kernel == global)
    gv01 (rows, extent, stride);
  else if (kernel == column_mark)
    columns_mark (table, rows, stride, extent);
  else if (kernel == column_global)
    columns_global (rows, extent, stride);
  else
    rows_mark (table + origin, rows, stride, extent);

  size_t first = 0, mismatches = 0;
  if (memcmp (table, expected, sizeof table))
    for (size_t k = 0; k < capacity; ++k)
      if (memcmp (&table[k], &expected[k], sizeof table[k]))
        {
          if (mismatches++ == 0)
            first = k;
        }
  printf ("%s rows=%d stride=%d extent=%d team=%d expected_team=%d"
          " mismatched_elements=%zu", names[kernel], rows, stride, extent,
          team, wanted_team, mismatches);
  if (mismatches)
    printf (" first=%zu actual=%.0f serial=%.0f", first, table[first],
            expected[first]);
  putchar ('\n');
  return mismatches != 0 || team != wanted_team;
}

int
main (void)
{
  int failed = check (mark, mark_rows, 4, 8, 1);
  failed |= check (global, table_rows, ld, ld + ld / 2, 1);
  failed |= check (equal, table_rows, ld, ld, WORKERS);
  for (int delta = -1; delta <= 1; ++delta)
    {
      int wanted_team = delta > 0 ? 1 : WORKERS;
      failed |= check (mark, table_rows, ld, ld + delta, wanted_team);
      failed |= check (global, table_rows, ld, ld + delta, wanted_team);
    }
  failed |= check (column_mark, table_rows, table_rows - 1, ld, 1);
  failed |= check (column_global, table_rows, table_rows - 1, ld, 1);
  failed |= check (column_mark, table_rows, table_rows, ld, WORKERS);
  failed |= check (column_global, table_rows, table_rows, ld, WORKERS);
  failed |= check (mark, table_rows, -ld, ld - 1, 1);
  return failed;
}
#endif
