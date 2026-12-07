// S15-70: the KNC -O2 inline limits (knc-inline-params.c) leave -Os alone.
// options: -Os -march=knc -Q --help=params
// scan-output: ^\s*--param=max-inline-insns-single=\s+70\s*$
// scan-output: ^\s*--param=max-inline-insns-auto=\s+15\s*$
// scan-output: ^\s*--param=early-inlining-insns=\s+6\s*$
int knc_inline_params_os (void) { return 0; }
