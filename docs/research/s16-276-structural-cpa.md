# S16-276: structural critical-path acceleration (M5 recurrences, M6 control flow and data)

Status: DONE, round claude3. Screen on existing data, two survivors card-measured (batch 1, boot 36cc7bae, Turbo,
`.work/_shared/S16-276/b1-*.out`): H3 SFMT block 1.84x on the program (survives); N1 decoupled list 9% slower (killed).
Source: consultant memo `docs/research/s17b-cpa-consultant-memo.md`. Census and serial seconds: S16-273
(`.work/_shared/S16-273/census.tsv`; at 60 cores 97.9% of the corpus is serial, so serial seconds = T1 seconds).
Staging and scripts: `.work/_shared/S16-276/` (`fnpc.py` per-PC samples in one function, `fnshare.py` function
shares, `h3/patch_sfmt.py`, `n1/patch_nlist.py`, `stage/run.sh`, `env.sh`).

## Method

- Region seconds: S16-149 per-PC timer samples (`results/*.screen`, `S83P`) mapped to functions and
  instructions of the profiled binaries (S16-273 objdump cache), times the program's T1. A sample lands on
  the instruction after the one holding retirement.
- Model: KNC issues one bundle every 2 cycles per thread (`knc-machine.yaml` `thread_issue_interval`); vector
  ops issue on U only, latency 4 (`int_vector_op_issue_and_latency`). Gain on a region = base bundles (or
  measured ticks) over arm bundles plus exposed latency. Amdahl gain = T1 / (T1 - region + region / gain).
- Kill rule (ticket): model gain below 1.2x on the region, or region below 2% of every program's serial time.
- Survivors are hand arms on unchanged programs, built with the installed S16-253 knc head
  (`-O2 -mphinix -fno-tree-parallelize-loops`, the S16-273 arm flags), outputs bytewise against the base arm.

## M5, algebraic recurrence reconstruction

Corpus search: every hot symbol with a carried integer recurrence (CRC, Adler, rolling hash, LCG, GF(2)
generators, integer filters, carried prefix sums), from `regions.tsv` names and the instruction shapes.

| Lever (region) | Program | Region s (share) | Summary and composition | Model gain on region | Card gain | Exact | Amdahl (program) | Verdict |
|---|---|---|---|---|---|---|---|---|
| SFMT19937 recurrence, `gen_rand_array` + `sfmt_gen_rand_all`, one core | H3 | 1.38 (75%) | GF(2)-linear, w[i] = t[i] ^ R(w[i-2]) ^ L(w[i-1]); a 4-word block (one zmm) is the exact fixed point of 3 Jacobi sweeps, because L.L = 0 (SL1 = 18 >= 16) | 4x (75 -> 16.5 instructions per 128-bit word; 59 -> ~15 bundles) | 2.6x on region (0.84 s saved); program 1.83 -> 0.99 s, **1.84x**, 5 interleaved repeats, spread 0.01 s | EQUAL on every repeat (`sequence.out`, 80 MB `sequence.bin`) | 1.84x measured (model 2.3x) | **survives** |
| same, N cores | H3 | 1.38 | chunk summary is a 19937 x 19937 GF(2) map; jump-ahead = 19937 next-state steps plus state adds, about 14M instructions per core, against 0.67M instructions of vector work per core per 10^7-number fill | below 1 (jump costs 20x the chunk) | - | - | - | killed (priced); the jump polynomial is also not derivable by a compiler |
| Adler-32 `s1 += b; s2 += s1` in `stbi_zlib_compress` | N2-cpp, N2-fortran, N7 | 0.25, 0.11, 0.10 (0.35-0.53%) | 2x2 integer matrix per byte, associative | - | - | - | - | killed (region < 2%) |
| CRC-32 in `stbi_write_png_to_mem` | N2, N7 | under 0.05 | GF(2) 32x32 | - | - | - | - | killed (< 2%); the 5% hot loop there is the filter heuristic `sum |(signed char)b|`, a plain reduction (vectorizer, u8 upconvert) |
| CRC-32C `leveldb::crc32c::Extend` | B7 | 0.16-0.27 (1.1-1.8%) | GF(2) 32x32 | - | - | - | - | killed (< 2%) |
| PCG32 LCG `pcg32_random_r`, `rndFloatRange`, `pcg32_srandom_r` | N8 | 0.67 (2.1%) | affine mod 2^64, 2 words, 2 imul to compose | 1.0x: one draw at a time; output depends on the old state, the imul chain is hidden by the x87 work between draws | - | - | - | killed (priced) |
| XXH32 in LZ4 frame, `LZ4_XXH32_update` | B1 | 0.36 (20.5%) | none: rotate-multiply rounds are not linear | - | - | - | - | killed for M5; 4 independent lanes, refer to M1 lane packing (S16-273), about 2x on region, B1 1.1x |
| Random123 counters | H4 | 10.9 | no recurrence (counter-based) | - | - | - | - | S16-264's |
| BLAKE3 compress | B2 | 8.1 | no recurrence; chunks already independent (`hash_many`) | - | - | - | - | refer to SIMD (16 chunks per zmm) |
| Integer IIR filters, carried prefix sums | - | none hot | opus, liquid, minimp3 are float builds | - | - | - | - | none found |

No overlap with S16-253 (FSM enumeration needs a small state; SFMT carries 19937 bits) or S16-264 (counter
loops have no carried state). Only one M5 lever survives; there is no second prototype to build.

## M6, control flow and data reconstruction

| Lever (region) | Program | Region s (share) | Dominant term | Model gain on region | Card gain | Exact | Amdahl (program) | Verdict |
|---|---|---|---|---|---|---|---|---|
| Decoupled address generation in `site_neighbour_list` (linked-cell list build) | N1 | 14.3 (55%) | not dependent loads: per neighbour cell 30 instructions of index arithmetic (6 `ifl[]` loads, 2 dependent `imul`) and the `cell[jcell]` head load; 37% of the region's samples are stalls after `imul` and the head load (480, 491, 364 samples on single instructions against about 100 per issue slot) | 1.35x: index loop split off, hoisted out of the framework-type loop, 4 chains interleaved (24 instructions per cell, no `imul` stall), walk 7 instructions per cell | **0.91x**: base 25.79-25.98 s, arm 28.30-28.35 s (3 repeats) | not established (run.sh flaw, below) | 0.91x measured (model 1.16x) | **killed (measured)** |
| SWAR token scan, picohttpparser | B10 | 1.19 (32%) | branch per byte, but tokens are 3-16 bytes (`GET`, `/item/57`, `Host`, `example.invalid`) | about 1.15x (8-byte step pays setup and tail on every token) | - | - | - | killed (priced) |
| If-conversion of binary searches, HarfBuzz `Coverage::get_coverage`, `ClassDef::get_class` | G7 | 1.56 (13%) | branch per level | about 1.0x: random-branch cost on KNC is 5.05 ticks per branch at 1 thread (`c10_branch_pattern_delta`), the `cmov` chain adds a load-compare-select latency of the same size | - | - | - | killed (priced) |
| Branch-heavy rest (B8 sort compare, C8, B9, G6) | B, C, G | prev-PC branch share 12-23% | no per-miss penalty in the machine file; same bound as above | below 1.2x | - | - | - | killed (priced); N5 min-plus if-conversion is S16-273 L3, N2 countm SWAR is S16-273 L2 |
| Interpreter dispatch, QuickJS `JS_CallInternal` | B6 | 0.54 (4.7%) | B6 is JSON parse and GC; the interpreter already uses direct threading (`DIRECT_DISPATCH 1`, 210 replicated indirect jumps) | 1.0x (nothing left for threaded dispatch or table layout) | - | - | - | killed (priced) |
| Interpreter dispatch, PCRE2 `match` switch | B4 | 0.44 (7.8%: 94 samples on the 5-instruction dispatch, 41 on case entries) | one shared `jmpq *table(,%rdx,8)` | at most 1.44x if every case-entry stall were a misprediction removed by replication; expected below 1.2x | - | - | - | killed (priced; program bound 1.024x) |
| Pointer chasing, LevelDB `SkipList::FindGreaterOrEqual` + comparators | B7 | 4.7 (32%) | dependent `next_[level]` then key deref and `memcmp` | - | - | - | - | killed (legality): `Node` has a flexible `next_[]` sized by `AllocateNode` and is placement-new'd in an `Arena`, so its layout is visible through pointer arithmetic; it is already pool-allocated; prefetch is S16-272 |
| Pointer chasing, QuickJS GC `mark_children`, `gc_scan_incref_child` | B6 | 0.97 (8.5%) | object-graph walk | - | - | - | - | killed (legality): every GC object starts with `JSGCObjectHeader` and is cast between types; split or reorder would change a layout visible through casts |
| Pool allocation for `std::map` nodes (nlohmann) | C8 | malloc 55% | allocator | - | - | - | - | killed (legality): replacing `operator new` is observable without a whole-program proof |
| Tree walk, REBOUND `reb_tree_calculate_acceleration...` | S4 | 4.0 (in the DSO) | x87 arithmetic (S16-273), not loads | - | - | - | - | killed (not pointer-dominated) |
| Structural scan, simdjson stage 1 | B5 | | | | | | | S16-253's; Pison noted as reference only |

Legality conditions for the layout levers (structure splitting, field reorder, pool allocation, pointer
compression): the type's layout must not escape (no `sizeof`/`offsetof` arithmetic, no casts to other types,
no flexible or trailing arrays sized by the program, no memcpy of whole objects), every allocation site must be
visible (LTO, no replaceable `operator new`), and pointer identity must be preserved for comparisons and
hashing. None of the corpus chase regions (B7, B6, C8, S4, N1 cell lists) meets all of them.

## Hand arms (batch 1, LEAD-REQUEST-1)

- H3 `vec`: `h3/patch_sfmt.py` inserts `s276_block` (GCC vector extensions: `vpshufd`, `valignd`, masked
  `vpermd`, shifts, xors; no intrinsics) before the scalar phase loops of `gen_rand_array` and
  `sfmt_gen_rand_all`; phase remainders stay scalar. Host check: base and arm equal on `sequence.out` and the
  80 MB `sequence.bin`; with 2 sweeps instead of 3 the arm differs at byte 50 (negative control).
- N1 `nlist`: `n1/patch_nlist.py` rewrites only the scalar branch of `site_neighbour_list`: (1) `jcell` for every
  neighbour cell, 4-way interleaved; (2) the original walk using it, relocation values loaded only for
  occupied cells. The `-fopt-info` attempt to vectorize (1) fails: gather with an `int` index needs a V16SI to
  V16DI conversion the KNC backend does not have, and the gathers need alias versioning (gaps for the ticket).

## Card batch 1 and the N1 miss

- H3: model said 4x on 1.38 s, card gives 2.6x on it (1.84x program). The block is issue-bound as modelled,
  but the 3-sweep chain (about 16 cycles per sweep) is not fully hidden behind the 120-cycle issue estimate,
  and the 80 MB of stores stay. Still the largest single-program gain of the CPA screen.
- N1: the failed assumption is that the per-instruction sample spikes after `imul` and the `cell[]` load
  (37% of the region) were latency an interleave could hide. The card says the region is issue-bound: the arm
  executes 24.25 (index loop, 11 spill references per 4 cells) + 9 (walk: `jc[]` load, `cell` base reloaded
  from the stack, test, branch, increments) = 33 instructions per empty cell against 30 in the base, and it is
  slower by about the same ratio (1.11x instructions, 1.17x region time). Lesson for the model: on a 2-cycle
  issue interval, a sample spike after a short-latency op is not a hideable stall; price by instruction count
  first and claim stall recovery only for latencies above the issue interval (x87 divide, misses).
- run.sh flaw: N1's console holds nondeterministic text beyond the `hh:mm:ss` lines, so base repeats 2 and 3
  were already `DIFF:console.cmp`, and the loop stopped at the first file, so `thermo.txt` was never
  compared. N1's exactness is therefore unestablished (moot after the kill). Fix for later scripts: compare
  each named file and report each (`thermo=EQUAL console=DIFF`), contract file first, and check base against
  base before trusting a DIFF.

## Compiler ticket drafts

1. **Short-lag recurrence blocking (VBC v3, one core): compiler-derivable, not a library rewrite.** The arm
   needs no algebra the compiler cannot check on the unchanged `SFMT.c`. Jacobi sweeps over a block of B words
   are exact for *any* pure recurrence w[i] = f(t[i], w[i-1], w[i-2]) after B sweeps: sweep j fixes word j,
   like forward substitution. Linearity is needed only for profit, not legality. What the pass must prove or
   recognize, per phase loop:
   a. the carried values: `r1 = r2; r2 = &array[i]` is a rotated pointer induction, so after peeling,
      c = out[i-2] and d = out[i-1]; all other reads (a, b) have dependence distance >= B against the writes
      (b lags by 34, a by 156 or reads the not-yet-written word in place), and `array` vs `sfmt->state` needs a
      runtime alias check;
   b. the 4 x u32 lane group of a `w128_t`, with `lshift128`/`rshift128` written as 64-bit `shl`/`shr`/`or` on
      lane pairs, rebuilt as an SLP group with in-lane permutes (`vpshufd`) plus per-lane shifts; this is the
      hardest piece, an idiom match for 128-bit byte shifts;
   c. separability: f = t(a, b) ^ g(c, d) (xor, or add mod 2^n), so t is computed once per block (vector)
      and only g is swept; profit needs cost(g) x sweeps < scalar cost per word x B;
   d. optional sweep reduction: B - 1 sweeps suffice when every lag-path of length B - 1 that stays in the
      block composes to zero; here L.L = (x << 18) << 18 = 0 on 32-bit lanes, a constant-fold of the shift
      amounts (SL1 >= 16). Without it the pass uses B = 4 sweeps (about 20 more instructions per block).
   Measured on the hand arm: H3 1.84x, bytewise. Gate: H3 bytewise on unchanged source at 1.6x or better.
   Census result below decides whether to file it.
2. ~~Decoupled address generation for list walks~~: not drafted, killed by the N1 measurement.

**Generator census (gate of draft 1)** (`.work/_shared/S16-276/gencensus.py`: PC-sample seconds in functions named
like a generator, all 45 profiled programs; sources grepped across `S16-126/src`, held-out units excluded):

| Generator | Where it runs | Seconds | Form |
|---|---|---|---|
| SFMT19937 `gen_rand_array`, `sfmt_gen_rand_all` | H3 | 0.95 + 0.42 (75%) | xor-shift GF(2), lags 1, 2 |
| PCG32 | N8 | 0.34 (1.1%) | affine mod 2^64 (not xor-shift) |
| glibc `random`/`random_r` | H1 | 0.13 (0.5%) | additive lagged, in libc (outside the compiler) |
| MT19937 (`std::mt19937`; LightGBM, dlib, QuantLib, Ceres sources) | none hot | 0 | |
| xorshift / xoshiro (llama2.c `random_u32`, box2d, others) | inlined, once per token or setup | about 0 | |
| WELL | not in the corpus | 0 | |

Result: SFMT in H3 is the only xor-shift generator with time in the corpus. By the draft's own rule the pass is
a one-program lever (H3 is 1.82 s of 640 s; geomean effect about 1.013x over 48 workloads). Recommendation:
do not file the pass for S17B; keep draft 1 in the backlog as the measured VBC v3 proof of concept, to be
revived only if a new corpus program brings an xor-shift or MT generator with real time.

## Not proven yet

Whether a pass can match the 128-bit shift idiom written as 64-bit halves (item b); N1 arm exactness (moot).
