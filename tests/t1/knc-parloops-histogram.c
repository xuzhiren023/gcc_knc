// options: -O2 -march=knc -ftree-parallelize-loops=4 -fdump-tree-optimized=stderr
// scan-asm-func count_bytes: (?:call|jmp)\s+count_bytes\._loopfn\.\d+
// scan-asm: ^count_bytes\._loopfn\.\d+:\s*\n(?:(?!^\s*\.size)[\s\S])*?\bcall\s+GOMP_parallel\b
// scan-asm-func weighted: (?:call|jmp)\s+weighted\._loopfn\.\d+
// scan-asm: ^weighted\._loopfn\.\d+:\s*\n(?:(?!^\s*\.size)[\s\S])*?\bcall\s+GOMP_parallel\b
// scan-output: ^;; Function weighted\._loopfn\.\d+ \((?:(?!^;; Function)[\s\S])*?(_\d+) = \(unsigned int\) _\d+;\s+(_\d+) = \(unsigned int\) _\d+;\s+_\d+ = (?:\1 \+ \2|\2 \+ \1);
// scan-asm-func array256: (?:call|jmp)\s+array256\._loopfn\.\d+
// scan-asm: ^array256\._loopfn\.\d+:\s*\n(?:(?!^\s*\.size)[\s\S])*?\bcall\s+GOMP_parallel\b
// scan-asm-not: ^(?:unbounded|over_cap|fp_bins|indirect_key|array257|pointer257)\._loopfn\.
#include <stddef.h>

#ifndef DRIVER
__attribute__ ((noipa)) void
count_bytes (unsigned *h, const unsigned char *key, size_t n)
{
  for (size_t i = 0; i < n; ++i)
    ++h[key[i]];
}

__attribute__ ((noipa)) void
weighted (int *restrict h, const unsigned char *key, const int *weight, size_t n)
{
  for (size_t i = 0; i < n; ++i)
    if (key[i] < 16)
      h[key[i]] += weight[i];
}

void unbounded (unsigned *restrict h, const unsigned *key, size_t n)
{
  for (size_t i = 0; i < n; ++i) ++h[key[i]];
}
void over_cap (unsigned *restrict h, const unsigned *key, size_t n)
{
  for (size_t i = 0; i < n; ++i) ++h[key[i] & 511];
}
void fp_bins (double *restrict h, const unsigned char *key, size_t n)
{
  for (size_t i = 0; i < n; ++i) ++h[key[i]];
}
void indirect_key (unsigned *h, const unsigned char *key, const unsigned *idx, size_t n)
{
  for (size_t i = 0; i < n; ++i) ++h[key[idx[i]]];
}
unsigned *array256 (const unsigned short *key, size_t n)
{
  static unsigned h[256];
  for (size_t i = 0; i < n; ++i) ++h[key[i]];
  return h;
}
unsigned *array257 (const unsigned short *key, size_t n)
{
  static unsigned h[257];
  for (size_t i = 0; i < n; ++i) ++h[key[i]];
  return h;
}
void pointer257 (unsigned *restrict h, const unsigned short *key, size_t n)
{
  for (size_t i = 0; i < n; ++i)
    if (key[i] <= 256) ++h[key[i]];
}
#else
/* Compile the driver with autopar off. Wrap GOMP_parallel and calloc at link. */
#include <errno.h>
#include <limits.h>
#include <stdio.h>
#include <string.h>
#include <sys/mman.h>
#include <unistd.h>
extern void count_bytes (unsigned *, const unsigned char *, size_t);
extern void weighted (int *restrict, const unsigned char *, const int *, size_t);
extern void __real_GOMP_parallel (void (*) (void *), void *, unsigned, unsigned);
extern void *__real_calloc (size_t, size_t);
static unsigned forks;
static int fail_alloc;
void *__wrap_calloc (size_t n, size_t size)
{
  if (!fail_alloc) return __real_calloc (n, size);
  fail_alloc = 0;
  errno = ENOMEM;
  return NULL;
}

void __wrap_GOMP_parallel (void (*fn) (void *), void *data, unsigned n, unsigned flags)
{
  ++forks;
  __real_GOMP_parallel (fn, data, n, flags);
}

enum { n = 1 << 22 };
static int alias_case (size_t bin_word, size_t key_byte, unsigned want_forks)
{
  static unsigned data[n / sizeof (unsigned) + 256], ref[n / sizeof (unsigned) + 256];
  memset (data, 0, sizeof data);
  memset (ref, 0, sizeof ref);
  data[bin_word] = ref[bin_word] = 255;
  unsigned char *key = (unsigned char *) &ref + key_byte;
  for (size_t i = 0; i < n; ++i) ++ref[bin_word + key[i]];
  unsigned before = forks;
  count_bytes (data + bin_word, (unsigned char *) &data + key_byte, n);
  return forks - before == want_forks && !memcmp (data, ref, sizeof data);
}

extern unsigned long long GOMP_knc_histogram_team (unsigned long long, unsigned, unsigned, unsigned);
static void warm_worker (void *arg) { (void) arg; }

int main (void)
{
  static unsigned char key[n];
  static int weight[n], bins[256] = { -1 }, expected[256] = { -1 };
  long page = sysconf (_SC_PAGESIZE);
  if (page <= 0) return 1;
  char *p = mmap (NULL, 2 * page, PROT_READ | PROT_WRITE,
                  MAP_PRIVATE | MAP_ANONYMOUS, -1, 0);
  if (p == MAP_FAILED || mprotect (p + page, page, PROT_NONE)) return 1;
  unsigned *only = (unsigned *) (p + page) - 1;
  *only = UINT_MAX;
  count_bytes (NULL, NULL, 0);
  count_bytes (only, key, 1);
  unsigned small = forks;
  __real_GOMP_parallel (warm_worker, NULL, 4, 0);
  count_bytes (only, key, n);
  unsigned count_forks = forks - small;
  fail_alloc = 1;
  errno = EDOM;
  count_bytes (only, key, n);
  int alloc_fallback = errno == EDOM && !fail_alloc && forks == small + count_forks;
  fail_alloc = 0;

  for (size_t i = 0; i < n; ++i) key[i] = i % 31;
  key[0] = key[1] = key[n / 2] = 0;
  weight[0] = INT_MAX; weight[1] = 1; weight[n / 2] = INT_MIN;
  weight[3] = -7; weight[15] = 9; weight[18] = 13;
  for (size_t i = 0; i < n; ++i)
    if (key[i] < 16) expected[key[i]] += weight[i];
  weighted (bins, key, weight, n);
  unsigned weighted_forks = forks - small - count_forks;

  int alias = alias_case (0, 0, 0) && alias_case (n / sizeof (unsigned), 1, 0)
              && alias_case (0, 256 * sizeof (unsigned) - 1, 0)
              && alias_case (n / sizeof (unsigned), 0, 1);
  int exact = *only == 2 * n && !memcmp (bins, expected, sizeof bins) && alias;
  __real_GOMP_parallel (warm_worker, NULL, 15, 0);
  unsigned wide = GOMP_knc_histogram_team (7799, 15, 256, 8);
  unsigned narrow = GOMP_knc_histogram_team (7799, 15, 1, 8);
  printf ("exact=%d small=%u count_forks=%u alloc_fallback=%d weighted_forks=%u wide=%u narrow=%u\n",
          exact, small, count_forks, alloc_fallback, weighted_forks, wide, narrow);
  return !(exact && !small && count_forks == 1 && alloc_fallback
           && weighted_forks == 1 && wide == 1 && narrow == 15);
}
#endif
