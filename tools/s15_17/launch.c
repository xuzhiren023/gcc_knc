/* S15-17 card launcher: run one program once per configuration, libgomp build and repeat,
   inside one card_run job, and prefix every line it prints with what was run.

     s15_launch REPS LIMIT CONFIG[,CONFIG...] PROGRAM [ARGS...]

   libgomp builds: each staged file libgomp-NAME.so.1 is one build.  The launcher links it as
   lib-NAME/libgomp.so.1 and runs with LD_LIBRARY_PATH=lib-NAME:. (the other runtimes load from
   "."); with no such file it runs once with LD_LIBRARY_PATH=. .  Within a repeat every
   configuration runs each build in turn, the build order reversed on odd repeats (ABBA).

   CONFIG is BASE[/a|/p][+fD][+pN][+r]; /a sets OMP_WAIT_POLICY=active, /p passive; +fD sets
   GOMP_KNC_FORK_PREFETCH=D and +pN GOMP_KNC_PARK=N (a libgomp without them ignores them); +r
   (S15-20) gives the S13-02 region timer the team sizes in the staged file regions.txt
   (S13_REGION_THREADS, with S13_CORES=n): the mixed replay.  BASE, with n granted cores:
     d0   nothing set: libgomp's KNC default (core places, spread, four per core)
     tN   only OMP_NUM_THREADS=N (KNC core places, spread)
     kK   only GOMP_KNC_THREADS_PER_CORE=K
     sK   OMP_PLACES = the n granted cores, OMP_PROC_BIND=spread, OMP_NUM_THREADS=K*n
   The child's stderr goes to the same pipe.  Lines of s13_regions.out (the S13-02 region timer, tools/s13_02/region_wrap.c) are relayed
   the same way after the run.  Each run prints, after its own lines, S15RUN rep= cfg= lib= wall_us= status=.  LIMIT is the
   seconds one run may take before it is killed.  The child gets S15_T0, CLOCK_MONOTONIC in
   microseconds just before exec, so it can print its load time.  Built without OpenMP: this
   process must not load a libgomp itself.  */
#define _GNU_SOURCE
#include <errno.h>
#include <glob.h>
#include <sched.h>
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <sys/wait.h>
#include <time.h>
#include <unistd.h>

static int cpus[64][4], ncores;
static pid_t child;
static char libs[8][64];
static int nlibs;

static void
fail (const char *what)
{
  fprintf (stderr, "s15_launch: %s\n", what);
  exit (2);
}

static double
mono_us (void)
{
  struct timespec t;
  clock_gettime (CLOCK_MONOTONIC, &t);
  return t.tv_sec * 1e6 + t.tv_nsec * 1e-3;
}

/* The granted CPUs grouped by core, from sysfs.  */
static void
topology (void)
{
  cpu_set_t granted;
  int ids[64], counts[64] = {0}, cpu, i;
  const char *fake = getenv ("S15_FAKE_CORES");	/* Host smoke run only.  */
  if (fake)
    for (ncores = atoi (fake), i = 0; i < 4 * ncores && i < 256; i++)
      cpus[i / 4][i % 4] = i + 1, counts[i / 4] = 4;
  else if (sched_getaffinity (0, sizeof granted, &granted))
    fail ("no affinity");
  for (cpu = 0; !fake && cpu < CPU_SETSIZE; cpu++)
    {
      char path[128];
      int id;
      FILE *f;
      if (!CPU_ISSET (cpu, &granted))
	continue;
      snprintf (path, sizeof path, "/sys/devices/system/cpu/cpu%d/topology/core_id", cpu);
      f = fopen (path, "r");
      if (!f || fscanf (f, "%d", &id) != 1)
	fail ("cannot read core_id");
      fclose (f);
      for (i = 0; i < ncores && ids[i] != id; i++)
	;
      if (i == 64 || counts[i] == 4)
	fail ("unexpected topology");
      if (i == ncores)
	ids[ncores++] = id;
      cpus[i][counts[i]++] = cpu;
    }
  if (!ncores)
    fail ("no cores");
  printf ("S15META cores=%d first_cpu=%d last_cpu=%d\n", ncores, cpus[0][0],
	  cpus[ncores - 1][counts[ncores - 1] - 1]);
}

static void
find_libs (void)
{
  glob_t found;
  size_t i;
  if (glob ("libgomp-*.so.1", 0, 0, &found) == 0)
    for (i = 0; i < found.gl_pathc && nlibs < 8; i++)
      {
	const char *name = found.gl_pathv[i] + strlen ("libgomp-");
	size_t len = strlen (name) - strlen (".so.1");
	char dir[96], target[160], link[160];
	if (len == 0 || len >= sizeof libs[0])
	  continue;
	memcpy (libs[nlibs], name, len);
	libs[nlibs][len] = 0;
	snprintf (dir, sizeof dir, "lib-%s", libs[nlibs]);
	snprintf (target, sizeof target, "../%s", found.gl_pathv[i]);
	snprintf (link, sizeof link, "%s/libgomp.so.1", dir);
	mkdir (dir, 0755);
	unlink (link);
	if (symlink (target, link))
	  fail ("symlink");
	nlibs++;
      }
  globfree (&found);
}

/* Set the environment of CONFIG in this (child) process.  */
static void
configure (const char *config, const char *lib)
{
  static char places[8192], number[32], path[96], copy[64], table[4096];
  char base[16], *plus, *slash, *next;
  size_t len;
  int k, core, j, used = 0;

  if (strlen (config) >= sizeof copy)
    fail ("unknown configuration");
  strcpy (copy, config);
  plus = strchr (copy, '+');
  if (plus)
    *plus++ = 0;
  slash = strchr (copy, '/');
  len = slash ? (size_t) (slash - copy) : strlen (copy);
  if (len >= sizeof base)
    fail ("unknown configuration");
  memcpy (base, copy, len);
  base[len] = 0;
  unsetenv ("OMP_PLACES");
  unsetenv ("OMP_PROC_BIND");
  unsetenv ("OMP_NUM_THREADS");
  unsetenv ("OMP_WAIT_POLICY");
  unsetenv ("GOMP_CPU_AFFINITY");
  unsetenv ("GOMP_SPINCOUNT");
  unsetenv ("GOMP_KNC_THREADS_PER_CORE");
  unsetenv ("GOMP_KNC_FORK_PREFETCH");
  unsetenv ("GOMP_KNC_PARK");
  unsetenv ("S13_REGION_THREADS");
  unsetenv ("S13_CORES");
  setenv ("OMP_DYNAMIC", "FALSE", 1);
  for (; plus; plus = next)
    {
      next = strchr (plus, '+');
      if (next)
	*next++ = 0;
      if (plus[0] == 'f' && plus[1] >= '0' && plus[1] <= '9')
	setenv ("GOMP_KNC_FORK_PREFETCH", plus + 1, 1);
      else if (plus[0] == 'p' && plus[1] >= '0' && plus[1] <= '9')
	setenv ("GOMP_KNC_PARK", plus + 1, 1);
      else if (!strcmp (plus, "r"))
	{
	  FILE *f = fopen ("regions.txt", "r");
	  if (!f || !fgets (table, sizeof table, f))
	    fail ("no regions.txt");
	  fclose (f);
	  table[strcspn (table, "\r\n")] = 0;
	  snprintf (number, sizeof number, "%d", ncores);
	  setenv ("S13_REGION_THREADS", table, 1);
	  setenv ("S13_CORES", number, 1);
	}
      else
	fail ("unknown configuration suffix");
    }
  if (lib)
    snprintf (path, sizeof path, "lib-%s:.", lib);
  else
    strcpy (path, ".");
  setenv ("LD_LIBRARY_PATH", path, 1);
  if (slash && !strcmp (slash, "/a"))
    setenv ("OMP_WAIT_POLICY", "active", 1);
  else if (slash && !strcmp (slash, "/p"))
    setenv ("OMP_WAIT_POLICY", "passive", 1);
  else if (slash)
    fail ("unknown wait policy");

  k = atoi (base + 1);
  if (!strcmp (base, "d0"))
    return;
  if (base[0] == 't' && k >= 1)
    {
      setenv ("OMP_NUM_THREADS", base + 1, 1);
      return;
    }
  if (base[0] == 'k' && k >= 1 && k <= 4)
    {
      setenv ("GOMP_KNC_THREADS_PER_CORE", base + 1, 1);
      return;
    }
  if (base[0] != 's' || k < 1 || k > 4)
    fail ("unknown configuration");
  for (core = 0; core < ncores; core++)
    for (j = 0; j < 4; j++)
      used += snprintf (places + used, sizeof places - used, "%s%s%d%s", core && !j ? "," : "",
			j ? "," : "{", cpus[core][j], j == 3 ? "}" : "");
  snprintf (number, sizeof number, "%d", k * ncores);
  setenv ("OMP_PLACES", places, 1);
  setenv ("OMP_PROC_BIND", "spread", 1);
  setenv ("OMP_NUM_THREADS", number, 1);
}

static void
on_alarm (int sig)
{
  (void) sig;
  if (child > 0)
    kill (-child, SIGKILL);
}

static void
run (char **argv, const char *config, const char *lib, int rep, int limit)
{
  int fds[2], status;
  double t0, t1;
  char line[4096];
  FILE *in;

  fflush (stdout);
  if (pipe (fds))
    fail ("pipe");
  t0 = mono_us ();
  child = fork ();
  if (child < 0)
    fail ("fork");
  if (!child)
    {
      char stamp[32];
      setpgid (0, 0);
      close (fds[0]);
      dup2 (fds[1], 1);
      dup2 (fds[1], 2);
      close (fds[1]);
      configure (config, lib);
      snprintf (stamp, sizeof stamp, "%.0f", mono_us ());
      setenv ("S15_T0", stamp, 1);
      execv (argv[0], argv);
      _exit (127);
    }
  close (fds[1]);
  alarm (limit);
  in = fdopen (fds[0], "r");
  while (in && fgets (line, sizeof line, in))
    printf ("rep=%d cfg=%s lib=%s %s", rep, config, lib ? lib : "-", line);
  if (in)
    fclose (in);
  while (waitpid (child, &status, 0) < 0)
    if (errno != EINTR)
      fail ("waitpid");
  alarm (0);
  t1 = mono_us ();
  /* The S13-02 region timer's totals, when the program was linked with it.  */
  in = fopen ("s13_regions.out", "r");
  while (in && fgets (line, sizeof line, in))
    printf ("rep=%d cfg=%s lib=%s %s", rep, config, lib ? lib : "-", line);
  if (in)
    fclose (in);
  unlink ("s13_regions.out");
  printf ("S15RUN rep=%d cfg=%s lib=%s wall_us=%.0f status=%d\n", rep, config, lib ? lib : "-",
	  t1 - t0, WIFEXITED (status) ? WEXITSTATUS (status) : 128 + WTERMSIG (status));
  fflush (stdout);
}

int
main (int argc, char **argv)
{
  char *list[32], *item;
  int reps, limit, rep, n = 0, c, l;
  if (argc < 5)
    fail ("usage: s15_launch REPS LIMIT CONFIG[,CONFIG...] PROGRAM [ARGS...]");
  reps = atoi (argv[1]);
  limit = atoi (argv[2]);
  if (reps < 1 || limit < 1)
    fail ("bad arguments");
  for (item = strtok (argv[3], ","); item && n < 32; item = strtok (0, ","))
    list[n++] = item;
  if (!n)
    fail ("no configuration");
  signal (SIGALRM, on_alarm);
  topology ();
  find_libs ();
  for (rep = 0; rep < reps; rep++)
    for (c = 0; c < n; c++)
      {
	if (!nlibs)
	  run (argv + 4, list[c], 0, rep, limit);
	for (l = 0; l < nlibs; l++)
	  run (argv + 4, list[c], libs[rep % 2 ? nlibs - 1 - l : l], rep, limit);
      }
  return 0;
}
