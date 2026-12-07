/* S15-67: plain C integer dot products, written the obvious way.
   This file alone is built with each option under test; the harness (intdot.c) and the
   references (ref.c) are built separately, so nothing here is inlined into its caller.
   Integer sums wrap nowhere for the harness's data: it checks every sequential prefix
   fits in int32 before it trusts a result. */
#include <stdint.h>

/* int8 x int8 -> int32 */
int32_t dot_s8s8(const int8_t *a, const int8_t *b, long n)
{
    int32_t s = 0;
    for (long i = 0; i < n; i++)
        s += a[i] * b[i];
    return s;
}

/* uint8 x int8 -> int32 */
int32_t dot_u8s8(const uint8_t *a, const int8_t *b, long n)
{
    int32_t s = 0;
    for (long i = 0; i < n; i++)
        s += a[i] * b[i];
    return s;
}

/* int16 x int16 -> int32 */
int32_t dot_s16s16(const int16_t *a, const int16_t *b, long n)
{
    int32_t s = 0;
    for (long i = 0; i < n; i++)
        s += a[i] * b[i];
    return s;
}

/* Packed 4-bit x int8: byte j holds element 2j in its low nibble and 2j+1 in its high
   nibble, each stored with an offset of 8 (value = nibble - 8). n is even. */
int32_t dot_q4s8(const uint8_t *q, const int8_t *b, long n)
{
    int32_t s = 0;
    for (long j = 0; j < n / 2; j++) {
        int lo = (q[j] & 15) - 8;
        int hi = (q[j] >> 4) - 8;
        s += lo * b[2 * j] + hi * b[2 * j + 1];
    }
    return s;
}

/* Block-scaled int8 x int8: 32 values per block, one float scale per block; the inner
   sum is integer, the outer sum is float in source order. n is a multiple of 32. */
float dot_blk32(const int8_t *a, const int8_t *b, const float *scale, long n)
{
    float s = 0.0f;
    for (long k = 0; k < n / 32; k++) {
        int32_t t = 0;
        for (int i = 0; i < 32; i++)
            t += a[32 * k + i] * b[32 * k + i];
        s += scale[k] * (float)t;
    }
    return s;
}
