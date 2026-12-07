/* S15-10 card A/B: PolyBench dev nests (corpus sizes) versus hand-transformed nests with the same per-element
   operation order (only x87/vector precision and FMA contraction differ). Usage: nests.mic <pair> [reps].
   posix_memalign arrays passed to noinline functions keep PolyBench's unknown aliasing. */
#define _GNU_SOURCE
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>

#define NI 512   /* gemm, cholesky/ludcmp init, ludcmp kernel, jacobi-2d */
#define NA 4096  /* atax */
#define NH 64    /* heat-3d */
typedef double r512[NI];
typedef double r4k[NA];
typedef double p64[NH][NH];
#define NOI __attribute__((noinline))

static double now(void) { struct timespec t; clock_gettime(CLOCK_MONOTONIC, &t); return t.tv_sec + 1e-9 * t.tv_nsec; }
static void *mem(size_t n) { void *p; if (posix_memalign(&p, 64, n)) abort(); memset(p, 0, n); return p; }

/* cholesky.c / ludcmp.c init_array: the lower-triangular A, then B = A*A^T in t-r-s order. */
static void tri(int n, r512 *A) {
  for (int i = 0; i < n; i++) {
    for (int j = 0; j <= i; j++) A[i][j] = (double)(-j % n) / n + 1;
    for (int j = i + 1; j < n; j++) A[i][j] = 0;
    A[i][i] = 1;
  }
}
NOI void init_trs(int n, r512 *A, r512 *B) {
  for (int r = 0; r < n; ++r) for (int s = 0; s < n; ++s) B[r][s] = 0;
  for (int t = 0; t < n; ++t) for (int r = 0; r < n; ++r) for (int s = 0; s < n; ++s) B[r][s] += A[r][t] * A[s][t];
}
NOI void init_rst(int n, r512 *A, r512 *B) {  /* interchanged: t innermost, both A rows contiguous */
  for (int r = 0; r < n; ++r) for (int s = 0; s < n; ++s) B[r][s] = 0;
  for (int r = 0; r < n; ++r) for (int s = 0; s < n; ++s) for (int t = 0; t < n; ++t) B[r][s] += A[r][t] * A[s][t];
}
/* ludcmp.c kernel, factorization part (ijk, column access A[k][j]) and its ikj interchange. */
NOI void lu_ijk(int n, r512 *A) {
  for (int i = 0; i < n; i++) {
    for (int j = 0; j < i; j++) { double w = A[i][j]; for (int k = 0; k < j; k++) w -= A[i][k] * A[k][j]; A[i][j] = w / A[j][j]; }
    for (int j = i; j < n; j++) { double w = A[i][j]; for (int k = 0; k < i; k++) w -= A[i][k] * A[k][j]; A[i][j] = w; }
  }
}
NOI void lu_ikj(int n, r512 *A) {
  for (int i = 0; i < n; i++)
    for (int k = 0; k < i; k++) {
      A[i][k] = A[i][k] / A[k][k];
      for (int j = k + 1; j < n; j++) A[i][j] -= A[i][k] * A[k][j];
    }
}
/* gemm.c kernel (i-k-j) and a k-blocked version: a 64-row block of B (256 KiB) stays in L2. */
NOI void gemm_ikj(int n, double alpha, double beta, r512 *C, r512 *A, r512 *B) {
  for (int i = 0; i < n; i++) {
    for (int j = 0; j < n; j++) C[i][j] *= beta;
    for (int k = 0; k < n; k++) for (int j = 0; j < n; j++) C[i][j] += alpha * A[i][k] * B[k][j];
  }
}
NOI void gemm_kblock(int n, double alpha, double beta, r512 *C, r512 *A, r512 *B) {
  for (int i = 0; i < n; i++) for (int j = 0; j < n; j++) C[i][j] *= beta;
  for (int kk = 0; kk < n; kk += 64)
    for (int i = 0; i < n; i++)
      for (int k = kk; k < kk + 64 && k < n; k++) for (int j = 0; j < n; j++) C[i][j] += alpha * A[i][k] * B[k][j];
}
/* atax.c kernel and unroll-and-jam of i by 2 (n even). */
NOI void atax_ref(int n, r4k *A, double *x, double *y, double *tmp) {
  for (int i = 0; i < n; i++) y[i] = 0;
  for (int i = 0; i < n; i++) {
    tmp[i] = 0.0;
    for (int j = 0; j < n; j++) tmp[i] = tmp[i] + A[i][j] * x[j];
    for (int j = 0; j < n; j++) y[j] = y[j] + A[i][j] * tmp[i];
  }
}
NOI void atax_uj2(int n, r4k *A, double *x, double *y, double *tmp) {
  for (int i = 0; i < n; i++) y[i] = 0;
  for (int i = 0; i < n; i += 2) {
    tmp[i] = 0.0; tmp[i + 1] = 0.0;
    for (int j = 0; j < n; j++) { tmp[i] = tmp[i] + A[i][j] * x[j]; tmp[i + 1] = tmp[i + 1] + A[i + 1][j] * x[j]; }
    for (int j = 0; j < n; j++) { y[j] = y[j] + A[i][j] * tmp[i]; y[j] = y[j] + A[i + 1][j] * tmp[i + 1]; }
  }
}
/* jacobi-2d.c kernel and the two sweeps fused with a one-row skew (A row i-1 after B row i). */
#define JB(i) for (int j = 1; j < n - 1; j++) B[i][j] = 0.2 * (A[i][j] + A[i][j-1] + A[i][1+j] + A[1+i][j] + A[i-1][j])
#define JA(i) for (int j = 1; j < n - 1; j++) A[i][j] = 0.2 * (B[i][j] + B[i][j-1] + B[i][1+j] + B[1+i][j] + B[i-1][j])
NOI void jacobi_ref(int ts, int n, r512 *A, r512 *B) {
  for (int t = 0; t < ts; t++) { for (int i = 1; i < n - 1; i++) JB(i); for (int i = 1; i < n - 1; i++) JA(i); }
}
NOI void jacobi_fused(int ts, int n, r512 *A, r512 *B) {
  for (int t = 0; t < ts; t++) { for (int i = 1; i < n - 1; i++) { JB(i); if (i >= 2) JA(i - 1); } JA(n - 2); }
}
/* heat-3d.c kernel and the two sweeps fused with a one-plane skew. */
#define H(X, Y, i) for (int j = 1; j < n - 1; j++) for (int k = 1; k < n - 1; k++) Y[i][j][k] = \
  0.125 * (X[i+1][j][k] - 2.0 * X[i][j][k] + X[i-1][j][k]) + 0.125 * (X[i][j+1][k] - 2.0 * X[i][j][k] + X[i][j-1][k]) \
  + 0.125 * (X[i][j][k+1] - 2.0 * X[i][j][k] + X[i][j][k-1]) + X[i][j][k]
NOI void heat_ref(int ts, int n, p64 *A, p64 *B) {
  for (int t = 1; t <= ts; t++) { for (int i = 1; i < n - 1; i++) H(A, B, i); for (int i = 1; i < n - 1; i++) H(B, A, i); }
}
NOI void heat_fused(int ts, int n, p64 *A, p64 *B) {
  for (int t = 1; t <= ts; t++) { for (int i = 1; i < n - 1; i++) { H(A, B, i); if (i >= 2) H(B, A, i - 1); } H(B, A, n - 2); }
}

static double *in[2], *out[2], *aux[2][3];
static size_t words;
static double run(const char *pair, int v) {  /* set up inputs untimed, return region seconds */
  double *o = out[v], *a = in[v], t0;
  if (!strcmp(pair, "init")) {
    tri(NI, (r512 *)a); t0 = now();
    (v ? init_rst : init_trs)(NI, (r512 *)a, (r512 *)o); return now() - t0;
  }
  if (!strcmp(pair, "lu")) {
    tri(NI, (r512 *)a); init_rst(NI, (r512 *)a, (r512 *)o); t0 = now();
    (v ? lu_ikj : lu_ijk)(NI, (r512 *)o); return now() - t0;
  }
  if (!strcmp(pair, "gemm")) {
    r512 *A = (r512 *)aux[v][0], *B = (r512 *)aux[v][1], *C = (r512 *)o;
    for (int i = 0; i < NI; i++) for (int j = 0; j < NI; j++) {
      C[i][j] = (double)((i * j + 1) % NI) / NI; A[i][j] = (double)(i * (j + 1) % NI) / NI; B[i][j] = (double)(i * (j + 2) % NI) / NI; }
    t0 = now(); (v ? gemm_kblock : gemm_ikj)(NI, 1.5, 1.2, C, A, B); return now() - t0;
  }
  if (!strcmp(pair, "atax")) {
    r4k *A = (r4k *)a; double *x = aux[v][0], *tmp = aux[v][1];
    for (int i = 0; i < NA; i++) x[i] = 1 + i / (double)NA;
    for (int i = 0; i < NA; i++) for (int j = 0; j < NA; j++) A[i][j] = (double)((i + j) % NA) / (5 * NA);
    t0 = now(); (v ? atax_uj2 : atax_ref)(NA, A, x, o, tmp); return now() - t0;
  }
  if (!strcmp(pair, "jacobi")) {
    r512 *A = (r512 *)o, *B = (r512 *)a;
    for (int i = 0; i < NI; i++) for (int j = 0; j < NI; j++) { A[i][j] = ((double)i * (j + 2) + 2) / NI; B[i][j] = ((double)i * (j + 3) + 3) / NI; }
    t0 = now(); (v ? jacobi_fused : jacobi_ref)(100, NI, A, B); return now() - t0;
  }
  if (!strcmp(pair, "heat")) {
    p64 *A = (p64 *)o, *B = (p64 *)a;
    for (int i = 0; i < NH; i++) for (int j = 0; j < NH; j++) for (int k = 0; k < NH; k++)
      A[i][j][k] = B[i][j][k] = (double)(i + j + (NH - k)) * 10 / NH;
    t0 = now(); (v ? heat_fused : heat_ref)(40, NH, A, B); return now() - t0;
  }
  fprintf(stderr, "unknown pair %s (init lu gemm atax jacobi heat)\n", pair); exit(2);
}
static int cmp(const void *x, const void *y) { double a = *(const double *)x, b = *(const double *)y; return (a > b) - (a < b); }

int main(int argc, char **argv) {
  if (argc < 2) { fprintf(stderr, "usage: %s init|lu|gemm|atax|jacobi|heat [reps]\n", argv[0]); return 2; }
  int reps = argc > 2 ? atoi(argv[2]) : 3;
  words = (size_t)NA * NA;  /* largest array (atax A); others use a prefix */
  for (int v = 0; v < 2; v++) {
    in[v] = mem(words * 8); out[v] = mem(words * 8);
    for (int k = 0; k < 3; k++) aux[v][k] = mem((size_t)NI * NI * 8);
  }
  double t[2][16];
  if (reps > 16) reps = 16;
  for (int r = 0; r < reps; r++)
    for (int v = 0; v < 2; v++) {
      t[v][r] = run(argv[1], v);
      printf("RUN %s rep=%d variant=%s seconds=%.6f\n", argv[1], r, v ? "new" : "ref", t[v][r]);
      fflush(stdout);
    }
  size_t n = !strcmp(argv[1], "atax") ? NA : !strcmp(argv[1], "heat") ? (size_t)NH * NH * NH : (size_t)NI * NI;
  double maxrel = 0;
  for (size_t i = 0; i < n; i++) {
    double a = out[0][i], b = out[1][i], d = fabs(a - b) / (fabs(a) > 1e-300 ? fabs(a) : 1e-300);
    if (d > maxrel || d != d) maxrel = d;
  }
  for (int v = 0; v < 2; v++) {  /* S15-15: output sum of the last rep, to compare builds exactly */
    double sum = 0; for (size_t i = 0; i < n; i++) sum += out[v][i];
    printf("SUM %s variant=%s sum=%.17g\n", argv[1], v ? "new" : "ref", sum);
  }
  qsort(t[0], reps, sizeof(double), cmp); qsort(t[1], reps, sizeof(double), cmp);
  printf("RESULT %s ref_median=%.6f new_median=%.6f ref_min=%.6f new_min=%.6f speedup_median=%.3f max_rel_diff=%.3g\n",
         argv[1], t[0][reps / 2], t[1][reps / 2], t[0][0], t[1][0], t[0][reps / 2] / t[1][reps / 2], maxrel);
  return 0;
}
