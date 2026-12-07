/* S13-02 phase 1 card launcher: run ./workload (or ./place_probe) once per
   thread density and placement, inside one card_run job, and print one
   record per run for tools/s13_02/analyze.py.

     density_launch probe  1    LIMIT
     density_launch sweep  REPS LIMIT PROGRAM
     density_launch list   REPS LIMIT PROGRAM CONFIG,CONFIG,...
     density_launch replay REPS LIMIT PROGRAM REFERENCE TABLE

   card_run's claude-pin gives this process its CPUs; nothing here changes
   that mask.  With n granted cores and k = 1..4:
     sk  k*n threads, one place per core, spread: k per core, free to move
         between the core's CPUs (s4 is libgomp's KNC default, set explicitly)
     pk  k*n threads, each bound to its own CPU, k CPUs on every core
     ck  k*n threads, each bound to its own CPU, cores filled four deep
     d0  no OpenMP variable set: the default itself
     kk  only GOMP_KNC_THREADS_PER_CORE=k (phase 2: libgomp's density variable)
     nk  only OMP_NUM_THREADS=k*n, with GOMP_KNC_THREADS_PER_CORE=1 against it
     t0  only OMP_PLACES=threads
   PROGRAM probe runs ./place_probe in any mode.
     mixed  s4 with the team size of each region from TABLE (region_wrap.c)
   LIMIT is the seconds one run may take before it is killed.  */
#define _GNU_SOURCE
#include <errno.h>
#include <glob.h>
#include <sched.h>
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/wait.h>
#include <time.h>
#include <unistd.h>

static int cpus[64][4], ncores;
static pid_t child;
static const char *marks[] = {"Verification", "Solution Validates", "Failed Validation",
  "HPCG result is", "INVALID", "Result=FAILED", "search_likelihood", "Time in seconds",
  "Mop/s total", "Triad:", "S13_", 0};

static void fail (const char *what) { fprintf (stderr, "density_launch: %s\n", what); exit (2); }

static void topology (void)
{
  cpu_set_t granted;
  int ids[64], counts[64] = {0}, cpu, i;
  const char *fake = getenv ("S13_FAKE_CORES");	/* Host test only.  */
  if (fake)
    for (ncores = atoi (fake), i = 0; i < 4 * ncores; i++)
      cpus[i / 4][i % 4] = i + 1, counts[i / 4] = 4;
  else if (sched_getaffinity (0, sizeof granted, &granted)) fail ("no affinity");
  for (cpu = 0; !fake && cpu < CPU_SETSIZE; cpu++)
    {
      char path[128];
      int id;
      FILE *f;
      if (!CPU_ISSET (cpu, &granted)) continue;
      snprintf (path, sizeof path, "/sys/devices/system/cpu/cpu%d/topology/core_id", cpu);
      f = fopen (path, "r");
      if (!f || fscanf (f, "%d", &id) != 1) fail ("cannot read core_id");
      fclose (f);
      for (i = 0; i < ncores && ids[i] != id; i++);
      if (i == 64 || counts[i] == 4) fail ("unexpected topology");
      if (i == ncores) ids[ncores++] = id;
      cpus[i][counts[i]++] = cpu;
    }
  for (i = 0; i < ncores; i++)
    if (counts[i] != 4) fail ("a granted core has fewer than four CPUs");
  if (!ncores) fail ("no cores");
  printf ("S13_META {\"cores\":%d,\"first_cpu\":%d,\"last_cpu\":%d}\n", ncores,
	  cpus[0][0], cpus[ncores - 1][3]);
}

/* Set the OpenMP environment of one configuration; return its thread count.  */
static int configure (const char *config, const char *table)
{
  static char places[8192], number[32];
  int k = config[1] - '0', core, j, used = 0, mixed = !strcmp (config, "mixed");
  char kind = mixed ? 's' : config[0];
  unsetenv ("OMP_PLACES"); unsetenv ("OMP_PROC_BIND"); unsetenv ("OMP_NUM_THREADS");
  unsetenv ("GOMP_CPU_AFFINITY"); unsetenv ("S13_REGION_THREADS");
  unsetenv ("GOMP_KNC_THREADS_PER_CORE");
  setenv ("OMP_DYNAMIC", "FALSE", 1);
  setenv ("LD_LIBRARY_PATH", ".", 1);
  if (!strcmp (config, "d0")) return 4 * ncores;
  if (!strcmp (config, "t0")) { setenv ("OMP_PLACES", "threads", 1); return 4 * ncores; }
  if (strchr ("kn", kind) && k >= 1 && k <= 4 && !config[2])
    {
      snprintf (number, sizeof number, "%d", kind == 'k' ? k : k * ncores);
      setenv (kind == 'k' ? "GOMP_KNC_THREADS_PER_CORE" : "OMP_NUM_THREADS", number, 1);
      if (kind == 'n') setenv ("GOMP_KNC_THREADS_PER_CORE", "1", 1);
      return k * ncores;
    }
  if (mixed) k = 4;
  if (!strchr ("spc", kind) || k < 1 || k > 4 || (!mixed && config[2])) fail ("unknown configuration");
  for (core = 0; core < ncores; core++)
    for (j = 0; j < (kind == 'p' ? k : 4); j++)
      {
	const char *open = kind != 's' ? "{" : j == 0 ? "{" : "";
	const char *close = kind != 's' || j == 3 ? "}" : "";
	const char *comma = used ? "," : "";
	used += snprintf (places + used, sizeof places - used, "%s%s%d%s", comma, open,
			  cpus[core][j], close);
      }
  snprintf (number, sizeof number, "%d", k * ncores);
  setenv ("OMP_PLACES", places, 1);
  setenv ("OMP_PROC_BIND", kind == 's' ? "spread" : "close", 1);
  setenv ("OMP_NUM_THREADS", number, 1);
  if (mixed)
    {
      snprintf (number, sizeof number, "%d", ncores);
      setenv ("S13_CORES", number, 1);
      setenv ("S13_REGION_THREADS", table, 1);
    }
  return k * ncores;
}

static void relay (const char *path)
{
  FILE *f = fopen (path, "r");
  char line[1024];
  int i, shown = 0;
  if (!f) return;
  while (fgets (line, sizeof line, f) && shown < 600)
    for (i = 0; marks[i]; i++)
      if (strstr (line, marks[i]))
	{
	  line[strcspn (line, "\r\n")] = 0;
	  puts (line);
	  shown++;
	  break;
	}
  fclose (f);
}

/* HPCG writes its result into new files in the working folder.  */
static void reports (int show)
{
  static const char *patterns[] = {"HPCG-Benchmark*", "hpcg*.txt"};
  glob_t found;
  size_t i, p;
  for (p = 0; p < 2; p++)
    {
      if (glob (patterns[p], 0, 0, &found) == 0)
	for (i = 0; i < found.gl_pathc; i++)
	  {
	    if (show) relay (found.gl_pathv[i]);
	    unlink (found.gl_pathv[i]);
	  }
      globfree (&found);
    }
}

static void on_alarm (int sig) { (void) sig; if (child > 0) kill (-child, SIGKILL); }

static void run (const char *binary, const char *program, const char *config, int rep,
		 int limit, const char *table)
{
  struct timespec t0, t1;
  int status, threads = configure (config, table);
  reports (0);
  unlink ("s13_regions.out");
  printf ("S13_BEGIN {\"program\":\"%s\",\"config\":\"%s\",\"rep\":%d,\"threads\":%d,"
	  "\"cores\":%d}\n", program, config, rep, threads, ncores);
  fflush (stdout);
  clock_gettime (CLOCK_MONOTONIC, &t0);
  child = fork ();
  if (child < 0) fail ("fork");
  if (!child)
    {
      setpgid (0, 0);
      if (!freopen ("run.out", "w", stdout) || !freopen ("run.err", "w", stderr)) _exit (126);
      execl (binary, binary, (char *) 0);
      _exit (127);
    }
  alarm (limit);
  while (waitpid (child, &status, 0) < 0)
    if (errno != EINTR) fail ("waitpid");
  alarm (0);
  clock_gettime (CLOCK_MONOTONIC, &t1);
  relay ("run.out");
  relay ("run.err");
  reports (1);
  relay ("s13_regions.out");
  printf ("S13_RUN {\"wall_ns\":%lld,\"status\":%d}\n",
	  (t1.tv_sec - t0.tv_sec) * 1000000000LL + t1.tv_nsec - t0.tv_nsec,
	  WIFEXITED (status) ? WEXITSTATUS (status) : 128 + WTERMSIG (status));
  fflush (stdout);
}

int main (int argc, char **argv)
{
  static const char *all[] = {"s4", "s1", "s2", "s3", "p1", "p2", "p3", "p4", "c1", "c2", "c3"};
  const char *three[16];
  const char **list = all, *table = "";
  int n = 11, reps, limit, rep, i, probe;
  /* Run a program over whole core places within the granted partition. */
  if (argc >= 5 && !strcmp (argv[1], "exec-spread"))
    {
      char *end;
      long requested = strtol (argv[2], &end, 10);
      topology ();
      if (*end || requested < 1 || requested > ncores)
        fail ("core subset outside the granted partition");
      if (argv[3][0] != 's') fail ("exec-spread needs s1 through s4");
      ncores = requested;
      configure (argv[3], "");
      fflush (stdout);
      execv (argv[4], argv + 4);
      fail ("cannot exec workload");
    }
  if (argc < 4) fail ("usage: density_launch probe|sweep|list|replay REPS LIMIT [PROGRAM [...]]");
  probe = !strcmp (argv[1], "probe") || (argc > 4 && !strcmp (argv[4], "probe"));
  reps = atoi (argv[2]);
  limit = atoi (argv[3]);
  if (reps < 1 || limit < 1 || (!probe && argc < 5)) fail ("bad arguments");
  signal (SIGALRM, on_alarm);
  topology ();
  if (!strcmp (argv[1], "replay"))
    {
      if (argc != 7) fail ("replay needs REFERENCE and TABLE");
      three[0] = "s4"; three[1] = argv[5]; three[2] = "mixed";
      list = three; n = 3; table = argv[6];
    }
  else if (!strcmp (argv[1], "list"))
    {
      char *item = argc == 6 ? strtok (argv[5], ",") : 0;
      for (n = 0; item && n < 16; item = strtok (0, ","))
	three[n++] = item;
      if (!n) fail ("list needs configurations");
      list = three;
    }
  else if (strcmp (argv[1], "sweep") && strcmp (argv[1], "probe")) fail ("unknown mode");
  for (rep = 0; rep < reps; rep++)
    {
      /* Rotate the order so no configuration always follows the same one.  */
      for (i = 0; i < n; i++)
	run (probe ? "./place_probe" : "./workload", probe ? "probe" : argv[4],
	     list[(i + (n > 3 ? 3 : 1) * rep) % n], rep, limit, table);
      if (rep == 0 && list == all)
	run (probe ? "./place_probe" : "./workload", probe ? "probe" : argv[4], "d0", 0, limit, table);
    }
  return 0;
}
