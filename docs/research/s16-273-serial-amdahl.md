# S16-273: serial time under -mphinix at 60 cores, and the single-core levers that remove it

Status: FINAL, round claude7 (lead review fixes). Batches 1-3 measured. Survivors: L1, L2, L3. Killed: M1, the exp variant
of M2. Untested survivor: M2 scalar libm (N8, G2). Not tested: M3. Not proven: L4, L5, M4 (one block).
Staging, scripts and tables: `.work/_shared/S16-273/` (`census.py`, `census.tsv`, `top-symbols.tsv`,
`hot-loops.tsv`, `pcmix.py`, `pcmix-all.txt`, `opmix.py`, `checks.py`).

## Method

- Serial at 60 cores: `T1 - (T1 - P60) * 60/59` (S16-149 `timings.tsv`; T1 if P60 >= T1). Regions: `regions.tsv`,
  `loop-seconds.tsv` with the S16-148 ledger; dominant term from per-PC samples on the profiled binaries (`pcmix.py`).

## Finding 0: at 60 cores almost the whole corpus is serial

45 programs, 48 workloads: T1 637.4 s, serial at 60 cores 626.7 s (98.3%). Only B7 (14.7 of 17.8 s), N2-cpp
(42.1 of 46.1), N2-fortran, N7, H5 lose more than 0.5 s to the parallel version; 32 of 48 run slower with it
(P60 > T1, taken as T1). By stratum, serial share: B 0.95, C 1.00, G 1.00, H 0.99, N 0.98, S 1.00. So the
single-core speed of the serial part is the corpus speed: a 1.10x serial lever is a 1.10x program lever.

## Census (serial seconds at 60 cores, dominant term; T1 and P60 per workload in `census.tsv`)

| Program | Str | Serial s | Dominant term | Program | Str | Serial s | Dominant term | Program | Str | Serial s | Dominant term |
|---|---|---|---|---|---|---|---|---|---|---|---|
| N6 | N | 62.16 | x87 div chain + indirect loads | N10 | N | 12.00 | short loops + calls | B4 | B | 5.68 | interpreter-like matcher |
| S6-ex2 | S | 42.82 | memory latency + x87 chain (CSR) | G7 | G | 11.70 | branchy table lookups + I/O | N4 | N | 4.79 | x87 (PCG solver) |
| N2-cpp | N | 42.14 | missing vect (assert checks) | B6 | B | 11.43 | interpreter dispatch | H5 | H | 4.68 | x87 (no SIMD path) |
| S3 | S | 34.25 | control flow, x87 (neighbour loops) | N11 | N | 10.94 | memory streaming (vectorized) | H7 | H | 4.00 | int DCT |
| N8 | N | 32.26 | x87 + call overhead + libm | H4 | H | 10.88 | int instruction count (rounds) | B10 | B | 3.67 | I/O + parsing |
| N2-fortran | N | 30.58 | memory (vectorized stencil) | C6 | C | 10.42 | mixed, libc 48% | H9 | H | 3.67 | libm + x87 dot |
| S1 | S | 29.45 | x87 straight-line + store/reload | H2 | H | 9.59 | x87 SpMV + libc | N12 | N | 3.20 | vector/x87 FFT |
| H1 | H | 27.13 | libc I/O printf 55% | S10 | S | 9.32 | x87 | S6-ex1 | S | 3.12 | memory latency + x87 chain (CSR) |
| N1 | N | 25.97 | pointer walk (linked cells) | C5 | C | 8.54 | short/strided loops (S16-270/271) | S7-cvode | S | 2.84 | small dense/band LU |
| N5 | N | 20.23 | missing vect (guarded min-plus) | B2 | B | 8.52 | int instruction count (rotates) | S7-arkode | S | 2.73 | small dense/band LU |
| N7 | N | 18.87 | strided byte loads (transpose); unverified for the head build (batch 1) | B8 | B | 8.05 | libc memcmp | G8 | G | 2.65 | lexer (DSO) |
| B7 | B | 14.68 | pointer chase + libc | G1 | G | 7.26 | vector unaligned loads | B5 | B | 2.33 | branchy parsing |
| C8 | C | 13.49 | malloc + libc 55% | N13 | N | 7.22 | x87 | B9 | B | 1.82 | I/O |
| S2 | S | 12.94 | memory (vectorized) | G6 | G | 6.51 | memcpy/memset + calls | H3 | H | 1.82 | int SIMD-less RNG |
| G2 | G | 12.89 | libm + x87 | N3 | N | 5.88 | x87 + libgcc powi | B1 | B | 1.75 | compression int |
| H8 | H | 12.81 | x87 | S4 | S | 5.75 | x87 tree walk (DSO) | G4 | G | 1.31 | per-call cost (S16-268) |

Corpus by sampled instruction class (`pcmix.py`): integer ALU 161 s, x87 161 s, integer memory 120 s, L0 libraries 96 s
(I/O 42, str/mem 22, libm 15, malloc 9), vector 51 s, branch 19 s, call/frame 6 s. By previous instruction (`opmix.py`):
x87 arithmetic 70 s, x87 loads 37 s, x87 stores 37 s (store-reload for rounding and spills), `fldcw/fistp` 2.6 s.

## Top regions (about 316 s, 50% of profiled seconds; the census table classifies every program): bound versus measured

TSC 1.333 ticks/ns; `T_lb`/`T_pred` from `knc-machine.yaml` (x87 add/mul latency 3.02, divide 39.25/37.94, one-core
load 19.48 ticks per line). PC = share of samples at the instruction (`pcmix-all.txt`); V = vectorizer message.

| Region (s) | Dominant term | Evidence | Measured | T_lb / T_pred |
|---|---|---|---|---|
| N6 pamscale `main` (61.6) | x87 divide (unpipelined) on each sample, plus indirect tuple loads | PC: 22% `faddl` after the `fdiv` chain, 21% load of `tuplerow[xp]`, 18% `fildll` of the sample | | not proven: no T_lb derived (fdiv rt 38 ticks per sample and plane; no exact non-x87 form) |
| N2-cpp `evolve` (27.8) | missing vectorization: `assert` range checks in `Matrix::indx` | V: "possible alias involving gather/scatter"; with `-DNDEBUG` V8DF | 92.6 ticks/cell (4e8 cells) | memory 3 lines per 8 cells: 7.3 ticks/cell, 2.2 s / 3.5 s |
| S1 openlb `CSE::collide` (21.9) | x87 straight-line code; store-reload pairs | 84% x87 PCs; x87 stores 7.4 s, loads 6.7 s | | not proven: no T_lb derived |
| N2 `stbiw__zlib_countm` (18.9 + N7 2.5) | instruction count: byte-at-a-time early-exit compare, 3 branches per byte | PC: `movzbl`/`cmp`/`setne`/`cmp $0x102` spread | about 10 ticks/byte | 8 bytes per 6 instructions: about 1.5 ticks/byte |
| N2-fortran `evolve` (19.2) | correctly rounded vector divide by the invariant `dx**2` per cell | 54 `vmulpd`, 85 FMA, 30 `vcmpeqpd` in the loop; `stmxcsr` checks 8% of PCs | 64 ticks/cell | memory 7.3 ticks/cell |
| N5 `FloydWarshall` (18.9) | missing vectorization: guarded min-plus, `dist[i][k]` reloaded, rows may alias | 18% PCs at the row load | 12 ticks per update (V = 1280, 2.1e9 updates) | 16 lanes, row i streamed: 2.4 / 3 ticks, 3.8 s / 4.7 s |
| S6 mfem Gauss-Seidel, `AddMult` (29.2 + 13.4) | indirect `x[col[j]]` load latency plus x87 chain per row | 15% PCs at `fldl (x,col)` after the index load | | not proven: no T_lb derived (GS rows dependent; SpMV rows independent) |
| S3 phantom forces, density (14.0 + 13.1) | neighbour loops with `cycle`, control flow | V: unsupported control flow | | S16-267 territory, excluded |
| N1 moldy neighbour list, forces (14.0 + 5.6 + 3.1) | linked-cell pointer walk, integer index arithmetic | 33% int memory | | not modelled |
| H4 `main` (10.9), N11 `forward` (9.9), B2 blake3 (8.1), H1 printf (15 in I/O) | int issue rate; weight streaming; rotates; libc I/O | H4 85% int ALU; N11 16% `vloadunpack` | | no compiler lever |
| N7 `flip_block` (9.3) | strided byte transpose, load latency | 45% PCs on one `movzbl` | | not modelled |

## Levers, priced before card time (seconds recoverable x programs sharing the term)

| # | Lever | Programs (stratum) | Seconds in term | Predicted recovery | Hand arm in batch 1 |
|---|---|---|---|---|---|
| L1 | Version a loop on its hoisted invariant range checks (assert, bounds) so the checked-free copy vectorizes | N2-cpp confirmed; hot functions calling `__assert_fail`/`abort`: N2, N7, N10, N8, B7, B6 (70.7 s) | 27.8 confirmed | N2-cpp evolve 27.8 -> 3.5 s | `ndebug`: `core.cpp` with `-DNDEBUG` (asserts never fire in the run, so equal to the unchecked version) |
| L2 | Early-exit byte mismatch loop as 8-byte compare plus `tzcnt` (or early-break vectorization) | N2-cpp, N2-fortran, N7 (N) | 21.4 | about 15 s | `countm`: word-at-a-time `stbiw__zlib_countm`, same return value for every input |
| L3 | Invariant hoist plus if-converted conditional update with alias versioning (min-plus, relaxations) | N5 (N) | 18.9 | about 16 s | `fw`: `dist[i][k]` and row `k` hoisted when `i != k` and `dist[k][k] >= 0`, else the original loop |
| L4 | Vector divide by a loop invariant: hoisted correctly rounded reciprocal plus one FMA correction per element, with a fallback | N2-fortran confirmed; breadth not counted | 19.2 | about 12 s if exact | not in batch 1: exactness proof first |
| L5 | Interleave independent x87 chains (S16-02/S16-01) | x87 arithmetic 70 s, loads/stores 74 s: S1, N6, S6, H8, N8, H5, S10, G2, N13 (S, N, H, G) | 70 | at most 22 s (ceiling 1.45x) | not in batch 1 |
| - | Already ticketed (excluded): short rows, masked tails, pointee prefetch (S16-270/271/272); parallel scans and pipelines (S16-253, S16-267) | | | | |

## Batch 1 measured (one core, boot 36cc7bae, Turbo on, 3 interleaved reps, medians, every arm output EQUAL to base)

Arms: head compiler, `-O2 -mphinix -fno-tree-parallelize-loops`. Census serial-at-60 (S16-149, boot f9225f4b) is
rescaled by the same-boot base, `S_b = serial60 x base/T1`; arm serial is `min(S_b, arm)` (conservative) or
`S_b - (base - arm)` (additive). The N7 base (7.71 s) is 2.6x faster than census N7 T1 (19.93 s) on the same input and
arguments; the build differs and the cause was not isolated, so the census N7 row is unverified for this binary.

| Lever, program | Region s | Predicted | Measured T1 (same boot) | Region recovered | Serial at 60: conservative / additive |
|---|---|---|---|---|---|
| L1 `ndebug` (upper bound), N2-cpp | evolve 27.7 | saves 24.3 | 45.90 -> 20.57 s, 2.23x | 91% | |
| L2 `countm`, N2-cpp | countm 11.2 | 85% of loop | 45.90 -> 36.48 s, 1.26x | 84% | |
| L1 + L2, N2-cpp | 38.9 | 2.9x | 45.90 -> 11.12 s, 4.13x | | 3.78x / 5.82x |
| L2 `countm`, N2-fortran | countm 7.5 | 1.17x | 31.49 -> 25.13 s, 1.25x | 85% | 1.21x / 1.27x |
| L2 `countm`, N7 | countm 2.5 | 1.12x | 7.71 -> 5.96 s, 1.29x (`blur.png` EQUAL) | 70% | 1.22x / 1.32x |
| L3 `fw`, N5 | FloydWarshall 19.1 | about 4x | 20.24 -> 5.79 s, 3.50x | 76% | 3.48x / 3.55x |

- Both arms: no synergy. The levers touch disjoint code, so the savings add: 45.90 - 25.33 - 9.42 = 11.15 s predicted,
  11.12 s measured. After L1, L2's 9.4 s is 46% of what is left, so 2.23 x 1.85 = 4.13x.
- The 2.9x prediction split countm evenly between the two N2 programs; per binary it is 11.2 s and 7.5 s
  (`patterns.tsv`). L1 keeps its checks (versioned), so 2.23x is a ceiling.

**Amdahl, corpus (`amdahl3.py`, 48 workloads):**
- Measured L1-L3 give a geomean of 1.064x conservative (1.077x additive).
- Workloads at or above 1.25x: 2 conservative (N2-cpp, N5), 4 additive (adding N7 and N2-fortran); all in stratum N.
- Rescaled serial seconds: 614.7 -> 562.9.
- With L5 at its stall upper bound added: 1.119x, and 5 workloads at 1.25x or more (N2-cpp, N5, H5, S1, S10).
- Target 2 is met only if L5 reaches nearly its bound.

**How general are the patterns** (`patterns.py`, innermost loops >= 0.05 s in the profiled binaries, 48 workloads):
- A, loop exit to `__assert_fail`/`abort`/runtime error: 39 loops, 10 workloads, 35.3 s, of which N2-cpp `evolve` is
  27.7. Next is mfem Gauss-Seidel 2.9 s (zero-diagonal check, dependent rows: no vectorization). The rest are under 0.5 s each.
- B, byte-at-a-time early exit: 19 loops, 10 workloads (N, C, B, S), 24.2 s, of which stb's zlib `countm` is 21.2
  (N2-cpp, N2-fortran, N7). The rest, 3.0 s, is in C6, B6, B5, B10, B4, S1 and B7, each under 0.9 s.

## L5 priced on S, H and G, and the search for a non-N lever (lead answer 1)

**x87 latency stall** (`x87stall.py`): samples above each block's 25th percentile on an x87 instruction after x87
arithmetic, the most an interleave or schedule can hide (ceiling 1.45x, S16-02). Corpus 49.4 s (N 27.2, S 14.2, H 4.9,
G 2.4, C 0.8), including N6's 16.6 s after `fdiv` (unpipelined), which no interleave hides: 32.8 s without it.

| Workload | Stratum | x87 share | Stall share | Stall s | L5 upper bound | Form of the x87 code |
|---|---|---|---|---|---|---|
| S1 openlb `CSE::collide` | S | 80% | 24% | 7.1 | 1.32x | straight-line DAG per cell: needs a latency-aware x87 schedule, not row interleave |
| S10 ramses `trace2d`, `riemann_llf`, `ctoprim` | S | 51% | 24% | 2.1 | 1.29x | per-cell straight-line Fortran |
| H5 pffft `radf4_ps` (scalar fallback) | H | 95% | 36% | 1.5 | 1.47x | butterflies, independent pairs |
| H8 opus `opus_fft_impl`, `celt_*` | H | 41% | 21% | 2.4 | 1.23x | butterflies and short filters |
| G2 KPP `Fun`, `KppSolve`, `KppDecomp` | G | 55% | 31% | 2.0 | 1.18x | generated straight-line sparse LU and rates |
| S6-ex2 mfem `AddMult`, Gauss-Seidel | S | 58% | 10% | 4.3 | 1.11x | CSR rows: rows independent in `AddMult` (S16-02 form), dependent in GS |
| S7-cvode | S | 27% | 15% | 0.3 | 1.12x | small dense/band LU |
| H2, C5, C6, G1, H1 | | | under 15% | 0.4 each | under 1.06x | |

- L5 alone at its bound: geomean 1.054x; 1.25x only on S1, S10, H5. Most of the stall is straight-line code
  (S1, S10, G2), not the S16-02 row form; the flag probe (M3) ran on G2 and H8 only: inexact there.

**Other non-N terms, none above 1.10x on a program** (`vdiv.py`): correctly rounded vector divide is hot only in N; G1
`f2c_dger` is a vectorized memory stream; I/O and memcmp are library terms; call/frame 1%, gather/scatter 0.1%.

## CPA M1-M4 (owner scope extension): batches 2-3 (boot 36cc7bae; chains once, other modes 3 reps)

Kill rule: under 1.2x on the region, or region under 2% everywhere. Prototypes: `_shared/S16-273/m12/`, `m3/`.
Per-call times are net of the 42.9-43.2 ns harness (`ident`) unless marked gross.

| Lever | Region | Model | Card | Exactness | Whole program | Verdict |
|---|---|---|---|---|---|---|
| M1a FP chain kept in VPU | x87 chains (S1, S10, G2, H8) | below 1 | dependent op: VPU 4.01-4.06 ticks, x87 3.03-3.04; x87->VPU->x87 trip 24.2, store-reload 8.0 | | | killed |
| M1c integer chain in VPU | none found | | `imul` 9.08 ticks, `vpmulld` 4.01, GPR->VPU->GPR 23.1: pays only with 5 or more dependent multiplies per crossing | exact | | no region (S16-05) |
| M1b lane-pack across cells | S1 collide 21.9 s | about 6x | 1027.5 -> 81.5 ns/cell, 12.6x | 589135 of 589824 doubles differ after 20 passes (FP64 vs x87) | S1 is ISO: illegal | screen only |
| M2 scalar log `slog` | libm on serial path (table below) | 50 ns | 71.3 ns (gross 114.2) vs glibc 146.6: 2.06x; 84 ns bar met net, missed gross | 1e8 inputs, max 0.716 ULP, PASS | not run in a program | untested survivor (N8 16.7%, G2 39.9%) |
| M2 scalar exp `knc_exp` | G2 exp, about 2.7 s | 60 ns, 3x | 127 ns (gross 170.3) vs glibc 184: 1.45x; G2 12.88 -> 12.03 s | 1 ULP from glibc on 4.9% of [-745, 710] | G2 1.07x | killed: 127 ns misses the 84 ns bar |
| M3 `-fschedule-insns -fsched-pressure` | named: H5, G2, S10, S1 | twin: G2 `Fun` 8.5% slower | G2 (5-day driver) 0.48 s both; H8 12.40-12.47 -> 12.51-12.55 s | G2 `corpus.dat`, H8 `audio.packets` differ | | not tested on H5, S10 or S1 |
| M4 twin search on hot blocks | one block, G2 `Fun`: 9823 cycles, bound 5915 | 1.66x issue slack; list schedule 0 | | no equivalence proof | | one block, unproven |

**Libm on the serial path** (S16-149 `programs.tsv`, confirm phase; whether successive calls depend on each other
was checked only for G2):

| Program | Libm s | Share | Functions | Calls |
|---|---|---|---|---|
| N8 | 5.46 | 16.7% | pow, glibc internals | not determined |
| G2 | 5.14 | 39.9% | exp (119 sites), pow (20) | independent arguments (TEMP fixed), one rate set per step |
| C6, H9, S4 | 0.96, 0.85, 0.77 | 9.2%, 23.3%, 13.4% | internals; `cexpf` (H9) | not determined |
| H8, N11, H5, S7 | 0.52, 0.49, 0.41, 0.25 | 4.1-7.9% | `sincosf` (H5), `expf` (N11) | not determined |

- Exp model misses: 127 ns, not 60 (83 instructions, 53 x87; `(long)kd` becomes `fnstcw`/`fldcw`/`fistpll`/`fldcw`;
  4 store-reload crossings), and exp is about 2.7 s of G2's libm, not 3.9 (call-site weighting overcounted exp).
- Differences from glibc (0 on [-1, 1], 0.1% on [-40, 40], 4.9% on [-745, 710], always 1 ULP) suggest glibc 2.21
  `exp` is not correctly rounded on the card: inferred, no correctly rounded reference ran there (host check only).
- G2 round-2: base reps equal; fastm `concentrations.bin` equal in 3 reps, `corpus.dat` in rep 3; console differs in
  reps 1-2 only, cause unknown (run directory not kept).
- `vmath_log_1lane` 1674 ns gross: the installed `libknc_vmath` `log_8` is the v0 pointer-form core (`pw_core_log`,
  760 instructions, per-lane loops). Net per lane at 8 lanes that is 204 ns, against glibc's scalar 146.6.
  S16-250's candidate is 123 ns net per 8-lane call, so vectorized log under `-mphinix` stays slower than scalar
  until it is installed.

**Draft compiler tickets, ranked by measured gain x generality:**
1. **L2 word-at-a-time early-exit byte compare under `-mphinix`** (8 bytes, xor, trailing-zero count): 1.25x N2-fortran,
   1.26x N2-cpp, 1.29x N7 (same-boot T1); the pattern is in 10 workloads, 4 strata. Legality: integer, same return for
   every input, reads within what the loop already reads. Pass: vectorizer early break or loop idiom. Test: countm-shaped
   loop, all-match and a mismatch at each byte offset. About 300 lines.
2. **L1 loop versioning on hoisted range checks**: test the conjunction of the affine index checks over the iteration
   range once; on failure run the original loop, which asserts at the same iteration after the same stores. N2-cpp
   2.23x (upper bound). Pass: before the vectorizer, beside `-fversion-loops-for-strides`. Test: 2D stencil with an
   inlined assert accessor; it must vectorize, and an out-of-range run must still abort with the same message. 400-600 lines.
3. **L3 min-plus hoist**: hoist `d[i][k]`, if-convert `d[i][j] = min(d[i][j], d[i][k] + d[k][j])`, versioned on
   `i != k`, distinct rows and `d[k][k] >= 0`. N5 3.50x. Legality: the hand arm adds `dik + v` even when `v == INT_MAX`,
   which the original never evaluates; the compiler form must do that add unsigned (wrapping), as if-conversion does for
   possibly-overflowing arithmetic, or prove no overflow, and store under a mask. Test: random graphs with `INT_MAX`
   entries and negative edges against the original. 300-500 lines.

**Backlog.** Keep:
- S16-02: row-form stall is only S6 `AddMult` 1.11x, H5, H8; the rest is straight-line, for M4.
- S16-19: a parallel lever.
- S16-05: `imul` 9 ticks, but no region.
- S16-07/08, S16-09: no tile-bound region.
- S15-47/48: for S19.
- S15-95, S16-265, S16-268 D2/D5: owned by S16-270/271.
- S15-56: G1 and S2 unaligned halves, about 10 s.
- S16-21/22: N1 and B7 pointer walks, about 30 s.
- S16-29..33: B6 and B4, 17 s, one stratum.

Close as serial levers: S16-16, S15-45, S16-268 D6 (call and frame are 1% of the corpus) and S15-53 (not exact; the exact
form is L4). Promote: L2, L1, L3.

**Targets: neither is met.** Target 1: at most 4 programs at 1.25x, all stratum N (N2-cpp, N5; N7 and N2-fortran
only additively). Target 2: geomean 1.064x conservative (1.077x additive); the measured bound of the exact levers is
about 1.06x. The only priced path past 1.10x is L5 at its stall bound (1.119x with L1-L3), which needs an unbuilt x87
stack-aware scheduler (M4); its flag form (M3) was tested on G2 and H8 only, and there it was inexact and slower.
