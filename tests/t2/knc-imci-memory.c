/* Copyright (C) 2026 GCC-KNC contributors
   SPDX-License-Identifier: GPL-3.0-or-later WITH GCC-exception-3.1 */
/* Link with the scan functions from tests/t1/knc-imci-memory.c.  */
#include <zmmintrin.h>
#include <stdint.h>
#include <stdio.h>

typedef union {
  __m512i bits;
  uint32_t word[16];
} line;

typedef void operation (void *, const void *, unsigned);
struct test_case {
  const char *name;
  operation *intrinsic;
  operation *reference;
};

/* R27 ch. 6 pp. 132-143, 375-398, 459-460 (verified, early KNC ISA).
   Model the whole destination as read/write so the comparison also covers
   masked lanes and bytes beyond the end of a narrowing store.  */
#define REF_LOAD(NAME, INSN, CONV, MASK)                                  \
  extern operation test_##NAME;                                           \
  static void ref_##NAME (void *dst, const void *src, unsigned mask)       \
  {                                                                       \
    __m512i value = ((line *) dst)->bits;                                 \
    __asm__ (INSN " %1" CONV ", %g0" MASK                                  \
             : "+YJ" (value) : "m" (*(const line *) src),                  \
               "YL" ((__mmask16) mask));                                  \
    ((line *) dst)->bits = value;                                         \
  }

#define REF_STORE(NAME, INSN, CONV, MASK)                                 \
  extern operation test_##NAME;                                           \
  static void ref_##NAME (void *dst, const void *src, unsigned mask)       \
  {                                                                       \
    __asm__ (INSN " %g1" CONV ", %0" MASK                                  \
             : "+m" (*(line *) dst) : "YJ" (((const line *) src)->bits),   \
               "YL" ((__mmask16) mask));                                  \
  }

#define MASKED "%{%2%}"
REF_LOAD (load_epi32, "vmovdqa32", "", "")
REF_LOAD (mask_load_epi32, "vmovdqa32", "", MASKED)
REF_STORE (store_epi32, "vmovdqa32", "", "")
REF_STORE (mask_store_epi32, "vmovdqa32", "", MASKED)
REF_LOAD (extload_epi32, "vpbroadcastd", "%{uint16%}", "")
REF_LOAD (mask_extload_epi32, "vbroadcasti32x4", "%{sint8%}", MASKED)
REF_STORE (extstore_epi32, "vmovdqa32", "%{sint16%}", "")
REF_STORE (mask_extstore_epi32, "vmovdqa32", "%{uint8%}", MASKED)
REF_LOAD (load_epi64, "vmovdqa64", "", "")
REF_LOAD (mask_load_epi64, "vmovdqa64", "", MASKED)
REF_STORE (store_epi64, "vmovdqa64", "", "")
REF_STORE (mask_store_epi64, "vmovdqa64", "", MASKED)
REF_STORE (extstore_epi64, "vmovdqa64", "", "")
REF_STORE (mask_extstore_epi64, "vmovdqa64", "", MASKED)
REF_LOAD (load_ps, "vmovaps", "", "")
REF_LOAD (mask_load_ps, "vmovaps", "", MASKED)
REF_STORE (store_ps, "vmovaps", "", "")
REF_STORE (mask_store_ps, "vmovaps", "", MASKED)
REF_LOAD (extload_ps, "vmovaps", "%{float16%}", "")
REF_LOAD (mask_extload_ps, "vbroadcastss", "%{sint16%}", MASKED)
REF_STORE (extstore_ps, "vmovaps", "%{uint16%}", "")
REF_STORE (mask_extstore_ps, "vmovaps", "%{float16%}", MASKED)
REF_STORE (storenr_ps, "vmovnraps", "", "")
REF_STORE (storenrngo_ps, "vmovnrngoaps", "", "")
REF_LOAD (load_pd, "vmovapd", "", "")
REF_LOAD (mask_load_pd, "vmovapd", "", MASKED)
REF_STORE (store_pd, "vmovapd", "", "")
REF_STORE (mask_store_pd, "vmovapd", "", MASKED)
REF_STORE (extstore_pd, "vmovapd", "", "")
REF_STORE (mask_extstore_pd, "vmovapd", "", MASKED)
REF_STORE (storenr_pd, "vmovnrapd", "", "")
REF_STORE (storenrngo_pd, "vmovnrngoapd", "", "")

#define CASE(NAME) { #NAME, test_##NAME, ref_##NAME }
static const struct test_case operations[] = {
  CASE (load_epi32), CASE (mask_load_epi32),
  CASE (store_epi32), CASE (mask_store_epi32),
  CASE (extload_epi32), CASE (mask_extload_epi32),
  CASE (extstore_epi32), CASE (mask_extstore_epi32),
  CASE (load_epi64), CASE (mask_load_epi64),
  CASE (store_epi64), CASE (mask_store_epi64),
  CASE (extstore_epi64), CASE (mask_extstore_epi64),
  CASE (load_ps), CASE (mask_load_ps),
  CASE (store_ps), CASE (mask_store_ps),
  CASE (extload_ps), CASE (mask_extload_ps),
  CASE (extstore_ps), CASE (mask_extstore_ps),
  CASE (storenr_ps), CASE (storenrngo_ps),
  CASE (load_pd), CASE (mask_load_pd),
  CASE (store_pd), CASE (mask_store_pd),
  CASE (extstore_pd), CASE (mask_extstore_pd),
  CASE (storenr_pd), CASE (storenrngo_pd),
};

static uint32_t
next_word (uint32_t *state)
{
  uint32_t x = *state;
  x ^= x << 13;
  x ^= x >> 17;
  x ^= x << 5;
  return *state = x;
}

extern int narrow_with_tail (unsigned char *, const __m512i *);
extern void merge_sint8 (signed char *, const __m512i *, const __m512i *,
                         __mmask16);
extern void broadcast_bytes (__m512 *, unsigned char *, unsigned char);
extern void upconvert_words (__m512 *, const unsigned short *);

static int
check_memory_model (void)
{
  line first, second;
  unsigned char bytes[64] __attribute__ ((aligned (64))) = {0, 128, 255, 1};
  signed char merged[16] __attribute__ ((aligned (16))) = {0};
  unsigned short words[16] __attribute__ ((aligned (32)));
  __m512 result;
  const unsigned mask = 0x5555;

  for (int i = 0; i < 16; ++i)
    {
      first.word[i] = 20 * i - 160;
      second.word[i] = 160 - 20 * i;
      words[i] = 4369 * i;
    }

  /* The fourth byte feeds lanes 3, 7, 11 and 15 before it is cleared.  */
  broadcast_bytes (&result, bytes, 251);
  const unsigned char expected_bytes[4] = {0, 128, 255, 251};
  for (unsigned i = 0; i < 16; ++i)
    if (result[i] != (float) expected_bytes[i % 4])
      {
        printf ("uint8 broadcast lane %u: %g != %u\n", i,
                (double) result[i], (unsigned) expected_bytes[i % 4]);
        return 0;
      }

  upconvert_words (&result, words);
  for (unsigned i = 0; i < 16; ++i)
    if (result[i] != (float) words[i])
      {
        printf ("uint16 upconvert lane %u: %g != %u\n", i,
                (double) result[i], (unsigned) words[i]);
        return 0;
      }

  int tail = narrow_with_tail (bytes, &first.bits);
  if (tail != 7 || bytes[20] != 7)
    {
      printf ("narrow store tail: returned %d, byte 20 is %u\n",
              tail, (unsigned) bytes[20]);
      return 0;
    }

  merge_sint8 (merged, &first.bits, &second.bits, mask);
  for (int i = 0; i < 16; ++i)
    {
      int value = mask & (1u << i) ? 160 - 20 * i : 20 * i - 160;
      int expected = value < -128 ? -128 : value > 127 ? 127 : value;
      if (merged[i] != expected)
        {
          printf ("sint8 store lane %d: %d != %d\n", i, merged[i], expected);
          return 0;
        }
    }
  return 1;
}

int
main (void)
{
  static const uint32_t edges[] = {
    0, 1, 0xffffffff, 0x80000000, 0x7fffffff, 0xffff8000, 0x00007fff,
    0x007f0080, 0x3f800000, 0x7f800000, 0xff800000, 0x7fc01234,
    0x7f800001, 0x7c003c00, 0x00008000, 0xffff0001
  };
  static const unsigned masks[] = {0, 0xffff, 0x5555, 0xaaaa, 1, 0x8080};
  uint32_t state = 0x39ced031;
  for (unsigned sample = 0; sample < 256; ++sample)
    {
      line source, initial;
      unsigned mask = sample < sizeof masks / sizeof masks[0]
                      ? masks[sample] : next_word (&state) & 0xffff;
      for (unsigned j = 0; j < 16; ++j)
        {
          source.word[j] = sample < 16 ? edges[(sample + j) % 16]
                                       : next_word (&state);
          initial.word[j] = next_word (&state);
        }
      for (unsigned i = 0; i < sizeof operations / sizeof operations[0]; ++i)
        {
          line got = initial, expected = initial;
          operations[i].intrinsic (&got, &source, mask);
          operations[i].reference (&expected, &source, mask);
          /* Finish NGO writes before reading or reusing either line.  */
          __sync_synchronize ();
          for (unsigned j = 0; j < 16; ++j)
            if (got.word[j] != expected.word[j])
              {
                printf ("%s sample %u mask %04x word %u: %08x != %08x\n",
                        operations[i].name, sample, mask, j,
                        got.word[j], expected.word[j]);
                return 1;
              }
        }
    }
  if (!check_memory_model ())
    return 1;
  puts ("PASS: 32 IMCI memory intrinsics, 256 samples each; memory model and conversions");
  return 0;
}
