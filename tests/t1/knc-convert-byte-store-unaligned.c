// S12-34, ADR-0008 point 7; mirror of knc-convert-byte-register.c for the store.
// A truncating store (V16SI to V16QI or V16HI) to a destination that is only
// 1-byte aligned must be legal code: an aligned stack slot and an exact-size copy,
// never an unrecognizable insn.
// options: -O3
// scan-asm-not: \bvpackstore[lh]
// scan-asm-func trunc_u8: \bvmovdqa32\s+%zmm\d+\{uint8\},\s*-?\d*\(%r[sb]p\)
// scan-asm-func trunc_u8: \bvpandd\s
// scan-asm-func trunc_packed_s16: \bvmovdqa32\s+%zmm\d+\{uint16\},\s*-?\d*\(%r[sb]p\)
typedef unsigned char bytes __attribute__((vector_size(16)));
typedef short words __attribute__((vector_size(32)));
typedef int dwords __attribute__((vector_size(64)));
typedef bytes loose_bytes __attribute__((aligned(1)));
struct __attribute__((packed)) packed_words { char c; words w; };

void trunc_u8 (loose_bytes *p, dwords v)
{
  *p = __builtin_convertvector (v, bytes);
}

void trunc_packed_s16 (struct packed_words *p, dwords v)
{
  p->w = __builtin_convertvector (v, words);
}
