/* Link the T1 indexed reductions using their stated options and the existing
   knc-gather16-masked.c fixture using its own options. Run with one worker. */
#include <stdio.h>

int sum_signed (const float *, const int *, int);
int sum_bounded (const float *, const unsigned *, int);
int omp_signed (const float *, const int *, int);
int omp_bounded (const float *, const unsigned *, int);
unsigned sum_words (const unsigned *, const int *, int);
unsigned xor_words (const unsigned *, const int *, int);
unsigned long xor_wide (const unsigned long *, const int *, int);
double csr_row (const double *, const double *, const int *, int);
void masked_gather (const float *);
extern int m[1024], idx_masked[1024];
extern float a_masked[1024];

enum { N = 1024, MID = N / 2 };
static float f[N];
static double x[N], a[N];
static unsigned words[N], tagged[N];
static unsigned long wide[N];
static int col[N];

__attribute__ ((noipa, optimize ("no-tree-vectorize"))) static int
check (int n)
{
  unsigned bits = 0, word_sum = 0;
  unsigned long bits64 = 0;
  int sum = 0, dot = 0;
  for (int i = 0; i < n; ++i)
    {
      int j = MID + col[i];
      bits ^= words[j];
      word_sum += words[j];
      bits64 ^= wide[j];
      sum += (int) f[j];
      dot += (int) a[i] * (int) x[j];
    }
  return sum_signed (f + MID, col, n) == sum
      && sum_bounded (f, tagged, n) == sum
      && omp_signed (f + MID, col, n) == sum
      && omp_bounded (f, tagged, n) == sum
      && xor_words (words + MID, col, n) == bits
      && sum_words (words + MID, col, n) == word_sum
      && xor_wide (wide + MID, col, n) == bits64
      && csr_row (a, x + MID, col, n) == dot;
}

int
main (void)
{
  unsigned seed = 797;
  for (int i = 0; i < N; ++i)
    {
      seed = seed * 1664525u + 1013904223u;
      words[i] = seed;
      wide[i] = ((unsigned long) seed << 32) | (seed ^ i);
      x[i] = f[i] = (int) (seed >> 24) - 128;
      a[i] = (i % 11) - 5;
    }
  for (int clustered = 0; clustered <= 1; ++clustered)
    {
      int line = 0;
      for (int i = 0; i < N; ++i)
        {
          seed = seed * 1664525u + 1013904223u;
          if ((i & 7) == 0)
            line = (seed >> 22) & ~15;
          int j = clustered ? line + (i & 7) : (int) (seed >> 22);
          col[i] = j - MID;
          tagged[i] = (unsigned) j | ((unsigned) (i & 1) << 31);
          m[i] = (i % 5) < 2;
          idx_masked[i] = m[i] ? j : 0x7fffffff;
          a_masked[i] = 1000;
        }
      masked_gather (f);
      for (int i = 0; i < N; ++i)
        if (a_masked[i] != (m[i] ? f[MID + col[i]] : 1000))
          {
            printf ("FAIL masked gather clustered=%d lane=%d\n", clustered, i);
            return 1;
          }
      const int lengths[] = { 15, 16, 17, 255, 1021 };
      for (unsigned i = 0; i < sizeof lengths / sizeof lengths[0]; ++i)
        if (!check (lengths[i]))
          {
            printf ("FAIL indexed reduction clustered=%d n=%d\n", clustered, lengths[i]);
            return 1;
          }
    }
  puts ("PASS indexed reductions and partial gather masks");
  return 0;
}
