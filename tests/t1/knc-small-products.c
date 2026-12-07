// options: -O3 --param=knc-small-nest-slp=1
// S16-59. Each lane of a 2D pack computes a different output in dot order.
// One complete unmasked output store (or its unaligned low half) covers four
// rows. The paired product must do this for both destinations. Require an
// input rearrangement and packed arithmetic as well as the output stores.
// scan-asm-func single4f: \b(?:vperm(?:f32x4|d)|vpshufd)\b|\{[a-d]{4}\}|\{4to16\}
// scan-asm-func single4f: \bvfmadd\d+ps\b[^\n]*%zmm\d+[ \t]*$
// scan-asm-func single4f: \bv(?:movaps|movdqa32|packstorelps)\s+%zmm\d+,\s*[^%\n]*\(%(?![re]sp|[re]bp)[^)\n]+\)[ \t]*$
// scan-asm-func paired4f: \b(?:vperm(?:f32x4|d)|vpshufd)\b|\{[a-d]{4}\}|\{4to16\}
// The frozen single contracts each dot step. The frozen pair does not.
// scan-asm-func paired4f: \bvmulps\b[^\n]*%zmm\d+[ \t]*$
// scan-asm-func paired4f: \bvaddps\b[^\n]*%zmm\d+[ \t]*$
// scan-asm-func paired4f: \A(?![\s\S]*\bv(?:f|fn)m(?:add|sub)\d*ps\b)
// scan-asm-func paired4f: (?:\bv(?:movaps|movdqa32|packstorelps)\s+%zmm\d+,\s*[^%\n]*\(%(?![re]sp|[re]bp)[^)\n]+\)[ \t]*$[\s\S]*?){2}
// scan-asm-func sum2f: \bfmul\w*\b
// scan-asm-func sum2f: \A(?![\s\S]*\bv(?:fmadd\d+|mul|add)ps\b)

#define PRODUCT(NAME, T, M, K, N, PAIRED)                                 \
void NAME (const T *restrict a, const T *restrict b,                       \
           T *restrict c, T *restrict d)                                   \
{                                                                          \
  for (int i = 0; i < M; ++i)                                             \
    for (int j = 0; j < N; ++j)                                           \
      {                                                                    \
        T ab = 0, abt = 0;                                                 \
        for (int k = 0; k < K; ++k)                                        \
          {                                                                \
            ab += a[i*K+k] * b[k*N+j];                                     \
            if (PAIRED)                                                    \
              abt += a[i*K+k] * b[j*K+k];                                  \
          }                                                                \
        c[i*N+j] = ab;                                                     \
        if (PAIRED)                                                        \
          d[i*N+j] = abt;                                                  \
      }                                                                    \
}
#include "../bench/knc-small-products.def"

/* Four terms feeding one ordered result. There are no independent outputs. */
float
sum2f (const float *a, const float *b)
{
  float sum = 0;
  for (int i = 0; i < 2; ++i)
    for (int j = 0; j < 2; ++j)
      sum += a[2*i+j] * b[2*j+i];
  return sum;
}
