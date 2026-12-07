// S15-19 (ADR-0014 amendment 2 point 5): a KNC clone whose result would
// need more than one zmm (simdlen(16) on a function returning double) is
// declined with a warning, inbranch or not, defined or only declared, and
// its calls stay scalar.  Two-zmm parameters keep their clone and call.
// Before S15-19 these failed with "unsupported KNC register ABI mode".
// options: -O2 -fopenmp-simd
// scan-output: knc-declare-simd-wide\.c:19:\d+: warning: unsupported simdlen 16 for return type .double.
// scan-output: knc-declare-simd-wide\.c:22:\d+: warning: unsupported simdlen 16 for return type .double.
// scan-output: knc-declare-simd-wide\.c:25:\d+: warning: unsupported simdlen 16 for return type .double.
// scan-asm-not: _ZGV\w+_(?:wide|wgate|wdecl)\b
// scan-asm-func call_wdecl: \bcall\s+wdecl\b
// scan-asm-func call_wf: \bcall\s+_ZGVkN16v_wf\b

#define KEEP __attribute__ ((noinline))

/* Lines 19, 22 and 25 are named by the scan-output directives above.  */

#pragma omp declare simd notinbranch simdlen(16)
KEEP double wide (double x) { return x * x + 1.0; }

#pragma omp declare simd inbranch simdlen(16)
KEEP double wgate (double x) { return x * 3.0 - 2.0; }

#pragma omp declare simd notinbranch simdlen(16)
double wdecl (double x);

#pragma omp declare simd notinbranch simdlen(16)
float wf (double x);

/* Float loops vectorize with 16 lanes, so they would pick a 16-lane clone.  */
void call_wdecl (float *restrict y, const float *restrict x, int n)
{
#pragma omp simd
  for (int i = 0; i < n; i++)
    y[i] = (float) wdecl (x[i]);
}

void call_wf (float *restrict y, const float *restrict x, int n)
{
#pragma omp simd
  for (int i = 0; i < n; i++)
    y[i] = wf (x[i]);
}
