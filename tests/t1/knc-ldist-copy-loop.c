/* S15-66: on KNC, loop distribution must not turn a vectorizable copy
   loop into a call to the k1om glibc memcpy, a scalar 8-byte copy
   without prefetch (S15-08: 33% of STREAM's ticks).  The vector loop
   is 2.6x that memcpy at 1 MiB (memprobe row `up`).  Fill loops stay
   vector loops too (S15-66 card A/B: no unit slower, all exact).  A copy
   or fill the vectorizer cannot do (an aggregate or byte element) still
   becomes memcpy or memset.  */
// options: -O2 -march=knc
// scan-asm-func copy_stream: \A(?![\s\S]*\bmemcpy\b)[\s\S]*vmov\w*pd\s+%zmm\d+, c\b
// scan-asm-func copy_ints: \A(?![\s\S]*\bmemcpy\b)[\s\S]*%zmm\d+, \(
// scan-asm-func copy_struct: (call|jmp)\s+memcpy\b
// scan-asm-func copy_memcpy: \A(?![\s\S]*\b(?:memcpy|memmove)\b)[\s\S]*(?:vmov\w*pd|vpackstorelq)\s+%zmm\d+,
// scan-asm-func copy_aggregate: \A(?![\s\S]*\b(?:memcpy|memmove)\b)[\s\S]*(?:vmov\w*pd|vpackstorelq)\s+%zmm\d+,
// scan-asm-func copy_memmove: (?:vpackstorelq|vmov\w*pd)\s+%zmm\d+,[\s\S]*(?:call|jmp)\s+memmove\b
// scan-asm-func copy_tiny: \A(?![\s\S]*%zmm)(?![\s\S]*\b(?:memcpy|memmove)\b)
// scan-asm-func fill_stream: \A(?![\s\S]*\bmemset\b)[\s\S]*vmov\w*pd\s+%zmm\d+,
// scan-asm-func fill_bytes: (call|jmp)\s+memset\b

#define N (1L << 24)

double a[N], c[N];

/* STREAM's Copy kernel: constant trip count, static arrays.  */
void
copy_stream (void)
{
  for (long j = 0; j < N; j++)
    c[j] = a[j];
}

/* Runtime count, pointer arguments, unknown alignment.  */
void
copy_ints (int *restrict d, const int *restrict s, int n)
{
  for (int j = 0; j < n; j++)
    d[j] = s[j];
}

struct rgb { int r, g, b; };

void
copy_struct (struct rgb *restrict d, const struct rgb *restrict s, int n)
{
  for (int j = 0; j < n; j++)
    d[j] = s[j];
}

/* STREAM's initialization of c[].  */
void
fill_stream (void)
{
  for (long j = 0; j < N; j++)
    c[j] = 0.0;
}

void
fill_bytes (char *p, int n)
{
  for (int j = 0; j < n; j++)
    p[j] = 0;
}

/* S17C-05: a call to memcpy, or an aggregate assignment, is the same copy as
   the loop above and takes the same vector expansion from 64 bytes up; a
   memmove of unknown size keeps the call for small and overlapping
   regions; 32 bytes are plain moves.  */
#include <string.h>

void
copy_memcpy (void)
{
  memcpy (c, a, sizeof a);
}

struct big { double v[N]; };
struct big sa, sc;

void
copy_aggregate (void)
{
  sc = sa;
}

void
copy_memmove (double *d, const double *s, long n)
{
  memmove (d, s, n * sizeof (double));
}

struct small { double v[4]; };
struct small ta, tc;

void
copy_tiny (void)
{
  tc = ta;
}
