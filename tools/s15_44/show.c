/* S15-44 card helper: launch the A and B builds of one program in ABBA order, REPS pairs, one process at a
   time, and print each launch's own timing lines, which tools/s15_09/ab.c drops on purpose (STREAM's
   per-kernel "Copy:/Scale:/Add:/Triad:" rates, NPB's "Time in seconds"), with the launch's wall time.
   This separates time inside a program's timed region from time outside it (start-up, set-up, checks).
   Usage: show REPS A_BINARY B_BINARY. LD_LIBRARY_PATH is "." as in ab.c. Output lines:
     WALL <A|B> <rep> <seconds>
     LINE <A|B> <rep> <program line>     (only lines with a timing word, see keep())
   Exit 1 if a launch fails. */
#define _GNU_SOURCE
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/wait.h>
#include <time.h>
#include <unistd.h>

static double now(void)
{
  struct timespec t;
  clock_gettime(CLOCK_MONOTONIC, &t);
  return t.tv_sec + t.tv_nsec * 1e-9;
}

static int keep(const char *s)
{
  static const char *words[] = {"Copy:", "Scale:", "Add:", "Triad:", "Time in seconds", "Mop/s total",
                                "Verification", "VERIFICATION", "L2 Norm", "Solution", 0};
  for (int i = 0; words[i]; i++)
    if (strstr(s, words[i]))
      return 1;
  return 0;
}

static int launch(const char *bin, char tag, int rep)
{
  int fd[2];
  if (pipe(fd)) return 1;
  double start = now();
  pid_t pid = fork();
  if (pid == 0) {
    dup2(fd[1], 1);
    close(fd[0]);
    close(fd[1]);
    execl(bin, bin, (char *)0);
    _exit(127);
  }
  close(fd[1]);
  FILE *f = fdopen(fd[0], "r");
  char line[512];
  while (f && fgets(line, sizeof line, f))
    if (keep(line))
      printf("LINE %c %d %s", tag, rep, line);
  if (f) fclose(f);
  int status;
  if (pid < 0 || waitpid(pid, &status, 0) < 0) return 1;
  double t = now() - start;
  if (!WIFEXITED(status) || WEXITSTATUS(status) != 0) {
    printf("WALL %c %d FAILED status %d\n", tag, rep, status);
    return 1;
  }
  printf("WALL %c %d %.6f\n", tag, rep, t);
  fflush(stdout);
  return 0;
}

int main(int argc, char **argv)
{
  if (argc != 4) {
    fprintf(stderr, "usage: show REPS A_BINARY B_BINARY\n");
    return 2;
  }
  int reps = atoi(argv[1]), bad = 0;
  setenv("LD_LIBRARY_PATH", ".", 1);
  for (int r = 0; r < reps; r++)
    for (int i = 0; i < 2; i++) {
      int b = (r % 2) ? !i : i; /* A B, then B A */
      bad |= launch(argv[2 + b], "AB"[b], r);
    }
  return bad;
}
