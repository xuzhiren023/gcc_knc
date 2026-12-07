/* S15-26 card harness: run 1 or 4 copies of a serial program on the
   hardware threads of ONE core and time them from a common start to the last
   exit.  One copy on a core shows what a scheduler hides when nothing else
   shares the core; four copies (one per sibling) show the same code at 4
   threads per core.  Never starts a remote job: card_run grants the affinity.

   usage: quad COPIES ROUNDS ARM...
   The job directory holds workload-ARM for every arm, the shared runtimes
   and, for HPCG, hpcg.dat.  Each round runs every arm once, starting one arm
   later than the round before (rotation), so no arm always runs first.
   Copy k runs in run<k> with stdout and stderr in run<k>/out, printed
   afterwards between QUAD_OUT markers so the program's own verification
   lines reach the capture.  */
#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <sched.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <sys/types.h>
#include <sys/wait.h>
#include <time.h>
#include <unistd.h>

static int topology (int cpu, const char *field)
{
  char path[160];
  int value;
  FILE *f;
  snprintf (path, sizeof path, "/sys/devices/system/cpu/cpu%d/topology/%s", cpu, field);
  f = fopen (path, "r");
  if (!f || fscanf (f, "%d", &value) != 1)
    {
      fprintf (stderr, "Cannot read topology for CPU %d\n", cpu);
      exit (2);
    }
  fclose (f);
  return value;
}

static double now (void)
{
  struct timespec t;
  clock_gettime (CLOCK_MONOTONIC, &t);
  return t.tv_sec + t.tv_nsec * 1e-9;
}

static int cpus[4];

/* Run COPIES copies of workload-ARM; return nonzero if any copy failed.  */
static int run_arm (const char *arm, int copies, int round)
{
  int start[2], k, failed = 0;
  pid_t child[4];
  double t0, done[4], worst = 0, sum = 0;
  char path[512];

  if (system ("rm -rf run0 run1 run2 run3") || pipe (start))
    return 2;
  for (k = 0; k < copies; ++k)
    {
      snprintf (path, sizeof path, "run%d", k);
      mkdir (path, 0755);
      child[k] = fork ();
      if (child[k] < 0)
        return 2;
      if (!child[k])
        {
          cpu_set_t one;
          char byte;
          int out;
          CPU_ZERO (&one);
          CPU_SET (cpus[k], &one);
          if (sched_setaffinity (0, sizeof one, &one) || chdir (path))
            _exit (126);
          if (!access ("../hpcg.dat", R_OK)
              && system ("cp ../hpcg.dat hpcg.dat"))
            _exit (126);
          out = open ("out", O_WRONLY | O_CREAT | O_TRUNC, 0644);
          if (out < 0 || dup2 (out, 1) < 0 || dup2 (out, 2) < 0)
            _exit (126);
          setenv ("LD_LIBRARY_PATH", "..", 1);
          setenv ("OMP_NUM_THREADS", "1", 1);
          close (start[1]);
          /* Every copy waits here, already pinned, for the common start.  */
          if (read (start[0], &byte, 1) != 0)
            _exit (126);
          snprintf (path, sizeof path, "../workload-%s", arm);
          execl (path, "workload", (char *) 0);
          _exit (127);
        }
    }
  close (start[0]);
  sleep (1);
  t0 = now ();
  close (start[1]);
  for (k = 0; k < copies; ++k)
    {
      int status, which;
      pid_t pid;
      do
        pid = wait (&status);
      while (pid < 0 && errno == EINTR);
      for (which = 0; which < copies && child[which] != pid; ++which)
        ;
      if (pid < 0 || which == copies)
        return 2;
      done[which] = now () - t0;
      if (!WIFEXITED (status) || WEXITSTATUS (status))
        {
          failed = 1;
          printf ("QUAD_FAIL arm=%s round=%d copy=%d status=%d\n", arm, round,
                  which, status);
        }
    }
  for (k = 0; k < copies; ++k)
    {
      sum += done[k];
      if (done[k] > worst)
        worst = done[k];
    }
  /* The compared figure is "last": common start to the last copy's exit.  */
  printf ("QUAD_TIME arm=%s round=%d copies=%d last=%.6f mean=%.6f\n", arm,
          round, copies, worst, sum / copies);
  for (k = 0; k < copies; ++k)
    {
      FILE *f;
      int c;
      snprintf (path, sizeof path, "run%d/out", k);
      printf ("QUAD_OUT_BEGIN arm=%s round=%d copy=%d\n", arm, round, k);
      f = fopen (path, "r");
      if (f)
        {
          while ((c = getc (f)) != EOF)
            putchar (c);
          fclose (f);
        }
      fflush (stdout);
      /* HPCG writes its summary to a file in the run directory.  */
      snprintf (path, sizeof path,
                "for f in run%d/HPCG-Benchmark*.txt; do [ -f $f ] && cat $f;"
                " done; true", k);
      if (system (path))
        failed = 1;
      printf ("\nQUAD_OUT_END arm=%s round=%d copy=%d\n", arm, round, k);
    }
  fflush (stdout);
  return failed;
}

int main (int argc, char **argv)
{
  cpu_set_t granted;
  int n = 0, copies, rounds, core = -1, cpu, round, a, failed = 0;
  int arms = argc - 3;

  if (argc < 4 || ((copies = atoi (argv[1])) != 1 && copies != 4)
      || (rounds = atoi (argv[2])) < 1
      || sched_getaffinity (0, sizeof granted, &granted))
    {
      fprintf (stderr, "usage: quad 1|4 ROUNDS ARM...\n");
      return 2;
    }
  /* The first granted core that has all four of its threads.  */
  for (cpu = 0; cpu < CPU_SETSIZE && n < 4; ++cpu)
    {
      int id, other, have = 0;
      if (!CPU_ISSET (cpu, &granted))
        continue;
      id = topology (cpu, "core_id");
      for (other = 0; other < CPU_SETSIZE; ++other)
        if (CPU_ISSET (other, &granted) && topology (other, "core_id") == id)
          have++;
      if (have != 4)
        continue;
      core = id;
      for (other = 0; other < CPU_SETSIZE && n < 4; ++other)
        if (CPU_ISSET (other, &granted) && topology (other, "core_id") == id)
          cpus[n++] = other;
    }
  if (n != 4)
    {
      fprintf (stderr, "quad: no granted core with four threads\n");
      return 2;
    }
  printf ("QUAD_META copies=%d rounds=%d core=%d cpus=%d,%d,%d,%d\n", copies,
          rounds, core, cpus[0], cpus[1], cpus[2], cpus[3]);
  for (round = 0; round < rounds; ++round)
    for (a = 0; a < arms; ++a)
      if (run_arm (argv[3 + (a + round) % arms], copies, round))
        failed = 1;
  printf ("QUAD_DONE %s\n", failed ? "FAILED" : "ok");
  return failed;
}
