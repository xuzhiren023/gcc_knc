/* Build twice with stb_image.h from S16-126 N7, once with -DSTBI_NO_SIMD.
   Link the two objects with a third build of this file using -DDRIVER. */
#include <stdio.h>
#include <string.h>
#include <time.h>
enum { width = 1024, repeats = 512 };
typedef void kernel (int, unsigned char *, unsigned char *, unsigned char *, unsigned char *);

#ifndef DRIVER
#define STB_IMAGE_STATIC
#define STB_IMAGE_IMPLEMENTATION
#define STBI_ONLY_JPEG
#define STBI_NO_STDIO
#include "stb_image.h"
#ifdef STBI_NO_SIMD
void portable (int op, unsigned char *out, unsigned char *a, unsigned char *b, unsigned char *c)
{
  if (op) stbi__YCbCr_to_RGB_row (out, a, b, c, width, 4);
  else stbi__resample_row_hv_2 (out, a, b, width, 2);
}
#else
void compatibility (int op, unsigned char *out, unsigned char *a, unsigned char *b, unsigned char *c)
{
  if (op) stbi__YCbCr_to_RGB_simd (out, a, b, c, width, 4);
  else stbi__resample_row_hv_2_simd (out, a, b, width, 2);
}
#endif
#else
extern kernel portable, compatibility;
static unsigned char y[width], cb[width], cr[width], ref[4 * width], got[4 * width];

static double
run (kernel *f, int op, unsigned char *out)
{
  struct timespec start, end;
  f (op, out, y, cb, cr);
  clock_gettime (CLOCK_MONOTONIC, &start);
  for (int i = 0; i < repeats; ++i) f (op, out, y, cb, cr);
  clock_gettime (CLOCK_MONOTONIC, &end);
  return (end.tv_sec - start.tv_sec) * 1e3 + (end.tv_nsec - start.tv_nsec) * 1e-6;
}

int main (void)
{
  for (int i = 0; i < width; ++i)
    { y[i] = 17 * i; cb[i] = i + 5; cr[i] = i * i + 3; }
  for (int op = 0; op < 2; ++op)
    {
      double p = run (portable, op, ref);
      double c = run (compatibility, op, got);
      int equal = !memcmp (ref, got, (op ? 4 : 2) * width);
      printf ("%s %dx%d portable_ms=%.3f compatibility_ms=%.3f equal=%d\n",
              op ? "YCbCr_to_RGB" : "resample_hv_2", repeats, width, p, c, equal);
      if (!equal) return 1;
    }
  return 0;
}
#endif
