/* S15-06 card probe: what the KNC scalar bit-count instructions compute, flags included.

   The ISA manual (R27) is not on the build host, so the semantics of POPCNT, LZCNT, TZCNT and TZCNTI
   are measured here instead of read.  Encodings come from the k1om assembler: all four are VEX-encoded
   register-to-register instructions in 32- and 64-bit forms (docs/research/s15-06-bitcount.md).

   Built by `python3.12.exe tools/s15_06_bitcount.py stage` (-O2 -march=knc; round 1 with gcc-knc-16.2.0-4,
   round 2 with the same driver on slot 1's compilers).
   The instructions appear only in the inline asm below; the reference counts are plain C loops.

   For POPCNT, LZCNT and TZCNT, every input (0, 1, all-ones, the top bit, every single bit, every
   all-ones run from the top and from the bottom, alternating patterns, and pseudo-random values) runs
   with the incoming flags all clear and all set, with distinct and identical source and destination
   registers, and (32-bit forms) with the upper half of the destination preset to ones.  Each result is
   compared with the x86 definition GCC implements for -mpopcnt, -mlzcnt and -mbmi:
     popcnt: number of set bits; ZF = (source == 0); CF, OF, SF, AF, PF = 0
     lzcnt:  leading zero bits, operand width for 0; CF = (source == 0); ZF = (result == 0)
     tzcnt:  trailing zero bits, operand width for 0; CF = (source == 0); ZF = (result == 0)
     32-bit forms clear bits 63:32 of the destination.
   OF, SF, AF and PF after lzcnt/tzcnt are undefined on x86 and only reported.

   TZCNTI has no x86 counterpart; its result depends on the destination's incoming value too.  The
   probe prints a table of results and flags for a grid of incoming destinations and sources, and
   counts how often one candidate reading holds (the first set bit strictly above the incoming
   destination, operand width when there is none).  TZCNTI never decides PASS.

   A BUILTIN section checks the compiler's own code for the builtins (see there).
   Output: EDGE lines (result and flags of the named edge inputs), RESULT lines (one per instruction
   and width), TZCNTI lines, the BUILTIN line, then S15_06_PROBE PASS or FAIL.  Exit 0 only on PASS.
   -DHOST_SELFTEST builds the harness for an x86 host with LZCNT/BMI (TZCNTI stubbed out).
   Single-threaded and short (well under a second); run on any one CPU. */
#include <stdint.h>
#include <stdio.h>
#include <string.h>

#define CF 0x001u
#define PF 0x004u
#define AF 0x010u
#define ZF 0x040u
#define SF 0x080u
#define OF 0x800u
#define ARITH (CF | PF | AF | ZF | SF | OF)
#define FLAGS_CLEAR 0x002ull
#define FLAGS_SET (0x002ull | ARITH)

/* The asm pushes below %rsp, so step over the red zone first. */
#define PRE "lea -128(%%rsp), %%rsp\n\tpush %[fin]\n\tpopfq\n\t"
#define POST "\n\tpushfq\n\tpop %[fout]\n\tlea 128(%%rsp), %%rsp"

/* dst preset: the destination's value before the instruction (all ones by default). */
#define OP64(NAME, MN) \
  static uint64_t NAME (uint64_t src, uint64_t fin, uint64_t *fout) \
  { uint64_t dst = ~0ull, f; \
    __asm__ volatile (PRE MN " %[src], %[dst]" POST \
                      : [dst] "+&r" (dst), [fout] "=&r" (f) : [src] "r" (src), [fin] "r" (fin) : "cc"); \
    *fout = f; return dst; } \
  static uint64_t NAME##_same (uint64_t src, uint64_t fin, uint64_t *fout) \
  { uint64_t f; \
    __asm__ volatile (PRE MN " %[d], %[d]" POST : [d] "+r" (src), [fout] "=&r" (f) : [fin] "r" (fin) : "cc"); \
    *fout = f; return src; }
#define OP32(NAME, MN) \
  static uint64_t NAME (uint64_t src, uint64_t fin, uint64_t *fout) \
  { uint64_t dst = ~0ull, f; \
    __asm__ volatile (PRE MN " %k[src], %k[dst]" POST \
                      : [dst] "+&r" (dst), [fout] "=&r" (f) : [src] "r" (src), [fin] "r" (fin) : "cc"); \
    *fout = f; return dst; } \
  static uint64_t NAME##_same (uint64_t src, uint64_t fin, uint64_t *fout) \
  { uint64_t f; src |= 0xffffffff00000000ull; \
    __asm__ volatile (PRE MN " %k[d], %k[d]" POST : [d] "+r" (src), [fout] "=&r" (f) : [fin] "r" (fin) : "cc"); \
    *fout = f; return src; }

OP64 (popcnt64, "popcnt") OP32 (popcnt32, "popcnt")
OP64 (lzcnt64, "lzcnt")   OP32 (lzcnt32, "lzcnt")
OP64 (tzcnt64, "tzcnt")   OP32 (tzcnt32, "tzcnt")

#ifdef HOST_SELFTEST
/* Host check of the harness only: x86 has no TZCNTI, so its table is not meaningful there. */
static uint64_t tzcnti64 (uint64_t d, uint64_t s, uint64_t f, uint64_t *o) { (void) s; (void) f; *o = 0; return d; }
static uint64_t tzcnti32 (uint64_t d, uint64_t s, uint64_t f, uint64_t *o) { (void) s; (void) f; *o = 0; return d; }
#else
static uint64_t
tzcnti64 (uint64_t dst, uint64_t src, uint64_t fin, uint64_t *fout)
{
  uint64_t f;
  __asm__ volatile (PRE "tzcnti %[src], %[dst]" POST
                    : [dst] "+&r" (dst), [fout] "=&r" (f) : [src] "r" (src), [fin] "r" (fin) : "cc");
  *fout = f;
  return dst;
}

static uint64_t
tzcnti32 (uint64_t dst, uint64_t src, uint64_t fin, uint64_t *fout)
{
  uint64_t f;
  __asm__ volatile (PRE "tzcnti %k[src], %k[dst]" POST
                    : [dst] "+&r" (dst), [fout] "=&r" (f) : [src] "r" (src), [fin] "r" (fin) : "cc");
  *fout = f;
  return dst;
}
#endif

typedef uint64_t (*opfn) (uint64_t, uint64_t, uint64_t *);
enum kind { POP, LZ, TZ };
struct op { const char *name; enum kind kind; int bits; opfn distinct, same; };
static const struct op ops[] = {
  {"popcnt32", POP, 32, popcnt32, popcnt32_same}, {"popcnt64", POP, 64, popcnt64, popcnt64_same},
  {"lzcnt32", LZ, 32, lzcnt32, lzcnt32_same},     {"lzcnt64", LZ, 64, lzcnt64, lzcnt64_same},
  {"tzcnt32", TZ, 32, tzcnt32, tzcnt32_same},     {"tzcnt64", TZ, 64, tzcnt64, tzcnt64_same},
};

static uint64_t
mask_of (int bits)
{
  return bits == 64 ? ~0ull : (1ull << bits) - 1;
}

static uint64_t
reference (enum kind kind, int bits, uint64_t x)
{
  uint64_t n = 0;
  x &= mask_of (bits);
  if (kind == POP)
    for (int i = 0; i < bits; i++)
      n += (x >> i) & 1;
  else if (kind == LZ)
    for (int i = bits - 1; i >= 0 && !((x >> i) & 1); i--)
      n++;
  else
    for (int i = 0; i < bits && !((x >> i) & 1); i++)
      n++;
  return n;
}

/* Flags the x86 definition fixes, and their values. */
static void
expected_flags (enum kind kind, uint64_t src, uint64_t result, unsigned *defined, unsigned *value)
{
  if (kind == POP)
    {
      *defined = ARITH;
      *value = src == 0 ? ZF : 0;
    }
  else
    {
      *defined = CF | ZF;
      *value = (src == 0 ? CF : 0) | (result == 0 ? ZF : 0);
    }
}

struct tally { long cases, value_bad, upper_bad, cf_bad, zf_bad, other_bad, undef_varied; unsigned undef_seen; };

static int printed;

static void
check (const struct op *op, uint64_t src, struct tally *t)
{
  static const uint64_t fins[2] = {FLAGS_CLEAR, FLAGS_SET};
  uint64_t x = src & mask_of (op->bits), want = reference (op->kind, op->bits, x);
  unsigned defined, value;
  expected_flags (op->kind, x, want, &defined, &value);
  for (int form = 0; form < 2; form++)
    for (int fi = 0; fi < 2; fi++)
      {
        uint64_t fout, got = (form ? op->same : op->distinct) (src, fins[fi], &fout);
        unsigned f = (unsigned) fout & ARITH;
        int bad_value = (got & 0xffffffffull) != want, bad_upper = (got >> 32) != 0;
        int bad_cf = (defined & CF) && (f & CF) != (value & CF);
        int bad_zf = (defined & ZF) && (f & ZF) != (value & ZF);
        int bad_other = ((f ^ value) & defined & ~(CF | ZF)) != 0;
        t->cases++;
        t->value_bad += bad_value;
        t->upper_bad += bad_upper;
        t->cf_bad += bad_cf;
        t->zf_bad += bad_zf;
        t->other_bad += bad_other;
        t->undef_seen |= f & ~defined;
        if ((bad_value || bad_upper || bad_cf || bad_zf || bad_other) && printed < 40)
          {
            printed++;
            printf ("MISMATCH %s %s fin=%s src=0x%016llx got=0x%016llx want=%llu flags=0x%03x want=0x%03x/0x%03x\n",
                    op->name, form ? "same-reg" : "distinct", fi ? "set" : "clear",
                    (unsigned long long) src, (unsigned long long) got, (unsigned long long) want,
                    f, value, defined);
          }
      }
}

static void
print_flags (unsigned f)
{
  printf ("CF=%u ZF=%u SF=%u OF=%u PF=%u AF=%u", !!(f & CF), !!(f & ZF), !!(f & SF), !!(f & OF),
          !!(f & PF), !!(f & AF));
}

static uint64_t rng = 0x9e3779b97f4a7c15ull;

static uint64_t
next_random (void)
{
  rng ^= rng << 13;
  rng ^= rng >> 7;
  rng ^= rng << 17;
  return rng;
}

/* Compiler-generated code (S15-06 round 2): the builtins and the 16-bit lzcnt intrinsic as the compiler that
   builds this file emits them, against references whose volatile counter keeps the compiler from recognising
   them as a population or bit count.  Built with slot 1 (-march=knc gives popcnt/lzcnt/tzcnt), this checks the
   emitted sequences, zero inputs included, on the card. */
#ifdef __LZCNT__
#include <x86gprintrin.h>
#endif

static int
ref_count (enum kind kind, int bits, uint64_t x)
{
  volatile int n = 0;
  x &= mask_of (bits);
  if (kind == POP)
    for (int i = 0; i < bits; i++)
      n = n + (int) ((x >> i) & 1);
  else if (kind == LZ)
    for (int i = bits - 1; i >= 0 && !((x >> i) & 1); i--)
      n = n + 1;
  else
    for (int i = 0; i < bits && !((x >> i) & 1); i++)
      n = n + 1;
  return n;
}

__attribute__ ((noinline)) static int b_pop32 (uint32_t x) { return __builtin_popcount (x); }
__attribute__ ((noinline)) static int b_pop64 (uint64_t x) { return __builtin_popcountl (x); }
__attribute__ ((noinline)) static int b_pop16m (const uint16_t *p) { return __builtin_popcountg (*p); }
__attribute__ ((noinline)) static int b_clz32w (uint32_t x) { return x ? __builtin_clz (x) : 32; }
__attribute__ ((noinline)) static int b_clz64w (uint64_t x) { return x ? __builtin_clzl (x) : 64; }
__attribute__ ((noinline)) static int b_ctz32w (uint32_t x) { return x ? __builtin_ctz (x) : 32; }
__attribute__ ((noinline)) static int b_ctz64w (uint64_t x) { return x ? __builtin_ctzl (x) : 64; }
__attribute__ ((noinline)) static int b_ffs32 (int x) { return __builtin_ffs (x); }
__attribute__ ((noinline)) static int b_ffs64 (long x) { return __builtin_ffsl (x); }
#ifdef __LZCNT__
__attribute__ ((noinline)) static int b_lzcnt16 (uint16_t x) { return __lzcnt16 (x); }
#endif

static long builtin_bad;

static void
builtin_check (uint64_t v)
{
  uint16_t h = (uint16_t) v;
  struct { const char *name; long got, want; } c[] = {
    {"popcount32", b_pop32 ((uint32_t) v), ref_count (POP, 32, v)},
    {"popcount64", b_pop64 (v), ref_count (POP, 64, v)},
    {"popcount16-mem", b_pop16m (&h), ref_count (POP, 16, v)},
    {"clz32-or-32", b_clz32w ((uint32_t) v), ref_count (LZ, 32, v)},
    {"clz64-or-64", b_clz64w (v), ref_count (LZ, 64, v)},
    {"ctz32-or-32", b_ctz32w ((uint32_t) v), ref_count (TZ, 32, v)},
    {"ctz64-or-64", b_ctz64w (v), ref_count (TZ, 64, v)},
    {"ffs32", b_ffs32 ((int) (uint32_t) v), (v & 0xffffffffull) ? ref_count (TZ, 32, v) + 1 : 0},
    {"ffs64", b_ffs64 ((long) v), v ? ref_count (TZ, 64, v) + 1 : 0},
#ifdef __LZCNT__
    {"lzcnt16", b_lzcnt16 (h), ref_count (LZ, 16, v)},
#endif
  };
  for (unsigned i = 0; i < sizeof c / sizeof c[0]; i++)
    if (c[i].got != c[i].want)
      {
        if (builtin_bad < 20)
          printf ("BUILTIN MISMATCH %s v=0x%016llx got=%ld want=%ld\n", c[i].name, (unsigned long long) v,
                  c[i].got, c[i].want);
        builtin_bad++;
      }
}

static int
builtin_section (void)
{
  long n = 0;
  for (int i = 0; i < 64; i++)
    {
      uint64_t b = 1ull << i;
      const uint64_t vs[] = {b, ~b, b - 1, ~(b - 1), b | 1, b | (1ull << 63)};
      for (unsigned j = 0; j < sizeof vs / sizeof vs[0]; j++, n++)
        builtin_check (vs[j]);
    }
  const uint64_t edges[] = {0, 1, ~0ull, 0xffffffffull, 0xffff, 0x10000, 0x8000, 0x80000000ull};
  for (unsigned j = 0; j < sizeof edges / sizeof edges[0]; j++, n++)
    builtin_check (edges[j]);
  for (int r = 0; r < 20000; r++, n++)
    builtin_check (next_random () >> (r % 64));
  printf ("BUILTIN cases=%ld bad=%ld lzcnt16=%s %s\n", n, builtin_bad,
#ifdef __LZCNT__
          "checked",
#else
          "not-built",
#endif
          builtin_bad ? "DIFFERS" : "MATCHES");
  return builtin_bad != 0;
}

int
main (void)
{
  int fail = 0;
  const unsigned nops = sizeof ops / sizeof ops[0];

  for (unsigned o = 0; o < nops; o++)
    {
      const struct op *op = &ops[o];
      int b = op->bits;
      uint64_t top = 1ull << (b - 1), m = mask_of (b);
      const uint64_t edges[] = {0, 1, m, top, top | 1, m >> 1, m & ~1ull};
      const char *names[] = {"zero", "one", "all-ones", "top-bit", "top-and-bottom", "all-but-top",
                             "all-but-bottom"};
      for (unsigned e = 0; e < sizeof edges / sizeof edges[0]; e++)
        for (int fi = 0; fi < 2; fi++)
          {
            uint64_t fout, got = op->distinct (edges[e], fi ? FLAGS_SET : FLAGS_CLEAR, &fout);
            printf ("EDGE %s %-14s fin=%-5s result=%llu upper32=0x%08llx ", op->name, names[e],
                    fi ? "set" : "clear", (unsigned long long) (got & 0xffffffffull),
                    (unsigned long long) (got >> 32));
            print_flags ((unsigned) fout);
            printf ("\n");
          }

      struct tally t;
      memset (&t, 0, sizeof t);
      /* With bits above the operand width set too, for the 32-bit forms. */
      for (int hi = 0; hi < (b == 32 ? 2 : 1); hi++)
        {
          uint64_t junk = hi ? 0xa5a5a5a500000000ull : 0;
          for (unsigned e = 0; e < sizeof edges / sizeof edges[0]; e++)
            check (op, edges[e] | junk, &t);
          for (int i = 0; i < b; i++)
            {
              check (op, (1ull << i) | junk, &t);               /* single bit */
              check (op, ((m << i) & m) | junk, &t);            /* ones from bit i up */
              check (op, (m >> i) | junk, &t);                  /* ones from the bottom */
              check (op, (~(1ull << i) & m) | junk, &t);        /* all but bit i */
            }
          check (op, 0x5555555555555555ull & m, &t);
          check (op, 0xaaaaaaaaaaaaaaaaull & m, &t);
          for (int r = 0; r < 200000; r++)
            {
              uint64_t v = next_random ();
              check (op, (r & 1) ? v : v >> (r % b), &t);
            }
        }
      int bad = t.value_bad || t.upper_bad || t.cf_bad || t.zf_bad || t.other_bad;
      fail |= bad;
      printf ("RESULT %s cases=%ld value_bad=%ld upper32_not_cleared=%ld cf_bad=%ld zf_bad=%ld "
              "other_defined_bad=%ld undefined_flags_seen=0x%03x %s\n",
              op->name, t.cases, t.value_bad, t.upper_bad, t.cf_bad, t.zf_bad, t.other_bad, t.undef_seen,
              bad ? "DIFFERS" : "MATCHES");
    }

  /* TZCNTI: a table, plus the candidate reading. */
  static const int64_t dsts[] = {-2, -1, 0, 1, 2, 7, 30, 31, 32, 33, 62, 63, 64, 65, 100};
  for (int b = 32; b <= 64; b += 32)
    {
      uint64_t m = mask_of (b), top = 1ull << (b - 1);
      const uint64_t srcs[] = {0, 1, 2, m, top, 0x5555555555555555ull & m, 0xaaaaaaaaaaaaaaaaull & m,
                               0x8000000100000001ull & m, 0x0000000180000000ull & m};
      long agree = 0, total = 0;
      for (unsigned d = 0; d < sizeof dsts / sizeof dsts[0]; d++)
        for (unsigned s = 0; s < sizeof srcs / sizeof srcs[0]; s++)
          {
            uint64_t fout, in = (uint64_t) dsts[d];
            uint64_t got = (b == 32 ? tzcnti32 : tzcnti64) (in, srcs[s], FLAGS_CLEAR, &fout);
            printf ("TZCNTI%d dst_in=%lld src=0x%016llx result=%llu upper32=0x%08llx ", b,
                    (long long) dsts[d], (unsigned long long) srcs[s],
                    (unsigned long long) (got & 0xffffffffull), (unsigned long long) (got >> 32));
            print_flags ((unsigned) fout);
            printf ("\n");
            /* Candidate: first set bit above the incoming value (taken signed, of operand width). */
            int64_t start = b == 32 ? (int64_t) (int32_t) (uint32_t) in : (int64_t) in;
            uint64_t cand = (uint64_t) b;
            for (int64_t i = start + 1; i < b; i++)
              if (i >= 0 && ((srcs[s] >> i) & 1))
                {
                  cand = (uint64_t) i;
                  break;
                }
            total++;
            agree += (got & m) == cand;
          }
      printf ("TZCNTI%d candidate(first set bit above dst_in, width if none) agrees %ld/%ld\n", b, agree,
              total);
    }

  fail |= builtin_section ();
  printf ("S15_06_PROBE %s\n", fail ? "FAIL" : "PASS");
  return fail;
}
