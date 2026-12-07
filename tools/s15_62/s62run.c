/* S15-62 card launcher (project code). Runs one program once, serially, and reports its exit status, wall time
   (CLOCK_MONOTONIC from fork to wait, so it includes process start-up) and a 64-bit FNV-1a value of its stdout
   (an identity check between repeated runs, not a content record).
   Usage: s62run TIMEOUT_S STDIN|- OUT ERR PROGRAM [ARGS...]   (ERR equal to OUT: both streams into one file)
   Prints: S62R exit=N signal=S ns=T fnv=HEX bytes=B */
#include <fcntl.h>
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/wait.h>
#include <time.h>
#include <unistd.h>

static long long now_ns(void)
{
  struct timespec ts;
  clock_gettime(CLOCK_MONOTONIC, &ts);
  return (long long) ts.tv_sec * 1000000000LL + ts.tv_nsec;
}

int main(int argc, char **argv)
{
  if (argc < 6) {
    fprintf(stderr, "usage: s62run TIMEOUT STDIN OUT ERR PROGRAM [ARGS...]\n");
    return 2;
  }
  int timeout = atoi(argv[1]);
  long long t0 = now_ns();
  pid_t pid = fork();
  if (pid < 0)
    return 2;
  if (pid == 0) {
    int in = argv[2][0] == '-' && argv[2][1] == 0 ? open("/dev/null", O_RDONLY) : open(argv[2], O_RDONLY);
    int out = open(argv[3], O_WRONLY | O_CREAT | O_TRUNC, 0644);
    int err = strcmp(argv[3], argv[4]) == 0 ? out : open(argv[4], O_WRONLY | O_CREAT | O_TRUNC, 0644);
    if (in < 0 || out < 0 || err < 0)
      _exit(127);
    dup2(in, 0);
    dup2(out, 1);
    dup2(err, 2);
    alarm(timeout);
    execv(argv[5], argv + 5);
    _exit(127);
  }
  int status = 0;
  waitpid(pid, &status, 0);
  long long t1 = now_ns();
  unsigned long long h = 1469598103934665603ULL, bytes = 0;
  FILE *f = fopen(argv[3], "rb");
  if (f) {
    int c;
    while ((c = getc(f)) != EOF) {
      h = (h ^ (unsigned char) c) * 1099511628211ULL;
      bytes++;
    }
    fclose(f);
  }
  printf("S62R exit=%d signal=%d ns=%lld fnv=%016llx bytes=%llu\n", WIFEXITED(status) ? WEXITSTATUS(status) : -1,
         WIFSIGNALED(status) ? WTERMSIG(status) : 0, t1 - t0, h, bytes);
  return 0;
}
