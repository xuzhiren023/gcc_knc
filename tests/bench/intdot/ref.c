/* S15-67 scalar references, always built at -O0 by the same compiler as the binary.
   Integer references sum in int64 and report the largest |prefix| of the sequential
   sum, so the harness can prove the int32 loop under test never overflowed (no UB).
   ref_blk32 repeats the loop's float outer sum in source order; with -std=c11
   (standard excess precision) its -O0 result is the bit pattern every option must match. */
#include <stdint.h>

static void track(int64_t s, int64_t *peak)
{
    int64_t m = s < 0 ? -s : s;
    if (m > *peak)
        *peak = m;
}

int64_t ref_s8s8(const int8_t *a, const int8_t *b, long n, int64_t *peak)
{
    int64_t s = 0;
    for (long i = 0; i < n; i++) {
        s += (int64_t)a[i] * (int64_t)b[i];
        track(s, peak);
    }
    return s;
}

int64_t ref_u8s8(const uint8_t *a, const int8_t *b, long n, int64_t *peak)
{
    int64_t s = 0;
    for (long i = 0; i < n; i++) {
        s += (int64_t)a[i] * (int64_t)b[i];
        track(s, peak);
    }
    return s;
}

int64_t ref_s16s16(const int16_t *a, const int16_t *b, long n, int64_t *peak)
{
    int64_t s = 0;
    for (long i = 0; i < n; i++) {
        s += (int64_t)a[i] * (int64_t)b[i];
        track(s, peak);
    }
    return s;
}

int64_t ref_q4s8(const uint8_t *q, const int8_t *b, long n, int64_t *peak)
{
    int64_t s = 0;
    for (long i = 0; i < n; i++) {
        int nib = i % 2 ? q[i / 2] / 16 : q[i / 2] % 16;
        s += (int64_t)(nib - 8) * (int64_t)b[i];
        if (i % 2)
            track(s, peak); /* the loop adds both products of a byte in one statement */
    }
    return s;
}

float ref_blk32(const int8_t *a, const int8_t *b, const float *scale, long n, int64_t *peak)
{
    float s = 0.0f;
    for (long k = 0; k < n / 32; k++) {
        int64_t t = 0;
        for (int i = 0; i < 32; i++) {
            t += (int64_t)a[32 * k + i] * (int64_t)b[32 * k + i];
            track(t, peak);
        }
        s += scale[k] * (float)t;
    }
    return s;
}
