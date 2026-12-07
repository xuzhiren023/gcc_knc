/* S13-02 phase 1: time every outermost OpenMP parallel region, and optionally
   set its team size, without OMPT and without a libgomp change.

   Link the unchanged program with this object and
     -Wl,--wrap=GOMP_parallel (and the other entry points listed below).
   Each region is one outlined function; its key is the function's offset
   from an anchor in this object, so it is the same in every run of one
   binary.  At exit the totals go to the file named by S13_REGION_OUT
   (default s13_regions.out), written with plain write calls.

   S13_REGION_THREADS="key=k,key=k" with S13_CORES=n runs those regions with
   k*n threads when the program asked for the default team size.  */
#define _GNU_SOURCE
#include <fcntl.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include <unistd.h>

extern int omp_get_level (void);
typedef void (*region_fn) (void *);

#define MAX_REGIONS 512
static struct region
{
  region_fn fn;
  const char *entry;
  unsigned long long count, ns, max_ns;
  unsigned long long brief, brief_ns;	/* Entries under 1 ms.  */
  unsigned threads, override;
} regions[MAX_REGIONS];
static int nregions, dropped;
static long long start_ns;
static struct { long key; unsigned k; } wanted[MAX_REGIONS];
static int nwanted;
static unsigned cores;

static void anchor (void) {}

static long long
now (void)
{
  struct timespec t;
  clock_gettime (CLOCK_MONOTONIC, &t);
  return t.tv_sec * 1000000000LL + t.tv_nsec;
}

static long
key_of (region_fn fn)
{
  return (long) ((char *) fn - (char *) anchor);
}

static struct region *
find (region_fn fn, const char *entry)
{
  int i;
  for (i = 0; i < nregions; i++)
    if (regions[i].fn == fn)
      return &regions[i];
  if (nregions == MAX_REGIONS)
    {
      dropped++;
      return NULL;
    }
  regions[nregions].fn = fn;
  regions[nregions].entry = entry;
  for (i = 0; i < nwanted; i++)
    if (wanted[i].key == key_of (fn))
      regions[nregions].override = wanted[i].k * cores;
  return &regions[nregions++];
}

/* Outermost regions only: a nested region is part of its parent.  */
#define ENTER(fn, entry)						\
  struct region *r = omp_get_level () ? NULL : find (fn, entry);	\
  long long t0 = 0;							\
  if (r)								\
    {									\
      if (num_threads == 0 && r->override)				\
	num_threads = r->override;					\
      r->threads = num_threads;						\
      t0 = now ();							\
    }
#define LEAVE()								\
  if (r)								\
    {									\
      unsigned long long d = now () - t0;				\
      r->count++;							\
      r->ns += d;							\
      if (d < 1000000)							\
	r->brief++, r->brief_ns += d;					\
      if (d > r->max_ns)						\
	r->max_ns = d;							\
    }

#define WRAP(name, params, args)					\
  extern void __real_##name params;					\
  void __wrap_##name params						\
  {									\
    ENTER (fn, #name)							\
    __real_##name args;							\
    LEAVE ()								\
  }

#define P_PLAIN (region_fn fn, void *data, unsigned num_threads, unsigned flags)
#define P_CHUNK (region_fn fn, void *data, unsigned num_threads, long start, \
		 long end, long incr, long chunk, unsigned flags)
#define A_CHUNK (fn, data, num_threads, start, end, incr, chunk, flags)
#define P_RUNTIME (region_fn fn, void *data, unsigned num_threads, long start, \
		   long end, long incr, unsigned flags)
#define A_RUNTIME (fn, data, num_threads, start, end, incr, flags)

WRAP (GOMP_parallel, P_PLAIN, (fn, data, num_threads, flags))
WRAP (GOMP_parallel_loop_static, P_CHUNK, A_CHUNK)
WRAP (GOMP_parallel_loop_dynamic, P_CHUNK, A_CHUNK)
WRAP (GOMP_parallel_loop_guided, P_CHUNK, A_CHUNK)
WRAP (GOMP_parallel_loop_nonmonotonic_dynamic, P_CHUNK, A_CHUNK)
WRAP (GOMP_parallel_loop_nonmonotonic_guided, P_CHUNK, A_CHUNK)
WRAP (GOMP_parallel_loop_runtime, P_RUNTIME, A_RUNTIME)
WRAP (GOMP_parallel_loop_nonmonotonic_runtime, P_RUNTIME, A_RUNTIME)
WRAP (GOMP_parallel_loop_maybe_nonmonotonic_runtime, P_RUNTIME, A_RUNTIME)
WRAP (GOMP_parallel_sections,
      (region_fn fn, void *data, unsigned num_threads, unsigned count,
       unsigned flags), (fn, data, num_threads, count, flags))

extern unsigned __real_GOMP_parallel_reductions P_PLAIN;
unsigned
__wrap_GOMP_parallel_reductions P_PLAIN
{
  unsigned result;
  ENTER (fn, "GOMP_parallel_reductions")
  result = __real_GOMP_parallel_reductions (fn, data, num_threads, flags);
  LEAVE ()
  return result;
}

static void __attribute__ ((constructor))
begin (void)
{
  const char *table = getenv ("S13_REGION_THREADS"), *n = getenv ("S13_CORES");
  cores = n ? strtoul (n, NULL, 10) : 0;
  while (table && cores && *table && nwanted < MAX_REGIONS)
    {
      char *end;
      wanted[nwanted].key = strtol (table, &end, 10);
      if (*end != '=')
	break;
      wanted[nwanted++].k = strtoul (end + 1, &end, 10);
      table = *end == ',' ? end + 1 : end;
    }
  start_ns = now ();
}

static void __attribute__ ((destructor))
finish (void)
{
  long long end_ns = now (), t0, clock_ns;
  unsigned long long sum = 0;
  const char *path = getenv ("S13_REGION_OUT");
  char line[512];
  int i, fd;

  /* The cost of the two clock reads each region pays.  */
  t0 = now ();
  for (i = 0; i < 1000; i++)
    now ();
  clock_ns = (now () - t0) / 1000;

  fd = open (path ? path : "s13_regions.out", O_WRONLY | O_CREAT | O_TRUNC, 0644);
  if (fd < 0)
    return;
  for (i = 0; i < nregions; i++)
    {
      struct region *r = &regions[i];
      sum += r->ns;
      snprintf (line, sizeof line, "S13_REGION {\"key\":\"%ld\",\"order\":%d,"
		"\"entry\":\"%s\",\"count\":%llu,\"ns\":%llu,\"max_ns\":%llu,"
		"\"brief\":%llu,\"brief_ns\":%llu,\"threads\":%u}\n",
		key_of (r->fn), i, r->entry, r->count, r->ns, r->max_ns,
		r->brief, r->brief_ns, r->threads);
      if (write (fd, line, strlen (line)) < 0)
	break;
    }
  snprintf (line, sizeof line, "S13_TOTAL {\"process_ns\":%lld,\"region_ns\":%llu,"
	    "\"regions\":%d,\"dropped\":%d,\"clock_ns\":%lld}\n",
	    end_ns - start_ns, sum, nregions, dropped, clock_ns);
  if (write (fd, line, strlen (line)) < 0)
    dropped = -1;
  close (fd);
}
