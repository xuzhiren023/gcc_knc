/* Copyright (C) 2026 GCC-KNC contributors
   SPDX-License-Identifier: GPL-3.0-or-later WITH GCC-exception-3.1 */
/* Link with tests/t1/knc-imci-int32.c. */
#include <zmmintrin.h>
#include <stdint.h>
#include <stdio.h>

typedef union {
  __m512i v;
  uint32_t lane[16];
} words;

static uint32_t
next_word (uint32_t *state)
{
  uint32_t x = *state;
  x ^= x << 13;
  x ^= x >> 17;
  x ^= x << 5;
  return *state = x;
}

typedef void binary (__m512i *, const __m512i *, const __m512i *);

#define CHECK(name, insn, op)                                               \
  extern binary imci_##name;                                                \
  static int check_##name (const words *a, const words *b, unsigned sample)  \
  {                                                                         \
    words got, ref;                                                         \
    imci_##name (&got.v, &a->v, &b->v);                                     \
    __asm__ (insn " %g2, %g1, %g0" : "=YJ" (ref.v)                          \
             : "YJ" (a->v), "YJ" (b->v));                                   \
    for (unsigned i = 0; i < 16; ++i)                                       \
      {                                                                     \
        uint32_t expected = a->lane[i] op b->lane[i];                       \
        if (got.lane[i] != ref.lane[i] || got.lane[i] != expected)          \
          {                                                                 \
            printf (#name " sample %u lane %u: builtin %08x asm %08x "      \
                    "scalar %08x\n", sample, i, got.lane[i], ref.lane[i],   \
                    expected);                                              \
            return 0;                                                       \
          }                                                                 \
      }                                                                     \
    return 1;                                                               \
  }

/* R27 ch. 6, verified in the early KNC ISA. */
CHECK (add, "vpaddd", +)    /* pp. 432–433 */
CHECK (sub, "vpsubd", -)    /* pp. 556–557 */
CHECK (mullo, "vpmulld", *) /* pp. 515–516 */
CHECK (and, "vpandd", &)    /* pp. 441–442 */
CHECK (or, "vpord", |)      /* pp. 518–519 */
CHECK (xor, "vpxord", ^)    /* pp. 571–572 */

int
main (void)
{
  static const uint32_t edges[] = {0, 1, 0x80000000u, UINT32_MAX};
  uint32_t state = 0x29b74e31u;
  for (unsigned sample = 0; sample < 256; ++sample)
    {
      words a, b;
      for (unsigned lane = 0; lane < 16; ++lane)
        {
          a.lane[lane] = sample ? next_word (&state) : edges[lane / 4];
          b.lane[lane] = sample ? next_word (&state) : edges[lane % 4];
        }
      if (!check_add (&a, &b, sample) || !check_sub (&a, &b, sample)
          || !check_mullo (&a, &b, sample) || !check_and (&a, &b, sample)
          || !check_or (&a, &b, sample) || !check_xor (&a, &b, sample))
        return 1;
    }
  puts ("PASS: six IMCI int32 intrinsics, 256 vectors each");
  return 0;
}
