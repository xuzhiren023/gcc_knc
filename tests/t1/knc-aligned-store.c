/* S16-222: a vector fill stores one 64-byte line per instruction (vmovaps) in the main
   loop when the destination is proven aligned, or is made aligned by a run-time peel.
   An unaligned destination costs a vpackstorelps/vpackstorehps pair per vector (ISA
   manual VPACKSTOREL/H).  The peel is taken only for a fill (one store stream, no float
   arithmetic, elements of 4 bytes or more) whose known footprint, niters x element size,
   is at least 524288 bytes.  Card microbench, new/old time: 8 KB 0.68, 16 KB 1.04, 64 KB
   1.015, 128 KB 1.007, 512 KB 0.72, 1 MB 0.59: an aligned store saves nothing in L1 or L2
   and the peel costs about 85 ns a call, so only the streaming-store path pays.  An unknown
   n (OpenMP chunks included), a smaller known footprint, 16-bit elements, very-cheap,
   signaling NaNs and float arithmetic keep the old code (a 16-bit fill stays scalar).  The hot loop is the stretch
   between a label and its back branch with no pack store in it.  A pack scan uses
   vpackstorehps: vpackstorelps also matches the spill of a float argument.
   KNC_ALIGNED_STORE_DRIVER builds the T2 known-answer program, built with -O2 -march=knc
   -fopenmp and run on 16 threads (card_run --threads 16; it calls the OpenMP fill again
   with 7).  It checks base offsets 0-15 words with guard words around the destination
   and no write outside it: float and double fills of lengths 0-70 and 2048+37, 65536+37
   (unknown n), known-n 512 KB unaligned float and double fills (fill_big, fill_big_d: peel
   and streaming stores), copies F[i]=G[i+k] through globals (a copy never peels: the
   reference chosen for alignment is the load), and the results of the known-aligned
   fills.  */
// options: -O2 -march=knc -fopenmp
// scan-asm-func fill_known: (?m)^(\.L\d+):\s*\n(?:(?!\.L\d+:|vpackstore)[\s\S])*?\bvmovaps\s+%zmm\d+,\s*[^\n]*\([^)]+\)\s*\n(?:(?!\.L\d+:|vpackstore)[\s\S])*?\bj\w+\s+\1\s*$
// scan-asm-func fill_known_omp._omp_fn.0: \bvpackstorehps\b
// scan-asm-func fill_known_omp._omp_fn.0: (?m)\A(?![\s\S]*?^(\.L\d+):\s*\n(?:(?!\.L\d+:|vpackstore)[\s\S])*?\bvmovaps\s+%zmm\d+,\s*[^\n]*\([^)]+\)\s*\n(?:(?!\.L\d+:|vpackstore)[\s\S])*?\bj\w+\s+\1\s*$)
// scan-asm-func fill_ptr: \bvpackstorehps\b
// scan-asm-func fill_ptr: (?m)\A(?![\s\S]*?^(\.L\d+):\s*\n(?:(?!\.L\d+:|vpackstore)[\s\S])*?\bvmovaps\s+%zmm\d+,\s*[^\n]*\([^)]+\)\s*\n(?:(?!\.L\d+:|vpackstore)[\s\S])*?\bj\w+\s+\1\s*$)
// scan-asm-func fill_ptr_known: \bvmovnrngoaps\b
// scan-asm-func fill_ptr_known: (?m)^(\.L\d+):\s*\n(?:(?!\.L\d+:|vpackstore)[\s\S])*?\bvmovnrngoaps\s+%zmm\d+,\s*[^\n]*\([^)]+\)\s*\n(?:(?!\.L\d+:|vpackstore)[\s\S])*?\bj\w+\s+\1\s*$
// scan-asm-func fill_ptr_below: \bvpackstorehps\b
// scan-asm-func fill_ptr_below: (?m)\A(?![\s\S]*?^(\.L\d+):\s*\n(?:(?!\.L\d+:|vpackstore)[\s\S])*?\bvmovaps\s+%zmm\d+,\s*[^\n]*\([^)]+\)\s*\n(?:(?!\.L\d+:|vpackstore)[\s\S])*?\bj\w+\s+\1\s*$)
// scan-asm-func fill_known_omp._omp_fn.0: (?m)\A(?![\s\S]*\bvmovnrngo)
// scan-asm-func fill_ptr: (?m)\A(?![\s\S]*\bvmovnrngo)
// scan-asm-func fill_ptr_below: (?m)\A(?![\s\S]*\bvmovnrngo)
// scan-asm-func fill_u16: \bmovw\b
// scan-asm-func fill_u16: (?m)\A(?![\s\S]*\bvpackstore)
// scan-asm-func fill_arith: \bvpackstorehps\b
// scan-asm-func fill_arith: (?m)\A(?![\s\S]*\bvmovnrngo)
// scan-asm-func fill_snan: \bvpackstorehps\b
// scan-asm-func fill_snan: (?m)\A(?![\s\S]*\bvmovnrngo)
// scan-asm-func fill_short_known: \bvmovaps\s+%zmm\d+,\s*[^\n]*\([^)]+\)\s*\n
// scan-asm-func scale_ptr: \bvpackstorehps\b
// scan-asm-loop-not scale_ptr: (?m)\bvmovaps\s+%zmm\d+,\s*-?\d*\(%\w+(?:,%\w+(?:,\d)?)?\)\s*$

#include <stddef.h>

float g[4096] __attribute__((aligned (64)));
float s[48] __attribute__((aligned (64)));

#define NOIPA __attribute__((noipa))

NOIPA void fill_known (float v)
{
  for (int i = 0; i < 4096; i++)
    g[i] = v;
}

NOIPA void fill_known_omp (float v)
{
#pragma omp parallel for schedule (static)
  for (int i = 0; i < 4096; i++)
    g[i] = v;
}

NOIPA void fill_ptr (float *p, long n, float v)
{
  for (long i = 0; i < n; i++)
    p[i] = v;
}

/* Known 512 KB: peeled to an aligned streaming loop; 4 bytes less: not peeled.  */
NOIPA void fill_ptr_known (float *p, float v)
{
  for (long i = 0; i < 131072; i++)
    p[i] = v;
}

NOIPA void fill_ptr_below (float *p, float v)
{
  for (long i = 0; i < 131071; i++)
    p[i] = v;
}

NOIPA void fill_short_known (float v)
{
  for (int i = 0; i < 48; i++)
    s[i] = v;
}

/* 512 KB known footprints that must keep the pack loop: 16-bit elements, a computed
   float, and a fill under signaling NaNs (the x87 peel would quiet them).  */
NOIPA void fill_u16 (unsigned short *p, unsigned short v)
{
  for (long i = 0; i < 262144; i++)
    p[i] = v;
}

NOIPA void fill_arith (float *p, float v)
{
  for (int i = 0; i < 131072; i++)
    p[i] = (float) i * v;
}

__attribute__((optimize ("signaling-nans"))) NOIPA void fill_snan (float *p, float v)
{
  for (long i = 0; i < 131072; i++)
    p[i] = v;
}

/* A float computed in the loop, n unknown: no peel (S15-54).  */
NOIPA void scale_ptr (float *p, long n, float v)
{
  for (long i = 0; i < n; i++)
    p[i] = p[i] * v;
}

#ifdef KNC_ALIGNED_STORE_DRIVER
#include <omp.h>
#include <stdio.h>
#include <stdlib.h>

static int bad;
#define FAIL(...) do { if (bad++ < 8) printf (__VA_ARGS__); } while (0)

NOIPA void fill_dbl (double *p, long n, double v)
{
  for (long i = 0; i < n; i++)
    p[i] = v;
}

float F[4096], G[4096 + 16] __attribute__((aligned (64)));
NOIPA void copy_glob (long n, int k)
{
  for (long i = 0; i < n; i++)
    F[i] = G[i + k];
}

/* Fill N words at word offset OFF in a poisoned block; every other word, guards
   included, must keep the poison.  */
static void check_float (long n, int off, long total)
{
  float *base = aligned_alloc (64, (total + 64) * sizeof (float));
  for (long k = 0; k < total + 64; k++)
    base[k] = -7.0f;
  float v = 1.0f + (float) (n % 97) + 0.25f * off;
  fill_ptr (base + 32 + off, n, v);
  for (long k = 0; k < total + 64; k++)
    {
      long rel = k - (32 + off);
      float want = rel >= 0 && rel < n ? v : -7.0f;
      if (base[k] != want)
	FAIL ("FAIL float off %d n %ld word %ld: %g want %g\n", off, n, k, base[k], want);
    }
  free (base);
}

static void check_double (long n, int off, long total)
{
  double *base = aligned_alloc (64, (total + 64) * sizeof (double));
  for (long k = 0; k < total + 64; k++)
    base[k] = -7.0;
  double v = 1.0 + (double) (n % 97) + 0.25 * off;
  fill_dbl (base + 32 + off, n, v);
  for (long k = 0; k < total + 64; k++)
    {
      long rel = k - (32 + off);
      double want = rel >= 0 && rel < n ? v : -7.0;
      if (base[k] != want)
	FAIL ("FAIL double off %d n %ld word %ld: %g want %g\n", off, n, k, base[k], want);
    }
  free (base);
}

#define BIG 131072
float big[BIG + 64 + 64] __attribute__((aligned (64)));
NOIPA void fill_big (float *p, float v)
{
  for (long i = 0; i < BIG; i++)
    p[i] = v;
}

#define BIGD 65536
double bigd[BIGD + 64 + 64] __attribute__((aligned (64)));
NOIPA void fill_big_d (double *p, double v)
{
  for (long i = 0; i < BIGD; i++)
    p[i] = v;
}

int main (void)
{
  for (int off = 0; off < 16; off++)
    for (long n = 0; n <= 70; n++)
      {
	check_float (n, off, 128);
	check_double (n, off, 128);
      }
  /* Long enough for the prefetch and streaming-store loops, odd length, offsets 1 and 15.  */
  for (int pass = 0; pass < 2; pass++)
    {
      long n = pass ? 65536 + 37 : 2048 + 37;
      check_float (n, 1, n + 64);
      check_float (n, 15, n + 64);
      check_double (n, 1, n + 64);
      check_double (n, 7, n + 64);
    }
  /* Known n, 512 KB, destination at word 0, 3 and 15 of the line: guards stay untouched.  */
  for (int off = 0; off <= 15; off += off ? 12 : 3)
    {
      for (int i = 0; i < BIG + 128; i++)
	big[i] = -7.0f;
      fill_big (big + 32 + off, 9.5f);
      for (int i = 0; i < BIG + 128; i++)
	if (big[i] != (i >= 32 + off && i < 32 + off + BIG ? 9.5f : -7.0f))
	  FAIL ("FAIL big off %d word %d\n", off, i);
    }
  for (int off = 0; off <= 6; off += 3)
    {
      for (int i = 0; i < BIGD + 128; i++)
	bigd[i] = -7.0;
      fill_big_d (bigd + 32 + off, 9.25);
      for (int i = 0; i < BIGD + 128; i++)
	if (bigd[i] != (i >= 32 + off && i < 32 + off + BIGD ? 9.25 : -7.0))
	  FAIL ("FAIL big double off %d word %d\n", off, i);
    }
  fill_known (3.5f);
  for (int i = 0; i < 4096; i++)
    if (g[i] != 3.5f)
      FAIL ("FAIL known %d\n", i);
  /* 7 threads give 4096 / 7 chunks, so the chunk starts are not line aligned.  */
  int threads[] = { 7, 16 };
  for (int t = 0; t < 2; t++)
    {
      omp_set_num_threads (threads[t]);
      fill_known_omp (4.5f + t);
      for (int i = 0; i < 4096; i++)
	if (g[i] != 4.5f + t)
	  FAIL ("FAIL omp %d threads word %d\n", threads[t], i);
    }
  fill_short_known (2.0f);
  for (int i = 0; i < 48; i++)
    if (s[i] != 2.0f)
      FAIL ("FAIL short %d\n", i);
  /* A copy through two non-restrict globals: results only (it does not peel).  */
  for (int i = 0; i < 4096 + 16; i++)
    G[i] = (float) i;
  for (int k = 0; k < 16; k++)
    {
      for (int i = 0; i < 4096; i++)
	F[i] = -1.0f;
      copy_glob (4000, k);
      for (int i = 0; i < 4096; i++)
	if (F[i] != (i < 4000 ? (float) (i + k) : -1.0f))
	  FAIL ("FAIL copy k %d word %d\n", k, i);
    }
  puts (bad ? "FAIL" : "PASS");
  return bad != 0;
}
#endif
