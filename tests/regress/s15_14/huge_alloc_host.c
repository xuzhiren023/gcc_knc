/* S15-14 host test of the KNC large-allocation runtime (libgcc/config/i386/knc-huge-alloc.c):
   requests of 2 MiB and more on their own 2 MiB-page mappings, everything else and every failed
   mapping on the system allocator.  tests/tools/test_s15_14.py compiles this with the Cygwin GCC
   against the lane's file.  The entry points are renamed t_malloc etc., the
   system allocator is Cygwin's, and the MAP_HUGETLB mapping is a 2 MiB-aligned zeroed block whose
   failure can be injected.

   Expected:
   - rounding: a block of SIZE at offset OFF maps round_up (OFF + SIZE, 2 MiB) bytes; below 2 MiB
     nothing is mapped;
   - stagger: block n starts 64 + (n mod 16) x 4 KiB + (n x 17 mod 64) x 64 B into its mapping,
     rounded up to the requested alignment, always inside the first 2 MiB page;
   - every entry point returns a pointer aligned as asked (malloc/calloc/realloc 64 B, memalign
     rounding a non-power of two up, posix_memalign refusing a bad alignment with EINVAL);
     alignment above 1 MiB goes to the system allocator, counted as a fallback;
   - free and realloc take pointers of both allocators and move data between them intact;
   - an injected mapping failure falls back silently: a valid pointer, errno unchanged, counted;
   - eight threads allocating, reallocating and freeing at once leave no block, mapping or
     system allocation behind and never see another thread's data.  */
#define _GNU_SOURCE
#include <errno.h>
#include <malloc.h>
#include <pthread.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <unistd.h>

#define MIB ((size_t) 1 << 20)

/* ---- the system allocator and the huge mapping, counted ----------------------------------- */

static long sys_live, maps_live, map_calls, unmap_bad;
static int fail_maps;			/* 1: every mapping fails; 0: none */
static long fail_every;			/* fail every Nth mapping (threads) */
static size_t last_map_len;

static void *r_malloc (size_t n) { void *p = malloc (n); if (p) __atomic_add_fetch (&sys_live, 1, __ATOMIC_RELAXED); return p; }
static void *r_calloc (size_t n, size_t m) { void *p = calloc (n, m); if (p) __atomic_add_fetch (&sys_live, 1, __ATOMIC_RELAXED); return p; }
static void *r_memalign (size_t a, size_t n) { void *p = memalign (a, n); if (p) __atomic_add_fetch (&sys_live, 1, __ATOMIC_RELAXED); return p; }
static void r_free (void *p) { if (p) __atomic_sub_fetch (&sys_live, 1, __ATOMIC_RELAXED); free (p); }
static void *r_realloc (void *p, size_t n)
{
  void *q = realloc (p, n);
  if (!p && q) __atomic_add_fetch (&sys_live, 1, __ATOMIC_RELAXED);
  if (p && !n) __atomic_sub_fetch (&sys_live, 1, __ATOMIC_RELAXED);
  return q;
}

/* A mapping: 2 MiB aligned, zeroed, its length kept just before it is unmapped.  */
struct fake { void *p; size_t len; };
static struct fake fakes[4096];
static pthread_mutex_t fake_lock = PTHREAD_MUTEX_INITIALIZER;

static void *t_map (size_t len)
{
  long n = __atomic_add_fetch (&map_calls, 1, __ATOMIC_RELAXED);
  void *p = NULL;
  if (fail_maps || (fail_every && n % fail_every == 0) || len % (2 * MIB) || posix_memalign (&p, 2 * MIB, len))
    {
      errno = ENOMEM;
      return MAP_FAILED;
    }
  memset (p, 0, len);
  pthread_mutex_lock (&fake_lock);
  for (int i = 0; i < 4096; i++)
    if (!fakes[i].p) { fakes[i].p = p; fakes[i].len = len; break; }
  last_map_len = len;
  maps_live++;
  pthread_mutex_unlock (&fake_lock);
  errno = 0;				/* the real mmap leaves errno alone on success */
  return p;
}

static int t_unmap (void *p, size_t len)
{
  int i;
  pthread_mutex_lock (&fake_lock);
  for (i = 0; i < 4096 && fakes[i].p != p; i++)
    ;
  if (i == 4096 || fakes[i].len != len)
    unmap_bad++;
  else
    {
      fakes[i].p = NULL;
      maps_live--;
    }
  pthread_mutex_unlock (&fake_lock);
  memset (p, 0xa5, 4096);		/* a use after free shows */
  free (p);
  return 0;
}

#define KHA_TEST 1
#define KHA_ENTRY(name) t_##name
#define KHA_REAL(name) r_##name
#define KHA_USABLE(p) malloc_usable_size (p)
#define KHA_MAP_HUGE(len) t_map (len)
#define KHA_UNMAP_HUGE(p, len) t_unmap ((p), (len))
#include "knc-huge-alloc.c"

/* ---- checks -------------------------------------------------------------------------------- */

static int failed;
#define CHECK(cond, ...) \
  do { int ok_ = (cond); printf (ok_ ? "ok   " : "FAIL "); printf (__VA_ARGS__); printf ("\n"); failed += !ok_; } while (0)

static size_t off_of (const void *p) { return (uintptr_t) p & (2 * MIB - 1); }
static size_t stagger (unsigned long n) { return 64 + (n % 16) * 4096 + ((n * 17) % 64) * 64; }
static size_t round2m (size_t x) { return (x + 2 * MIB - 1) & ~(2 * MIB - 1); }

static void fill (unsigned char *p, size_t n, unsigned seed)
{
  for (size_t i = 0; i + 1 < n; i += 4093) p[i] = (unsigned char) (seed + i / 4093);
  if (n) p[n - 1] = (unsigned char) (seed * 7);
}

static int same (const unsigned char *p, size_t n, unsigned seed)
{
  for (size_t i = 0; i + 1 < n; i += 4093) if (p[i] != (unsigned char) (seed + i / 4093)) return 0;
  return !n || p[n - 1] == (unsigned char) (seed * 7);
}

/* the stride bytes below N only: a block cut short by realloc */
static int prefix (const unsigned char *p, size_t n, unsigned seed)
{
  for (size_t i = 0; i + 1 < n; i += 4093) if (p[i] != (unsigned char) (seed + i / 4093)) return 0;
  return 1;
}

static void rounding_and_stagger (void)
{
  static const size_t sizes[] = { 2 * MIB, 2 * MIB + 1, 4 * MIB - 64 - 4096, 4 * MIB, 10 * MIB + 123 };
  for (unsigned i = 0; i < sizeof sizes / sizeof *sizes; i++)
    {
      unsigned long n = kha_index;
      char *p = t_malloc (sizes[i]);
      CHECK (kha_owned (p) && off_of (p) == stagger (n) && last_map_len == round2m (stagger (n) + sizes[i]),
	     "malloc %zu: block %lu at offset %zu (want %zu), mapping %zu (want %zu)", sizes[i], n, off_of (p),
	     stagger (n), last_map_len, round2m (stagger (n) + sizes[i]));
      fill ((unsigned char *) p, sizes[i], i);
      t_free (p);
    }
  long maps = map_calls;
  char *small = t_malloc (2 * MIB - 1);
  CHECK (small && !kha_owned (small) && map_calls == maps, "malloc 2 MiB - 1 goes to the system allocator, no mapping");
  t_free (small);

  /* 32 consecutive blocks: the formula, all different, all in the first page.  */
  char *b[32];
  size_t seen[32];
  int distinct = 1, formula = 1;
  for (int i = 0; i < 32; i++)
    {
      unsigned long n = kha_index;
      b[i] = t_malloc (3 * MIB);
      seen[i] = off_of (b[i]);
      formula &= seen[i] == stagger (n) && seen[i] < 2 * MIB && (uintptr_t) b[i] % 64 == 0;
      for (int j = 0; j < i; j++) distinct &= seen[j] != seen[i];
    }
  CHECK (formula && distinct, "32 blocks: 64 + (n mod 16) x 4 KiB + (n x 17 mod 64) x 64 B, all different");
  for (int i = 0; i < 32; i++) t_free (b[i]);
}

static void alignment (void)
{
  static const size_t aligns[] = { 8, 16, 64, 128, 4096, 65536, 1 << 20 };
  for (unsigned i = 0; i < sizeof aligns / sizeof *aligns; i++)
    {
      size_t a = aligns[i];
      void *p = NULL, *q, *r;
      unsigned long n = kha_index;
      int rc = t_posix_memalign (&p, a, 5 * MIB);
      size_t want = (stagger (n) + (a > 64 ? a - 1 : 0)) & ~(a > 64 ? a - 1 : 0);
      CHECK (rc == 0 && kha_owned (p) && (uintptr_t) p % a == 0 && off_of (p) == want,
	     "posix_memalign %zu: rc %d, offset %zu (want %zu)", a, rc, off_of (p), want);
      q = t_aligned_alloc (a, 2 * MIB);
      r = t_memalign (a, 7 * MIB + 3);
      CHECK (kha_owned (q) && (uintptr_t) q % a == 0 && kha_owned (r) && (uintptr_t) r % a == 0,
	     "aligned_alloc and memalign %zu: on 2 MiB pages and aligned", a);
      t_free (p); t_free (q); t_free (r);
    }
  void *m = t_malloc (3 * MIB), *c = t_calloc (3, MIB), *g = t_realloc (NULL, 3 * MIB);
  CHECK (kha_owned (m) && kha_owned (c) && kha_owned (g) && (uintptr_t) m % 64 == 0 && (uintptr_t) c % 64 == 0
	 && (uintptr_t) g % 64 == 0, "malloc, calloc and realloc (NULL): on 2 MiB pages, 64-byte aligned");
  int zero = 1;
  for (size_t i = 0; i < 3 * MIB; i += 512) zero &= ((char *) c)[i] == 0;
  CHECK (zero, "calloc 3 MiB is zero");
  t_free (m); t_free (c); t_free (g);

  void *odd = t_memalign (3000, 3 * MIB);
  CHECK (kha_owned (odd) && (uintptr_t) odd % 4096 == 0, "memalign 3000 rounds up to 4096");
  t_free (odd);

  long fb = kha_fallbacks;
  void *big = NULL;
  int rc = t_posix_memalign (&big, 2 * MIB, 3 * MIB);
  CHECK (rc == 0 && !kha_owned (big) && (uintptr_t) big % (2 * MIB) == 0 && kha_fallbacks == (unsigned long) fb + 1,
	 "posix_memalign 2 MiB alignment: system allocator, aligned, counted");
  t_free (big);
  void *x = (void *) 1;
  CHECK (t_posix_memalign (&x, 0, 3 * MIB) == EINVAL && t_posix_memalign (&x, 12, 3 * MIB) == EINVAL
	 && t_posix_memalign (&x, 24, 3 * MIB) == EINVAL && x == (void *) 1,
	 "posix_memalign 0, 12, 24: EINVAL, pointer untouched");
}

static void across (void)
{
  long maps = maps_live;
  unsigned char *p = t_malloc (100000), *q;
  fill (p, 100000, 1);
  q = t_realloc (p, 3 * MIB);
  CHECK (kha_owned (q) && same (q, 100000, 1), "realloc small -> 3 MiB: on 2 MiB pages, data kept");
  fill (q, 3 * MIB, 2);
  size_t room = kha_head_of (q)->map_len - off_of (q);
  p = t_realloc (q, room);
  CHECK (p == q && same (p, 3 * MIB, 2), "realloc to the end of the mapping (%zu): same pointer", room);
  fill (p, room, 3);
  q = t_realloc (p, room + 1);
  CHECK (q != p && kha_owned (q) && same (q, room, 3) && maps_live == maps + 1,
	 "realloc past the mapping: new block, data kept, old one unmapped");
  p = t_realloc (q, 5000);
  CHECK (!kha_owned (p) && prefix (p, 5000, 3) && maps_live == maps,
	 "realloc block -> 5000 bytes: system allocator, first 5000 bytes kept, unmapped");
  t_free (p);

  q = t_malloc (4 * MIB);
  CHECK (t_realloc (q, 0) == NULL && maps_live == maps, "realloc (block, 0): freed, NULL");

  /* a large block the system allocator served (mapping failed) moves to 2 MiB pages on growth */
  fail_maps = 1;
  q = t_malloc (3 * MIB);
  fail_maps = 0;
  fill (q, 3 * MIB, 5);
  p = t_realloc (q, 5 * MIB);
  CHECK (!kha_owned (q) && kha_owned (p) && same (p, 3 * MIB, 5), "realloc system 3 MiB -> 5 MiB: moved to 2 MiB pages, data kept");
  t_free (p);

  t_free (NULL);
  q = t_realloc (NULL, 10);
  t_free (q);
  CHECK (sys_live == 0 && maps_live == maps && unmap_bad == 0 && kha_live == 0,
	 "nothing left: %ld system, %ld mappings, %ld bad unmaps, %lu live blocks", sys_live, maps_live - maps,
	 unmap_bad, kha_live);
}

static void fallback (void)
{
  long fb = kha_fallbacks;
  void *p[6] = { 0 };
  fail_maps = 1;
  errno = 1234;
  p[0] = t_malloc (3 * MIB);
  p[1] = t_calloc (1, 3 * MIB);
  p[2] = t_realloc (NULL, 3 * MIB);
  int rc = t_posix_memalign (&p[3], 4096, 3 * MIB);
  p[4] = t_aligned_alloc (64, 3 * MIB);
  p[5] = t_memalign (128, 3 * MIB);
  int err = errno;
  fail_maps = 0;
  int ok = rc == 0;
  for (int i = 0; i < 6; i++) ok &= p[i] && !kha_owned (p[i]);
  int zero = 1;
  for (size_t i = 0; i < 3 * MIB; i += 512) zero &= ((char *) p[1])[i] == 0;
  CHECK (ok && zero && err == 1234 && kha_fallbacks == (unsigned long) fb + 6 && (uintptr_t) p[3] % 4096 == 0 && (uintptr_t) p[5] % 128 == 0,
	 "mapping fails: all six entry points served by the system allocator, errno kept (%d), %lu counted, calloc zero",
	 err, kha_fallbacks - fb);
  for (int i = 0; i < 6; i++) t_free (p[i]);
  CHECK (sys_live == 0, "fallback blocks freed through free");
}

/* ---- threads ------------------------------------------------------------------------------- */

static unsigned rnd (unsigned *s) { *s = *s * 1103515245u + 12345u; return *s >> 8; }

static void *worker (void *arg)
{
  unsigned seed = (unsigned) (uintptr_t) arg * 2654435761u + 1;
  unsigned char *slot[6] = { 0 };
  size_t len[6] = { 0 };
  unsigned tag[6] = { 0 };
  long bad = 0;
  for (int it = 0; it < 1500; it++)
    {
      int k = rnd (&seed) % 6;
      if (slot[k] && !same (slot[k], len[k], tag[k])) bad++;
      unsigned r = rnd (&seed);
      size_t n = r % 4 ? 1 + rnd (&seed) % 70000 : 2 * MIB + rnd (&seed) % (5 * MIB);
      if (slot[k] && r % 3 == 0)
	{
	  unsigned char *q = t_realloc (slot[k], n);
	  if (!q) { bad++; continue; }
	  if (!prefix (q, n < len[k] ? n : len[k], tag[k])) bad++;
	  slot[k] = q;
	}
      else
	{
	  t_free (slot[k]);
	  void *v = NULL;
	  switch (r % 5)
	    {
	    case 0: slot[k] = t_malloc (n); break;
	    case 1: slot[k] = t_calloc (1, n); break;
	    case 2: slot[k] = t_posix_memalign (&v, 256, n) ? NULL : v; break;
	    case 3: slot[k] = t_aligned_alloc (4096, n); break;
	    default: slot[k] = t_memalign (64, n); break;
	    }
	  if (!slot[k]) { bad++; continue; }
	}
      len[k] = n;
      tag[k] = rnd (&seed);
      fill (slot[k], n, tag[k]);
    }
  for (int k = 0; k < 6; k++)
    {
      if (slot[k] && !same (slot[k], len[k], tag[k])) bad++;
      t_free (slot[k]);
    }
  return (void *) bad;
}

static void threads (void)
{
  pthread_t th[8];
  long bad = 0;
  unsigned long blocks = kha_blocks, fb = kha_fallbacks;
  fail_every = 7;
  for (long i = 0; i < 8; i++) pthread_create (&th[i], NULL, worker, (void *) i);
  for (int i = 0; i < 8; i++) { void *r; pthread_join (th[i], &r); bad += (long) r; }
  fail_every = 0;
  CHECK (bad == 0 && kha_blocks > blocks + 500 && kha_fallbacks > fb + 50,
	 "8 threads x 1500 operations: %ld corrupt or failed, %lu blocks, %lu fallbacks", bad, kha_blocks - blocks,
	 kha_fallbacks - fb);
  CHECK (sys_live == 0 && maps_live == 0 && unmap_bad == 0 && kha_live == 0,
	 "after the threads: %ld system, %ld mappings, %ld bad unmaps, %lu live blocks", sys_live, maps_live, unmap_bad,
	 kha_live);
}

int main (void)
{
  rounding_and_stagger ();
  alignment ();
  across ();
  fallback ();
  threads ();
  printf ("%s huge-alloc: %d failed\n", failed ? "FAIL" : "PASS", failed);
  return failed != 0;
}
