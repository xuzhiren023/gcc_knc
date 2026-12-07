/* Fixed bounds exercise the unrolled scalar, full-vector and partial-vector
   paths. Seven lanes can use either scalar or predicated memory operations.
   With one leftover, keep the full vector and use a scalar last element. */
// options: -O3 -march=knc --param=knc-short-loop-cost=1 -fdump-tree-vect-details=stderr
// scan-asm-func i32_1: \A(?![\s\S]*%zmm)[\s\S]*\baddl\b
// scan-asm-func f32_1: \A(?![\s\S]*%zmm)[\s\S]*\bfadd
// scan-asm-func f64_1: \A(?![\s\S]*%zmm)[\s\S]*\bfadd
// scan-asm-func i32_7: \A(?:(?![\s\S]*%zmm)[\s\S]*\baddl\b|(?=(?:[\s\S]*?\bvmovdqa32\s+[^\n]*\),\s*%zmm\d+\{%k[1-7]\}){2})(?=[\s\S]*\bvpaddd\b)[\s\S]*\bvmovdqa32\s+%zmm\d+,[^\n]*\{%k[1-7]\})
// scan-asm-func f32_7: \A[\s\S]*?\b(?:fadd|vaddps[^\n]*\{%k)
// scan-asm-func f64_7: \A[\s\S]*?\b(?:fadd|vaddpd[^\n]*\{%k)
// scan-asm-func i32_15: \A(?=(?:[\s\S]*?\bv\w+[ \t]+[^\n]*\),[^\n]*%zmm\d+\{%k[1-7]\}){2})[\s\S]*\bvmovdqa32\s+%zmm\d+,[^\n]*\{%k
// scan-asm-func f32_15: \A(?=(?:[\s\S]*?\bv\w+[ \t]+[^\n]*\),[^\n]*%zmm\d+\{%k[1-7]\}){2})[\s\S]*\bvmovaps\s+%zmm\d+,[^\n]*\{%k
// scan-asm-func f64_15: \A(?=(?:[\s\S]*?\bv\w+[ \t]+[^\n]*\),[^\n]*%zmm\d+\{%k[1-7]\}){2})[\s\S]*\bvmovapd\s+%zmm\d+,[^\n]*\{%k
// scan-asm-func i32_16: \A(?![\s\S]*\{%k)[\s\S]*\bvpaddd
// scan-asm-func f32_16: \A(?![\s\S]*\{%k)[\s\S]*\bvaddps
// scan-asm-func f64_16: \A(?![\s\S]*\{%k)[\s\S]*\bvaddpd
// scan-asm-func i32_17: \A(?![\s\S]*\{%k)(?=[\s\S]*\baddl\b)[\s\S]*\bvpaddd
// scan-asm-func f32_17: \A(?![\s\S]*\{%k)(?=[\s\S]*\bfadd)[\s\S]*\bvaddps
// scan-asm-func f64_17: \A(?![\s\S]*\{%k)(?=[\s\S]*\bfadd)[\s\S]*\bvaddpd
// scan-asm-func i32_31: \A(?=(?:[\s\S]*?\bv\w+[ \t]+[^\n]*\),[^\n]*%zmm\d+\{%k[1-7]\}){2})[\s\S]*\bvmovdqa32\s+%zmm\d+,[^\n]*\{%k
// scan-asm-func f32_31: \A(?=(?:[\s\S]*?\bv\w+[ \t]+[^\n]*\),[^\n]*%zmm\d+\{%k[1-7]\}){2})[\s\S]*\bvmovaps\s+%zmm\d+,[^\n]*\{%k
// scan-asm-func f64_31: \A(?=(?:[\s\S]*?\bv\w+[ \t]+[^\n]*\),[^\n]*%zmm\d+\{%k[1-7]\}){2})[\s\S]*\bvmovapd\s+%zmm\d+,[^\n]*\{%k

#define FIXED_TESTS(F, T, NAME, ALIGN) \
  F(T, NAME, ALIGN, 1) F(T, NAME, ALIGN, 7) F(T, NAME, ALIGN, 15) \
  F(T, NAME, ALIGN, 16) F(T, NAME, ALIGN, 17) F(T, NAME, ALIGN, 31)

#define ALIGNED(P) __builtin_assume_aligned(P, 64)
#define NATURAL(P) (P)

#define ADD(T, NAME, ALIGN, SUFFIX, COUNT)                               \
  void NAME##_##SUFFIX(void *restrict out, const void *restrict left,    \
                       const void *restrict right, int n)               \
  {                                                                     \
    T *d = ALIGN(out);                                                  \
    const T *a = ALIGN(left), *b = ALIGN(right);                        \
    for (int i = 0; i < (COUNT); ++i)                                   \
      d[i] = a[i] + b[i];                                               \
  }

#define FIXED(T, NAME, ALIGN, N) ADD(T, NAME, ALIGN, N, N)

#ifndef S1656_SWEEP
FIXED_TESTS(FIXED, int, i32, ALIGNED)
FIXED_TESTS(FIXED, float, f32, ALIGNED)
FIXED_TESTS(FIXED, double, f64, ALIGNED)
/* With unknown alignment, one to eight remaining elements take the scalar path. */
// scan-output: ^;; Function i32_plain_runtime\b[^\n]*\n(?:(?!;; Function )[^\n]*\n)*?[^\n]*masked epilogue versioned: fewer than 9 iterations run the scalar loop
ADD(int, i32_plain, NATURAL, runtime, n)
#else
/* The native probe calls the same fixed-bound bodies plus a runtime bound.
   One table per access contract keeps dispatch outside the measured loop. */
#define COUNTS(F, T, NAME, ALIGN) \
  F(T, NAME, ALIGN, 1) F(T, NAME, ALIGN, 2) F(T, NAME, ALIGN, 3) F(T, NAME, ALIGN, 4) \
  F(T, NAME, ALIGN, 5) F(T, NAME, ALIGN, 6) F(T, NAME, ALIGN, 7) F(T, NAME, ALIGN, 8) \
  F(T, NAME, ALIGN, 9) F(T, NAME, ALIGN, 10) F(T, NAME, ALIGN, 11) F(T, NAME, ALIGN, 12) \
  F(T, NAME, ALIGN, 13) F(T, NAME, ALIGN, 14) F(T, NAME, ALIGN, 15) F(T, NAME, ALIGN, 16) \
  F(T, NAME, ALIGN, 17) F(T, NAME, ALIGN, 18) F(T, NAME, ALIGN, 19) F(T, NAME, ALIGN, 20) \
  F(T, NAME, ALIGN, 21) F(T, NAME, ALIGN, 22) F(T, NAME, ALIGN, 23) F(T, NAME, ALIGN, 24) \
  F(T, NAME, ALIGN, 25) F(T, NAME, ALIGN, 26) F(T, NAME, ALIGN, 27) F(T, NAME, ALIGN, 28) \
  F(T, NAME, ALIGN, 29) F(T, NAME, ALIGN, 30) F(T, NAME, ALIGN, 31) F(T, NAME, ALIGN, 32) \
  F(T, NAME, ALIGN, 33) F(T, NAME, ALIGN, 34) F(T, NAME, ALIGN, 35) F(T, NAME, ALIGN, 36) \
  F(T, NAME, ALIGN, 37) F(T, NAME, ALIGN, 38) F(T, NAME, ALIGN, 39) F(T, NAME, ALIGN, 40) \
  F(T, NAME, ALIGN, 41) F(T, NAME, ALIGN, 42) F(T, NAME, ALIGN, 43) F(T, NAME, ALIGN, 44) \
  F(T, NAME, ALIGN, 45) F(T, NAME, ALIGN, 46) F(T, NAME, ALIGN, 47) F(T, NAME, ALIGN, 48) \
  F(T, NAME, ALIGN, 49) F(T, NAME, ALIGN, 50) F(T, NAME, ALIGN, 51) F(T, NAME, ALIGN, 52) \
  F(T, NAME, ALIGN, 53) F(T, NAME, ALIGN, 54) F(T, NAME, ALIGN, 55) F(T, NAME, ALIGN, 56) \
  F(T, NAME, ALIGN, 57) F(T, NAME, ALIGN, 58) F(T, NAME, ALIGN, 59) F(T, NAME, ALIGN, 60) \
  F(T, NAME, ALIGN, 61) F(T, NAME, ALIGN, 62) F(T, NAME, ALIGN, 63) F(T, NAME, ALIGN, 64)
typedef void (*kernel)(void *, const void *, const void *, int);
#define ADDRESS(T, NAME, ALIGN, N) NAME##_##N,
#define FAMILY(T, NAME, ALIGN)                       \
  COUNTS(FIXED, T, NAME, ALIGN)                      \
  ADD(T, NAME, ALIGN, runtime, n)                    \
  kernel const NAME##_cases[] = {NAME##_runtime, COUNTS(ADDRESS, T, NAME, ALIGN)};

FAMILY(int, i32, ALIGNED)
FAMILY(float, f32, ALIGNED)
FAMILY(double, f64, ALIGNED)
FAMILY(int, i32_plain, NATURAL)
FAMILY(float, f32_plain, NATURAL)
FAMILY(double, f64_plain, NATURAL)
#endif

/* Seven-tap convolution at one output position, with explicit increasing
   tap order for the FP sum. A partial-vector product must spill all eight
   lanes for ordered x87 additions. Scalar cleanup won even at seven lanes. */
// scan-asm-func conv_runtime: \A(?=[\s\S]*\bvmulpd\b)(?![\s\S]*\bvmulpd[^\n]*\{%k)[\s\S]*\bfmull\b
#define CONVOLUTION(NAME, COUNT)                                       \
  void NAME(void *restrict out, const void *restrict left,              \
            const void *restrict right, int n)                         \
  {                                                                    \
    const double *a = left, *b = right;                                \
    double sum = 0;                                                    \
    for (int i = 0; i < (COUNT); ++i)                                  \
      sum += a[i] * b[i];                                              \
    *(double *)out = sum;                                              \
  }
#ifdef S1656_SWEEP
CONVOLUTION(conv7, 7)
#endif
CONVOLUTION(conv_runtime, n)
