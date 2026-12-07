/* S15-13: three forms of a product loop over records of S doubles (S = 5, 7, 9), four fields used, for the
   knc-twin model (no card probe staged). The record shape of knc-boinc S13-07's quadrature intervals
   (seven doubles, coef1 and f[0..2] used) is S = 7:  o_k[i] = (c_k * r[i].v[k+1]) * r[i].v[0], k = 0, 1, 2.
     recS_scalar  the C loop as GCC-KNC compiles it today (x87; the vectorizer rejects the group of S)
     recS_gather  one vgatherdpd per field per 8 records (index {0, S, ..., 7S}, scale 8) in its jknzd loop
     recS_elem    elementwise: one masked vbroadcastsd per field per record (lane j under mask 1 << j)
   Each gather's mask is set to 0xff from a register (the 8-lane forms complete bits 7:0).
   Both vector forms do the same two roundings per output as the scalar form (binary64 multiply, no
   contraction). n is a multiple of 8; the outputs are 64-byte aligned. */

#define CONSTS static const double c1 = 0.55555555555, c2 = 0.88888888888, c3 = 0.55555555555;

#define SCALAR(S)                                                                                          \
  void rec##S##_scalar(double *restrict o0, double *restrict o1, double *restrict o2,                     \
                       const double *restrict r, long n)                                                  \
  {                                                                                                       \
    CONSTS                                                                                                \
    for (long i = 0; i < n; i++) {                                                                        \
      double w = r[S * i];                                                                                \
      o0[i] = c1 * r[S * i + 1] * w;                                                                      \
      o1[i] = c2 * r[S * i + 2] * w;                                                                      \
      o2[i] = c3 * r[S * i + 3] * w;                                                                      \
    }                                                                                                     \
  }

static const double cvec[3] __attribute__((aligned(64))) = {0.55555555555, 0.88888888888, 0.55555555555};

#define GATHER1(OFF, Z, K)                                                                                \
  "kmov %%r9d, %%" K "\n\t"                                                                               \
  "1:\n\t"                                                                                                \
  "vgatherdpd " OFF "(%3,%%zmm7,8), %%" Z "%{%%" K "%}\n\t"                                               \
  "jknzd 1b, %%" K "\n\t"

#define BODY_MUL                                                                                          \
  "vmulpd (%5)%{1to8%}, %%zmm1, %%zmm1\n\t"                                                               \
  "vmulpd 8(%5)%{1to8%}, %%zmm2, %%zmm2\n\t"                                                              \
  "vmulpd 16(%5)%{1to8%}, %%zmm3, %%zmm3\n\t"                                                             \
  "vmulpd %%zmm0, %%zmm1, %%zmm1\n\t"                                                                     \
  "vmulpd %%zmm0, %%zmm2, %%zmm2\n\t"                                                                     \
  "vmulpd %%zmm0, %%zmm3, %%zmm3\n\t"                                                                     \
  "vmovapd %%zmm1, (%0)\n\t"                                                                              \
  "vmovapd %%zmm2, (%1)\n\t"                                                                              \
  "vmovapd %%zmm3, (%2)\n\t"                                                                              \
  "addq $64, %0\n\t"                                                                                      \
  "addq $64, %1\n\t"                                                                                      \
  "addq $64, %2\n\t"

#define GATHER(S)                                                                                         \
  static const int idx##S[16] __attribute__((aligned(64))) = {0, S, 2 * S, 3 * S, 4 * S, 5 * S, 6 * S,     \
                                                               7 * S, 0, 0, 0, 0, 0, 0, 0, 0};            \
  void rec##S##_gather(double *restrict o0, double *restrict o1, double *restrict o2,                     \
                       const double *restrict r, long n)                                                  \
  {                                                                                                       \
    __asm__ volatile(                                                                                     \
      "vmovdqa32 (%6), %%zmm7\n\t"                                                                        \
      "movl $255, %%r9d\n\t"                                                                              \
      "2:\n\t"                                                                                            \
      GATHER1("0", "zmm0", "k1")                                                                          \
      GATHER1("8", "zmm1", "k2")                                                                          \
      GATHER1("16", "zmm2", "k3")                                                                         \
      GATHER1("24", "zmm3", "k4")                                                                         \
      BODY_MUL                                                                                            \
      "addq $" #S "*64, %3\n\t"                                                                           \
      "subq $8, %4\n\t"                                                                                   \
      "jnz 2b\n\t"                                                                                        \
      : "+r"(o0), "+r"(o1), "+r"(o2), "+r"(r), "+r"(n)                                                    \
      : "r"(cvec), "r"(idx##S)                                                                            \
      : "memory", "r9", "zmm0", "zmm1", "zmm2", "zmm3", "zmm7", "k1", "k2", "k3", "k4");                        \
  }

/* lane j of field F (byte offset 8F) comes from record j: one masked broadcast each, mask k_j = 1 << j;
   lane 0 is written by the unmasked broadcast, which the seven masked ones then overwrite lane by lane. */
#define LANES(S, F, Z)                                                                                    \
  "vbroadcastsd 8*" #F "(%3), %%" Z "\n\t"                                                                \
  "vbroadcastsd 8*(" #S "*1+" #F ")(%3), %%" Z "%{%%k1%}\n\t"                                             \
  "vbroadcastsd 8*(" #S "*2+" #F ")(%3), %%" Z "%{%%k2%}\n\t"                                             \
  "vbroadcastsd 8*(" #S "*3+" #F ")(%3), %%" Z "%{%%k3%}\n\t"                                             \
  "vbroadcastsd 8*(" #S "*4+" #F ")(%3), %%" Z "%{%%k4%}\n\t"                                             \
  "vbroadcastsd 8*(" #S "*5+" #F ")(%3), %%" Z "%{%%k5%}\n\t"                                             \
  "vbroadcastsd 8*(" #S "*6+" #F ")(%3), %%" Z "%{%%k6%}\n\t"                                             \
  "vbroadcastsd 8*(" #S "*7+" #F ")(%3), %%" Z "%{%%k7%}\n\t"

#define ELEM(S)                                                                                           \
  void rec##S##_elem(double *restrict o0, double *restrict o1, double *restrict o2,                       \
                     const double *restrict r, long n)                                                    \
  {                                                                                                       \
    __asm__ volatile(                                                                                     \
      "movl $2, %%eax\n\tkmov %%eax, %%k1\n\t"                                                            \
      "movl $4, %%eax\n\tkmov %%eax, %%k2\n\t"                                                            \
      "movl $8, %%eax\n\tkmov %%eax, %%k3\n\t"                                                            \
      "movl $16, %%eax\n\tkmov %%eax, %%k4\n\t"                                                           \
      "movl $32, %%eax\n\tkmov %%eax, %%k5\n\t"                                                           \
      "movl $64, %%eax\n\tkmov %%eax, %%k6\n\t"                                                           \
      "movl $128, %%eax\n\tkmov %%eax, %%k7\n\t"                                                          \
      "2:\n\t"                                                                                            \
      LANES(S, 0, "zmm0")                                                                                 \
      LANES(S, 1, "zmm1")                                                                                 \
      LANES(S, 2, "zmm2")                                                                                 \
      LANES(S, 3, "zmm3")                                                                                 \
      BODY_MUL                                                                                            \
      "addq $" #S "*64, %3\n\t"                                                                           \
      "subq $8, %4\n\t"                                                                                   \
      "jnz 2b\n\t"                                                                                        \
      : "+r"(o0), "+r"(o1), "+r"(o2), "+r"(r), "+r"(n)                                                    \
      : "r"(cvec)                                                                                         \
      : "memory", "rax", "zmm0", "zmm1", "zmm2", "zmm3", "k1", "k2", "k3", "k4", "k5", "k6", "k7");       \
  }

/* elementwise as GCC-KNC lowers a vector built from scalars today (the one-field stride loops it does vectorize,
   e.g. o[i] = 2 * r[i].v[6]): each lane through x87 (fldl, fstpl to a 64-byte stack slot), then one vector load */
#define X87LANE(S, F, J) "fldl 8*(" #S "*" #J "+" #F ")(%3)\n\tfstpl 8*" #J "(%6)\n\t"
#define X87LANES(S, F, Z)                                                                                 \
  X87LANE(S, F, 0) X87LANE(S, F, 1) X87LANE(S, F, 2) X87LANE(S, F, 3)                                     \
  X87LANE(S, F, 4) X87LANE(S, F, 5) X87LANE(S, F, 6) X87LANE(S, F, 7)                                     \
  "vmovapd (%6), %%" Z "\n\t"

#define X87ELEM(S)                                                                                        \
  void rec##S##_x87elem(double *restrict o0, double *restrict o1, double *restrict o2,                    \
                        const double *restrict r, long n)                                                 \
  {                                                                                                       \
    double slot[8] __attribute__((aligned(64)));                                                          \
    __asm__ volatile(                                                                                     \
      "2:\n\t"                                                                                            \
      X87LANES(S, 0, "zmm0")                                                                              \
      X87LANES(S, 1, "zmm1")                                                                              \
      X87LANES(S, 2, "zmm2")                                                                              \
      X87LANES(S, 3, "zmm3")                                                                              \
      BODY_MUL                                                                                            \
      "addq $" #S "*64, %3\n\t"                                                                           \
      "subq $8, %4\n\t"                                                                                   \
      "jnz 2b\n\t"                                                                                        \
      : "+r"(o0), "+r"(o1), "+r"(o2), "+r"(r), "+r"(n)                                                    \
      : "r"(cvec), "r"(slot)                                                                              \
      : "memory", "zmm0", "zmm1", "zmm2", "zmm3");                                                        \
  }

#define FORMS(S) SCALAR(S) GATHER(S) ELEM(S) X87ELEM(S)
FORMS(5)
FORMS(7)
FORMS(9)
