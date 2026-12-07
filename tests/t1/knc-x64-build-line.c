/* S16-119: reduced from X64 t00, x04, x06, x06b and x07.  */
#if !defined (__KNC__) || !defined (__x86_64__)
#error The build must target KNC
#endif

#if defined (__SSE__) || defined (__SSE2__) || defined (__SSSE3__) \
    || defined (__SSE4_2__) || defined (__AVX__) || defined (__AVX2__) \
    || defined (__AVX512F__) || defined (__FMA__) || defined (__BMI__) \
    || defined (__BMI2__) || defined (__MOVBE__) || defined (__MMX__)
#error x64 flags must not enable unsupported ISA feature macros
#endif

#if defined (PROBE_CTOR)
struct Ctor {
  __attribute__ ((target ("default"))) Ctor () {}
  __attribute__ ((target ("avx2"))) Ctor () {}
};
int main () { Ctor c; return 0; }
#elif defined (PROBE_VERSIONS)
__attribute__ ((target ("popcnt"))) int probe (void) { return 29; }
__attribute__ ((target ("default"))) int probe (void) { return 17; }
int call_probe (void) { return probe (); }
int (*probe_address) (void) = &probe;
#elif defined (PROBE_CPU)
int probe (void)
{
  return __builtin_cpu_supports ("sse")
         | __builtin_cpu_supports ("sse2")
         | __builtin_cpu_supports ("ssse3")
         | __builtin_cpu_supports ("sse4.2")
         | __builtin_cpu_supports ("avx")
         | __builtin_cpu_supports ("avx2")
         | __builtin_cpu_supports ("avx512f");
}
#elif defined (PROBE_TUNE)
__attribute__ ((target ("tune=znver3")))
double probe (double x, int k)
{
  double y = x * 3.0;
  if (k == 3) return 1.0;
  return y + k;
}
#else
#if defined (PROBE_TARGET)
__attribute__ ((target ("avx2,arch=haswell")))
#elif defined (PROBE_PRAGMA)
#pragma GCC push_options
#pragma GCC target ("avx512f")
#elif defined (PROBE_CLONES)
__attribute__ ((target_clones ("avx2", "arch=x86-64-v4", "default")))
#endif
#include "knc-reject-avx.c"
#if defined (PROBE_PRAGMA)
#pragma GCC pop_options
#endif
#endif
