/* S15-54: the one data stream is loaded and stored in the long loop.
   Match its memory operands so an aligned constant cannot satisfy the check.  */
// options: -O3 -march=knc --param=vect-masked-alignment-peel=256
// scan-asm-func peel_long: (?m)^\s*vmovaps\s+[^\n]*\{%k[1-7]\}
// scan-asm-func peel_long: (?m)^(\.L\d+):\s*\n(?:(?!\.L\d+:)[\s\S])*?\bvmovaps\s+[^\n]*\([^)]+\),\s*%zmm\d+\s*\n(?:(?!\.L\d+:)[\s\S])*?\bvmovaps\s+%zmm\d+,\s*[^\n]*\([^)]+\)\s*\n(?:(?!\.L\d+:)[\s\S])*?\bj\w+\s+\1\s*$
// scan-asm-not: (?m)^\s*f(?:ld|st|add|sub|mul|div)\w*\s
// scan-asm-func peel_short: \bvloadunpacklps\b[\s\S]*\bvloadunpackhps\b[\s\S]*\bvpackstorelps\b[\s\S]*\bvpackstorehps\b

#define PEEL_LONG_N 511

void peel_long (float *);

#ifndef KNC_PEEL_DRIVER
__attribute__((noipa)) void
peel_long (float *a)
{
  for (int i = 0; i < PEEL_LONG_N; ++i)
    a[i] *= a[i];
}

__attribute__((noipa)) void
peel_short (float *a)
{
  for (int i = 0; i < 32; ++i)
    a[i] += 1.0f;
}
#endif
