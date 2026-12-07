/* S15-20 host test of libgomp's parked threads for KNC, compiled with the Cygwin GCC against the
   lane's libgomp/config/linux/knc/park.h by tests/tools/test_s15_20.py.

   When a team shrinks, libgomp's surplus pool threads exit, and a later larger team creates them
   again (S15-17 card: growing 60 -> 240 costs 79.6 ms, 0.44 ms per thread).  park.h keeps them:
   the master records each surplus thread under the place it is bound to and sets its park word;
   a later team start takes a parked thread for each slot it would create a thread for, one bound
   to the slot's place if there is one, otherwise any, which then binds itself to the new place.

   This file models gomp_team_start's choice of threads (libgomp/team.c: a slot keeps or gets an
   old member bound to the slot's place; other old members are surplus; other slots need a
   thread) for proc_bind spread, close and master over P places, and checks after every start:
   - every member is a live thread, in one slot only, not parked, bound to its slot's place;
   - the parked count is the number of live threads whose word says parked;
   - a thread parked by a start is not taken by that same start (it has not left the dock yet);
   - members plus parked never exceed the largest team so far, except by the threads a start
     created while it also parked some; surplus threads of later starts exit until that excess
     is gone;
   - for spread or close teams at most as large as the first, no thread is ever created, bound
     again or made to exit: 240 -> 60 -> 240 reuses the 180;
   - a parked thread on another place is taken, and told to bind again, only when none is parked
     on the slot's place;
   - draining (pool teardown) returns every parked thread once.
   The park word: a recall of a sleeping thread asks for a wake and of a spinning one does not,
   and a thread never misses a recall, whichever of the two moves first (two real threads).
   GOMP_KNC_PARK: unset or 1 parks, 0 does not; anything else is invalid and parks.  */
#include <pthread.h>
#include <stdbool.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

struct thread
{
  void *next;
  unsigned place;		/* Place bound to plus one; 0 not bound.  */
  int word;
  bool alive;
  unsigned parked_at, member_at;	/* Start numbers.  */
};
#define GOMP_KNC_PARK_NEXT(t) (((struct thread *) (t))->next)
#define GOMP_KNC_PARK_PLACE(t) (((struct thread *) (t))->place)
#include "park.h"

#define MAXT 256
#define MAXP 64
enum policy { SPREAD, CLOSE, MASTER };

static int failed;

static void
check (bool ok, const char *what)
{
  if (!ok && failed++ < 20)
    printf ("FAIL %s\n", what);
}

/* One simulated pool.  */
static struct gomp_knc_parked parked;
static void *heads[MAXP + 1];
static struct thread *members[MAXT], *all[1 << 16];
static unsigned used, nall, places, starts;
static unsigned created, exited, rebound, recalled, slept;
static unsigned long seed = 20261119;

static unsigned
rnd (unsigned n)
{
  seed = seed * 6364136223846793005UL + 1442695040888963407UL;
  return (unsigned) (seed >> 33) % n;
}

static struct thread *
new_thread (unsigned place)
{
  struct thread *t = calloc (1, sizeof *t);
  t->place = place;
  t->alive = true;
  all[nall++] = t;
  return t;
}

static void
reset (unsigned p)
{
  unsigned i;
  for (i = 0; i < nall; i++)
    free (all[i]);
  nall = used = starts = created = exited = rebound = recalled = slept = 0;
  places = p;
  memset (&parked, 0, sizeof parked);
  memset (heads, 0, sizeof heads);
  parked.head = heads;
  parked.nplaces = p;
  members[0] = new_thread (p ? 1 : 0);
  used = 1;
}

/* The place (from 0) of each slot of a team of T, as gomp_team_start computes it with the
   master on the first of P places.  */
static void
slot_places (enum policy policy, unsigned t, unsigned p, unsigned *req)
{
  unsigned i, s, rest, k = 1, at = 0;
  req[0] = 0;
  if (policy == MASTER)
    for (i = 1; i < t; i++)
      req[i] = 0;
  else if (t > p)
    {
      s = t / p;
      rest = t % p;
      for (i = 1; i < t; i++)
	{
	  if (k == s)
	    {
	      if (++at == p)
		at = 0;
	      k = 1;
	      if (i == t - rest)
		s = 1;
	    }
	  else
	    ++k;
	  req[i] = at;
	}
    }
  else if (policy == CLOSE)
    for (i = 1; i < t; i++)
      req[i] = i;
  else
    {
      s = p / t;
      rest = (s + 1) * (p % t);
      for (i = 1; i < t; i++)
	{
	  at += at < rest ? s + 1 : s;
	  if (at == p)
	    at = 0;
	  req[i] = at;
	}
    }
}

/* One non-nested team start of T threads.  Returns the threads it created.  */
static unsigned
team_start (unsigned t, enum policy policy)
{
  static unsigned req[MAXT];
  struct thread *next[MAXT], *m;
  unsigned i, j, old = used, made = 0, live = 0, parked_live = 0, limit;
  bool taken[MAXT] = { false }, rebind;

  if (t == 1)
    return 0;			/* gomp_team_start leaves the pool alone.  */
  starts++;
  if (places)
    slot_places (policy, t, places, req);
  gomp_knc_park_start (&parked, t, old);
  next[0] = members[0];
  for (i = 1; i < t; i++)
    {
      unsigned want = places ? req[i] + 1 : 0;
      next[i] = NULL;
      if (i < old && !taken[i] && members[i]->place == want)
	j = i;
      else
	for (j = 1; j < old; j++)
	  if (!taken[j] && members[j]->place == want)
	    break;
      if (j < old)
	{
	  taken[j] = true;
	  next[i] = members[j];
	}
    }
  for (j = 1; j < old; j++)
    if (!taken[j])
      {
	m = members[j];
	check (m->word == GOMP_KNC_PARK_RUN, "a surplus member has a park word set");
	if (gomp_knc_park_push (&parked, m))
	  {
	    m->word = GOMP_KNC_PARK_PARKED;
	    m->parked_at = starts;
	    /* Some threads have stopped spinning by the time they are wanted.  */
	    if (rnd (3) == 0)
	      {
		check (gomp_knc_park_fall_asleep (&m->word), "a parked thread cannot sleep");
		slept++;
	      }
	  }
	else
	  {
	    m->alive = false;
	    exited++;
	  }
      }
  for (i = 1; i < t; i++)
    if (next[i] == NULL)
      {
	unsigned want = places ? req[i] + 1 : 0;
	bool exact = want <= parked.nplaces && parked.head[want] != NULL, asleep;
	m = gomp_knc_park_pop (&parked, want, &rebind);
	if (m == NULL)
	  {
	    check (!exact, "a thread parked on the slot's place was not taken");
	    next[i] = new_thread (want);
	    made++;
	    continue;
	  }
	check (m->alive, "a dead thread was taken");
	check (m->parked_at != starts, "a thread parked by this start was taken by it");
	check (m->word == GOMP_KNC_PARK_PARKED || m->word == GOMP_KNC_PARK_ASLEEP,
	       "a thread that is not parked was taken");
	check (rebind == (m->place != want), "wrong request to bind again");
	check (!(exact && rebind), "a thread of another place was taken before one of the slot's");
	asleep = m->word == GOMP_KNC_PARK_ASLEEP;
	check (gomp_knc_park_recall (&m->word, rebind) == asleep,
	       "a wake is asked for exactly when the thread sleeps");
	check (m->word == (rebind ? GOMP_KNC_PARK_REBIND : GOMP_KNC_PARK_RECALL), "recall state");
	/* The thread's side.  */
	if (m->word == GOMP_KNC_PARK_REBIND)
	  {
	    m->place = want;
	    rebound++;
	  }
	m->word = GOMP_KNC_PARK_RUN;
	recalled++;
	next[i] = m;
      }
  memcpy (members, next, t * sizeof next[0]);
  used = t;
  created += made;

  for (i = 0; i < t; i++)
    {
      m = members[i];
      check (m->alive && m->word == GOMP_KNC_PARK_RUN, "a member is dead or parked");
      check (m->member_at != starts, "a thread is in two slots");
      m->member_at = starts;
      if (i)
	check (m->place == (places ? req[i] + 1 : 0), "a member is not bound to its slot's place");
    }
  for (i = 0; i < nall; i++)
    if (all[i]->alive)
      {
	live++;
	if (all[i]->word != GOMP_KNC_PARK_RUN)
	  {
	    parked_live++;
	    check (all[i]->member_at != starts, "a parked thread is a member");
	  }
      }
  check (parked_live == parked.count, "parked count");
  check (live == used + parked.count, "live threads are members or parked");
  limit = parked.limit;
  check (limit >= t && limit >= old, "limit below a team size");
  /* PARKED.EXCESS is what the surplus of this start could not shed.  */
  check (live <= limit + (made ? parked.nfresh : parked.excess),
	 "more live threads than the largest team");
  return made;
}

static void
run (const unsigned *sizes, enum policy policy)
{
  for (; *sizes; sizes++)
    team_start (*sizes, policy);
}

static void
test_default_sequences (void)
{
  static const unsigned multiples[] = { 240, 60, 240, 120, 60, 180, 240, 1, 240, 30, 240, 0 };
  static const unsigned odd[] = { 240, 45, 50, 240, 100, 110, 7, 131, 240, 59, 61, 240, 0 };
  static const unsigned growing[] = { 60, 240, 60, 240, 120, 240, 0 };
  static const unsigned *all_sequences[] = { multiples, odd, growing };
  unsigned s, policy;

  for (policy = SPREAD; policy <= CLOSE; policy++)
    for (s = 0; s < 3; s++)
      {
	reset (60);
	run (all_sequences[s], policy);
	check (created == 239, "spread/close: a thread was created although one was parked");
	check (exited == 0, "spread/close: a thread exited");
	check (rebound == 0, "spread/close: a thread was bound again");
	check (recalled > 0 && slept > 0, "the sequence did not recall sleeping and spinning threads");
	check (parked.count == 0, "threads still parked under a full team");
      }
  /* No place list (OMP_PROC_BIND=false with no places): one list.  */
  reset (0);
  run ((const unsigned[]) { 8, 2, 8, 3, 5, 8, 0 }, SPREAD);
  check (created == 7 && exited == 0 && rebound == 0, "no places: 8 -> 2 -> 8 did not reuse");
}

static void
test_other_place (void)
{
  /* 4 places, 8 threads spread (2 a place), then 2 and 6 threads all on the master's place:
     that place has one other thread, so 4 slots take threads parked elsewhere, which bind
     again.  */
  reset (4);
  team_start (8, SPREAD);
  team_start (2, MASTER);
  check (parked.count == 6, "8 -> 2: six parked");
  team_start (6, MASTER);
  check (created == 7 && rebound == 4 && exited == 0, "threads of other places were not reused");
}

static void
test_fresh_and_excess (void)
{
  /* 240 spread, then 8 on the master's place, which holds 4: slots 4-7 need threads, and the
     236 surplus have not left the dock, so 4 are created (as before this ticket).  The next
     start has 244 live threads against a largest team of 240: 4 of its surplus exit.  */
  reset (60);
  team_start (240, SPREAD);
  check (team_start (8, MASTER) == 4, "threads parked by a start were given slots of that start");
  check (parked.count == 236 && parked.nfresh == 236 && exited == 0, "236 parked by this start");
  check (team_start (240, SPREAD) == 0, "240 again created threads");
  check (exited == 4 && parked.count == 0 && created == 243, "the excess of 4 did not exit");
}

static void
test_random (void)
{
  unsigned i, n = 0;
  reset (60);
  for (i = 0; i < 3000; i++)
    n += team_start (1 + rnd (240), (enum policy) rnd (3));
  check (starts > 2900 && recalled > 10000 && rebound > 100 && exited > 0 && n > 0,
	 "the random sequence did not reach every path");
  /* Teardown: every parked thread once, those parked by the last start too.  */
  team_start (9, MASTER);
  {
    unsigned want = parked.count, got = 0;
    struct thread *m;
    check (want > 0 && parked.nfresh > 0, "nothing parked before the drain");
    while ((m = gomp_knc_park_drain (&parked)) != NULL)
      {
	check (m->alive && m->word != GOMP_KNC_PARK_RUN, "drained a thread that is not parked");
	m->word = GOMP_KNC_PARK_RUN;
	got++;
      }
    check (got == want && parked.count == 0 && parked.nfresh == 0, "drain missed or repeated a thread");
  }
}

static void
test_env (void)
{
  static const struct { const char *text; bool on, invalid; } cases[] = {
    { NULL, true, false }, { "1", true, false }, { "0", false, false }, { " 0\t", false, false },
    { " 1 ", true, false }, { "", true, true }, { "2", true, true }, { "on", true, true },
    { "0x", true, true }, { "00", true, true }, { "-1", true, true },
  };
  unsigned i;
  for (i = 0; i < sizeof cases / sizeof cases[0]; i++)
    {
      bool invalid = !cases[i].invalid;
      check (gomp_knc_park_env (cases[i].text, &invalid) == cases[i].on
	     && invalid == cases[i].invalid, "GOMP_KNC_PARK value");
    }
}

/* Two real threads on one park word.  The host has no futex: a sleeper waits on a condition
   variable while the word says asleep, and a wake that park.h asks for signals it.  */
static pthread_mutex_t lock = PTHREAD_MUTEX_INITIALIZER;
static pthread_cond_t cond = PTHREAD_COND_INITIALIZER;
static int word, round_at, seen_at, wakes, sleeps, stop;
#define ROUNDS 20000

static void *
parked_thread (void *arg)
{
  int done = 0, spin;
  (void) arg;
  while (done < ROUNDS)
    {
      /* Docked until the master has parked this thread for the next round.  */
      while (__atomic_load_n (&round_at, __ATOMIC_SEQ_CST) == done)
	if (__atomic_load_n (&stop, __ATOMIC_SEQ_CST))
	  return NULL;
      for (spin = done % 7 * 40; spin > 0 && __atomic_load_n (&word, __ATOMIC_SEQ_CST)
						== GOMP_KNC_PARK_PARKED; spin--)
	;
      if (__atomic_load_n (&word, __ATOMIC_SEQ_CST) == GOMP_KNC_PARK_PARKED
	  && gomp_knc_park_fall_asleep (&word))
	{
	  pthread_mutex_lock (&lock);
	  sleeps++;
	  while (__atomic_load_n (&word, __ATOMIC_SEQ_CST) == GOMP_KNC_PARK_ASLEEP)
	    pthread_cond_wait (&cond, &lock);
	  pthread_mutex_unlock (&lock);
	}
      if (__atomic_load_n (&word, __ATOMIC_SEQ_CST) != (done % 2 ? GOMP_KNC_PARK_REBIND
							  : GOMP_KNC_PARK_RECALL))
	__atomic_store_n (&stop, 2, __ATOMIC_SEQ_CST);
      __atomic_store_n (&word, GOMP_KNC_PARK_RUN, __ATOMIC_SEQ_CST);
      __atomic_store_n (&seen_at, ++done, __ATOMIC_SEQ_CST);
    }
  return NULL;
}

static void
test_word (void)
{
  pthread_t thread;
  int r, spin;
  unsigned long waited;

  pthread_create (&thread, NULL, parked_thread, NULL);
  for (r = 0; r < ROUNDS && !stop; r++)
    {
      __atomic_store_n (&word, GOMP_KNC_PARK_PARKED, __ATOMIC_SEQ_CST);
      __atomic_store_n (&round_at, r + 1, __ATOMIC_SEQ_CST);
      for (spin = r % 11 * 30; spin > 0; spin--)
	__atomic_load_n (&seen_at, __ATOMIC_SEQ_CST);
      if (gomp_knc_park_recall (&word, r % 2))
	{
	  pthread_mutex_lock (&lock);
	  wakes++;
	  pthread_cond_broadcast (&cond);
	  pthread_mutex_unlock (&lock);
	}
      for (waited = 0; __atomic_load_n (&seen_at, __ATOMIC_SEQ_CST) != r + 1; waited++)
	if (waited > 2000000000UL || __atomic_load_n (&stop, __ATOMIC_SEQ_CST))
	  {
	    __atomic_store_n (&stop, 1, __ATOMIC_SEQ_CST);
	    /* Let a sleeper that missed its wake go, so that the test can end.  */
	    pthread_mutex_lock (&lock);
	    __atomic_store_n (&word, GOMP_KNC_PARK_RUN, __ATOMIC_SEQ_CST);
	    pthread_cond_broadcast (&cond);
	    pthread_mutex_unlock (&lock);
	    break;
	  }
    }
  pthread_join (thread, NULL);
  check (stop != 2, "the thread saw another state than the one it was recalled with");
  check (stop == 0, "the thread missed a recall");
  check (wakes == sleeps, "wakes asked for differ from the times the thread slept");
  printf ("word: rounds=%d sleeps=%d wakes=%d\n", r, sleeps, wakes);
}

int
main (void)
{
  test_default_sequences ();
  test_other_place ();
  test_fresh_and_excess ();
  test_random ();
  test_env ();
  test_word ();
  printf ("%s\n", failed ? "park_host: FAILED" : "park_host: ok");
  return failed != 0;
}
