/* S15-17 host test of two libgomp helpers for KNC, compiled with the Cygwin GCC against the lane's
   libgomp/config/linux/knc/{guided,fork}.h by tests/tools/test_s15_17.py.

   guided.h: a guided-schedule chunk claim that takes its chunk with one fetch-and-add instead of a
   compare-and-swap loop (S15-17: at 240 threads every successful CAS made each other core's CAS
   fail once, about 10 us per chunk on the card).  Expected, for long and unsigned long long
   loops, up and down, any increment:
   - every iteration of the space is handed out exactly once, in chunks of whole increments;
   - a chunk is at least chunk_size iterations unless it ends the space, and at most
     max (chunk_size, ceil (n / nthreads)) for the n unassigned when the space started;
   - once the space is exhausted every claim returns false;
   - with the counter read stale (other threads claimed in between) a claim still takes its chunk
     with exactly one read-modify-write (the GOMP_KNC_GUIDED_BEFORE_RMW hook counts them), while
     the counter's range allows the overshoot of all threads; near the ends of the type the claim
     may retry but never wraps the counter.
   fork.h: GOMP_KNC_FORK_PREFETCH, how many threads ahead gomp_team_start prefetches the lines it
   is about to write: unset gives the default 8; 0 to 64, blanks around it allowed, give
   themselves; anything else is invalid and keeps the default.  */
#include <limits.h>
#include <pthread.h>
#include <stdbool.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

/* Read-modify-writes at each nesting depth of claims: depth 0 is the claim under test, depth 1
   the stale claims the hook runs inside it.  */
static int rmw_at[4], hook_depth, competitors;
static unsigned long multi_rmw;
static void competitor (void);
#define GOMP_KNC_GUIDED_BEFORE_RMW() \
  do { rmw_at[hook_depth]++; if (hook_depth == 0 && competitors > 0) competitor (); } while (0)
#include "guided.h"
#include "fork.h"

static int failed;

static void
check (bool ok, const char *what)
{
  if (!ok)
    {
      printf ("FAIL %s\n", what);
      failed++;
    }
}

/* One simulated work share.  */
static struct
{
  long next, start, end, incr;
  unsigned long long next_u, start_u, end_u, incr_u;
  bool up, ull;
  unsigned long chunk, nthreads, total;
  unsigned char *seen;
  unsigned long claims, minimum_bad, maximum_bad, ranges_bad, qmax;
} ws;

static unsigned long seed = 12345;

static unsigned long
rnd (void)
{
  seed = seed * 6364136223846793005UL + 1442695040888963407UL;
  return seed >> 33;
}

/* Record one handed-out range [S, E): its iterations, in increments from the start.  */
static void
record (unsigned long long first, unsigned long long count, bool last)
{
  unsigned long long k;
  ws.claims++;
  if (count < ws.chunk && !last)
    ws.minimum_bad++;
  if (count > ws.qmax)
    ws.maximum_bad++;
  for (k = 0; k < count; k++)
    {
      if (first + k >= ws.total)
	{
	  ws.ranges_bad++;
	  return;
	}
      ws.seen[first + k]++;
    }
}

static bool claim_one_inner (void);

/* One claim; counts the claims that needed more than one read-modify-write.  */
static bool
claim_one (void)
{
  int d = hook_depth, before = rmw_at[d];
  bool got = claim_one_inner ();
  if (rmw_at[d] - before > 1)
    multi_rmw++;
  return got;
}

static bool
claim_one_inner (void)
{
  if (!ws.ull)
    {
      long s, e;
      if (!gomp_knc_guided_claim (&ws.next, ws.end, ws.incr, ws.chunk, ws.nthreads, &s, &e))
	return false;
      if (ws.incr > 0 ? !(s < e && s >= ws.start && e <= ws.end)
		      : !(s > e && s <= ws.start && e >= ws.end))
	{
	  ws.ranges_bad++;
	  return true;
	}
      {
	unsigned long long a = ws.incr > 0 ? (unsigned long long) s - ws.start
					    : (unsigned long long) ws.start - s;
	unsigned long long b = ws.incr > 0 ? (unsigned long long) e - s
					    : (unsigned long long) s - e;
	unsigned long long step = ws.incr > 0 ? ws.incr : 0ULL - (unsigned long long) ws.incr;
	if (a % step || (b % step && e != ws.end))
	  ws.ranges_bad++;
	record (a / step, (b + step - 1) / step, e == ws.end);
      }
    }
  else
    {
      unsigned long long s, e;
      if (!gomp_knc_guided_claim_ull (&ws.next_u, ws.end_u, ws.incr_u, ws.up, ws.chunk,
				      ws.nthreads, &s, &e))
	return false;
      if (ws.up ? !(s < e && s >= ws.start_u && e <= ws.end_u)
		: !(s > e && s <= ws.start_u && e >= ws.end_u))
	{
	  ws.ranges_bad++;
	  return true;
	}
      {
	unsigned long long step = ws.up ? ws.incr_u : 0ULL - ws.incr_u;
	unsigned long long a = ws.up ? s - ws.start_u : ws.start_u - s;
	unsigned long long b = ws.up ? e - s : s - e;
	if (a % step || (b % step && e != ws.end_u))
	  ws.ranges_bad++;
	record (a / step, (b + step - 1) / step, e == ws.end_u);
      }
    }
  return true;
}

/* Claims by other threads between this claim's read and its read-modify-write.  */
static void
competitor (void)
{
  int k, n = rnd () % (competitors + 1);
  hook_depth++;
  for (k = 0; k < n; k++)
    claim_one ();
  hook_depth--;
}

/* Hand out the whole space of TOTAL iterations, one simulated thread at a time with up to
   COMP stale claims inside each, and check it.  */
static void
space (const char *name, bool ull, long long start, long long incr, unsigned long total,
       unsigned long chunk, unsigned long nthreads, int comp, bool one_rmw)
{
  char what[160];
  unsigned long k, q, idle = 0;

  memset (&ws, 0, sizeof ws);
  ws.ull = ull;
  ws.chunk = chunk;
  ws.nthreads = nthreads;
  ws.total = total;
  ws.seen = calloc (total + 1, 1);
  q = (total + nthreads - 1) / nthreads;
  ws.qmax = q > chunk ? q : chunk;
  if (!ull)
    {
      ws.start = ws.next = (long) start;
      ws.incr = (long) incr;
      ws.end = (long) (start + incr * (long long) total);
    }
  else
    {
      ws.start_u = ws.next_u = (unsigned long long) start;
      ws.incr_u = (unsigned long long) incr;
      ws.up = incr > 0;
      ws.end_u = ws.start_u + ws.incr_u * total;
    }
  competitors = comp;
  multi_rmw = 0;
  /* Each simulated thread claims until it is told the space is done.  */
  while (idle < nthreads)
    if (!claim_one ())
      idle++;
  for (k = 0; k < total; k++)
    if (ws.seen[k] != 1)
      {
	snprintf (what, sizeof what, "%s: iteration %lu handed out %d times", name, k, ws.seen[k]);
	check (false, what);
	break;
      }
  snprintf (what, sizeof what, "%s: %lu chunks under chunk_size before the end", name, ws.minimum_bad);
  check (ws.minimum_bad == 0, what);
  snprintf (what, sizeof what, "%s: %lu chunks above max (chunk, ceil (n / threads))", name, ws.maximum_bad);
  check (ws.maximum_bad == 0, what);
  snprintf (what, sizeof what, "%s: %lu ranges outside the space or off the increment", name, ws.ranges_bad);
  check (ws.ranges_bad == 0, what);
  snprintf (what, sizeof what, "%s: %lu claims needed more than one read-modify-write", name,
	    multi_rmw);
  check (!one_rmw || multi_rmw == 0, what);
  if (!ull)
    {
      snprintf (what, sizeof what, "%s: the counter wrapped", name);
      check (incr > 0 ? ws.next >= ws.end : ws.next <= ws.end, what);
    }
  else
    {
      snprintf (what, sizeof what, "%s: the counter wrapped", name);
      check (ws.up ? ws.next_u >= ws.end_u : ws.next_u <= ws.end_u, what);
    }
  printf ("%s %s: %lu iterations, %lu chunks\n", failed ? "...." : "ok  ", name, total, ws.claims);
  free (ws.seen);
}

/* Real threads: NT threads claim one space of TOTAL iterations, chunk 1.  */
static long shared_next, shared_end;
static unsigned char *hits;

static void *
worker (void *arg)
{
  long s, e;
  unsigned long nt = (unsigned long) arg;
  while (gomp_knc_guided_claim (&shared_next, shared_end, 1, 1, nt, &s, &e))
    for (; s < e; s++)
      __atomic_add_fetch (&hits[s], 1, __ATOMIC_RELAXED);
  return NULL;
}

static void
threads (unsigned long nt, long total)
{
  pthread_t t[64];
  unsigned long k;
  long i;
  char what[96];
  shared_next = 0;
  shared_end = total;
  hits = calloc (total, 1);
  competitors = 0;
  for (k = 0; k < nt; k++)
    pthread_create (&t[k], NULL, worker, (void *) nt);
  for (k = 0; k < nt; k++)
    pthread_join (t[k], NULL);
  for (i = 0; i < total && hits[i] == 1; i++)
    ;
  snprintf (what, sizeof what, "%lu real threads: iteration %ld handed out %d times", nt, i,
	    i < total ? hits[i] : 1);
  check (i == total, what);
  printf ("%s %lu real threads over %ld iterations\n", i == total ? "ok  " : "FAIL", nt, total);
  free (hits);
}

static void
prefetch (const char *env, unsigned int want, bool want_invalid)
{
  bool invalid = !want_invalid;
  unsigned int got = gomp_knc_fork_prefetch (env, &invalid);
  bool ok = got == want && invalid == want_invalid;
  printf ("%s GOMP_KNC_FORK_PREFETCH %s: %u%s (want %u%s)\n", ok ? "ok  " : "FAIL",
	  env ? env : "unset", got, invalid ? " invalid" : "", want, want_invalid ? " invalid" : "");
  failed += !ok;
}

int
main (void)
{
  static const char *const bad[] = {"", " ", "-1", "65", "640", "+3", "3x", "2.5", "eight",
				    "18446744073709551624"};
  unsigned int i;

  /* Ordinary spaces, fetch-and-add path: exactly one read-modify-write per claim.  */
  space ("long up, chunk 4, 240 threads", false, 0, 1, 40000, 4, 240, 0, true);
  space ("long up, chunk 4, 240 threads, stale reads", false, 0, 1, 40000, 4, 240, 3, true);
  space ("long up by 3, chunk 1, 60 threads, stale", false, -5000, 3, 9001, 1, 60, 5, true);
  space ("long down by 7, chunk 64, 16 threads, stale", false, 100000, -7, 12345, 64, 16, 4, true);
  space ("long one thread", false, 10, 1, 1000, 8, 1, 2, true);
  space ("long fewer iterations than threads", false, 0, 1, 3, 4, 240, 3, true);
  space ("long empty", false, 7, 1, 0, 4, 240, 0, true);
  space ("ull up, chunk 4, 240 threads, stale", true, 0, 1, 40000, 4, 240, 3, true);
  space ("ull down by 5, chunk 2, 120 threads, stale", true, 1000000000000LL, -5, 77777, 2, 120, 4, true);
  /* Near the ends of the type: the claim may retry, must still cover and never wrap.  */
  space ("long up ending at LONG_MAX - 1", false, LONG_MAX - 1 - 50000, 1, 50000, 4, 240, 3, false);
  space ("long down ending at LONG_MIN + 2", false, LONG_MIN + 2 + 3 * 20000LL, -3, 20000, 1, 240, 3,
	 false);
  space ("ull up ending at ULLONG_MAX - 1", true, (long long) (ULLONG_MAX - 1 - 30000), 1, 30000, 2,
	 240, 3, false);
  space ("ull down ending at 1", true, 1 + 4 * 25000LL, -4, 25000, 1, 240, 3, false);
  threads (16, 1000000);

  prefetch (NULL, 8, false);
  prefetch ("0", 0, false);
  prefetch ("8", 8, false);
  prefetch (" 64\t", 64, false);
  prefetch ("1", 1, false);
  for (i = 0; i < sizeof bad / sizeof bad[0]; i++)
    prefetch (bad[i], 8, true);

  printf ("%s\n", failed ? "FAILED" : "all passed");
  return failed != 0;
}
