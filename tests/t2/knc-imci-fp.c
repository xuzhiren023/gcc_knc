/* Copyright (C) 2026 GCC-KNC contributors
   SPDX-License-Identifier: GPL-3.0-or-later WITH GCC-exception-3.1 */
/* Link with tests/t1/knc-imci-fp.c. */
#include <zmmintrin.h>
#include <inttypes.h>
#include <stdio.h>

typedef union {
  __m512 ps;
  __m512d pd;
  uint32_t word[16];
  uint64_t dword[8];
} lanes;

static uint64_t
random_bits (uint64_t *state)
{
  uint64_t x = *state;
  x ^= x << 13;
  x ^= x >> 7;
  x ^= x << 17;
  return *state = x;
}

/* Generate a single exceptional operand per edge case. This also lets
   equivalent fused encodings use different physical operand orders. */
static uint64_t
operand (unsigned sample, unsigned lane, unsigned arg, unsigned width,
         uint64_t *state)
{
  static const uint64_t edges[][2] = {
    {0, 0}, {0x80000000, UINT64_C (0x8000000000000000)},
    {1, 1}, {0x007fffff, UINT64_C (0x000fffffffffffff)},
    {0x00800000, UINT64_C (0x0010000000000000)},
    {0x7f7fffff, UINT64_C (0x7fefffffffffffff)},
    {0x7f800000, UINT64_C (0x7ff0000000000000)},
    {0xff800000, UINT64_C (0xfff0000000000000)},
    {0x7fc01234, UINT64_C (0x7ff8000000001234)},
    {0xff801234, UINT64_C (0xfff0000000001234)}
  };
  uint64_t exponent = edges[6][width == 64];
  uint64_t bits = random_bits (state);
  if (sample == 1 && lane < 2)
    {
      /* (1 + ulp) * (1 - ulp) rounds to 1 before a separate add. */
      uint64_t one = width == 64 ? UINT64_C (0x3ff0000000000000) : 0x3f800000;
      if (arg == 0) return one + 1;
      if (arg == 1) return one - 2;
      return lane ? one : one | (UINT64_C (1) << (width - 1));
    }
  if (sample < 30 && arg == sample % 3)
    return edges[(sample / 3 + lane) % 10][width == 64];
  /* Keep random partners finite, including on lanes containing a NaN. */
  return (bits & exponent) == exponent ? bits ^ (exponent & -exponent) : bits;
}

#define MASK_ps __mmask16
#define MASK_pd __mmask8

/* R27 ch. 6 pp. 109-118, 401, 404, 613-622 and pp. 201-295
   (verified in the early KNC specification). Use 213 for a first-operand
   merge and 231 for a third-operand merge. */
#define REFERENCE(insn, s, x, y)                                         \
  __asm__ (insn #s " %g2, %g1, %g0" : "+YJ" (ref.s)                     \
           : "YJ" (x->s), "YJ" (y->s))
#define MASKED_REFERENCE(insn, s, x, y)                                  \
  __asm__ (insn #s " %g2, %g1, %g0%{%3%}" : "+YJ" (ref.s)               \
           : "YJ" (x->s), "YJ" (y->s), "YL" ((MASK_##s) k))
#define CHECK(name, s, merge, reference) do {                            \
    typedef __typeof__ (((lanes *) 0)->s) vector_type;                   \
    extern void name##_##s (vector_type *, const vector_type *,          \
                            const vector_type *, const vector_type *,    \
                            MASK_##s);                                   \
    lanes got, ref = *merge;                                             \
    name##_##s (&got.s, &a->s, &b->s, &c->s, k);                         \
    reference;                                                           \
    for (unsigned i = 0; i < 16; ++i)                                    \
      if (got.word[i] != ref.word[i])                                    \
        {                                                                \
          printf (#name "_" #s " sample %u mask %04x word %u: "          \
                  "builtin %08" PRIx32 " asm %08" PRIx32 "\n",            \
                  sample, k, i, got.word[i], ref.word[i]);               \
          return 0;                                                      \
        }                                                                \
  } while (0)
#define BINARY(op, s)                                                    \
  CHECK (op, s, c, REFERENCE ("v" #op, s, a, b));                        \
  CHECK (mask_##op, s, c, MASKED_REFERENCE ("v" #op, s, a, b))
#define FUSED(op, s)                                                     \
  CHECK (op, s, c, REFERENCE ("v" #op "231", s, a, b));                  \
  CHECK (mask_##op, s, a, MASKED_REFERENCE ("v" #op "213", s, b, c));    \
  CHECK (mask3_##op, s, c, MASKED_REFERENCE ("v" #op "231", s, a, b))

#define MAKE_CHECK(s)                                                    \
  static int check_##s (const lanes *a, const lanes *b, const lanes *c,  \
                        unsigned k, unsigned sample)                     \
  {                                                                      \
    BINARY (add, s); BINARY (sub, s); BINARY (mul, s);                    \
    BINARY (subr, s); BINARY (addn, s);                                  \
    FUSED (fmadd, s); FUSED (fmsub, s);                                  \
    FUSED (fnmadd, s); FUSED (fnmsub, s);                                \
    return 1;                                                            \
  }

MAKE_CHECK (ps)
MAKE_CHECK (pd)

int
main (void)
{
  static const unsigned masks[] = {0, 0xffff, 0xaaaa, 0x5555};
  uint64_t state = UINT64_C (0x38f95c2d764afe81);
  for (unsigned sample = 0; sample < 256; ++sample)
    {
      lanes ps[3], pd[3];
      unsigned k = sample < 4 ? masks[sample] : random_bits (&state) & 0xffff;
      for (unsigned arg = 0; arg < 3; ++arg)
        {
          for (unsigned i = 0; i < 16; ++i)
            ps[arg].word[i] = operand (sample, i, arg, 32, &state);
          for (unsigned i = 0; i < 8; ++i)
            pd[arg].dword[i] = operand (sample, i, arg, 64, &state);
        }
      if (!check_ps (&ps[0], &ps[1], &ps[2], k, sample)
          || !check_pd (&pd[0], &pd[1], &pd[2], k & 255, sample))
        return 1;
    }
  puts ("PASS: 44 FP intrinsics matched assembly, 256 vectors each");
  return 0;
}
