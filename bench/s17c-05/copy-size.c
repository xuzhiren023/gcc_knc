/* S17C-05 card job: memcpy of a run-time size, library copy against the word
   loop (--param=knc-copy-loop-min), one thread, plus an exactness check of
   memcpy and memmove (overlap in both directions, odd sizes, 8-byte
   misaligned pointers).  Build the same file twice: with the param 0 (the
   call) and with the default (the loop).  */
#define _GNU_SOURCE
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include <stdint.h>

#define MAXB (128u << 20)

__attribute__ ((noinline)) void cp (void *d, const void *s, size_t n) { memcpy (d, s, n); }
__attribute__ ((noinline)) void mv (void *d, const void *s, size_t n) { memmove (d, s, n); }

static double now (void)
{
  struct timespec t;
  clock_gettime (CLOCK_MONOTONIC, &t);
  return t.tv_sec + t.tv_nsec * 1e-9;
}

static unsigned char *ref, *work;

static int check_move (size_t n, long off)	/* work[64+off .. ] <- work[64 ..] */
{
  size_t i;
  for (i = 0; i < n + 192; i++)
    work[i] = ref[i] = (unsigned char) (i * 131 + 7);
  mv (work + 64 + off, work + 64, n);
  /* reference: byte loop through a temporary */
  {
    unsigned char *t = malloc (n + 1);
    for (i = 0; i < n; i++) t[i] = ref[64 + i];
    for (i = 0; i < n; i++) ref[64 + off + i] = t[i];
    free (t);
  }
  return memcmp (work, ref, n + 192) != 0;
}

int main (void)
{
  static const size_t sizes[] = { 16, 32, 48, 64, 128, 256, 512, 1024, 4096,
				  32768, 262144, 1u << 20, 8u << 20, 64u << 20, 128u << 20 };
  unsigned char *a, *b;
  size_t k;
  int bad = 0;
  if (posix_memalign ((void **) &a, 64, MAXB + 128) || posix_memalign ((void **) &b, 64, MAXB + 128)
      || posix_memalign ((void **) &work, 64, 1 << 16) || posix_memalign ((void **) &ref, 64, 1 << 16))
    return 2;
  memset (a, 1, MAXB + 128);
  memset (b, 0, MAXB + 128);
  for (size_t i = 0; i < MAXB; i++) a[i] = (unsigned char) (i * 2654435761u >> 24);

  for (int arm = 0; arm < 2; arm++)	/* arm 0: 64-byte aligned, arm 1: +8 bytes on both */
    for (k = 0; k < sizeof sizes / sizeof *sizes; k++)
      {
	size_t n = sizes[k];
	size_t reps = (256u << 20) / n;
	double best = 1e9;
	if (reps < 3) reps = 3;
	for (int trial = 0; trial < 5; trial++)
	  {
	    double t0 = now ();
	    for (size_t r = 0; r < reps; r++)
	      cp (b + 8 * arm, a + 8 * arm, n);
	    double t = (now () - t0) / reps;
	    if (t < best) best = t;
	  }
	if (memcmp (a + 8 * arm, b + 8 * arm, n)) { bad++; printf ("MISMATCH copy n=%zu\n", n); }
	printf ("COPY arm=%d bytes=%zu ns=%.1f GBps=%.3f\n", arm, n, best * 1e9, n / best * 1e-9);
	memset (b, 0, n + 16);
      }

  /* exactness: memmove overlap both ways, odd sizes, and plain memcpy tails */
  for (size_t n = 1; n < 700; n += (n < 140 ? 1 : 37))
    for (long off = -24; off <= 24; off += 8)
      bad += check_move (n, off);
  for (size_t n = 700; n < 5000; n += 523)
    for (long off = -64; off <= 64; off += 8)
      bad += check_move (n, off);
  for (size_t n = 1; n < 400; n += 3)
    {
      cp (b + 8, a + 8, n);
      b[8 + n] = 0x5a;
      bad += memcmp (b + 8, a + 8, n) != 0 || b[8 + n] != 0x5a;
    }
  printf ("EXACT bad=%d\n", bad);
  return bad != 0;
}
