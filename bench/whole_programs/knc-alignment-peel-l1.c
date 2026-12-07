/* Compile the kernel separately at -O3 -march=knc with the peel arm's
   parameter.  Compile the driver with -DKNC_PEEL_DRIVER -O2 -march=knc.  */

enum { elements = 4095, repeats = 65536 };

void add_one (float *);

#ifndef KNC_PEEL_DRIVER
void
add_one (float *a)
{
  for (int i = 0; i < elements; ++i)
    a[i] += 1.0f;
}
#else
#include <stdio.h>

static float data[elements + 1] __attribute__((aligned (64)));

int
main (void)
{
  float *a = data + 1;
  data[0] = -1.0f;
  for (int i = 0; i < elements; ++i)
    a[i] = i % 32;

  for (int r = 0; r < repeats; ++r)
    add_one (a);

  if (data[0] != -1.0f)
    return 1;
  for (int i = 0; i < elements; ++i)
    if (a[i] != (float) (i % 32 + repeats))
      {
        fprintf (stderr, "S15-54 L1 mismatch at %d\n", i);
        return 1;
      }

  FILE *out = fopen ("arrays.bin", "wb");
  if (!out)
    return 2;
  size_t written = fwrite (data, sizeof (*data), elements + 1, out);
  return fclose (out) != 0 || written != elements + 1 ? 2 : 0;
}
#endif
