/* S15-12: histogram forms for the knc-twin model (no card probe staged).
   hist_scalar: h[idx[i]]++ as GCC-KNC compiles it (the NPB-IS key-population shape).
   hist_priv:   lane privatization, table laid out [bin][16 lanes]: no two lanes of one vector touch one element,
                so gather, add, scatter is exact without conflict detection; the 16 copies are summed afterwards.
   hist_sgc:    scatter-then-gather check on the shared table: each round scatters lane ids to tag[idx], gathers them
                back, and updates only the lanes that read their own id (one lane per distinct bin), until no lane is
                pending. Integer only here (rounds apply duplicates highest lane first).
   n is a multiple of 16; idx and the tables are 64-byte aligned. */
#include <stdint.h>

void hist_scalar(int *restrict h, const int *restrict idx, long n)
{
  for (long i = 0; i < n; i++)
    h[idx[i]]++;
}

static const int iota[16] __attribute__((aligned(64))) = {0,1,2,3,4,5,6,7,8,9,10,11,12,13,14,15};
static const int ones[16] __attribute__((aligned(64))) = {1,1,1,1,1,1,1,1,1,1,1,1,1,1,1,1};

void hist_priv(int *restrict hp, const int *restrict idx, long n)
{
  __asm__ volatile(
    "vmovdqa32 %3, %%zmm2\n\t"
    "vmovdqa32 %4, %%zmm4\n\t"
    "1:\n\t"
    "vmovdqa32 (%1), %%zmm1\n\t"
    "vpslld $4, %%zmm1, %%zmm1\n\t"
    "vpaddd %%zmm2, %%zmm1, %%zmm1\n\t"
    "movl $65535, %%r8d\n\t"
    "kmov %%r8d, %%k1\n\t"
    "2:\n\t"
    "vpgatherdd (%0,%%zmm1,4), %%zmm3%{%%k1%}\n\t"
    "jknzd 2b, %%k1\n\t"
    "vpaddd %%zmm4, %%zmm3, %%zmm3\n\t"
    "kmov %%r8d, %%k2\n\t"
    "3:\n\t"
    "vpscatterdd %%zmm3, (%0,%%zmm1,4)%{%%k2%}\n\t"
    "jknzd 3b, %%k2\n\t"
    "addq $64, %1\n\t"
    "subq $16, %2\n\t"
    "jne 1b\n\t"
    : "+r"(hp), "+r"(idx), "+r"(n)
    : "m"(iota), "m"(ones)
    : "memory", "r8", "zmm1", "zmm2", "zmm3", "zmm4", "k1", "k2");
}

void hist_sgc(int *restrict h, int *restrict tag, const int *restrict idx, long n)
{
  __asm__ volatile(
    "vmovdqa32 %4, %%zmm2\n\t"
    "vmovdqa32 %5, %%zmm4\n\t"
    "1:\n\t"
    "vmovdqa32 (%2), %%zmm1\n\t"
    "movl $65535, %%r8d\n\t"
    "kmov %%r8d, %%k1\n\t"
    "2:\n\t"
    "kmov %%k1, %%k2\n\t"
    "3:\n\t"
    "vpscatterdd %%zmm2, (%1,%%zmm1,4)%{%%k2%}\n\t"
    "jknzd 3b, %%k2\n\t"
    "kmov %%k1, %%k3\n\t"
    "4:\n\t"
    "vpgatherdd (%1,%%zmm1,4), %%zmm5%{%%k3%}\n\t"
    "jknzd 4b, %%k3\n\t"
    "vpcmpeqd %%zmm2, %%zmm5, %%k4%{%%k1%}\n\t"
    "kmov %%k4, %%k5\n\t"
    "kmov %%k4, %%k6\n\t"
    "5:\n\t"
    "vpgatherdd (%0,%%zmm1,4), %%zmm3%{%%k5%}\n\t"
    "jknzd 5b, %%k5\n\t"
    "vpaddd %%zmm4, %%zmm3, %%zmm3\n\t"
    "6:\n\t"
    "vpscatterdd %%zmm3, (%0,%%zmm1,4)%{%%k6%}\n\t"
    "jknzd 6b, %%k6\n\t"
    "kandn %%k1, %%k4\n\t"
    "kmov %%k4, %%k1\n\t"
    "jknzd 2b, %%k1\n\t"
    "addq $64, %2\n\t"
    "subq $16, %3\n\t"
    "jne 1b\n\t"
    : "+r"(h), "+r"(tag), "+r"(idx), "+r"(n)
    : "m"(iota), "m"(ones)
    : "memory", "r8", "zmm1", "zmm2", "zmm3", "zmm4", "zmm5", "k1", "k2", "k3", "k4", "k5", "k6");
}
