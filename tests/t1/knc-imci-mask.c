/* Copyright (C) 2026 GCC-KNC contributors
   SPDX-License-Identifier: GPL-3.0-or-later WITH GCC-exception-3.1 */
// options: -O2 -march=knc
// scan-asm-func imci_kand: \bkand\s
// scan-asm-func imci_kandn: \bkandn\s
// scan-asm-func imci_kandnr: \bkandnr\s
// scan-asm-func imci_kor: \bkor\s
// scan-asm-func imci_kxor: \bkxor\s
// scan-asm-func imci_kxnor: \bkxnor\s
// scan-asm-func imci_knot: \bknot\s
// scan-asm-func imci_kmov: \bkmov\s+%k[0-7],\s*%k[0-7]\b
// scan-asm-func imci_kmerge2l1h: \bkmerge2l1h\s
// scan-asm-func imci_kmerge2l1l: \bkmerge2l1l\s
// scan-asm-func imci_kmovlhb: \bkmerge2l1l\s
// scan-asm-func imci_kortestz: \bkortest\s
// scan-asm-func imci_kortestc: \bkortest\s
// scan-asm-func imci_kconcathi_64: \bkconcath\s
// scan-asm-func imci_kconcatlo_64: \bkconcatl\s
// scan-asm-func imci_kextract_64: \bkextract\s
// scan-asm-func imci_int2mask: \bkmov\s+%(?:e\w+|r\d+d),\s*%k[0-7]\b
// scan-asm-func imci_mask2int: \bkmov\s+%k[0-7],\s*%(?:e\w+|r\d+d)\b

#include <immintrin.h>

#define BINARY(type, name)                            \
  type imci_##name (__mmask16 a, __mmask16 b)         \
  { return _mm512_##name (a, b); }

BINARY (__mmask16, kand)
BINARY (__mmask16, kandn)
BINARY (__mmask16, kandnr)
BINARY (__mmask16, kor)
BINARY (__mmask16, kxor)
BINARY (__mmask16, kxnor)
BINARY (__mmask16, kmerge2l1h)
BINARY (__mmask16, kmerge2l1l)
BINARY (__mmask16, kmovlhb)
BINARY (int, kortestz)
BINARY (int, kortestc)
BINARY (long long, kconcathi_64)
BINARY (long long, kconcatlo_64)

__mmask16 imci_knot (__mmask16 a) { return _mm512_knot (a); }
__mmask16 imci_kmov (__mmask16 a) { return _mm512_kmov (a); }

__mmask16
imci_kextract_64 (long long a, unsigned field)
{
  switch (field)
    {
    case 0: return _mm512_kextract_64 (a, 0);
    case 1: return _mm512_kextract_64 (a, 1);
    case 2: return _mm512_kextract_64 (a, 2);
    default: return _mm512_kextract_64 (a, 3);
    }
}

/* Put the mask on the register boundary even when the ABI uses a GPR. */
__mmask16
imci_int2mask (int a)
{
  __mmask16 k = _mm512_int2mask (a);
  __asm__ ("" : "+YK" (k));
  return k;
}

int
imci_mask2int (__mmask16 k)
{
  __asm__ ("" : "+YK" (k));
  return _mm512_mask2int (k);
}
