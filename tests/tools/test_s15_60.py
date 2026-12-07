"""Host check for S15-60: on KNC a spread team keeps its thread numbers on the same places when it
follows a team of its own size, also after a smaller team.

Run with KNC_GCC_SLOT set to the lane's slot (gcc3: 3). No build and no card execution.
The lane tree's gomp_team_start (libgomp/team.c, from the comment before it to its end) is compiled
on the host inside the harness below, which stands in for the rest of libgomp: 60 places, the master
on the first, OMP_PROC_BIND=spread, and pthread_create replaced by a thread record that takes its
place and thread number from the start data as gomp_thread_start does. The target hooks that
config/linux/knc/team.c defines for gomp_team_start's placement are taken from that file.

The sequence is the one of S15-20's card check (region 23 to 25 of the 240-CPU runs): 119 threads,
then 125, then 125. OpenMP keeps threadprivate data between two such 125-thread teams, so each
thread number must be the same thread on the same place in both.
"""
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'tools'))
import storage                                          # noqa: E402

SHARED = ROOT.parent / '_shared' if ROOT.parent.name == '.work' else ROOT / '.work/_shared'
TREE = SHARED / storage.GCC_SLOTS[storage.gcc_slot()][0]
TC = SHARED / 'toolchain'
CYGWIN = TC / 'cygwin/bin'
TEAM_C = TREE / 'libgomp/team.c'
KNC_TEAM_C = TREE / 'libgomp/config/linux/knc/team.c'

HARNESS = r'''
#include <stdbool.h>
#include <stddef.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <pthread.h>

#define LIBGOMP_USE_PTHREADS 1
#define HAVE_SYNC_BUILTINS 1
#define MAXT 512
#define NPLACES 60

enum { omp_proc_bind_false, omp_proc_bind_true, omp_proc_bind_master,
       omp_proc_bind_close, omp_proc_bind_spread };

struct gomp_team;
struct gomp_taskgroup;
struct gomp_team_state
{
  struct gomp_team *team;
  void *work_share, *last_work_share;
  unsigned team_id, level, active_level, place_partition_off, place_partition_len;
  int def_allocator;
  unsigned long single_count;
  unsigned long static_trip;
};
struct gomp_task_icv { unsigned long nthreads_var; char bind_var; };
struct gomp_task { struct gomp_task_icv icv; struct gomp_taskgroup *taskgroup; };
struct gomp_thread_pool;
struct gomp_thread
{
  void (*fn) (void *);
  void *data;
  struct gomp_team_state ts;
  struct gomp_task *task;
  int release;
  unsigned place;
  struct gomp_thread_pool *thread_pool;
  int num_teams, team_num, id;
};
struct gomp_thread_pool
{
  struct gomp_thread **threads;
  unsigned threads_size, threads_used;
  int threads_dock;
};
struct gomp_team
{
  struct gomp_team_state prev_ts;
  int work_shares[1];
  int barrier;
  int *ordered_release[MAXT];
  struct gomp_task implicit_task[MAXT];
};
struct gomp_thread_start_data
{
  void (*fn) (void *);
  void *fn_data;
  struct gomp_team_state ts;
  struct gomp_task *task;
  struct gomp_thread_pool *thread_pool;
  unsigned int place;
  unsigned int num_teams, team_num;
  bool nested;
  pthread_t handle;
};
typedef pthread_t gomp_thread_handle;

static struct gomp_thread master = { .place = 1, .id = 0 };
static struct gomp_thread_pool the_pool;
static struct gomp_task_icv gomp_global_icv = { 0, omp_proc_bind_spread };
static void *places[NPLACES];
static void **gomp_places_list = places;
static unsigned long *gomp_nthreads_var_list, gomp_nthreads_var_list_len;
static char *gomp_bind_var_list;
static unsigned long gomp_bind_var_list_len;
static bool gomp_display_affinity_var;
static pthread_attr_t gomp_thread_attr;
static long gomp_managed_threads;
static int next_id = 1;

static struct gomp_thread *gomp_thread (void) { return &master; }
static struct gomp_task *gomp_implicit_task (struct gomp_team *t, unsigned i)
{ return &t->implicit_task[i]; }
static void gomp_init_task (struct gomp_task *t, struct gomp_task *p, struct gomp_task_icv *icv)
{ (void) p; t->icv = *icv; }
static void gomp_init_affinity (void) { }
static void gomp_init_thread_affinity (pthread_attr_t *a, unsigned p) { (void) a; (void) p; }
static pthread_attr_t *gomp_adjust_thread_attr (pthread_attr_t *a, pthread_attr_t *b)
{ (void) b; return a; }
static void gomp_simple_barrier_init (int *b, unsigned n) { (void) b; (void) n; }
static void gomp_simple_barrier_reinit (int *b, unsigned n) { (void) b; (void) n; }
static void gomp_simple_barrier_wait (int *b) { (void) b; }
static void gomp_barrier_wait (int *b) { (void) b; }
static void gomp_display_affinity_thread (gomp_thread_handle h, struct gomp_team_state *ts, unsigned p)
{ (void) h; (void) ts; (void) p; }
static gomp_thread_handle gomp_thread_self (void) { return pthread_self (); }
static gomp_thread_handle gomp_thread_to_pthread_t (struct gomp_thread *t) { (void) t; return pthread_self (); }
static void gomp_fatal (const char *f, ...) { fprintf (stderr, "fatal: %s\n", f); exit (2); }
#define gomp_alloca __builtin_alloca
#define gomp_malloc malloc
#define gomp_realloc realloc
static void *gomp_thread_start (void *x) { return x; }

/* A new thread: what gomp_thread_start takes from its start data.  */
static int
create (pthread_t *h, const pthread_attr_t *a, void *(*f) (void *), void *x)
{
  struct gomp_thread_start_data *d = x;
  struct gomp_thread *t = calloc (1, sizeof *t);
  (void) h; (void) a; (void) f;
  t->ts = d->ts;
  t->task = d->task;
  t->place = d->place;
  t->thread_pool = d->thread_pool;
  t->id = next_id++;
  t->ts.team->ordered_release[t->ts.team_id] = &t->release;
  t->thread_pool->threads[t->ts.team_id] = t;
  return 0;
}
#define pthread_create create
#define pthread_attr_init(a) 0
#define pthread_attr_destroy(a) 0
#define pthread_attr_getstacksize(a, s) (*(s) = 0, 0)
#define pthread_attr_setstacksize(a, s) 0

#define gomp_team_start_park(pool, team, nthreads, old_threads_used, \
			     affinity_thr, affinity_count) do { } while (0)
#define gomp_team_start_unpark(pool, start_data) false

@KNC_HOOKS@

@TEAM_START@

static void fn (void *x) { (void) x; }

/* One non-nested region of N threads: the place and the thread of every
   thread number, then what gomp_team_end gives back to the master.  */
static void
region (unsigned n, unsigned *place, int *id)
{
  struct gomp_team *team = calloc (1, sizeof *team);
  unsigned i;

  gomp_team_start (fn, NULL, n, 0, team, NULL);
  place[0] = master.place;
  id[0] = master.id;
  for (i = 1; i < n; i++)
    {
      struct gomp_thread *t = the_pool.threads[i];
      if (t == NULL || t->ts.team_id != i || t->ts.team != team)
        {
          printf ("thread number %u not set up\n", i);
          exit (1);
        }
      place[i] = t->place;
      id[i] = t->id;
    }
  master.ts = team->prev_ts;
  master.task = NULL;
}

int
main (void)
{
  static unsigned p1[MAXT], p2[MAXT];
  static int id1[MAXT], id2[MAXT];
  unsigned i, moved = 0, rebound = 0;

  master.thread_pool = &the_pool;
  master.ts.place_partition_off = 0;
  master.ts.place_partition_len = NPLACES;
  region (119, p1, id1);
  region (125, p1, id1);
  region (125, p2, id2);
  for (i = 0; i < 125; i++)
    {
      rebound += p1[i] != p2[i];
      moved += id1[i] != id2[i];
      if (p1[i] != p2[i])
        printf ("thread %u: place %u, then %u\n", i, p1[i] - 1, p2[i] - 1);
    }
  printf ("S15-60 119-125-125 rebound=%u moved=%u\n", rebound, moved);
  return rebound != 0 || moved != 0;
}
'''


def env():
    return dict(os.environ, PATH=os.pathsep.join([str(CYGWIN), os.environ['PATH']]))


def team_start_source():
    """gomp_team_start of the lane tree, with the target hook defaults before it."""
    text = TEAM_C.read_text()
    begin = text.index('/* A target may prefetch, before')
    end = text.index('/* Terminate the current team.', begin)
    return text[begin:end]


def knc_hooks():
    """The definitions in config/linux/knc/team.c of gomp_team_start's placement hooks."""
    text = KNC_TEAM_C.read_text()
    return '\n'.join(re.findall(r'^#define gomp_team_start_affinity_\w+.*$', text, re.M))


class SameSizeTeamKeepsPlaces(unittest.TestCase):
    def test_119_125_125_spread(self):
        source = HARNESS.replace('@KNC_HOOKS@', knc_hooks()).replace('@TEAM_START@', team_start_source())
        with tempfile.TemporaryDirectory(dir=os.environ.get('TMPDIR')) as tmp:
            src = Path(tmp) / 'team_host.c'
            exe = Path(tmp) / 'team_host.exe'
            src.write_text(source)
            subprocess.run([str(CYGWIN / 'gcc'), '-O1', '-w', str(src), '-o', str(exe)], env=env(), check=True)
            result = subprocess.run([str(exe)], env=env(), text=True, stdout=subprocess.PIPE, timeout=60)
        print(result.stdout)
        self.assertEqual(result.returncode, 0, result.stdout[-2000:])


if __name__ == '__main__':
    unittest.main()
