#include <stdio.h>

int
main (void)
{
  static const int bits_by_field[] = { 24, 0, 53, 64 };
  unsigned short cw;
  __asm__ volatile ("fnstcw %0" : "=m" (cw));
  unsigned int field = (cw >> 8) & 3;
  int bits = bits_by_field[field];
  printf ("x87 precision control %u (%d-bit)\n", field, bits);
  return bits != EXPECTED_BITS;
}
