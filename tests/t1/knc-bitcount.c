// S15-06: -march=knc uses the card's scalar popcnt, lzcnt and tzcnt (VEX-encoded, register source,
// 32 and 64 bits only; docs/research/s15-06-bitcount.md).  Before: a call to __popcountdi2, bsr plus
// a fixup for clz, and rep; bsf (a plain bsf on KNC) for ctz.
// lzcnt and tzcnt return the operand width for a zero input, so "x ? clz(x) : width" is one
// instruction with no test or branch.  Memory and 16-bit sources must reach the instructions through
// a register: the k1om assembler has no other form, and this runner assembles with --march=k1om.
// options: -O2 -march=knc
// scan-asm-not: __popcount
// scan-asm-func pc32: \bpopcntl?\s+%(?:e\w+|r\d+d),\s*%(?:e\w+|r\d+d)
// scan-asm-func pc64: \bpopcntq?\s+%r\w+,\s*%r\w+
// scan-asm-func pc32_zext: \bpopcntl?\s+%(?:e\w+|r\d+d),
// scan-asm-func pc_mem: \bpopcntl?\s+%(?:e\w+|r\d+d),
// scan-asm-func pc16_mem: \bpopcnt[lq]?\s+%
// scan-asm-func clz32: \A(?![\s\S]*^\s*bs[fr])[\s\S]*\blzcntl?\s+%(?:e\w+|r\d+d),\s*%(?:e\w+|r\d+d)
// scan-asm-func clz64: \A(?![\s\S]*^\s*bs[fr])[\s\S]*\blzcntq?\s+%r\w+,\s*%r\w+
// scan-asm-func ctz32: \A(?![\s\S]*^\s*(?:rep|bs[fr]))[\s\S]*\btzcntl?\s+%(?:e\w+|r\d+d),\s*%(?:e\w+|r\d+d)
// scan-asm-func ctz64: \A(?![\s\S]*^\s*(?:rep|bs[fr]))[\s\S]*\btzcntq?\s+%r\w+,\s*%r\w+
// scan-asm-func clz32_or_width: \A(?![\s\S]*^\s*(?:test|cmp|j|bs[fr]))[\s\S]*\blzcntl?\s+%edi,\s*%eax
// scan-asm-func clz64_or_width: \A(?![\s\S]*^\s*(?:test|cmp|j|bs[fr]))[\s\S]*\blzcntq?\s+%rdi,\s*%rax
// scan-asm-func ctz32_or_width: \A(?![\s\S]*^\s*(?:test|cmp|j|rep|bs[fr]))[\s\S]*\btzcntl?\s+%edi,\s*%eax
// scan-asm-func ctz64_or_width: \A(?![\s\S]*^\s*(?:test|cmp|j|rep|bs[fr]))[\s\S]*\btzcntq?\s+%rdi,\s*%rax
// scan-asm-func clz16: \blzcnt[lq]?\s+%
// scan-asm-func ctz16: \btzcnt[lq]?\s+%
// scan-asm-func ffs32: \btzcntl?\s+%
// The 16-bit intrinsics and builtins count in 32 bits (lead decision: no 16-bit lzcnt from headers).
// scan-asm-func lzcnt16_intrin: \blzcntl?\s+%(?:e\w+|r\d+d),
// scan-asm-func lzcnt32_intrin: \blzcntl?\s+%(?:e\w+|r\d+d),
// scan-asm-func clzs_builtin: \blzcntl?\s+%(?:e\w+|r\d+d),

#include <x86gprintrin.h>

int pc32 (unsigned x) { return __builtin_popcount (x); }
int pc64 (unsigned long x) { return __builtin_popcountl (x); }
unsigned long pc32_zext (unsigned x) { return __builtin_popcount (x); }
int pc_mem (const unsigned *p) { return __builtin_popcount (*p); }
int pc16_mem (const unsigned short *p) { return __builtin_popcountg (*p); }

int clz32 (unsigned x) { return __builtin_clz (x); }
int clz64 (unsigned long x) { return __builtin_clzl (x); }
int ctz32 (unsigned x) { return __builtin_ctz (x); }
int ctz64 (unsigned long x) { return __builtin_ctzl (x); }

int clz32_or_width (unsigned x) { return x ? __builtin_clz (x) : 32; }
int clz64_or_width (unsigned long x) { return x ? __builtin_clzl (x) : 64; }
int ctz32_or_width (unsigned x) { return x ? __builtin_ctz (x) : 32; }
int ctz64_or_width (unsigned long x) { return x ? __builtin_ctzl (x) : 64; }

int clz16 (unsigned short x) { return __builtin_clzg (x, 16); }
int ctz16 (unsigned short x) { return __builtin_ctzg (x, 16); }
int ffs32 (int x) { return __builtin_ffs (x); }

unsigned short lzcnt16_intrin (unsigned short x) { return __lzcnt16 (x); }
unsigned lzcnt32_intrin (unsigned x) { return _lzcnt_u32 (x); }
unsigned short clzs_builtin (unsigned short x) { return __builtin_clzs (x); }
