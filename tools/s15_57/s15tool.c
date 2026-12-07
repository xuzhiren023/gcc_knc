/* S15-57 card helper (project code, built with GCC 5.1.1 -O2): time one launch, compare outputs, hash output.
     s15tool run TIMEOUT STDIN OUT ERR PROG [ARGS...]   launch-to-exit on CLOCK_MONOTONIC_RAW; STDIN may be "-";
                                                       after TIMEOUT seconds the child's process group is killed
     s15tool cmp text|bin ABSTOL RELTOL A B     numeric-tolerant comparison (text tokens, or s15 array dumps)
     heartwall-tie, cfd-cell0-y, gramschmidt-pivot use the comparison rules in docs/research/s15-126.md.
     s15tool md5 FILE [EXITCODE]                md5 of FILE, with "exit N\n" appended when EXITCODE is given
   Output lines start with "S15" so the host collector can find them in the job's stdout. */
#define _GNU_SOURCE
#include <ctype.h>
#include <errno.h>
#include <fcntl.h>
#include <math.h>
#include <signal.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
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

static int run(int argc, char **argv)
{
  struct timespec t0, t1;
  int status;
  if (argc < 7) return 2;
  signal(SIGALRM, on_alarm);
  clock_gettime(CLOCK_MONOTONIC_RAW, &t0);
  child = fork();
  if (child < 0) return 2;
  if (child == 0) {
    int in = strcmp(argv[3], "-") ? open(argv[3], O_RDONLY) : open("/dev/null", O_RDONLY);
    int out = open(argv[4], O_WRONLY | O_CREAT | O_TRUNC, 0644);
    int err = open(argv[5], O_WRONLY | O_CREAT | O_TRUNC, 0644);
    setpgid(0, 0);
    if (in < 0 || out < 0 || err < 0) _exit(126);
    dup2(in, 0); dup2(out, 1); dup2(err, 2);
    execv(argv[6], argv + 6);
    _exit(127);
  }
  setpgid(child, child);
  alarm((unsigned)atoi(argv[2]));
  while (waitpid(child, &status, 0) < 0)
    if (errno != EINTR) return 2;
  clock_gettime(CLOCK_MONOTONIC_RAW, &t1);
  alarm(0);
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
  /* non-finite values compare by class before any tolerance (1.0 vs inf passed: inf <= reltol * inf) */
  if (isnan(a) || isnan(b)) return isnan(a) && isnan(b);
  if (isinf(a) || isinf(b)) return a == b;
  /* a bit-exact check sees the sign of zero */
  if (a == b) return !(abstol == 0 && reltol == 0 && signbit(a) != signbit(b));
  diff = fabs(a - b);
  if (diff <= abstol) return 1;
  return diff <= reltol * fmax(fabs(a), fabs(b));
}

enum text_comparison { TEXT, HEARTWALL_TIE, CFD_CELL0_Y };

/* Tokens separated by white space; a token that parses completely as a number compares with tolerance. */
static int cmp_text(const char *pa, const char *pb, double abstol, double reltol,
                    enum text_comparison mode)
{
  size_t na, nb;
  char *a = slurp(pa, &na), *b = slurp(pb, &nb), *sa, *sb, *ta, *tb;
  long tokens = 0, inexact = 0;
  double worst = 0;
  if (!a || !b) { printf("S15C fail missing\n"); return 1; }
  ta = strtok_r(a, " \t\r\n", &sa);
  tb = strtok_r(b, " \t\r\n", &sb);
  while (ta && tb) {
    char *ea, *eb;
    double x = strtod(ta, &ea), y = strtod(tb, &eb);
    ++tokens;
    if (*ea == 0 && *eb == 0 && ea != ta && eb != tb) {
      if (x != y || signbit(x) != signbit(y)) { /* also -0.0 vs 0.0 */
        double rel = fabs(x - y) / fmax(fmax(fabs(x), fabs(y)), 1e-300);
        ++inexact;
        if (rel > worst) worst = rel;
        int sensitive = 0;
        /* S15-126: the two frame-19 peaks for endocardial point 1. */
        if (mode == HEARTWALL_TIE && tokens == 2050)
          sensitive = fmin(x, y) == 382 && fmax(x, y) == 383;
        /* Two header counts, then cell 0's x- and y-momenta. */
        if (mode == CFD_CELL0_Y && tokens == 4)
          sensitive = fabs(x) <= 5e-8 && fabs(y) <= 5e-8 && fabs(x-y) <= 5e-8;
        if (!sensitive && !close_enough(x, y, abstol, reltol)) {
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
  printf("S15C pass tokens=%ld inexact=%ld worst_rel=%.3g\n", tokens, inexact, worst);
  return 0;
}

/* Array dumps written by s15_polybench.c: 80-byte name, uint64 count, count doubles; repeated. */
static int cmp_bin(const char *pa, const char *pb, double abstol, double reltol,
                   int gramschmidt_pivot)
{
  size_t na, nb, off = 0;
  char *a = slurp(pa, &na), *b = slurp(pb, &nb);
  long values = 0, inexact = 0;
  double worst = 0;
  if (!a || !b || na != nb || na == 0) { printf("S15C fail size %zu %zu\n", a ? na : 0, b ? nb : 0); return 1; }
  if (memcmp(a, b, na) == 0) { printf("S15C pass identical bytes=%zu\n", na); return 0; }
  while (off < na) {
    uint64_t count, i;
    if (off + 88 > na || memcmp(a + off, b + off, 88)) { printf("S15C fail header at %zu\n", off); return 1; }
    const char *name = a + off;
    memcpy(&count, a + off + 80, 8);
    off += 88;
    if (count > (na - off) / 8) { printf("S15C fail count\n"); return 1; }
    for (i = 0; i < count; ++i, off += 8) {
      double x, y;
      memcpy(&x, a + off, 8);
      memcpy(&y, b + off, 8);
      ++values;
      if (x != y || signbit(x) != signbit(y)) { /* also -0.0 vs 0.0 */
        double rel = fabs(x - y) / fmax(fmax(fabs(x), fabs(y)), 1e-300);
        ++inexact;
        if (rel > worst) worst = rel;
        /* S15-126: near-null pivot at k=503 in the large dataset. */
        int pivot = gramschmidt_pivot && count == 1200 * 1200
                    && !memcmp(name, "R", 2) && i == 503 * 1200 + 504;
        int sensitive = 0;
        if (pivot) {
          double lo = fmin(x, y), hi = fmax(x, y);
          sensitive = close_enough(lo, -0.80720246272629981, abstol, reltol)
                      && close_enough(hi, 4.1727211564122841, abstol, reltol);
        }
        if (!sensitive && !close_enough(x, y, abstol, reltol)) {
          printf("S15C fail array=%.80s index=%llu a=%.17g b=%.17g\n", name,
                 (unsigned long long)i, x, y);
          return 1;
        }
      }
    }
  }
  printf("S15C pass values=%ld inexact=%ld worst_rel=%.3g\n", values, inexact, worst);
  return 0;
}

/* MD5 (RFC 1321), written from the RFC's description. */
static const uint32_t K[64] = {
  0xd76aa478, 0xe8c7b756, 0x242070db, 0xc1bdceee, 0xf57c0faf, 0x4787c62a, 0xa8304613, 0xfd469501,
  0x698098d8, 0x8b44f7af, 0xffff5bb1, 0x895cd7be, 0x6b901122, 0xfd987193, 0xa679438e, 0x49b40821,
  0xf61e2562, 0xc040b340, 0x265e5a51, 0xe9b6c7aa, 0xd62f105d, 0x02441453, 0xd8a1e681, 0xe7d3fbc8,
  0x21e1cde6, 0xc33707d6, 0xf4d50d87, 0x455a14ed, 0xa9e3e905, 0xfcefa3f8, 0x676f02d9, 0x8d2a4c8a,
  0xfffa3942, 0x8771f681, 0x6d9d6122, 0xfde5380c, 0xa4beea44, 0x4bdecfa9, 0xf6bb4b60, 0xbebfbc70,
  0x289b7ec6, 0xeaa127fa, 0xd4ef3085, 0x04881d05, 0xd9d4d039, 0xe6db99e5, 0x1fa27cf8, 0xc4ac5665,
  0xf4292244, 0x432aff97, 0xab9423a7, 0xfc93a039, 0x655b59c3, 0x8f0ccc92, 0xffeff47d, 0x85845dd1,
  0x6fa87e4f, 0xfe2ce6e0, 0xa3014314, 0x4e0811a1, 0xf7537e82, 0xbd3af235, 0x2ad7d2bb, 0xeb86d391};
static const int R[16] = {7, 12, 17, 22, 5, 9, 14, 20, 4, 11, 16, 23, 6, 10, 15, 21};

struct md5 { uint32_t h[4]; uint64_t len; unsigned char buf[64]; size_t used; };

static void md5_block(struct md5 *m, const unsigned char *p)
{
  uint32_t w[16], a = m->h[0], b = m->h[1], c = m->h[2], d = m->h[3];
  int i;
  for (i = 0; i < 16; ++i)
    w[i] = p[4 * i] | p[4 * i + 1] << 8 | p[4 * i + 2] << 16 | (uint32_t)p[4 * i + 3] << 24;
  for (i = 0; i < 64; ++i) {
    uint32_t f, t;
    int g, round = i / 16;
    if (round == 0) { f = (b & c) | (~b & d); g = i; }
    else if (round == 1) { f = (d & b) | (~d & c); g = (5 * i + 1) % 16; }
    else if (round == 2) { f = b ^ c ^ d; g = (3 * i + 5) % 16; }
    else { f = c ^ (b | ~d); g = (7 * i) % 16; }
    t = d; d = c; c = b;
    f += a + K[i] + w[g];
    b += (f << R[round * 4 + i % 4]) | (f >> (32 - R[round * 4 + i % 4]));
    a = t;
  }
  m->h[0] += a; m->h[1] += b; m->h[2] += c; m->h[3] += d;
}

static void md5_add(struct md5 *m, const unsigned char *p, size_t n)
{
  m->len += n;
  while (n) {
    size_t take = 64 - m->used < n ? 64 - m->used : n;
    memcpy(m->buf + m->used, p, take);
    m->used += take; p += take; n -= take;
    if (m->used == 64) { md5_block(m, m->buf); m->used = 0; }
  }
}

static int md5(int argc, char **argv)
{
  struct md5 m = {{0x67452301, 0xefcdab89, 0x98badcfe, 0x10325476}, 0, {0}, 0};
  unsigned char block[65536], pad[72] = {0x80};
  uint64_t bits;
  size_t got, padlen;
  FILE *f = fopen(argv[2], "rb");
  int i;
  if (!f) { printf("S15H missing\n"); return 1; }
  while ((got = fread(block, 1, sizeof block, f))) md5_add(&m, block, got);
  fclose(f);
  if (argc > 3) {
    char tail[32];
    int n = snprintf(tail, sizeof tail, "exit %s\n", argv[3]);
    md5_add(&m, (unsigned char *)tail, n);
  }
  bits = m.len * 8;
  padlen = (m.used < 56 ? 56 : 120) - m.used;
  md5_add(&m, pad, padlen);
  for (i = 0; i < 8; ++i) block[i] = (unsigned char)(bits >> (8 * i));
  md5_add(&m, block, 8);
  printf("S15H md5=");
  for (i = 0; i < 16; ++i) printf("%02x", (m.h[i / 4] >> (8 * (i % 4))) & 0xff);
  printf("\n");
  return 0;
}

int main(int argc, char **argv)
{
  setvbuf(stdout, NULL, _IOLBF, 0);
  if (argc > 1 && !strcmp(argv[1], "run")) return run(argc, argv);
  if (argc == 7 && !strcmp(argv[1], "cmp")) {
    const char *mode = argv[2];
    double abstol = atof(argv[3]), reltol = atof(argv[4]);
    if (!strcmp(mode, "bin") || !strcmp(mode, "gramschmidt-pivot"))
      return cmp_bin(argv[5], argv[6], abstol, reltol, !strcmp(mode, "gramschmidt-pivot"));
    if (!strcmp(mode, "heartwall-tie"))
      return cmp_text(argv[5], argv[6], abstol, reltol, HEARTWALL_TIE);
    if (!strcmp(mode, "cfd-cell0-y"))
      return cmp_text(argv[5], argv[6], abstol, reltol, CFD_CELL0_Y);
    return cmp_text(argv[5], argv[6], abstol, reltol, TEXT);
  }
  if (argc >= 3 && !strcmp(argv[1], "md5")) return md5(argc, argv);
  fprintf(stderr, "usage: s15tool run|cmp|md5 ...\n");
  return 2;
}
