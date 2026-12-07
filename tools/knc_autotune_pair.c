/* knc-autotune pair driver (S15-49): run two builds or settings of one program in ABBA order, one
   process at a time, on the card, and check that their outputs are identical.

   Usage: pair [-a NAME=VALUE]... [-b NAME=VALUE]... [-i REGEX]... [-k FILE]... [-u FILE]... [-w N]
               PAIRS A_BINARY B_BINARY [ARGS...]
     -a, -b   environment for the A or B launches only (GOMP_KNC_THREADS_PER_CORE=2)
     -i       drop stdout and stderr lines that match the extended REGEX before comparing (timings)
     -k       a file the program writes; its bytes must equal those of the first A launch
     -u       remove FILE before every launch (a checkpoint the program would resume from)
     -w       first launch each arm N times, untimed and unchecked (first-launch effects); default 0
     -t       tests only: a launch's time is the number the program wrote to FILE, not the clock

   Both arms run with the same argv[0] ("./program") and with LD_LIBRARY_PATH="." first, so runtimes
   staged beside the binaries load. Wall time is CLOCK_MONOTONIC from fork to exit. Pair p runs A then B
   when p is even and B then A when p is odd; its ratio is B's time over A's. Output lines:
     RUN <A|B> <pair> <seconds>
     PAIR <pair> <B/A>
     MISMATCH <what>             (with up to six DIFF lines)
     SUMMARY pairs N medianA S medianB S ratio R spread S exact yes|no failed none|A|B
   spread is half the range of the pair ratios. Exit 0 when every launch exited 0 (a mismatch is
   reported by "exact no", not by the exit status), 3 when an A launch failed, 4 when a B launch failed,
   2 on a usage or file error. */
#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <regex.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/wait.h>
#include <time.h>
#include <unistd.h>

#define MAXOPT 32

static char *env_a[MAXOPT], *env_b[MAXOPT], *keep[MAXOPT], *unlink_first[MAXOPT];
static regex_t ignore[MAXOPT];
static int n_env_a, n_env_b, n_keep, n_unlink, n_ignore, warmup;
static const char *time_file;

static double now(void)
{
  struct timespec t;
  clock_gettime(CLOCK_MONOTONIC, &t);
  return t.tv_sec + t.tv_nsec * 1e-9;
}

static int ignored(const char *line)
{
  for (int i = 0; i < n_ignore; i++)
    if (!regexec(&ignore[i], line, 0, NULL, 0))
      return 1;
  return 0;
}

/* The whole file, without ignored lines when FILTER is set; NULL if unreadable. *LEN gets the size. */
static char *slurp(const char *path, int filter, size_t *len)
{
  FILE *f = fopen(path, "rb");
  size_t cap = 1 << 16, used = 0, n = 0;
  char *out, *line = NULL;
  ssize_t got;
  if (!f)
    return NULL;
  out = malloc(cap);
  while ((got = getline(&line, &n, f)) > 0) {
    if (filter && ignored(line))
      continue;
    while (used + got + 1 > cap)
      out = realloc(out, cap *= 2);
    memcpy(out + used, line, got);
    used += got;
  }
  out[used] = 0;
  free(line);
  fclose(f);
  *len = used;
  return out;
}

static void show_diff(const char *what, const char *ref, const char *got)
{
  int shown = 0;
  while ((*ref || *got) && shown < 6) {
    size_t a = strcspn(ref, "\n"), b = strcspn(got, "\n");
    if (a != b || strncmp(ref, got, a)) {
      printf("DIFF %s ref: %.*s\nDIFF %s got: %.*s\n", what, (int)(a > 160 ? 160 : a), ref, what,
             (int)(b > 160 ? 160 : b), got);
      shown++;
    }
    ref += a + (ref[a] == '\n');
    got += b + (got[b] == '\n');
  }
}

/* Compare a file with its reference; 1 if equal. */
static int same(const char *what, const char *ref_path, const char *path, int filter)
{
  size_t la, lb;
  char *ref = slurp(ref_path, filter, &la), *got = slurp(path, filter, &lb);
  int ok = ref && got && la == lb && !memcmp(ref, got, la);
  if (!ok) {
    printf("MISMATCH %s%s\n", what, got ? "" : " missing");
    if (ref && got && filter)
      show_diff(what, ref, got);
  }
  free(ref);
  free(got);
  return ok;
}

static double launch(const char *bin, char arm, int pair, char **argv)
{
  char out[64], err[64];
  int status;
  for (int i = 0; i < n_unlink; i++)
    if (unlink(unlink_first[i]) && errno != ENOENT)
      return -1;
  snprintf(out, sizeof out, "pair-out.%c.%d", arm, pair);
  snprintf(err, sizeof err, "pair-err.%c.%d", arm, pair);
  double start = now();
  pid_t pid = fork();
  if (pid == 0) {
    int o = open(out, O_WRONLY | O_CREAT | O_TRUNC, 0644), e = open(err, O_WRONLY | O_CREAT | O_TRUNC, 0644);
    if (o < 0 || e < 0)
      _exit(126);
    dup2(o, 1);
    dup2(e, 2);
    char **env = arm == 'A' ? env_a : env_b;
    for (int i = 0, n = arm == 'A' ? n_env_a : n_env_b; i < n; i++)
      putenv(env[i]);
    execv(bin, argv);
    _exit(127);
  }
  if (pid < 0 || waitpid(pid, &status, 0) < 0)
    return -1;
  double t = now() - start;
  if (!WIFEXITED(status) || WEXITSTATUS(status) != 0) {
    printf("RUN %c %d FAILED status %d\n", arm, pair, status);
    return -1;
  }
  if (time_file) {
    FILE *f = fopen(time_file, "r");
    if (!f || fscanf(f, "%lf", &t) != 1)
      t = -1;
    if (f)
      fclose(f);
    unlink(time_file);
  }
  return t;
}

/* After a launch: compare its outputs and kept files with the first A launch's. */
static int check(char arm, int pair)
{
  char path[96], ref[96];
  int ok = 1;
  for (int s = 0; s < 2; s++) {
    const char *stream = s ? "err" : "out";
    snprintf(ref, sizeof ref, "pair-%s.A.0", stream);
    snprintf(path, sizeof path, "pair-%s.%c.%d", stream, arm, pair);
    if (strcmp(ref, path))
      ok &= same(path, ref, path, 1);
  }
  for (int i = 0; i < n_keep; i++) {
    snprintf(ref, sizeof ref, "pair-keep.%d", i);
    if (arm == 'A' && pair == 0) {
      if (rename(keep[i], ref)) {
        printf("MISMATCH %s missing after A 0\n", keep[i]);
        ok = 0;
      }
      continue;
    }
    snprintf(path, sizeof path, "%s %c %d", keep[i], arm, pair);
    ok &= same(path, ref, keep[i], 0);
    unlink(keep[i]);
  }
  return ok;
}

static int cmp(const void *a, const void *b)
{
  double x = *(const double *)a, y = *(const double *)b;
  return (x > y) - (x < y);
}

static double median(double *v, int n)
{
  qsort(v, n, sizeof *v, cmp);
  return n % 2 ? v[n / 2] : (v[n / 2 - 1] + v[n / 2]) / 2;
}

int main(int argc, char **argv)
{
  int c;
  while ((c = getopt(argc, argv, "+a:b:i:k:t:u:w:")) != -1) {
    int full = (c == 'a' && n_env_a == MAXOPT) || (c == 'b' && n_env_b == MAXOPT) ||
               (c == 'i' && n_ignore == MAXOPT) || (c == 'k' && n_keep == MAXOPT) || (c == 'u' && n_unlink == MAXOPT);
    if (full) {
      fprintf(stderr, "pair: more than %d -%c options\n", MAXOPT, c);
      return 2;
    }
    switch (c) {
    case 'a': env_a[n_env_a++] = optarg; break;
    case 'b': env_b[n_env_b++] = optarg; break;
    case 'k': keep[n_keep++] = optarg; break;
    case 'u': unlink_first[n_unlink++] = optarg; break;
    case 'w': warmup = atoi(optarg); break;
    case 't': time_file = optarg; break;
    case 'i':
      if (regcomp(&ignore[n_ignore++], optarg, REG_EXTENDED | REG_NOSUB)) {
        fprintf(stderr, "pair: bad regular expression: %s\n", optarg);
        return 2;
      }
      break;
    default:
      return 2;
    }
  }
  if (argc - optind < 3 || atoi(argv[optind]) < 1) {
    fprintf(stderr, "usage: pair [-a N=V] [-b N=V] [-i RE] [-k FILE] [-u FILE] PAIRS A B [ARGS...]\n");
    return 2;
  }
  int pairs = atoi(argv[optind]), exact = 1;
  char *bins[2] = {argv[optind + 1], argv[optind + 2]};
  char **args = calloc(argc, sizeof *args);
  args[0] = "./program";
  for (int i = optind + 3; i < argc; i++)
    args[i - optind - 2] = argv[i];
  const char *lib = getenv("LD_LIBRARY_PATH");
  char *path = malloc(strlen(lib ? lib : "") + 3);
  sprintf(path, lib && *lib ? ".:%s" : ".", lib);
  setenv("LD_LIBRARY_PATH", path, 1);
  for (int w = 0; w < warmup; w++)
    for (int which = 0; which < 2; which++)
      if (launch(bins[which], "AB"[which], 9000 + w, args) < 0) {
        printf("SUMMARY pairs %d failed %c exact no\n", pairs, "AB"[which]);
        return which ? 4 : 3;
      }
  double *ta = calloc(pairs, sizeof *ta), *tb = calloc(pairs, sizeof *tb), *ratio = calloc(pairs, sizeof *ratio);
  for (int p = 0; p < pairs; p++) {
    for (int k = 0; k < 2; k++) {
      int which = (p % 2) ^ k;
      char arm = "AB"[which];
      double t = launch(bins[which], arm, p, args);
      if (t < 0) {
        printf("SUMMARY pairs %d failed %c exact no\n", pairs, arm);
        return which ? 4 : 3;
      }
      (which ? tb : ta)[p] = t;
      printf("RUN %c %d %.6f\n", arm, p, t);
      exact &= check(arm, p);
      fflush(stdout);
    }
    ratio[p] = tb[p] / ta[p];
    printf("PAIR %d %.6f\n", p, ratio[p]);
  }
  double ma = median(ta, pairs), mb = median(tb, pairs), mr = median(ratio, pairs);
  printf("SUMMARY pairs %d medianA %.6f medianB %.6f ratio %.6f spread %.6f exact %s failed none\n", pairs, ma,
         mb, mr, (ratio[pairs - 1] - ratio[0]) / 2, exact ? "yes" : "no");
  return 0;
}
