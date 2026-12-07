// options: -O2 -march=knc
// Compile the same file with -msse4.2 on x64 and compare stdout byte for byte.
#include <nmmintrin.h>
#include <limits.h>
#include <stdio.h>

static void
row (int sample, int control, char kind, __m128i mask, int index,
     int above, int carry, int overflow, int sign, int zero)
{
  const unsigned char *bytes = (const unsigned char *) &mask;
  printf ("%d %02x %c ", sample, (unsigned) control, kind);
  for (int i = 0; i < 16; ++i)
    printf ("%02x", (unsigned) bytes[i]);
  printf (" %d %d %d %d %d %d\n", index, above, carry, overflow, sign, zero);
}

static __attribute__ ((noipa)) void
compare (int sample, __m128i a, int la, __m128i b, int lb)
{
#define EXPLICIT(q, k) _mm_cmpestr##q (a, la, b, lb, k)
#define IMPLICIT(q, k) _mm_cmpistr##q (a, b, k)
#define ROW(kind, query, k) \
  row (sample, k, kind, query (m, k), query (i, k), query (a, k), \
       query (c, k), query (o, k), query (s, k), query (z, k))
#define FORMAT(k) ROW ('E', EXPLICIT, k); ROW ('I', IMPLICIT, k)
#define FORMATS(k) FORMAT (k); FORMAT (k + 1); FORMAT (k + 2); FORMAT (k + 3)
#define AGGREGATIONS(k) FORMATS (k); FORMATS (k + 4); FORMATS (k + 8); FORMATS (k + 12)
#define POLARITIES(k) \
  AGGREGATIONS (k); AGGREGATIONS (k + 16); AGGREGATIONS (k + 32); AGGREGATIONS (k + 48)
  POLARITIES (0);
  POLARITIES (64);
}

int
main (void)
{
  static const struct {
    unsigned char a[16], b[16];
    int la, lb;
  } samples[] = {
    /* Byte and word terminators at different positions, followed by matches. */
    { {0x80,0x80, 4,5, 0,7, 0,0, 4,5, 6,7, 8,9, 10,11},
      {0x80,0x80, 2,3, 4,5, 0,6, 0,0, 4,5, 8,9, 4,5}, -5, 12 },
    /* Full vectors, a range crossing zero when signed, and an ordered
       match that starts at the last word and runs off the register. */
    { {0x80,0x80, 4,5, 6,7, 8,9, 1,2, 3,4, 5,6, 7,8},
      {1,2, 3,4, 5,6, 7,8, 9,10, 11,12, 13,14, 0x80,0x80}, 23, INT_MIN },
    /* Empty pattern, then a short pattern against an empty string. */
    { {0}, {1,2,3,4,5,6,7,8,9,10,11,12,13,14,15,16}, 0, 16 },
    { {1,2,3,4}, {0}, 4, 0 }
  };
  for (unsigned i = 0; i < sizeof samples / sizeof samples[0]; ++i)
    compare (i, _mm_loadu_si128 ((const __m128i *) samples[i].a), samples[i].la,
             _mm_loadu_si128 ((const __m128i *) samples[i].b), samples[i].lb);
  return 0;
}
