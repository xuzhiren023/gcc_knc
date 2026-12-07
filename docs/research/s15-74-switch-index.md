# S15-74: switch index read once (clox dispatch head)

Change: `--param tablejump-index-reg` (gcc/params.opt, default 0). When it is set, `do_tablejump` (gcc/expr.cc) puts a
MEM index into a register once, before the range compare. `-march=knc` sets it to 1 (`ix86_knc_vectorizer_params`);
other targets are unchanged (x86 identity, run by the lead: 1962 identical at -O2 and -O2 -mavx512f).
Cause and model: `docs/research/s15-71-clox-dispatch.md`.

On clox `vm.c` and the T1 reducer, the head is now GCC 5.1.1's form: `movzbl -1(%rcx),%eax; cmpb $36,%al; ja;
jmp *T(,%rax,8)`. With the param at 0 the old form comes back (`cmpb $36,-1(%rdx); ja; movzbl -1(%rdx),%ecx; jmp *`).

## Card (lead, 2026-11-20, ended 15:50 EST; 7120, one core, ECC off, Turbo on; all arms in one job)

Staging: `python tools/s15_74/stage.py`. Collect: `python tools/s15_74/stage.py collect .work/_state/s15-74-card/s74.out`.
Arms: `d` = S15-63's GCC 5.1.1 -O2 binary. `k0` = slot-4 GCC-KNC -O2 -march=knc with the param at 0 (byte-identical to
S15-63's `clox.k`). `kn` = the same compiler with the -march=knc default. 3 rounds per arm, with the order reversed on
odd rounds. Absolute times run about 7% above S15-63's job (a different card state), so compare arms within this job only.

Language tests, `kn`: 246 pass, 0 fail.

| probe (TSC ticks per dispatch, n = 21) | param 0 | S15-74 | saved |
|---|---|---|---|
| eq (push, push, equal, pop) | 31.454 | 27.428 | 4.026 |
| pp (push, pop) | 29.218 | 25.190 | 4.028 |
| cp (constant, pop) | 34.680 | 30.660 | 4.020 |

S15-71 measured 27.449 ticks for the hand-rewritten GCC 5.1.1 head on eq; the compiler's output now gives the same.

| clox, median of 3 (s) | GCC 5.1.1 | param 0 | S15-74 | GCC 5.1.1 / S15-74 | param 0 / S15-74 |
|---|---|---|---|---|---|
| equality | 47.68 | 53.17 | 46.80 | 1.019 | 1.136 |
| fib | 15.23 | 16.15 | 14.77 | 1.032 | 1.094 |
| binary_trees | 28.96 | 29.43 | 28.30 | 1.023 | 1.040 |
| instantiation | 11.33 | 11.00 | 10.72 | 1.057 | 1.026 |
| invocation | 5.30 | 5.26 | 5.02 | 1.056 | 1.048 |
| method_call | 2.98 | 3.10 | 2.93 | 1.015 | 1.058 |
| properties | 7.06 | 7.27 | 7.00 | 1.009 | 1.039 |
| trees | 39.28 | 41.16 | 39.04 | 1.006 | 1.054 |
| zoo | 5.81 | 5.98 | 5.73 | 1.015 | 1.045 |

Spreads are within 0.6% everywhere. stdout (numbers dropped) agrees across the binaries and rounds for every benchmark.

Against the S15-71 prediction (S15-71 rewrote only the head): equality vs the control was 1.119x there and is 1.136x
here, and fib was 1.079x there and is 1.094x here. The probe matches the hand-written GCC 5 head. Every clox benchmark
is now faster than GCC 5.1.1. Before the change, seven of the nine were slower.

## ICE sweep (torture compile, slot 4 at 34141a2ea9a, --jobs 4, 15:52-16:47 EST)

All four levels (O0, O2, O2-g, O3) were compiled, ending 16:47. The output folder `.work/_shared/torture-compile` holds
23, 22, 22 and 22 failure logs. None of them contains an internal compiler error, a segfault or a timeout. That is the
same 22 expected failures per level that S15-73 recorded. The script then hung before it wrote its summary: no
compiler children, almost no CPU, the same hang S15-73 hit. So there is no summary table. The process (Cygwin pid
88333) is still alive for the lead to stop. The engineer's kill was refused by the sandbox.
