/* S12-34 card probe, run by the lead after building at -O2 and -O3:
   xgcc -B<build>/ -O3 -march=knc tests/t2/knc-convert-byte-store-unaligned.c -o <shared>/byte-store
   tools/card_run <shared>/byte-store
   A truncating store of 16 ints to a 1-byte-aligned V16QI (or V16HI) destination
   writes exactly 16 (32) bytes and each byte is the lane modulo 256 (65536); the guard
   bytes on both sides are unchanged.  All 64 destination offsets, both widths. */
#include <stdio.h>
#include <string.h>

typedef unsigned char bytes __attribute__((vector_size(16)));
typedef unsigned short words __attribute__((vector_size(32)));
typedef int dwords __attribute__((vector_size(64)));
typedef bytes loose_bytes __attribute__((aligned(1), may_alias));
typedef words loose_words __attribute__((aligned(1), may_alias));
#define NOIPA __attribute__((noipa))

static NOIPA void store8 (unsigned char *p, dwords v)
{
  *(loose_bytes *) p = __builtin_convertvector (v, bytes);
}

static NOIPA void store16 (unsigned char *p, dwords v)
{
  *(loose_words *) p = __builtin_convertvector (v, words);
}

int main (void)
{
  int bad = 0;
  for (int off = 0; off < 64; off++)
    for (int width = 1; width <= 2; width++)
      {
        unsigned char buf[256];
        memset (buf, 0xA5, sizeof buf);
        dwords v;
        for (int i = 0; i < 16; i++)
          v[i] = (i * 0x01010101 + 0x12345 * (i + 1)) ^ (i << 20);
        __asm__ volatile ("" : "+YJ" (v));
        if (width == 1)
          store8 (buf + 64 + off, v);
        else
          store16 (buf + 64 + off, v);
        for (int k = 0; k < (int) sizeof buf; k++)
          {
            int rel = k - (64 + off);
            unsigned char want = 0xA5;
            if (rel >= 0 && rel < 16 * width)
              {
                int lane = rel / width, byte = rel % width;
                want = ((unsigned) v[lane] >> (8 * byte)) & 0xff;
              }
            if (buf[k] != want)
              {
                if (bad++ < 8)
                  printf ("FAIL width %d off %d byte %d: %02x want %02x\n",
                          width, off, k, buf[k], want);
              }
          }
      }
  puts (bad ? "FAIL" : "PASS");
  return bad != 0;
}
