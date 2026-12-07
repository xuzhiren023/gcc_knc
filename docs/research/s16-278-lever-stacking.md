# S16-278: stacking near-miss serial levers per program

Status: FINAL, round claude3. One card batch (one job, C1). Answer: savings stack as predicted (C1 additive to
0.02 s), but the near misses are small. The best stack measured is 1.184x on C1 (hand prefetch plus a library
exp), short of 1.2x. The compiler-derivable part there is D3 `l1` alone, 1.074x (exp is a runtime library and
inexact). No other program's discounted stack reaches 1.15x. Staging, scripts and output: `.work/_shared/S16-278/` (`c1/mkexp.sh`, `stage/s278-c1.sh`, `b1-C1.out`).

## Method

- Inputs only, nothing redone: S16-273 (final note, `census.tsv`, `x87stall.txt`, `b1-*.out`, `b2-*.out`,
  `b3-g2r.out`), S16-276, S16-268 (`prof1.txt`, `stage2/3` outputs), S16-266/267, S16-270. S16-264 has no note (a
  parallel counter-loop ticket, no serial lever).
- Program time: serial seconds at 60 cores (S16-273 census; equal to T1 within 2% except where noted). C1 is
  not in the census; its T1 (S16-268 base 12.14 s) is used.
- Disjoint savings add: whole = T / (T - sum of seconds saved). S16-273 measured this on N2-cpp (L1 + L2:
  predicted 11.14 s, measured 11.12 s).
- Discount for modelled gains = measured saving / modelled saving on the four cases the ticket names:

  | Case | Model | Card | Ratio of saved time |
  |---|---|---|---|
  | exp per call (S16-273 M2') | 3x (67% saved) | 1.45x (31%) | 0.46 |
  | H3 SFMT block (S16-276) | 4x (75%) | 2.6x (61.5%) | 0.82 |
  | N1 neighbour list, region (S16-276) | 1.35x (25.9%) | 0.85x on the region (-17%; program 0.91x) | -0.66 |
  | G2 exp, whole program (S16-273) | 1.25x (20%) | 1.07x (6.6%) | 0.33 |

  Class discount used per lever: instruction-count rewrites take H3's 0.82; library replacement takes G2's 0.33;
  latency-stall recovery (L5, M4) takes N1's, clamped to 0, because both measured x87 schedule attempts gained
  nothing. Both were sched1, the flag form, not L5/M4 itself: G2 0% (5-day driver, 0.48 s both arms), H8 0.8%
  slower; twin, G2 `Fun`: sched1 10658 against 9823 cycles, list scheduling 0. The median of the four ratios
  (0.40, between 0.33 and 0.46) is shown as a generous sensitivity column. L5 ceilings and N8's zero-libm figure
  are bounds, not models; the discounts are applied to them all the same.

## Step 1: ledger (lever x program, priced or measured)

Kept rows only; dropped levers are listed after the table. s = seconds; "card" = measured on the card.

| Program | Lever (region) | Region s | Gain | Source | Why not taken | Kind (strata) |
|---|---|---|---|---|---|---|
| N2-cpp | L1 range-check versioning (`evolve`) | 27.7 | card: saves 25.3 s, 2.23x program (ceiling) | S16-273 | taken (draft 2) | compiler; pattern in 12 workloads, gain on 1 (N) |
| N2-cpp | L2 word-at-a-time `countm` | 11.2 | card: saves 9.4 s, 1.26x | S16-273 | taken (draft 1) | compiler; 10 workloads, 4 strata (N, C, B, S); gain on N2 x2, N7 |
| N2-fortran | L2 `countm` | 7.5 | card: 31.49 -> 25.13 s, 1.25x (serial 1.22x) | S16-273 | taken | as above |
| N2-fortran | L4 invariant divide: reciprocal + one FMA correction | 19.2 | model: about 12 s if exact | S16-273 | exactness proof first | compiler; N only (N2-fortran; N3, N1 at function level) |
| N7 | L2 `countm` | 2.5 (census) | card: 7.71 -> 5.96 s, 1.29x on the staged run | S16-273 `b1-N7r2.out` | taken; S16-273's note kept the model (1.14x) | as L2 |
| N5 | L3 min-plus hoist + if-conversion | 18.9 | card: 3.49x | S16-273 | taken (draft 3) | compiler; 1 program (N) |
| H3 | SFMT recurrence blocking (VBC v3) | 1.38 | card: 2.6x region, 1.84x program | S16-276 | one-program pass, not filed | compiler-derivable; 1 program (H) |
| C5 | fc short-row promotion (D1) | 3.70 | card: 1.57x | S16-268 | ticketed (S16-270/271) | compiler; short-row sites in 24 programs |
| C5 | conv strided-operand packing (D2) | 3.06 | card: 1.35x | S16-268 | ticketed | compiler; confirmed on 1 |
| C5 | `img2col` range hoist | 1.20 | card: 1.03x | S16-268 | under the gate | compiler |
| C5 | fc + conv + img together | | card: 9.09 -> 3.23 s, 2.81x | S16-268 | | |
| C1 | D3 one-level pointee prefetch (`l1`) | | card: 1.077x | S16-268 | ticket draft D3 | compiler; proxy 8 programs in B, C, G, H, S |
| C1 | `pf1` (l1 + second line + field chain) | | card: 1.102x | S16-268 | field chain not proposed | partly hand |
| C1 | `pf3` (prefetch by allocation order) | | card: 1.156x | S16-268 | relies on allocation order; not derivable | one program's hand tuning |
| C1 | knc_exp for `exp` (ExponentialResidual) | 1.29 (`prof1.txt`: `exp` plus unresolved libm, all counted as exp) | per call measured 31% saved: about 0.40 s predicted; card 0.245 s (below) | S16-273 per-call x S16-268 profile | not tried | runtime library, not a compiler transformation |
| G2 | knc_exp for `exp` | about 2.7 | card: 12.88 -> 12.03 s, 1.071x (`b3-g2r.out`); `concentrations.bin` equal every rep | S16-273 | killed at 1.07x and for bits against glibc | runtime library; G, C (C1), N (N8 libm unknown) |
| G2 | L5/M4 x87 stall, `Fun`, `KppSolve`, `KppDecomp` | 2.0 (bound) | bound 1.18x; M4 unbuilt; sched1 (flag form) 0% on the 5-day driver | S16-273 | no scheduler exists | compiler; S, N, H, G |
| H8 | L5 x87 stall | 2.4 | bound 1.23x | S16-273 | as above | as above |
| S1 | L5 x87 stall (`CSE::collide`) | 7.1 | bound 1.32x | S16-273 | as above | as above |
| S10 | L5 x87 stall | 2.1 | bound 1.29x | S16-273 | as above | as above |
| H5 | L5 x87 stall (`radf4_ps`) | 1.5 | bound 1.47x | S16-273 | as above | as above |
| N13, S6-ex2, N8 | L5 x87 stall | 1.0, 4.3, 2.5 | bounds 1.16x, 1.11x, 1.08x | S16-273 | as above | as above |
| N8 | libm replacement | 5.4 (zero-libm bound 1.20x) | not measured; functions are not exp | S16-273 | killed before the card | runtime library |
| B1 | XXH32 in LZ4 frame, 4 independent integer lanes packed (exact) | 0.36 (20.5%) | model about 2x on region, B1 about 1.1x | S16-276 | referred to M1 lane packing; unmeasured | compiler (SLP of independent integer lanes); 1 program (B) |
| B10 | SWAR token scan | 1.19 | model about 1.15x on region | S16-276 | priced below the line | compiler idiom; B |
| B4 | PCRE2 dispatch replication | 0.44 | model at most 1.44x, program bound 1.024x | S16-276 | priced below the line | compiler; B |
| G4 | `-fno-plt` + `-fno-semantic-interposition` | | card: 1.059x (1.066x at O3), sub-additive | S16-268 | withdrawn: eager binding in executables; PIC-only needs the M4 gate | flags; G, S |
| N2-cpp, N2-fortran, N7, B7 | Adler-32, CRC-32, CRC-32C | 0.10-0.27 each | | S16-276 | region under 2% | |
| S3 | pipeline of `dens.F90:646` (5 cores) | 13.18 | estimate 1.32x program, harness only | S16-267 | parallel lever, not serial; own ticket | compiler; S |

Dropped (stacking cannot rescue them): M1b FP lane packing (S1, not exact, illegal in ISO C++); sched1
(slower and inexact); G4 x87 exit in ISO mode (inexact); M1a FP chain in VPU (slower); N1 decoupled list walk
(card 0.91x); S16-270 masked pair (0.85x at 1 thread); G7 binary-search if-conversion, B6 interpreter dispatch,
N8 PCG (priced 1.0x); B7 skiplist, B6 GC, C8 pool allocation (illegal layout or allocator changes).

exp exactness: `knc_exp` is designed to be correctly rounded on its fast path and calls glibc `exp` near a
rounding boundary or out of range (S16-273 quotes a host check, 0 differences in 4 M inputs and 1.6% fallbacks,
whose output was not recorded). glibc 2.21 `exp` itself is not correctly
rounded (1 ULP on 4.9% of [-745, 710]), so knc_exp is neither bit-identical to glibc nor fully correctly
rounded. A correctly rounded variant needs a correctly rounded slow path in place of the glibc fallback (cost
only on the fallback calls). The ticket keeps exp only if such a variant exists; it is kept below as conditional, and
every stack is shown with and without it.

## Step 2: stack per program

Overlap removed: L1/L2 on N2 are different functions; L5 is in the x87 arithmetic functions, exp in libm,
prefetch in the evaluator's walks (C1): all disjoint. pf1 and pf3 contain l1 (same loops): only one of them
counts. Measured savings are taken as measured; only modelled savings are discounted.

Near-miss programs (no single lever passes 1.2x alone):

| Program | Stack | Measured s | Modelled or bound s | Model or bound (undiscounted) | Discounted, class | Discounted, median 0.40 | Card | Without exp (class) |
|---|---|---|---|---|---|---|---|---|
| C1 | pf3 + exp | 1.64 (pf3) | 0.40 (exp, per-call measured) | 1.202x | 1.202x | 1.202x | **1.184x** | 1.154x (one lever) |
| C1 | pf1 + exp | 1.13 | 0.40 | 1.143x | 1.143x | 1.143x | | 1.102x |
| C1 | l1 + exp (l1 derivable, exp library) | 0.86 | 0.40 | 1.116x | 1.116x | 1.116x | **1.101x** | 1.074x (card; the derivable stack) |
| G2 | exp + L5 bound | 0.85 | 2.0 (bound) | 1.284x | 1.071x | 1.147x | 1.071x (exp only, S16-273) | 1.0x |
| H5 | L5 only | 0 | 1.5 (bound) | 1.472x | 1.0x | 1.147x | |
| S1 | L5 only | 0 | 7.1 (bound) | 1.318x | 1.0x | 1.107x | |
| S10 | L5 only | 0 | 2.1 (bound) | 1.291x | 1.0x | 1.099x | |
| N8 | libm + L5 | 0 | 5.4 + 2.5 (both bounds) | 1.323x | 1.058x | 1.094x | |
| B1 | XXH32 lanes | 0 | 0.18 | 1.115x | 1.092x (H3) | 1.043x | |
| H8 | L5 only | 0 | 2.4 (bound) | 1.231x | 1.0x | 1.081x | |
| G4 | noplt + nosi (measured together) | 0.07 | | | 1.058x | | |

Programs that already pass with one lever (stacking does not change their decision): N2-cpp (L1 + L2 measured
together, 4.13x, serial 3.79x: a ceiling, because the L1 arm is `-DNDEBUG`), N5 (3.49x), C5 (2.81x measured together), H3 (1.84x), N7 (1.29x on the staged
run), N2-fortran (L2 1.25x; L4 is an instruction-count rewrite, so it takes 0.82: 1.45x alone, 2.06x with L2;
unmeasured and exactness unproven).

Reading:
- No near-miss stack built from compiler levers reaches 1.15x. The closest are G2 and H5 at 1.147x, and only
  under the generous median discount for L5, a lever class that has measured 0 twice.
- One stack reaches 1.2x: C1 pf3 + exp at 1.202x, with 80% of the saving measured. It is made of one program's
  hand prefetch and a runtime-library exp that is conditional on a correctly rounded slow path. By the ticket it
  is reported as a single-program stack, not a compiler result. It was the only stack at the line, so it was
  card-tested (step 3): **1.184x measured**, a miss; exp gave 0.25 s, not 0.40.
- The compiler-derivable stack on C1 is D3 `l1` alone: **1.074x measured**. `l1` + exp (1.116x predicted,
  1.101x measured) includes the runtime-library exp.

## Step 3: combined hand arm, C1 (card batch 1, boot 36cc7bae, Turbo on, 2026-12-05 20:38 EST)

Arms on the unchanged S16-268 binaries (`stage2/C1/base.mic`, `pf3.mic`, `stage3/C1/l1.mic`; one base binary):
`base`, `l1`, `pf3`, and each with `s278exp.so` preloaded (`baseexp`, `l1exp`, `pf3exp`). `s278exp.so` is
S16-273's `fastm.c` unchanged except that its fallback jumps to the next `exp` in lookup order (glibc, through
`dlsym(RTLD_NEXT)`), and it counts calls and fallbacks. Three interleaved rounds (round 1 reversed), every run
directory kept, each output file compared with base round 0 and reported on its own.

| Arm | Rounds (s) | Median s | Program | Predicted s |
|---|---|---|---|---|
| base | 12.058, 12.150, 12.115 | 12.115 | 1.000x | 12.14 |
| baseexp | 11.870, 11.937, 11.857 | 11.870 | 1.021x | 11.74 |
| l1 | 11.251, 11.275, 11.331 | 11.275 | 1.074x | 11.28 |
| l1exp | 11.006, 11.037, 11.002 | 11.006 | 1.101x | 10.88 |
| pf3 | 10.498, 10.519, 10.499 | 10.499 | 1.154x | 10.51 |
| pf3exp | 10.276, 10.216, 10.234 | 10.234 | **1.184x** | 10.10 |

- Noise rule (DEVELOPMENT_CYCLE section 10): every exp round is faster than every round of its own arm
  without exp (base, l1 and pf3 pairs), so the exp gain is real; the ranges do not overlap anywhere.
- Additivity holds: pf3 saves 1.616 s and exp 0.245 s; sum predicts 10.254 s, measured 10.234. l1 + exp predicts
  11.030, measured 11.006.
- The miss is exp: 0.245 s saved, not 0.40. The preload took effect: 6,311,936 calls per run (23 x 274,432),
  311,296 fallbacks to glibc (274,432 of them are `exp(0)` in the first evaluation at m = c = 0, below the fast
  path's 2^-60 cut, plus 36,864). Measured saving 39 ns per call, against 57 ns in the S16-273 latency bench. The
  fallbacks account for at most about 8 of the 18 ns missing per call; the rest is unexplained.
- Exactness: `result.out` (the `Final` parameter line and the `Iterations`/cost summary line, S16-268's contract)
  is EQUAL to base round 0 in all 18 runs. The console differs even base round 1 against round 0: Ceres prints
  `iter_time` and `total_time` columns in every iteration row, so the console is not an exactness signal.
  `result.out` EQUAL is the exactness basis.

## Step 4: generality

| Lever | Strata it hits | Compiler or hand |
|---|---|---|
| L2 `countm` | N, C, B, S (pattern); gain on N only so far | compiler |
| L1 range-check versioning | N, B, S (pattern); gain on N2-cpp only | compiler |
| L3 min-plus | N | compiler, one program |
| L4 invariant divide | N | compiler |
| L5/M4 x87 schedule | S, N, H, G | compiler, unbuilt, no measured gain |
| D3 pointee prefetch | C (measured), B, G, H, S (proxy) | compiler |
| pf3 | C1 only (1.154x card) | hand |
| knc_exp | G2 1.07x, C1 1.021x (both card) | runtime library |
| VBC v3 SFMT | H3 only | compiler-derivable, one program |
| XXH32 lane packing | B1 only | compiler |

Reading: every lever that passes 1.2x in this corpus passes alone (N2-cpp, N5, C5, H3, N7, N2-fortran). The
near misses are small and stacking them does not cross the line: the best hand-plus-library stack is 1.184x
(C1), the best derivable one D3 `l1` alone, 1.074x (C1). L5/M4, the only lever wide enough to lift S1, S10, H5, H8 and G2
together, has no measured gain at all.

## Compiler tickets, recommended order (expected whole-program gain on the best program)

1. **L3 min-plus hoist and if-conversion** (S16-273 draft 3): N5 3.49x; card.
2. **D1/D2 short rows and strided packing** (S16-268, ticketed): C5 1.57x and 1.35x, 2.81x with `img2col`; card.
   D1's masked tail cannot use the S16-270 pair (killed at 1 thread).
3. **L1 range-check versioning** (draft 2): N2-cpp 2.23x, a ceiling (`-DNDEBUG` arm); 4.13x with L2, also a ceiling.
4. **L4 divide by a loop invariant** (S16-273): N2-fortran 1.45x alone, 2.06x with L2 (H3 discount 0.82, as an
   instruction-count rewrite); modelled only. Gate: an exactness proof (correctly rounded reciprocal and one FMA
   correction, with a range fallback), then a hand arm.
5. **L2 early-exit byte compare** (draft 1): N7 1.29x (staged run), N2-cpp 1.26x, N2-fortran 1.25x; card. The
   broadest lever (three programs measured, the pattern in 10 workloads and 4 strata).
6. **D3 one-level pointee prefetch** (S16-268): C1 1.074x (card, again here). Below the 1.2x line.

Not recommended: L5/M4 x87 schedule (no measured gain; the two attempts were the sched1 flag form and the twin;
revisit only with a working scheduler prototype measured on G2 `Fun`); knc_exp as a library (G2 1.071x, C1
1.021x; not bit-identical to glibc and not fully correctly rounded; on C1 it saved 39 ns per call, not 57);
XXH32 lane packing (B1 at most 1.1x); pf3 (one program's hand tuning).

## Not proven yet

Why knc_exp saved 39 ns per call on C1 against 57 ns in the latency bench (fallbacks explain at most 8 ns). The
N7 staged run's base (7.7 s) against its census T1 (19.9 s).
