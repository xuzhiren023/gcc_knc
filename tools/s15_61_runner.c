/* S15-61 card runner: run each program named in LIST serially with a per-program deadline.

   Usage: s15-61-runner SECONDS LIST
   Prints one line per program: "RESULT <name> OK|TIMEOUT|EXIT<n>|SIGNAL<n> <last stdout line>".
   A timeout is recorded, not treated as a failure; the host compares the stdout line with the oracle. */
#define _GNU_SOURCE
#include <errno.h>
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/select.h>
#include <sys/types.h>
#include <sys/wait.h>
#include <time.h>
#include <unistd.h>

static double now(void)
{
  struct timespec ts;
  clock_gettime(CLOCK_MONOTONIC, &ts);
  return ts.tv_sec + ts.tv_nsec * 1e-9;
}

static void last_line(const char *buf, size_t len, char *out, size_t cap)
{
  while (len > 0 && (buf[len - 1] == '\n' || buf[len - 1] == '\r' || buf[len - 1] == ' '))
    len--;
  size_t start = len;
  while (start > 0 && buf[start - 1] != '\n')
    start--;
  size_t n = len - start < cap - 1 ? len - start : cap - 1;
  memcpy(out, buf + start, n);
  out[n] = 0;
  for (size_t i = 0; i < n; i++)
    if (out[i] < 32 || out[i] > 126)
      out[i] = '?';
}

int main(int argc, char **argv)
{
  if (argc != 3) {
    fprintf(stderr, "usage: %s SECONDS LIST\n", argv[0]);
    return 2;
  }
  double limit = atof(argv[1]);
  FILE *list = fopen(argv[2], "r");
  if (limit <= 0 || !list) {
    fprintf(stderr, "bad arguments\n");
    return 2;
  }
  char name[256];
  int count = 0;
  while (fgets(name, sizeof name, list)) {
    name[strcspn(name, "\r\n")] = 0;
    if (!name[0])
      continue;
    int fd[2];
    if (pipe(fd) != 0)
      return 3;
    pid_t pid = fork();
    if (pid < 0)
      return 3;
    if (pid == 0) {
      setpgid(0, 0);
      dup2(fd[1], 1);
      close(fd[0]);
      close(fd[1]);
      char path[300];
      snprintf(path, sizeof path, "./%s", name);
      execl(path, path, (char *)0);
      _exit(127);
    }
    setpgid(pid, pid);
    close(fd[1]);
    static char buf[1 << 16];
    size_t len = 0;
    int status = 0, done = 0, timed_out = 0;
    double deadline = now() + limit;
    while (!done) {
      fd_set rd;
      FD_ZERO(&rd);
      FD_SET(fd[0], &rd);
      struct timeval tv = {0, 50000};
      if (select(fd[0] + 1, &rd, 0, 0, &tv) > 0) {
        char tmp[4096];
        ssize_t r = read(fd[0], tmp, sizeof tmp);
        if (r > 0) {
          /* keep the tail of stdout only */
          if (len + r > sizeof buf) {
            size_t keep = sizeof buf / 2;
            memmove(buf, buf + len - keep, keep);
            len = keep;
          }
          memcpy(buf + len, tmp, r);
          len += r;
        }
      }
      if (waitpid(pid, &status, WNOHANG) == pid)
        done = 1;
      else if (now() > deadline) {
        kill(-pid, SIGKILL);
        waitpid(pid, &status, 0);
        timed_out = done = 1;
      }
    }
    /* drain what is left */
    for (;;) {
      char tmp[4096];
      ssize_t r = read(fd[0], tmp, sizeof tmp);
      if (r <= 0 || len + r > sizeof buf)
        break;
      memcpy(buf + len, tmp, r);
      len += r;
    }
    close(fd[0]);
    char line[200];
    last_line(buf, len, line, sizeof line);
    if (timed_out)
      printf("RESULT %s TIMEOUT\n", name);
    else if (WIFSIGNALED(status))
      printf("RESULT %s SIGNAL%d %s\n", name, WTERMSIG(status), line);
    else if (WEXITSTATUS(status) != 0)
      printf("RESULT %s EXIT%d %s\n", name, WEXITSTATUS(status), line);
    else
      printf("RESULT %s OK %s\n", name, line);
    fflush(stdout);
    count++;
  }
  printf("DONE %d\n", count);
  return 0;
}
