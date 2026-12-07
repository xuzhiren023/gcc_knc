// S15-70: -march=knc -O2 inlines with the -O3 limits (card A/B: tramp3d-v4 0.697
// of -O2's time, 1.058x GCC 5.1.1 -O2; development units geomean 0.997).  -Os
// keeps the generic -O2 limits (knc-inline-params-os.c).
// options: -O2 -march=knc -Q --help=params
// scan-output: ^\s*--param=max-inline-insns-single=\s+200\s*$
// scan-output: ^\s*--param=max-inline-insns-auto=\s+30\s*$
// scan-output: ^\s*--param=early-inlining-insns=\s+14\s*$
int knc_inline_params (void) { return 0; }
