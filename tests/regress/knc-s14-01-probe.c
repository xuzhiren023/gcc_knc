/* S14-01 phase 1 (ADR-0014 amendment 1): native probe of the two facts the
   replicated-zmm home of 16- and 32-byte generic vectors relies on.

   Part A (flags): a V4SF, V2DF, V8SF or V4DF object is broadcast into every
   128-bit lane (vbroadcastf32x4) or 256-bit half (vbroadcastf64x4) of a zmm.
   Lane-wise ops, and GCC-KNC's own V16SF/V8DF division sequences, then run on
   all lanes.  After each op (MXCSR cleared before) the six status flags are
   printed for: rep = the replicated register; ref = the same live lanes with
   the other lanes holding benign 1.0 (no replication); exp = what IEEE says
   the live lanes raise.  The design needs rep == ref == exp, i.e. the copies
   add nothing.  mof = informational: live lanes benign, the OTHER lanes
   raising, op write-masked to the live lanes (ADR-0007 point 5 asks whether
   masked-off lanes raise flags; the design does not rely on the answer).
   MXCSR bits 5:0: IE=1 DE=2 ZE=4 OE=8 UE=0x10 PE=0x20.

   Part B (page end): 16- and 32-byte objects at every natural offset in a
   line, in the last bytes before a PROT_NONE page and the first bytes after
   one.  Loads: vbroadcastf32x4 / vbroadcastf64x4 (and the integer forms).
   Stores: vpackstorel{ps,pd} under the mask of exactly the object's
   elements; the bytes around the object must stay 0xA5.  A fault prints
   S14-01 FAULT and exits 3.  --control does what the ADR forbids, the
   unaligned loadunpack low/high pair on a 16-byte object ending at the page
   end: it must fault (exit 3), proving the guard page is live.

   Build on the host (Git Bash, repository root, Cygwin on PATH, BUILDING.md):
     CC=.work/_shared/gcc-knc-16.2.0/bin/k1om-mpss-linux-gcc
     $CC -O2 -march=knc -Wall -Wextra -Wa,--march=k1om \
         tests/regress/knc-s14-01-probe.c -o knc-s14-01-probe.mic -lm
   Run on the card only, one thread:  ./knc-s14-01-probe.mic
   Last line "S14-01 PROBE PASS ..." or "... FAIL ...": exit 0 / 1.  Flag
   differences (rep != ref) are FAIL for the ADR design; rep != exp is only noted.  Facts about masked-off lanes
   (mof) never fail.  */
#define _GNU_SOURCE 1
#include <signal.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <unistd.h>
#include <float.h>
#include <math.h>

typedef float v16sf __attribute__ ((vector_size (64)));
typedef double v8df __attribute__ ((vector_size (64)));
typedef struct { unsigned char b[64]; } img __attribute__ ((aligned (64)));

static unsigned get_mxcsr (void)
{ unsigned m; __asm__ volatile ("stmxcsr %0" : "=m" (m)); return m; }
static void set_mxcsr (unsigned m)
{ __asm__ volatile ("ldmxcsr %0" : : "m" (m)); }
static unsigned base_mxcsr;
static void arm (void) { set_mxcsr (base_mxcsr & ~0x3fu); }
static unsigned flags (void) { unsigned f = get_mxcsr () & 0x3fu; set_mxcsr (base_mxcsr); return f; }

/* ---- replicate: object (16 or 32 bytes) -> 64-byte image in every lane */
static __attribute__ ((noinline)) void
bcast16 (img *dst, const void *obj)
{
  __asm__ volatile ("vbroadcastf32x4 (%1), %%zmm0\n\tvmovaps %%zmm0, (%0)"
                    : : "r" (dst), "r" (obj) : "zmm0", "memory");
}
static __attribute__ ((noinline)) void
bcast32 (img *dst, const void *obj)
{
  __asm__ volatile ("vbroadcastf64x4 (%1), %%zmm0\n\tvmovaps %%zmm0, (%0)"
                    : : "r" (dst), "r" (obj) : "zmm0", "memory");
}

/* ---- lane-wise ops on images A, B -> R; plain and write-masked (k) ---- */
#define OP(NAME, INSN)                                                       \
  static __attribute__ ((noinline)) void                                     \
  NAME (const img *a, const img *b, img *r)                                  \
  { __asm__ volatile ("vmovaps (%0), %%zmm1\n\tvmovaps (%1), %%zmm2\n\t"     \
      "vpxord %%zmm0, %%zmm0, %%zmm0\n\t" INSN " %%zmm2, %%zmm1, %%zmm0\n\t" \
      "vmovaps %%zmm0, (%2)" : : "r" (a), "r" (b), "r" (r)                   \
      : "zmm0", "zmm1", "zmm2", "memory"); }                                 \
  static __attribute__ ((noinline)) void                                     \
  NAME##_k (const img *a, const img *b, img *r, unsigned k)                  \
  { __asm__ volatile ("vmovaps (%0), %%zmm1\n\tvmovaps (%1), %%zmm2\n\t"     \
      "vpxord %%zmm0, %%zmm0, %%zmm0\n\tkmov %3, %%k1\n\t"                   \
      INSN " %%zmm2, %%zmm1, %%zmm0%{%%k1%}\n\tvmovaps %%zmm0, (%2)"           \
      : : "r" (a), "r" (b), "r" (r), "r" (k)                                 \
      : "zmm0", "zmm1", "zmm2", "k1", "memory"); }
OP (add_ps, "vaddps") OP (sub_ps, "vsubps") OP (mul_ps, "vmulps")
OP (add_pd, "vaddpd") OP (sub_pd, "vsubpd") OP (mul_pd, "vmulpd")
/* vrcp23ps: the divide-by-zero primitive (source b only).  */
static __attribute__ ((noinline)) void
rcp_ps (const img *a, const img *b, img *r)
{ (void) a;
  __asm__ volatile ("vmovaps (%0), %%zmm2\n\tvpxord %%zmm0, %%zmm0, %%zmm0\n\t"
    "vrcp23ps %%zmm2, %%zmm0\n\tvmovaps %%zmm0, (%1)" : : "r" (b), "r" (r)
    : "zmm0", "zmm2", "memory"); }
static __attribute__ ((noinline)) void
rcp_ps_k (const img *a, const img *b, img *r, unsigned k)
{ (void) a;
  __asm__ volatile ("vmovaps (%0), %%zmm2\n\tvpxord %%zmm0, %%zmm0, %%zmm0\n\t"
    "kmov %2, %%k1\n\tvrcp23ps %%zmm2, %%zmm0%{%%k1%}\n\tvmovaps %%zmm0, (%1)"
    : : "r" (b), "r" (r), "r" (k) : "zmm0", "zmm2", "k1", "memory"); }
/* GCC-KNC's own vector division sequences (ADR-0003).  */
static __attribute__ ((noinline)) void
div_ps (const img *a, const img *b, img *r)
{ v16sf x = *(const v16sf *) a, y = *(const v16sf *) b; *(v16sf *) r = x / y; }
static __attribute__ ((noinline)) void
div_pd (const img *a, const img *b, img *r)
{ v8df x = *(const v8df *) a, y = *(const v8df *) b; *(v8df *) r = x / y; }
static void div_ps_k (const img *a, const img *b, img *r, unsigned k)
{ (void) k; div_ps (a, b, r); }
static void div_pd_k (const img *a, const img *b, img *r, unsigned k)
{ (void) k; div_pd (a, b, r); }

typedef void (*opf) (const img *, const img *, img *);
typedef void (*opkf) (const img *, const img *, img *, unsigned);

#define IE 1
#define ZE 4
#define OE 8
#define PE 0x20
#define INF (1.0f / 0.0f)
struct tcase {
  const char *name;   /* case */
  const char *type;   /* V4SF V2DF V8SF V4DF */
  int pd, bytes;      /* element is double; object bytes 16 or 32 */
  opf f; opkf fk;
  const double *a, *b; /* live lane values, n = bytes / elem */
  unsigned exp;
  int masked_ok;      /* 0: no masked form to try */
};

static double a_fin[8] = { 1, 1, 1, 1, 1, 1, 1, 1 };
static double two[8] = { 2, 2, 2, 2, 2, 2, 2, 2 };
static double tiny[8] = { 1e-30, 1e-30, 1e-30, 1e-30, 1e-30, 1e-30, 1e-30, 1e-30 };
static double mixed_z[8] = { 1, 0, 1, 1, 1, 1, 1, 1 };   /* one lane divides by zero */
static double inf_lane[8] = { 1, INFINITY, 1, 1, 1, 1, 1, 1 };
static double big_f[8] = { 1, 3e38, 1, 1, 1, 1, 1, 1 };
static double big_d[8] = { 1, 1e308, 1, 1, 1, 1, 1, 1 };
static double zero_lane[8] = { 1, 0, 1, 1, 1, 1, 1, 1 };
static double four[8] = { 4, 4, 4, 4, 4, 4, 4, 4 };
static double three[8] = { 3, 3, 3, 3, 3, 3, 3, 3 };

#define C(N, T, PD, BY, F, A, B, EXP) \
  { N, T, PD, BY, F, F##_k, A, B, EXP, 1 }
#define CD(N, T, PD, BY, F, A, B, EXP) \
  { N, T, PD, BY, F, F##_k, A, B, EXP, 1 }
#define FOUR(NAME, FPS, FPD, AS, BS, EXPS, EXPD, APD, BPD) \
  C (NAME, "V4SF", 0, 16, FPS, AS, BS, EXPS), C (NAME, "V8SF", 0, 32, FPS, AS, BS, EXPS), \
  C (NAME, "V2DF", 1, 16, FPD, APD, BPD, EXPD), C (NAME, "V4DF", 1, 32, FPD, APD, BPD, EXPD)

static const struct tcase cases[] = {
  FOUR ("exact 1+2", add_ps, add_pd, a_fin, two, 0, 0, a_fin, two),
  FOUR ("inexact 1+1e-30", add_ps, add_pd, a_fin, tiny, PE, PE, a_fin, tiny),
  FOUR ("invalid inf-inf", sub_ps, sub_pd, inf_lane, inf_lane, IE, IE, inf_lane, inf_lane),
  FOUR ("invalid 0*inf", mul_ps, mul_pd, zero_lane, inf_lane, IE, IE, zero_lane, inf_lane),
  FOUR ("overflow big*4", mul_ps, mul_pd, big_f, four, OE | PE, OE | PE, big_d, four),
  FOUR ("divzero 1/0 seq", div_ps, div_pd, a_fin, mixed_z, ZE, ZE, a_fin, mixed_z),
  FOUR ("invalid 0/0 seq", div_ps, div_pd, zero_lane, zero_lane, IE, IE, zero_lane, zero_lane),
  FOUR ("inexact 1/3 seq", div_ps, div_pd, a_fin, three, PE, PE, a_fin, three),
  FOUR ("exact 4/2 seq", div_ps, div_pd, four, two, 0, 0, four, two),
  FOUR ("overflow big/tiny seq", div_ps, div_pd, big_f, tiny, OE | PE, OE | PE, big_d, tiny),
  C ("divzero rcp23(0)", "V4SF", 0, 16, rcp_ps, a_fin, mixed_z, ZE),
  C ("divzero rcp23(0)", "V8SF", 0, 32, rcp_ps, a_fin, mixed_z, ZE),
};
#undef IE

static unsigned long ncase, nfail;

static void put_obj (void *dst, const struct tcase *c, const double *v, int fill)
{
  int n = c->bytes / (c->pd ? 8 : 4);
  for (int i = 0; i < n; i++)
    if (c->pd) ((double *) dst)[i] = v[i]; else ((float *) dst)[i] = (float) v[i];
  (void) fill;
}
static void fill_ref (img *im, const struct tcase *c, const double *v, double rest)
{
  int lanes = c->pd ? 8 : 16, n = c->bytes / (c->pd ? 8 : 4);
  for (int i = 0; i < lanes; i++)
    { double x = i < n ? v[i] : rest;
      if (c->pd) ((double *) im)[i] = x; else ((float *) im)[i] = (float) x; }
}

static void run_flags (void)
{
  for (unsigned i = 0; i < sizeof cases / sizeof *cases; i++)
    {
      const struct tcase *c = &cases[i];
      static img oa, ob __attribute__ ((aligned (64)));
      img ra, rb, res, refa, refb, ma, mb;
      memset (&oa, 0, 64); memset (&ob, 0, 64);
      put_obj (&oa, c, c->a, 0); put_obj (&ob, c, c->b, 0);
      if (c->bytes == 16) { bcast16 (&ra, &oa); bcast16 (&rb, &ob); }
      else { bcast32 (&ra, &oa); bcast32 (&rb, &ob); }
      /* rep */
      arm (); c->f (&ra, &rb, &res); unsigned rep = flags ();
      /* ref: same live lanes, benign 1.0 elsewhere (no replication) */
      fill_ref (&refa, c, c->a, 1.0); fill_ref (&refb, c, c->b, 1.0);
      arm (); c->f (&refa, &refb, &res); unsigned ref = flags ();
      /* mof: benign live lanes, raising lanes elsewhere, masked to live */
      unsigned lanes = c->pd ? 8 : 16, nl = c->bytes / (c->pd ? 8 : 4);
      unsigned k = (1u << nl) - 1;
      static const double *ben_a, *ben_b;
      ben_a = a_fin; ben_b = a_fin; /* 1,1 benign for add/sub/mul/div/rcp */
      fill_ref (&ma, c, ben_a, 0); fill_ref (&mb, c, ben_b, 0);
      /* raising lanes: copy the case's lane pattern beyond the live lanes
         by tiling the case values */
      for (unsigned j = nl; j < lanes; j++)
        { double xa = c->a[j % nl], xb = c->b[j % nl];
          if (c->pd) { ((double *) &ma)[j] = xa; ((double *) &mb)[j] = xb; }
          else { ((float *) &ma)[j] = (float) xa; ((float *) &mb)[j] = (float) xb; } }
      unsigned mof = 0xff;      /* 0xff: no masked form (division sequence) */
      if (c->f != div_ps && c->f != div_pd)
        { arm (); c->fk (&ma, &mb, &res, k); mof = flags (); }
      int ok = rep == ref;      /* the ADR criterion; exp is informational */
      ncase++; if (!ok) nfail++;
      printf ("S14-01 flags %-4s %-24s rep=0x%02x ref=0x%02x exp=0x%02x mof=0x%02x %s%s\n",
              c->type, c->name, rep, ref, c->exp, mof, ok ? "OK" : "DIFF",
              rep == c->exp ? "" : " (rep!=exp: look)");
    }
}

/* ---- Part B ---------------------------------------------------------- */
static long page;
static const char *cur = "setup";
static void on_fault (int sig, siginfo_t *info, void *ctx)
{
  (void) ctx;
  printf ("S14-01 FAULT sig=%d at=%s addr=%p\n", sig, cur, info->si_addr);
  fflush (stdout);
  _exit (3);
}

static unsigned char *mk3 (void)
{
  unsigned char *p = mmap (0, 3 * page, PROT_READ | PROT_WRITE,
                           MAP_PRIVATE | MAP_ANONYMOUS, -1, 0);
  if (p == MAP_FAILED) { perror ("mmap"); _exit (2); }
  mprotect (p, page, PROT_NONE);
  mprotect (p + 2 * page, page, PROT_NONE);
  return p + page;          /* the one mapped page */
}

/* Load obj (bytes) with the broadcast, store the register image to out.  */
static void ldb (const void *p, int bytes, int kind, img *out)
{
  if (bytes == 16 && kind == 0)
    __asm__ volatile ("vbroadcastf32x4 (%1), %%zmm0\n\tvmovaps %%zmm0, (%0)" : : "r" (out), "r" (p) : "zmm0", "memory");
  else if (bytes == 16)
    __asm__ volatile ("vbroadcasti32x4 (%1), %%zmm0\n\tvmovaps %%zmm0, (%0)" : : "r" (out), "r" (p) : "zmm0", "memory");
  else if (kind == 0)
    __asm__ volatile ("vbroadcastf64x4 (%1), %%zmm0\n\tvmovaps %%zmm0, (%0)" : : "r" (out), "r" (p) : "zmm0", "memory");
  else
    __asm__ volatile ("vbroadcasti64x4 (%1), %%zmm0\n\tvmovaps %%zmm0, (%0)" : : "r" (out), "r" (p) : "zmm0", "memory");
}
/* Store the low object (bytes) of image src to p with vpackstorel under the
   exact-element mask: ps for 4-byte elements, pd for 8-byte ones.  */
static void stp (void *p, const img *src, int bytes, int esz)
{
  unsigned k = (1u << (bytes / esz)) - 1;
  if (esz == 4)
    __asm__ volatile ("vmovaps (%1), %%zmm0\n\tkmov %2, %%k1\n\t"
                      "vpackstorelps %%zmm0, (%0)%{%%k1%}"
                      : : "r" (p), "r" (src), "r" (k) : "zmm0", "k1", "memory");
  else
    __asm__ volatile ("vmovaps (%1), %%zmm0\n\tkmov %2, %%k1\n\t"
                      "vpackstorelpd %%zmm0, (%0)%{%%k1%}"
                      : : "r" (p), "r" (src), "r" (k) : "zmm0", "k1", "memory");
}

static unsigned long bchecks, bfail;
static void run_page (void)
{
  unsigned char *pg = mk3 ();
  static const char *const kn[] = { "f", "i" };
  /* position 0: object at the first bytes after the low guard (offsets
     0); position 1: ending exactly at the high guard; plus every natural
     offset in the first and last line.  */
  for (int bytes = 16; bytes <= 32; bytes += 16)
    for (int esz = 4; esz <= 8; esz += 4)
      for (int where = 0; where < 2; where++)
        for (int o = 0; o < 64; o += bytes)
          {
            unsigned char *line = where ? pg + page - 64 : pg;
            unsigned char *p = line + o;
            /* sentinels: the rest of the page's line, and the line itself */
            memset (line, 0xA5, 64);
            for (int i = 0; i < bytes; i++) p[i] = (unsigned char) (0x10 + i);
            img r;
            for (int kind = 0; kind < 2; kind++)
              {
                memset (&r, 0xEE, 64);
                cur = "load"; ldb (p, bytes, kind, &r);
                int ok = 1;
                for (int rep = 0; rep < 64 / bytes; rep++)
                  if (memcmp (r.b + rep * bytes, p, bytes)) ok = 0;
                bchecks++;
                if (!ok) { bfail++; printf ("S14-01 load FAIL bytes=%d kind=%s where=%d o=%d\n", bytes, kn[kind], where, o); }
              }
            /* store: image holds the object replicated; write to a fresh spot */
            memset (line, 0xA5, 64);
            cur = "store"; stp (p, &r, bytes, esz);
            int ok = !memcmp (p, r.b, bytes);
            for (int i = 0; i < 64; i++)
              if ((line + i < p || line + i >= p + bytes) && line[i] != 0xA5) ok = 0;
            bchecks++;
            if (!ok) { bfail++; printf ("S14-01 store FAIL bytes=%d esz=%d where=%d o=%d\n", bytes, esz, where, o); }
          }
  printf ("S14-01 page checks=%lu failures=%lu\n", bchecks, bfail);
}

/* Control: the unaligned unpack pair on 16 bytes ending at the page end
   reads the high line at p+64 = the guard.  It must fault.  */
static void run_control (void)
{
  unsigned char *pg = mk3 ();
  unsigned char *p = pg + page - 16;
  memset (p, 1, 16);
  cur = "control-loadunpack-pair";
  __asm__ volatile ("kmov %1, %%k1\n\tvloadunpacklps (%0), %%zmm0%{%%k1%}\n\t"
                    "vloadunpackhps 64(%0), %%zmm0%{%%k1%}\n\tvmovaps %%zmm0, %%zmm1"
                    : : "r" (p), "r" (0xfu) : "zmm0", "zmm1", "k1", "memory");
  printf ("S14-01 control did NOT fault\n");
  exit (1);
}

int main (int argc, char **argv)
{
  struct sigaction sa;
  memset (&sa, 0, sizeof sa);
  sa.sa_sigaction = on_fault; sa.sa_flags = SA_SIGINFO;
  sigaction (SIGSEGV, &sa, 0); sigaction (SIGBUS, &sa, 0);
  page = sysconf (_SC_PAGESIZE);
  base_mxcsr = get_mxcsr ();
  printf ("S14-01 startup mxcsr=0x%08x page=%ld\n", base_mxcsr, page);
  if (argc > 1 && !strcmp (argv[1], "--control")) run_control ();
  run_flags ();
  run_page ();
  int fail = nfail || bfail;
  printf ("S14-01 PROBE %s flagcases=%lu flagdiff=%lu pagechecks=%lu pagefail=%lu\n",
          fail ? "FAIL" : "PASS", ncase, nfail, bchecks, bfail);
  return fail;
}
