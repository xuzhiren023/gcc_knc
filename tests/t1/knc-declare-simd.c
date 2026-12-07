// S15-05 (ADR-0014 amendment 2): OpenMP declare simd under -march=knc gets one
// clone family, ISA letter k (private to GCC-KNC), 512 bits: 16 lanes for
// 4-byte and 8 lanes for 8-byte characteristic types, N and M variants, the
// inbranch mask as the last unsigned int.  No x86 (b, c, d, e) clone exists.
// tools/s15_05_checks.py also builds this file as two translation units
// (-DS15_CALLER_ONLY / -DS15_CALLEE_ONLY) and as the card program (-DS15_MAIN).
// options: -O2 -fopenmp-simd
// scan-asm-not: _ZGV[a-jl-zA-Z]
// scan-asm: ^_ZGVkN16v_poly:
// scan-asm-not: _ZGVkM16v_poly
// scan-asm: ^_ZGVkM16v_gate:
// scan-asm-not: _ZGVkN16v_gate
// scan-asm: ^_ZGVkN16vul_ramp:
// scan-asm: ^_ZGVkN8v_dpoly:
// scan-asm: ^_ZGVkN16vv_imix:
// scan-asm: ^_ZGVkM16vv_imix:
// scan-asm-func _ZGVkN16v_poly: \bv(?:mul|fmadd\w*)ps\b.*%zmm
// scan-asm-func _ZGVkN8v_dpoly: \bv(?:mul|fmadd\w*)pd\b.*%zmm
// scan-asm-func call_poly: \bcall\s+_ZGVkN16v_poly\b
// scan-asm-func call_gate: \bcall\s+_ZGVkM16v_gate\b
// scan-asm-func call_ramp: \bcall\s+_ZGVkN16vul_ramp\b
// scan-asm-func call_dpoly: \bcall\s+_ZGVkN8v_dpoly\b
// scan-asm-func call_imix: \bcall\s+_ZGVkN16vv_imix\b
// A carried dependence must keep the scalar call.
// scan-asm-func chain_poly: \bcall\s+poly\b
// scan-asm-loop-not chain_poly: _ZGV
// Narrow cases: no clone, a warning, scalar calls.
// scan-asm-not: _ZGV\w+_(?:narrow|len4)\b

#pragma omp declare simd notinbranch
float poly (float x);
#pragma omp declare simd inbranch
float gate (float x);
#pragma omp declare simd notinbranch uniform(a) linear(i:1)
float ramp (float x, float a, int i);
#pragma omp declare simd notinbranch
double dpoly (double x);
#pragma omp declare simd
int imix (int x, int k);

#ifndef S15_CALLER_ONLY
#define KEEP __attribute__ ((noinline))
KEEP float poly (float x) { return x * x + 1.0f; }
KEEP float gate (float x) { return x * 3.0f - 2.0f; }
KEEP float ramp (float x, float a, int i) { return x * a + (float) i; }
KEEP double dpoly (double x) { return x * x + 1.0; }
KEEP int imix (int x, int k) { return (x * 31) ^ (k + (x >> 3)); }
#ifndef S15_MAIN
#pragma omp declare simd notinbranch
KEEP signed char narrow (signed char x) { return x + 1; }
#pragma omp declare simd notinbranch simdlen(4)
KEEP float len4 (float x) { return x + 1.0f; }
#endif
#endif

#ifndef S15_CALLEE_ONLY
void call_poly (float *restrict y, const float *restrict x, int n)
{
#pragma omp simd
  for (int i = 0; i < n; i++)
    y[i] = poly (x[i]);
}

void call_gate (float *restrict y, const float *restrict x,
		const int *restrict m, int n)
{
#pragma omp simd
  for (int i = 0; i < n; i++)
    if (m[i])
      y[i] = gate (x[i]);
}

void call_ramp (float *restrict y, const float *restrict x, float a, int n)
{
#pragma omp simd
  for (int i = 0; i < n; i++)
    y[i] = ramp (x[i], a, i);
}

void call_dpoly (double *restrict y, const double *restrict x, int n)
{
#pragma omp simd
  for (int i = 0; i < n; i++)
    y[i] = dpoly (x[i]);
}

void call_imix (int *restrict y, const int *restrict x,
		const int *restrict k, int n)
{
#pragma omp simd
  for (int i = 0; i < n; i++)
    y[i] = imix (x[i], k[i]);
}

void call_imix_gate (int *restrict y, const int *restrict x,
		     const int *restrict k, const int *restrict m, int n)
{
#pragma omp simd
  for (int i = 0; i < n; i++)
    if (m[i])
      y[i] = imix (x[i], k[i]);
}

void chain_poly (float *y, int n)
{
  for (int i = 1; i < n; i++)
    y[i] = poly (y[i - 1]);
}
#endif

#if defined S15_MAIN && !defined S15_CALLEE_ONLY
/* Card program: the clone results must equal the scalar function bit for
   bit.  The scalar reference goes through volatile pointers, one call per
   element, so it can use neither the clones nor a folded result.  Float and
   double inputs are small integers and halves, so every product and sum is
   exact and neither x87 excess precision nor contraction can change a bit;
   the int function takes arbitrary bit patterns.  Lengths cover every
   remainder of the lane count and masks every pattern of a small set.  */
#include <stdio.h>
#include <string.h>

#define N 83
static float xf[N], yf[N], rf[N];
static double xd[N], yd[N], rd[N];
static int xi[N], ki[N], yi[N], ri[N], m[N];

static float (*volatile p_poly) (float) = poly;
static float (*volatile p_gate) (float) = gate;
static float (*volatile p_ramp) (float, float, int) = ramp;
static double (*volatile p_dpoly) (double) = dpoly;
static int (*volatile p_imix) (int, int) = imix;

static int bad;
static void same (const char *what, int n, const void *a, const void *b,
		  unsigned long size)
{
  if (memcmp (a, b, size))
    {
      printf ("FAIL %s n=%d\n", what, n);
      bad++;
    }
}

int main (int argc, char **argv)
{
  /* The seed comes from the command line count: not a compile-time value.  */
  unsigned s = 12345u + (unsigned) argc;
  static const unsigned patterns[] = { 0u, ~0u, 0x5555u, 0xaaaau, 0x8001u,
				       0x00ffu, 0xff00u, 0x0001u, 0x8000u,
				       0x1248u };
  (void) argv;
  for (int i = 0; i < N; i++)
    {
      s = s * 1103515245u + 12345u;
      xf[i] = (float) ((int) (s >> 20) - 2048) * 0.5f;
      xd[i] = (double) ((int) (s >> 12) - 524288) * 0.5;
      xi[i] = (int) (s ^ (s << 7));
      ki[i] = (int) (s * 2654435761u);
    }
  for (int n = 0; n <= N; n++)
    {
      for (int i = 0; i < N; i++)
	yf[i] = rf[i] = -7.0f, yd[i] = rd[i] = -7.0, yi[i] = ri[i] = -7;
      call_poly (yf, xf, n);
      for (int i = 0; i < n; i++)
	rf[i] = p_poly (xf[i]);
      same ("poly", n, yf, rf, sizeof yf);
      call_ramp (yf, xf, 4.0f, n);
      for (int i = 0; i < n; i++)
	rf[i] = p_ramp (xf[i], 4.0f, i);
      same ("ramp", n, yf, rf, sizeof yf);
      call_dpoly (yd, xd, n);
      for (int i = 0; i < n; i++)
	rd[i] = p_dpoly (xd[i]);
      same ("dpoly", n, yd, rd, sizeof yd);
      call_imix (yi, xi, ki, n);
      for (int i = 0; i < n; i++)
	ri[i] = p_imix (xi[i], ki[i]);
      same ("imix", n, yi, ri, sizeof yi);
      for (unsigned p = 0; p < sizeof patterns / sizeof patterns[0]; p++)
	{
	  for (int i = 0; i < N; i++)
	    {
	      m[i] = (patterns[p] >> ((i + n) & 15)) & 1;
	      yf[i] = rf[i] = -9.0f, yi[i] = ri[i] = -9;
	    }
	  call_gate (yf, xf, m, n);
	  call_imix_gate (yi, xi, ki, m, n);
	  for (int i = 0; i < n; i++)
	    if (m[i])
	      rf[i] = p_gate (xf[i]), ri[i] = p_imix (xi[i], ki[i]);
	  same ("gate", n, yf, rf, sizeof yf);
	  same ("imix masked", n, yi, ri, sizeof yi);
	}
    }
  puts (bad ? "S15-05 declare simd: FAIL" : "S15-05 declare simd: PASS");
  return bad != 0;
}
#endif
