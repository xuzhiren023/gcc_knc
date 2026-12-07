/* S15-09 card A/B driver: alternate two builds of one program (A = KNC -O2, B = -O2 plus one
   candidate change), ABBA order, one process at a time on the CPUs card_run grants.
   Usage: ab [-u FILE] [-k FILE] [-d] REPS A_BINARY B_BINARY [ARGS...]
   -d: also drop lines that are only a decimal number with a point (S15-70: clox benchmarks print their
   elapsed seconds that way).
   -k FILE: the program writes FILE (STREAM's arrays.bin); its content must equal the first A launch's.
   -u FILE removes FILE before every launch (MilkyWay's checkpoint, as tools/corpus_milkyway.py's
   driver does). LD_LIBRARY_PATH is "." so the staged compiler runtimes load, as tools/corpus/launch.c.
   Each run's stdout goes to out.A.N / out.B.N; stderr to err.A.N / err.B.N. Wall time is
   CLOCK_MONOTONIC from fork to exit. Exactness: every output must equal out.A.0 byte for byte
   after dropping lines that contain a timing word (see timing_line). Prints one RUN line per
   launch and a SUMMARY line with medians and B/A. Exit 1 on a failed launch or a mismatch. */
#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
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

static int drop_decimal;

/* A line holding only digits with one decimal point, like "14.1534" (S15-63's clox mask). */
static int decimal_line(const char *s)
{
  int digits = 0, points = 0;
  for (; *s && *s != '\n'; s++) {
    if (*s >= '0' && *s <= '9') digits++;
    else if (*s == '.') points++;
    else return 0;
  }
  return digits > 0 && points == 1;
}

static int timing_line(const char *s)
{
  if (drop_decimal && decimal_line(s))
    return 1;
  static const char *words[] = {"time", "Time", "TIME", "seconds", "Mop/s", "MB/s", "Rate", "GFLOP",
                                "elapsed", "clock", "duration",
                                /* S15-28: NPB prints its build flags ("FFLAGS = ..."), which differ by
                                   construction between the arms; STREAM prints a per-run timer estimate. */
                                "FLAGS", "microseconds", 0};
  /* STREAM's four result lines hold only rates and times (S15-28 rerun: still mismatched A against B). */
  static const char *starts[] = {"Copy:", "Scale:", "Add:", "Triad:", 0};
  for (int i = 0; starts[i]; i++)
    if (!strncmp(s, starts[i], strlen(starts[i])))
      return 1;
  /* Per-process records, not results (S15-09 window 2: every corpus job mismatched A against A):
     the corpus environment block (tools/corpus/environment.c prints /proc/self/maps addresses and
     smaps page counts) and MilkyWay's wall-clock "HH:MM:SS: ..." checkpoint lines. */
  if (!strncmp(s, "CORPUS_ENV", 10))
    return 1;
  /* S15-28 rerun 2: NPB's Fortran output shows the environment records without their first letter, and a
     long /proc/self/maps record wraps so that the program's own path stands on a line of its own. The two
     arms are staged as workload.A and workload.B. */
  if (strstr(s, "ORPUS_ENV") || strstr(s, "/workload."))
    return 1;
  if (strlen(s) > 9 && s[2] == ':' && s[5] == ':' && s[8] == ':')
    return 1;
  for (int i = 0; words[i]; i++)
    if (strstr(s, words[i]))
      return 1;
  return 0;
}

/* Read a file without its timing lines into a malloc'd buffer. */
static char *filtered(const char *path)
{
  FILE *f = fopen(path, "r");
  size_t cap = 1 << 16, len = 0;
  char *out = malloc(cap), *line = NULL;
  size_t n = 0;
  ssize_t got;
  if (!f || !out) return NULL;
  out[0] = 0;
  while ((got = getline(&line, &n, f)) > 0) {
    if (timing_line(line)) continue;
    while (len + got + 1 > cap) out = realloc(out, cap *= 2);
    memcpy(out + len, line, got);
    len += got;
    out[len] = 0;
  }
  free(line);
  fclose(f);
  return out;
}

static const char *remove_first;
static const char *keep_file; /* -k FILE: a result file the program writes; compared by content */

/* Content of the program's result file as one number (FNV-1a), so a 400 MB array dump need not be kept;
   the file is removed. 0 when there is no file. */
static unsigned long long file_content(const char *path)
{
  FILE *f = fopen(path, "rb");
  unsigned long long h = 1469598103934665603ULL;
  static unsigned char buf[1 << 16];
  size_t got;
  if (!f) return 0;
  while ((got = fread(buf, 1, sizeof buf, f)) > 0)
    for (size_t i = 0; i < got; i++) h = (h ^ buf[i]) * 1099511628211ULL;
  fclose(f);
  unlink(path);
  return h ? h : 1;
}

/* Show what differs, so a mismatch can be told from a line the filter should drop: up to six line pairs. */
static void show_diff(const char *path, const char *ref, const char *got)
{
  int shown = 0;
  while ((*ref || *got) && shown < 6) {
    size_t a = strcspn(ref, "\n"), b = strcspn(got, "\n");
    if (a != b || strncmp(ref, got, a)) {
      printf("DIFF %s A0: %.*s\nDIFF %s it: %.*s\n", path, (int)(a > 160 ? 160 : a), ref,
             path, (int)(b > 160 ? 160 : b), got);
      shown++;
    }
    ref += a + (ref[a] == '\n');
    got += b + (got[b] == '\n');
  }
}

static double launch(const char *bin, char tag, int rep, char **args)
{
  if (remove_first && unlink(remove_first) && errno != ENOENT) return -1;
  char out[64], err[64];
  int status;
  double start = now();
  pid_t pid = fork();
  if (pid == 0) {
    snprintf(out, sizeof out, "out.%c.%d", tag, rep);
    snprintf(err, sizeof err, "err.%c.%d", tag, rep);
    int o = open(out, O_WRONLY | O_CREAT | O_TRUNC, 0644), e = open(err, O_WRONLY | O_CREAT | O_TRUNC, 0644);
    if (o < 0 || e < 0) _exit(126);
    dup2(o, 1);
    dup2(e, 2);
    args[0] = (char *)bin;
    execv(bin, args);
    _exit(127);
  }
  if (pid < 0 || waitpid(pid, &status, 0) < 0) return -1;
  double t = now() - start;
  if (!WIFEXITED(status) || WEXITSTATUS(status) != 0) {
    printf("RUN %c %d FAILED status %d\n", tag, rep, status);
    return -1;
  }
  return t;
}

static int cmp(const void *a, const void *b)
{
  double x = *(const double *)a, y = *(const double *)b;
  return (x > y) - (x < y);
}

int main(int argc, char **argv)
{
  if (argc > 2 && !strcmp(argv[1], "-u")) {
    remove_first = argv[2];
    argv += 2;
    argc -= 2;
  }
  if (argc > 2 && !strcmp(argv[1], "-k")) {
    keep_file = argv[2];
    argv += 2;
    argc -= 2;
  }
  if (argc > 1 && !strcmp(argv[1], "-d")) {
    drop_decimal = 1;
    argv++;
    argc--;
  }
  setenv("LD_LIBRARY_PATH", ".", 1);
  if (argc < 4) {
    fprintf(stderr, "usage: ab [-u FILE] [-k FILE] [-d] REPS A B [ARGS...]\n");
    return 2;
  }
  int reps = atoi(argv[1]), bad = 0;
  char *bins[2] = {argv[2], argv[3]};
  char **args = calloc(argc, sizeof *args);
  for (int i = 4; i < argc; i++) args[i - 3] = argv[i];
  double *ta = calloc(reps, sizeof *ta), *tb = calloc(reps, sizeof *tb);
  for (int r = 0; r < reps; r++) {
    int first = (r % 2 == 0) ? 0 : 1; /* ABBA: A first on even reps */
    for (int k = 0; k < 2; k++) {
      int which = k == 0 ? first : 1 - first;
      double t = launch(bins[which], "AB"[which], r, args);
      if (t < 0) { bad = 1; continue; }
      (which ? tb : ta)[r] = t;
      printf("RUN %c %d %.6f\n", "AB"[which], r, t);
      if (keep_file) {
        static unsigned long long first_content;
        unsigned long long c = file_content(keep_file);
        if (r == 0 && which == 0) first_content = c;
        if (!c || c != first_content) {
          printf("MISMATCH %s.%c.%d%s\n", keep_file, "AB"[which], r, c ? "" : " missing");
          bad = 1;
        }
      }
      fflush(stdout);
    }
  }
  /* stdout and stderr both: MilkyWay reports its likelihood on stderr. */
  for (int s = 0; s < 2; s++) {
    const char *stream = s ? "err" : "out";
    char path[64];
    snprintf(path, sizeof path, "%s.A.0", stream);
    char *ref = filtered(path);
    if (!ref) {
      printf("MISMATCH %s unreadable\n", path);
      bad = 1;
      continue;
    }
    for (int r = 0; r < reps; r++)
      for (int w = 0; w < 2; w++) {
        snprintf(path, sizeof path, "%s.%c.%d", stream, "AB"[w], r);
        char *got = filtered(path);
        if (!got || strcmp(got, ref)) {
          printf("MISMATCH %s\n", path);
          if (got) show_diff(path, ref, got);
          bad = 1;
        }
        free(got);
      }
    free(ref);
  }
  qsort(ta, reps, sizeof *ta, cmp);
  qsort(tb, reps, sizeof *tb, cmp);
  double ma = ta[reps / 2], mb = tb[reps / 2];
  printf("SUMMARY reps %d medianA %.6f medianB %.6f B/A %.4f minA %.6f minB %.6f exact %s\n", reps, ma, mb,
         ma > 0 ? mb / ma : 0.0, ta[0], tb[0], bad ? "no" : "yes");
  return bad;
}
