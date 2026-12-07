/* Copyright (C) 2026 GCC-KNC contributors
   SPDX-License-Identifier: GPL-3.0-or-later WITH GCC-exception-3.1 */
/* Link with tests/t1/knc-imci-mask.c. */
#include <stdint.h>
#include <stdio.h>

typedef uint16_t mask;

static int
equal (const char *name, unsigned sample, uint64_t got, uint64_t ref,
       uint64_t expected)
{
  if (got == ref && ref == expected)
    return 1;
  printf ("%s sample %u: intrinsic %016llx asm %016llx expected %016llx\n",
          name, sample, (unsigned long long) got, (unsigned long long) ref,
          (unsigned long long) expected);
  return 0;
}

/* R27 ch. 6 pp. 79-105, verified in the early KNC specification.
   The kmovlhb mapping is an inference from the inventory. */
#define BINARY(name, insn, expected)                                    \
  do {                                                                  \
    extern mask imci_##name (mask, mask);                               \
    mask ref = a;                                                       \
    __asm__ (insn " %1, %0" : "+YK" (ref) : "YK" (b));                  \
    if (!equal (#name, sample, imci_##name (a, b), ref, (mask) (expected))) \
      return 0;                                                         \
  } while (0)

static int
check_pair (mask a, mask b, unsigned sample)
{
  BINARY (kand, "kand", a & b);
  BINARY (kandn, "kandn", ~a & b);
  BINARY (kandnr, "kandnr", a & ~b);
  BINARY (kor, "kor", a | b);
  BINARY (kxor, "kxor", a ^ b);
  BINARY (kxnor, "kxnor", ~(a ^ b));
  BINARY (kmerge2l1h, "kmerge2l1h", (b << 8) | (a >> 8));
  BINARY (kmerge2l1l, "kmerge2l1l", (b << 8) | (a & 255));
  BINARY (kmovlhb, "kmerge2l1l", (b << 8) | (a & 255));

  extern mask imci_knot (mask), imci_kmov (mask);
  mask inverted, copied;
  __asm__ ("knot %1, %0" : "=YK" (inverted) : "YK" (a));
  __asm__ ("kmov %1, %0" : "=YK" (copied) : "YK" (a));

  extern int imci_kortestz (mask, mask), imci_kortestc (mask, mask);
  unsigned char zero, carry;
  __asm__ ("kortest %3, %2\n\tsetz %0\n\tsetc %1"
           : "=q" (zero), "=q" (carry) : "YK" (a), "YK" (b) : "cc");

  extern long long imci_kconcatlo_64 (mask, mask), imci_kconcathi_64 (mask, mask);
  uint64_t hi, lo, packed = ((uint64_t) a << 16) | b;
  __asm__ ("kconcatl %2, %1, %0" : "=r" (lo) : "YK" (a), "YK" (b));
  __asm__ ("kconcath %2, %1, %0" : "=r" (hi) : "YK" (a), "YK" (b));

  return equal ("knot", sample, imci_knot (a), inverted, (mask) ~a)
    && equal ("kmov", sample, imci_kmov (a), copied, a)
    && equal ("kortestz", sample, imci_kortestz (a, b), zero, (a | b) == 0)
    && equal ("kortestc", sample, imci_kortestc (a, b), carry, (a | b) == 65535)
    && equal ("kconcatlo_64", sample, imci_kconcatlo_64 (a, b), lo, packed)
    && equal ("kconcathi_64", sample, imci_kconcathi_64 (a, b), hi, packed << 32);
}

static int
check_word (uint64_t word, unsigned sample)
{
  extern mask imci_int2mask (int), imci_kextract_64 (long long, unsigned);
  extern int imci_mask2int (mask);
  mask k = word, narrowed;
  int x = (int) word, widened;
  __asm__ ("kmov %1, %0" : "=YK" (narrowed) : "r" (x));
  __asm__ ("kmov %1, %0" : "=r" (widened) : "YK" (k));
  if (!equal ("int2mask", sample, imci_int2mask (x), narrowed, k)
      || !equal ("mask2int", sample, imci_mask2int (k), widened, k))
    return 0;

#define EXTRACT(field)                                                   \
  do {                                                                   \
    mask ref;                                                            \
    __asm__ ("kextract $" #field ", %1, %0" : "=YK" (ref) : "r" (word)); \
    if (!equal ("kextract_64[" #field "]", sample,                       \
                imci_kextract_64 (word, field), ref,                     \
                (mask) (word >> (16 * field))))                          \
      return 0;                                                          \
  } while (0)
  EXTRACT (0);
  EXTRACT (1);
  EXTRACT (2);
  EXTRACT (3);
  return 1;
}

int
main (void)
{
  static const mask edges[] = {0, 1, 0x8000, 0xffff, 0xaaaa, 0x5555, 0x12ef};
  const unsigned count = sizeof edges / sizeof edges[0];
  unsigned sample = 0;
  for (unsigned i = 0; i < count; ++i)
    for (unsigned j = 0; j < count; ++j, ++sample)
      {
        uint64_t pair = ((uint64_t) edges[i] << 16) | edges[j];
        if (!check_pair (edges[i], edges[j], sample)
            || !check_word ((pair << 32) | (uint32_t) ~pair, sample))
          return 1;
      }

  uint64_t state = UINT64_C (0x365aad9bcef41827);
  for (unsigned i = 0; i < 256; ++i, ++sample)
    {
      state ^= state << 13;
      state ^= state >> 7;
      state ^= state << 17;
      if (!check_pair ((mask) state, (mask) (state >> 16), sample)
          || !check_word (state, sample))
        return 1;
    }
  printf ("PASS: 18 IMCI mask intrinsics, %u samples\n", sample);
  return 0;
}
