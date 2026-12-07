/* S15-63 card helper (project code, built with GCC 5.1.1 -O2): time one launch, compare outputs, hash output.
     s15tool run TIMEOUT STDIN OUT ERR PROG [ARGS...]   launch-to-exit on CLOCK_MONOTONIC_RAW; STDIN may be "-";
                                                       after TIMEOUT seconds the child's process group is killed
     s15tool cmp text|bin ABSTOL RELTOL A B     numeric-tolerant comparison (text tokens, or s15 array dumps)
   Output lines start with "S15" so the host collector can find them in the job's stdout. */
#define _GNU_SOURCE
#include <ctype.h>
#include <errno.h>
#include <fcntl.h>
#include <math.h>
#include <regex.h>
#include <sched.h>
#include <signal.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/resource.h>
#include <sys/wait.h>
#include <time.h>
#include <unistd.h>

static pid_t child;
static volatile sig_atomic_t timed_out;

static void on_alarm(int sig)
{
  (void)sig;
  timed_out = 1;
  if (child > 0) kill(-child, SIGKILL);
}

static int tasks(const char *path)
{
  char status[4096];
  int fd = open(path, O_RDONLY);
  if (fd < 0) return 0;
  ssize_t n = read(fd, status, sizeof status - 1);
  close(fd);
  if (n <= 0) return 0;
  status[n] = 0;
  const char *field = strstr(status, "\nThreads:");
  return field ? atoi(field + sizeof "\nThreads:" - 1) : 0;
}

static int run(int argc, char **argv, int panel)
{
  struct timespec t0, t1;
  struct rusage usage;
  sigset_t done;
  int status, rc, one = 0, peak = 0;
  char proc[64];
  if (argc < 7 + panel) return 2;
  if (panel) {
    one = peak = !strcmp(argv[2], "1");
    ++argv;
    sigemptyset(&done);
    sigaddset(&done, SIGCHLD);
    if (sigprocmask(SIG_BLOCK, &done, NULL)) return 2;
  }
  signal(SIGALRM, on_alarm);
  clock_gettime(CLOCK_MONOTONIC_RAW, &t0);
  child = fork();
  if (child < 0) return 2;
  if (child == 0) {
    int in = strcmp(argv[3], "-") ? open(argv[3], O_RDONLY) : open("/dev/null", O_RDONLY);
    int out = open(argv[4], O_WRONLY | O_CREAT | O_TRUNC, 0644);
    int err = open(argv[5], O_WRONLY | O_CREAT | O_TRUNC, 0644);
    setpgid(0, 0);
    if (panel) {
      struct rlimit memory;
      if (sigprocmask(SIG_UNBLOCK, &done, NULL) || getrlimit(RLIMIT_AS, &memory)) _exit(126);
      if (memory.rlim_cur > (6ULL << 30)) {
        memory.rlim_cur = 6ULL << 30;
        if (setrlimit(RLIMIT_AS, &memory)) _exit(126);
      }
    }
    if (one) {
      cpu_set_t allowed;
      int cpu;
      if (sched_getaffinity(0, sizeof allowed, &allowed)) _exit(126);
      for (cpu = 0; cpu < CPU_SETSIZE && !CPU_ISSET(cpu, &allowed); ++cpu) {}
      if (cpu == CPU_SETSIZE) _exit(126);
      CPU_ZERO(&allowed);
      CPU_SET(cpu, &allowed);
      if (sched_setaffinity(0, sizeof allowed, &allowed)) _exit(126);
    }
    if (in < 0 || out < 0 || err < 0) _exit(126);
    dup2(in, 0); dup2(out, 1); dup2(err, 2);
    execv(argv[6], argv + 6);
    _exit(127);
  }
  setpgid(child, child);
  if (panel && !one) snprintf(proc, sizeof proc, "/proc/%d/status", (int)child);
  alarm((unsigned)atoi(argv[2]));
  while ((rc = wait4(child, &status, panel && !one ? WNOHANG : 0, &usage)) <= 0) {
    if (rc < 0 && errno != EINTR) return 2;
    if (rc == 0) {
      const struct timespec interval = {0, 5000000};
      int n = tasks(proc);
      if (n > peak) peak = n;
      sigtimedwait(&done, NULL, &interval);
    }
  }
  clock_gettime(CLOCK_MONOTONIC_RAW, &t1);
  alarm(0);
  if (panel) {
    printf("wall_seconds=%.9f cpu_seconds=%.6f peak_memory_kib=%ld workers=%d exit=%d timeout=%d\n",
           (t1.tv_sec-t0.tv_sec) + (t1.tv_nsec-t0.tv_nsec)*1e-9,
           usage.ru_utime.tv_sec + usage.ru_stime.tv_sec +
           (usage.ru_utime.tv_usec + usage.ru_stime.tv_usec)*1e-6, usage.ru_maxrss,
           peak, WIFEXITED(status) ? WEXITSTATUS(status) : 128+WTERMSIG(status), (int)timed_out);
    return 0;
  }
  printf("S15T ns=%lld %s=%d timeout=%d\n",
         (long long)(t1.tv_sec - t0.tv_sec) * 1000000000LL + (t1.tv_nsec - t0.tv_nsec),
         WIFEXITED(status) ? "exit" : "signal", WIFEXITED(status) ? WEXITSTATUS(status) : WTERMSIG(status),
         (int)timed_out);
  return 0; /* the status line is the result; the driver reads it from the output */
}

static char *slurp(const char *path, size_t *size)
{
  FILE *f = fopen(path, "rb");
  char *data = NULL;
  size_t cap = 0, n = 0, got;
  if (!f) return NULL;
  do {
    if (n + 65536 + 1 > cap) {
      cap = 2 * cap + 65536 + 1;
      data = realloc(data, cap);
      if (!data) exit(2);
    }
    got = fread(data + n, 1, 65536, f);
    n += got;
  } while (got);
  fclose(f);
  data[n] = 0;
  *size = n;
  return data;
}

static int close_enough(double a, double b, double abstol, double reltol)
{
  double diff;
  if (isnan(a) || isnan(b)) return isnan(a) && isnan(b);
  if (a == b) return 1;
  diff = fabs(a - b);
  if (diff <= abstol) return 1;
  return diff <= reltol * fmax(fabs(a), fabs(b));
}

/* Tokens separated by white space; a token that parses completely as a number compares with tolerance. */
static int cmp_text(const char *pa, const char *pb, double abstol, double reltol)
{
  size_t na, nb;
  char *a = slurp(pa, &na), *b = slurp(pb, &nb), *sa, *sb, *ta, *tb;
  long tokens = 0, inexact = 0;
  double worst = 0, worst_abs = 0;
  if (!a || !b) { printf("S15C fail missing\n"); return 1; }
  ta = strtok_r(a, " \t\r\n", &sa);
  tb = strtok_r(b, " \t\r\n", &sb);
  while (ta && tb) {
    char *ea, *eb;
    double x = strtod(ta, &ea), y = strtod(tb, &eb);
    ++tokens;
    if (*ea == 0 && *eb == 0 && ea != ta && eb != tb) {
      if (x != y) {
        double rel = fabs(x - y) / fmax(fmax(fabs(x), fabs(y)), 1e-300);
        ++inexact;
        if (rel > worst) worst = rel;
        if (fabs(x - y) > worst_abs) worst_abs = fabs(x - y);
        if (!close_enough(x, y, abstol, reltol)) {
          printf("S15C fail token=%ld a=%s b=%s\n", tokens, ta, tb);
          return 1;
        }
      }
    } else if (strcmp(ta, tb)) {
      printf("S15C fail token=%ld a=%.40s b=%.40s\n", tokens, ta, tb);
      return 1;
    }
    ta = strtok_r(NULL, " \t\r\n", &sa);
    tb = strtok_r(NULL, " \t\r\n", &sb);
  }
  if (ta || tb) { printf("S15C fail length tokens=%ld\n", tokens); return 1; }
  printf("S15C pass tokens=%ld inexact=%ld worst_rel=%.3g worst_abs=%.3g\n", tokens, inexact, worst, worst_abs);
  return 0;
}

/* Array dumps written by s15_polybench.c: 80-byte name, uint64 count, count doubles; repeated. */
static int cmp_bin(const char *pa, const char *pb, double abstol, double reltol)
{
  size_t na, nb, off = 0;
  char *a = slurp(pa, &na), *b = slurp(pb, &nb);
  long values = 0, inexact = 0;
  double worst = 0, worst_abs = 0;
  if (!a || !b || na != nb || na == 0) { printf("S15C fail size %zu %zu\n", a ? na : 0, b ? nb : 0); return 1; }
  if (memcmp(a, b, na) == 0) { printf("S15C pass identical bytes=%zu\n", na); return 0; }
  while (off < na) {
    uint64_t count, i;
    if (off + 88 > na || memcmp(a + off, b + off, 88)) { printf("S15C fail header at %zu\n", off); return 1; }
    memcpy(&count, a + off + 80, 8);
    off += 88;
    if (count > (na - off) / 8) { printf("S15C fail count\n"); return 1; }
    for (i = 0; i < count; ++i, off += 8) {
      double x, y;
      memcpy(&x, a + off, 8);
      memcpy(&y, b + off, 8);
      ++values;
      if (x != y) {
        double rel = fabs(x - y) / fmax(fmax(fabs(x), fabs(y)), 1e-300);
        ++inexact;
        if (rel > worst) worst = rel;
        if (fabs(x - y) > worst_abs) worst_abs = fabs(x - y);
        if (!close_enough(x, y, abstol, reltol)) {
          printf("S15C fail array=%.80s index=%llu a=%.17g b=%.17g\n", a + off - 88 - 8 * i,
                 (unsigned long long)i, x, y);
          return 1;
        }
      }
    }
  }
  printf("S15C pass values=%ld inexact=%ld worst_rel=%.3g worst_abs=%.3g\n", values, inexact, worst, worst_abs);
  return 0;
}

/* Filter known metadata without changing the bytes or line endings of results. */
static int filter(char **argv)
{
  regex_t pattern;
  char *line = NULL;
  size_t cap = 0;
  ssize_t n;
  FILE *fp;
  if (regcomp(&pattern, argv[3], REG_EXTENDED) || !(fp = fopen(argv[4], "rb"))) return 2;
  while ((n = getline(&line, &cap, fp)) > 0) {
    char last = line[n - 1];
    if (last == '\n') line[n - 1] = 0;
    int match = regexec(&pattern, line, 0, NULL, 0) == 0;
    line[n - 1] = last;
    if (match == !strcmp(argv[2], "keep"))
      if (fwrite(line, 1, n, stdout) != (size_t)n) return 2;
  }
  return ferror(fp) || fflush(stdout) ? 2 : 0;
}

/* Measure a single executable inside a multi-command recipe, inheriting its
   input and output descriptors. The enclosing panel owns affinity and timeout. */
static int measure(char **argv)
{
  struct timespec start, end;
  struct rusage usage;
  int status;
  if (clock_gettime(CLOCK_MONOTONIC_RAW, &start)) return 2;
  pid_t pid = fork();
  if (!pid) { execv(argv[3], argv + 3); _exit(127); }
  if (pid < 0) return 2;
  while (wait4(pid, &status, 0, &usage) < 0) if (errno != EINTR) return 2;
  if (clock_gettime(CLOCK_MONOTONIC_RAW, &end)) return 2;
  if (!WIFEXITED(status)) return 128 + WTERMSIG(status);
  if (WEXITSTATUS(status)) return WEXITSTATUS(status);
  FILE *out = fopen(argv[2], "a");
  if (!out) return 2;
  fprintf(out, "TARGET %s %.9f %.6f\n", strrchr(argv[3], '/') + 1,
          end.tv_sec - start.tv_sec + (end.tv_nsec - start.tv_nsec)*1e-9,
          usage.ru_utime.tv_sec + usage.ru_stime.tv_sec +
          (usage.ru_utime.tv_usec + usage.ru_stime.tv_usec)*1e-6);
  return fclose(out) != 0;
}

int main(int argc, char **argv)
{
  setvbuf(stdout, NULL, _IOLBF, 0);
  if (argc >= 4 && !strcmp(argv[1], "measure") && strchr(argv[3], '/')) return measure(argv);
  if (argc > 1 && !strcmp(argv[1], "run")) return run(argc, argv, 0);
  if (argc > 1 && !strcmp(argv[1], "panel")) return run(argc, argv, 1);
  if (argc == 5 && !strcmp(argv[1], "filter")) return filter(argv);
  if (argc == 7 && !strcmp(argv[1], "cmp"))
    return (!strcmp(argv[2], "bin") ? cmp_bin : cmp_text)(argv[5], argv[6], atof(argv[3]), atof(argv[4]));
  fprintf(stderr, "usage: s15tool run|cmp ...\n");
  return 2;
}
