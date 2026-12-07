# x64 SIMD code on KNC: keeping compatibility without giving up speed (2026-12-01)

Owner's question: "see if there is a way to preserve the compatibility without sacrificing performance and not
costing too much development time."

Written 2026-12-01 10:45 EST by a Fable 5.2 design agent, from three explorations (A header, B compiler, C policy)
and two skeptic reviews. I checked the skeptics' challenges by rerunning their probes with the slot 3 compiler.
**Nothing here ran on the card.** Speed figures are instruction counts and knc-twin estimates of class
"unvalidated scenario estimate". Probes: `.work/_shared/x64-simd-design/{A-header,approach-b,approach-c,skeptic,synthesis}/`.

## 1. Answer

1. **Yes, in stages.** Compatibility is cheap and can be complete. Speed splits by code class.
2. **Floating-point and 32-bit integer loops** written with SSE/AVX intrinsics can run at the full 512 bits, level
   with the same program's portable path. One new compiler step does it, and it reuses the existing vectorizer.
3. **Codec, hashing and parser code** (byte and word lanes, state carried between iterations, `movemask` branches)
   cannot be widened. Its realistic target is one IMCI instruction per SSE operation. Today that path is 5 to 100
   instructions per operation, so finishing it is worth more than widening for this class.
4. **Cost:** about 10.5 to 13.5 engineer-weeks for "builds unchanged, x64 results, 128-bit path is real vector
   code", plus 3.5 to 5 for widening. Three things keep it down: no per-builtin compiler folds, no SIMDe fork, and
   AVX2 and byte lanes wait for measured use.
5. **Commit the first part now; gate widening on a one-week prototype.** Nobody has built the widening step yet.

## 2. Recommended design

Five pieces. Pieces 1 to 3 give compatibility and the speed floor. Piece 4 gives 512 bits where the code allows.
Piece 5 waits for the corpus build report.

### Piece 1: build safety (driver, flags, attributes)

- `-march=native` and named x64 `-march` values mean `knc` on the k1om compiler, with one warning. Today they are
  accepted silently and emit xmm/ymm code that only the assembler rejects (`approach-c/c20_arch.c`).
- `-mbmi2`-class flags that emit instructions outside the KNC set get the same treatment (`c14_bmi2.c`).
- `<immintrin.h>`, `<x86intrin.h>` and `<xmmintrin.h>` become includable, with the non-SIMD helpers working
  (`_mm_pause`, `_mm_malloc`, prefetch, `rdtsc`). Today every include is 714 to 9,617 error lines (`c12_inc.c`).
- `-msse2`-class flags, `target("...")` attributes and pragmas, and `target_clones` are accepted **only for a
  family whose real headers exist**. Clones collapse to the default version. For other families today's error stays.
- **No link-able trap stubs.** Build probes such as `check_c_compiler_flag(-mavx2)` rely on today's error to drop
  AVX2 kernels at configure time. Stubs would turn that safe "no" into a run-time trap (skeptic 2; reasoning, no
  corpus build behind it).

### Piece 2: SSE and SSE2 headers, exactness first

- Our own GCC-style `xmmintrin.h` and `emmintrin.h` for k1om. The interface comes from GCC's i386 headers.
  `__m128`, `__m128d`, `__m128i` stay real GCC vector types, so operators, subscripts and by-value passing work.
- **Generic vector code where it is exact.** Add, subtract, multiply, logic, 32-bit integer operations, constant
  shuffles.
- **About 40 real builtins where GNU C is not exact or gets folded:**
  - compares and min/max: under `-ffast-math` a C compare is folded as if NaN did not exist. The NaN test
    `_mm_cmpneq_ps(x,x)` becomes constant zero (rerun `skeptic/s07_fastmath.c`: 28 compare instructions, then 0).
    x64 GCC always emits the compare;
  - scalar-lane operations (`_ss`, `_sd`): the POWER-style spelling runs on x87 today (`skeptic/s02_sd.c`:
    `fldl; faddl; fstpl`), which rounds twice and can alter a signalling-NaN bit pattern;
  - `movemask`, vector sqrt and divide, `rcp`/`rsqrt`, saturating add, average, rounding conversions, MXCSR.
- **Conversions get a fix-up.** x64 returns `0x80000000` for NaN and out-of-range inputs. The card returns 0 for
  NaN and saturates (`docs/research/card-runs-s5.md`, S5-02). One compare and blend per conversion corrects it.
- **MXCSR is a translated view.** Loading the x64 default `0x1f80` faults on the card, and the startup value is
  `0x00200000` (`for-the-other-agent.md`, `card-runs-s3.md`). `_mm_getcsr`/`_mm_setcsr` present the x64 layout
  and keep the card's bits legal. Unmasking exceptions cannot be supported.
- **A contraction barrier keeps x64 results.** Without it `_mm_add_pd(_mm_mul_pd(a,b),c)` becomes one FMA, which
  baseline x64 never does. `__builtin_assoc_barrier` stops it and survives the vectorizer (`A-header/p00b_scalar.c`,
  `out/E_k1.s`: 0 FMA). The header drops the barrier under `-ffast-math`. Owner or lead to confirm (section 5).
- Feature macros (`__SSE2__` and the rest) stay undefined, as ADR-0025 point 3 says.
- Tests compare against the same source built and run on the x64 host, then on the card.

### Piece 3: the 128-bit floor (finish the short-mode backend)

This is what straight-line code, strict-FP reductions, hashing state and `movemask` loops will run, and what
stb_image, minimp3 and Box2D mostly are.

- Target: every SSE operation is one IMCI instruction or a short IMCI sequence. No x87, no general registers, no
  stack round trip. Values stay replicated across the zmm (ADR-0014 amendment 1).
- Today only moves, FP add/subtract/multiply and FMA are like that. Instruction counts per operation
  (`A-header/p_ops.c`, `approach-b/p13_short_mode_ops.c`): compare 38 to 58, min 41 to 68, sqrt 104 to 127,
  integer add 18, `cmpeq_epi8` 103, `movemask_epi8` 62. One ChaCha block function is 593 instructions where
  one per operation would be about 46 per double round (`skeptic/x_arx.c`).
- Needed: integer arithmetic, logic and shifts; compare into a k register and select; min/max with x64 NaN rules;
  conversions; sqrt and divide; broadcast and set; two-input shuffles; masked scalar-lane operations;
  bit-transparent moves; `movemask` straight from a k register; by-value `__v16qi`/`__v8hi` (a hard ABI error
  today, `skeptic/s05_abi.c`).
- **Unaligned 16-byte load and store needs a design.** `_mm_loadu_*` is the usual load in real code. Today it
  bounces through the stack with two scalar moves each way, because the unpack pair can fault at a page end
  (`card-runs-s5.md`). A line-crossing test is the candidate.
- **64-bit integer lanes are correct, not fast.** IMCI has no `vpaddq`, `vpsubq`, `vpsllq`, `vpsrlq`, `vpmuludq`,
  `vpcmpeqq`, `vpshufb` or `vpsadbw`: the k1om assembler rejects all eight (rerun `skeptic/s01_asm.s`).
  Add and subtract can use the IMCI carry pair (`vpaddsetcd`, `vpadcd` assemble: `synthesis/a1.s`). State this
  class as outside the speed goal.

### Piece 4: widening to 512 bits (lane-split loop copy)

- **Mechanism.** If-conversion already makes a second copy of a loop for the vectorizer, guarded by
  `.LOOP_VECTORIZED`, and lowers bit-fields only in that copy (`tree-if-conv.cc` lines 4218 to 4285 at the merged
  head). Add one more lowering there: split 128-bit and 256-bit vector values, loads, stores and loop-carried
  vector PHIs into per-lane scalars. The unchanged loop vectorizer then builds 512-bit code. If it fails, the copy
  is deleted and the untouched 128-bit loop runs. Remainder iterations also run the 128-bit loop, never x87.
- **Why a compiler step and not a header trick.** A header in generic vectors is never widened: 0 of 15 kernels,
  "no vectype for stmt" (rerun). A header written lane by lane is widened in 11 of 15, but every loop that is not
  vectorized collapses to x87 scalar code (55 x87 instructions for a 4x4 matrix times vector, against 22 zmm
  instructions in the vector form). Only the versioned copy gives both.
- **Rules the pass needs. All five come from the skeptics and all five reproduced.**
  1. **Version on element alignment.** With GCC's real `_mm_loadu_pd` type (alignment 1) the 512-bit loop sits
     behind `orq; andl $63; jne`: both pointers must be 64-byte aligned, which malloc memory almost never is
     (rerun `approach-b/p10`). KNC's unpack loads need only element alignment. Without this change the widened
     loop rarely runs. The explorers' 11 of 15 used element-aligned loads, so it hid this.
  2. **Refuse plans that are not a clean packing of whole source vectors.** A float 3-point stencil with
     overlapping `loadu` is "vectorized" at factor 16 with 210 `vpermd`; its plain C twin has none (rerun
     `skeptic/s06_stencil.c`). The clean kernels I tabulated have no `vpermd` in the main loop; the bad ones
     have 36 to 210. So keep the widened copy only when its main loop has no interleave permutes and no gathers.
     The vectorizer's own cost check compares against x87 lanes, so it accepts the bad plans; the pass must
     reject them itself. The exact test is for the prototype to fix.
  3. **Refuse FP reductions unless `-fassociative-math` is in effect.** Strict FP gives factor 16, 626
     instructions, 64 `vpermd`, 177 x87 (rerun `approach-b/p06`). With `-ffast-math` it is factor 4 and clean.
     This is ADR-0023's rule already. Integer reductions widen at any setting.
  4. **Refuse loops that use one `__m128i` at two lane widths** (`skeptic/x_lowered.c` K=8). The pass must infer
     one lane width per value; the explorers chose lane types by hand.
  5. **Reductions need autopar's attention separately.** Autopar rejects every loop-carried vector accumulator,
     integers included, also under `-ffast-math` (rerun `skeptic/x_red.c`: 3 `GOMP_parallel` calls, none for the
     two intrinsic forms). It runs before if-conversion, so the lane split does not help it. Options: split
     reduction PHIs before autopar, teach autopar vector-typed reductions, or use the existing second autopar
     instance after vectorization (`passes.def` line 326). The prototype should pick one.
- Behind a target hook that is false elsewhere, so x86 output stays identical (ADR-0006).

### Piece 5: byte and word lanes, one shared package (gated)

- IMCI has no byte or word arithmetic. A zmm holds 16 bytes as 16 dwords, the same count as one xmm. There is
  nothing to widen; the goal is parity with a literal translation.
- One isolated byte operation is already good: saturating add is 7 instructions per 16 bytes (rerun
  `skeptic/x_bytes.c`). Chained operations collapse: two compares + or + `movemask` 44 instructions (about 6 is
  possible), `pshufb` lookup 120, unpack + `mullo_epi16` 112.
- The portable path is no better: flat u8 and int16 loops are not vectorized at all ("Analysis failed with vector
  mode V16QI/V16HI").
- So build it once for both: byte and word values held in dword lanes, compare results in k registers,
  converting loads and stores, and fold extend-after-truncate. The auto-vectorizer and the intrinsic path share it.

### How compatibility is preserved

| Kind of x64 code | After this design |
|---|---|
| Keys SIMD on `__SSE2__`/`__AVX2__` or run-time detection (about two thirds, by the corpus note's reading) | Unchanged: takes its portable path, which is vectorized at 512 bits and parallelized |
| Assumes "x86-64 implies SSE2" (stb_image, minimp3, Box2D, BLAKE3) | Builds unchanged, x64 results, on pieces 2 and 3 |
| Includes x86 headers only for helpers | Builds (piece 1) |
| `-march=native`, `-msse2`, `target("sse2")` | Builds (piece 1); AVX-family flags follow once that family exists |
| xmm/ymm inline assembly, `.S` kernels | Still a loud error; the project's own no-asm switch is the answer |
| Scalar FP code that expects SSE2 rounding, or sets FTZ/DAZ and computes in scalar | **Not covered.** Scalar FP is x87 on KNC (audit row X9). "Same results as x64" should be scoped to the intrinsic operations |

### How performance is kept (evidence)

- **Widened loops reach the portable path.** daxpy, twin estimate in cycles per double: portable C 3.04, widened
  intrinsic 3.26, best literal 128-bit about 8.5 to 9.0, today's `loadu` form 32.5
  (`A-header/twin/sim_*/summary.md`, `approach-c/k_ideal128.s`).
- **Read the ratios carefully.** The 6x to 13x gaps the explorers quote mostly measure today's unfinished
  128-bit backend. Against a finished 128-bit path, widening is worth about 3x on FP loops.
- **Shuffles survive widening when they are per 128-bit lane.** SSE shuffles and IMCI swizzles are both per lane:
  the 4x4 matrix batch becomes `{aaaa}..{dddd}` swizzles with no `vpermd` (`out/E_k15.s`). The and/andnot/or
  select becomes one `vcmpps` into a k register plus one blend (`out/E_k4.s`).
- **Coverage is good on FP, poor on integer codec shapes.** Regular SSE/SSE2 kernels: 11 of 15 widen. Ordinary
  loop shapes: 4 of 12 clean, 3 bad plans, 5 not widened (`skeptic/s04_shapes.c`). Codec, hash and parser
  kernels: 4 of 13, and 2 of those 4 are doubtful (`skeptic/x_lowered.c`, rerun).
- **Autopar** already parallelizes store-only intrinsic loops in both forms. Reductions need rule 5.
- **New small finding (mine).** KNC has no integer vector negate pattern, so `o[i] = -a[i]` on ints and any loop
  that stores a compare mask as 0/-1 are not vectorized ("op not supported by target",
  `synthesis/f3_mask_to_int.c`: 1 of 6 loops vectorized). It blocks mask-producing intrinsic loops and plain C
  alike. One small ticket.

### Cost

Engineer-weeks are my estimates from probes and code reading, not from a prototype. They are higher than the
explorers' 7 to 13 because they include what skeptic 2 found unpriced: the builtin set, MXCSR translation,
conversion fix-ups, transparent moves, the refusal rules, 64-bit lanes and the byte-vector ABI.

| Stage | Work | Engineer-weeks | Tickets |
|---|---|---|---|
| 0 | Build safety; includable helpers; integer negate; card facts job; x64-host golden harness | 1.5 to 2 | 4 to 5 |
| 0 | Lane-split prototype on four kernels, go or no-go | 1 | 1 |
| 1 | SSE/SSE2 headers, about 40 builtins, per-intrinsic tests (397 entries, S16-114) | 3 to 4 | 3 |
| 1 | MXCSR translation and conversion fix-ups | 1 | 1 to 2 |
| 1 | 128-bit backend path for FP and 32-bit integers, masks, shuffles, unaligned access, ABI | 3 to 4 | 4 |
| 1 | 64-bit integer lanes, correct only; flag and attribute acceptance | 1 to 1.5 | 2 |
| 2 | Lane-split pass with the refusal rules (after the prototype) | 2 to 3 | 2 |
| 2 | Element-alignment versioning; vector reductions with autopar | 1.5 to 2 | 2 |
| 3 | Byte and word lanes, shared with the auto-vectorizer | 3 to 4 | 2 to 3 |
| 3 | SSE3 to SSE4.2 headers | 2 | 2 |
| 3 | AVX, AVX2, FMA headers | 3 to 4 | 3 |
| 3 | Corpus build report and macro policy | 1 | 2 |

- Stages 0 and 1: **10.5 to 13.5 engineer-weeks, about 16 tickets.** Result: x64 SSE/SSE2 code builds unchanged,
  gives x64 results, and its 128-bit path is real vector code.
- Stage 2: **3.5 to 5 more, about 4 tickets.** Result: FP and int32 intrinsic loops at 512 bits.
- Stage 3: 9 to 11, each item only if the build report asks for it.
- **Calendar.** These are human units. In this project S14-01, the short-mode foundation (ABI, moves, FP
  operations, card tests, two review rounds), went from start to approval in 19 hours on 2026-11-18, and 8 to 15
  tickets were approved per day over the last five days. The real limits are the single card (bit tests for 397
  intrinsics, exclusive timing runs) and lead review. I would not promise a date before the prototype reports.

## 3. What to do first, and what later

**First (cheap, high value, can start in S17):**
1. Map `-march=native` and x64 `-march` names to knc with a warning. Today this is the one silent failure.
2. Make the x86 headers includable for the non-SIMD helpers.
3. Add the integer vector negate pattern.
4. One card job for facts: CPUID leaf 1 ecx and leaf 7; whether FTZ/DAZ change vector arithmetic; conversion and
   min/max edge cases against the x64 host.
5. Build the x64-host golden harness (the host has an x86-64 GCC in `.work/_shared/toolchain/cygwin/bin`).
6. The one-week lane-split prototype: `loadu` daxpy, dot under `-ffast-math`, the int32 mix kernel, and the float
   stencil as the case it must refuse.
7. The ADR amendments in section 6, so tickets can be written.

**Then (S20B core):** pieces 2 and 3. They stand without piece 4.

**Then, if the prototype says go:** piece 4.

**Later, by measured use:** piece 5, SSE3 to SSE4.2, AVX/AVX2/FMA.

**Not recommended:**
- Lowering every `__builtin_ia32_*` in the compiler (239 folds for SSE/SSE2, about 600 through AVX2, and every
  upstream merge needs matching folds).
- Shipping SIMDe. Its portable fallback neither vectorizes nor uses IMCI here (`A-header/p_struct.c`), it would
  still need pieces 3 and 4, and it needs exceptions to ADR-0025 point 4 and ADR-0013 point 8.
- Trap stubs for unimplemented families.
- Speed work on 64-bit integer lanes.

## 4. Comparison of approaches

"Simple" is element-wise FP or int32 loops. "Shuffle-heavy" is constant shuffles, complex arithmetic, small
matrices. "Horizontal" is sums, dot products, `movemask`, searches.

| Approach | Compatibility | Simple | Shuffle-heavy | Horizontal | Autopar | Cost (engineer-weeks, SSE/SSE2) | Main risk |
|---|---|---|---|---|---|---|---|
| Today | Any x86 SIMD header is a hard error | n/a | n/a | n/a | n/a | 0 | "x86-64 implies SSE2" programs do not build |
| C: policy and dispatch only | Dispatching code builds; baseline-SSE2 code still needs real headers | Portable path, full 512 bits | Portable path | Strict-FP sums slow; byte code scalar | Works on portable loops | 3.5 to 4.5, plus headers | Trap stubs fail at run time; no fast path for codecs and hashing |
| A header only, generic vectors (POWER style) | Full source compatibility | 128-bit: about 3x behind portable when the backend is finished, 3x to 10x today | One instruction per shuffle after backend work | 128-bit, exact | Store loops yes; accumulators no | 5 to 7 with backend | Never reaches 512 bits; fails the ADR-0025 bar on FP loops |
| A header only, lane by lane | Same | 512-bit in 11 of 15 kernels | 512-bit when per-lane | Not widened | Yes | 2 to 3 | Every miss collapses to x87 scalar code; must not ship alone |
| B-front: upstream headers + builtin folds | Exact interface, also direct `__builtin_ia32_*` calls | Same as its middle end | Same | Same | Same | 11 to 15 | 239 folds to write and review; upstream merges break it |
| SIMDe as the shipped header | Wide family coverage at once | Not vectorized, x87 in its portable form | Same | Same | n/a | Saves header writing only | Provenance and licence exceptions; a fork to maintain |
| **Recommended: pieces 1 to 4** | Full source compatibility; x64 results for intrinsic operations | 512-bit, level with portable (3.26 against 3.04 cycles per double, estimate) | 512-bit for per-lane shuffles; 128-bit otherwise | 512-bit for integer sums and for FP sums under `-ffast-math`; otherwise 128-bit, exact | Store loops yes; reductions after rule 5 | 14 to 18.5 | Widening pass unprototyped; all speed figures unmeasured on the card |

## 5. Open questions and the measurements that settle them

| Question | Measurement on the development corpus or card |
|---|---|
| Do the twin estimates hold? | Card run of four kernels in three forms (portable, 128-bit, widened): one FP loop, one reduction, one ARX kernel, one byte kernel. Exclusive card, per ADR-0025's bar |
| What share of each program's hot time sits in widenable loops? | Build report with one `-fopt-info` record per intrinsic loop (widened, or refused and why), plus per-loop time on the card. This decides each family's macro |
| How often does the element-alignment test pass? | Counter build of the corpus programs that use `loadu` |
| How much intrinsic hot code is 8-bit or 16-bit? | Same build report, by lane width. Decides piece 5 (stb_image, minimp3 and the codecs are the likely cases) |
| What does the lane-split pass cost and which statements can it handle? | The one-week prototype; then compile time and code size on the corpus |
| Which route for intrinsic reductions under autopar? | Prototype the three options of rule 5 on the dot and integer-sum kernels |
| Are edge results really identical to x64? | Differential runs, host against card: float-to-int out of range and NaN, min/max with NaN and signed zero, signalling compares, signalling-NaN patterns through every move, shuffle and select |
| Do FTZ and DAZ change vector arithmetic on the card? | One card probe. Recorded today as "not shown" |
| Can a program's own CPUID code misdetect AVX2? | Dump CPUID leaf 1 ecx and leaf 7 on the card |
| How should unaligned 16-byte access be done? | Card timing of the guarded unpack pair against alternatives, including the page-end case |
| Is the intrinsic path worth it against x64 itself? | Add the x64-host time of each corpus program to the build report. No approach measured this; it is the project's business bar |

**Decisions for the owner or lead:**
- Contraction barrier on by default in the SSE headers (x64-baseline results), dropped under `-ffast-math`? Upstream
  GCC on an FMA machine does contract across intrinsics, so ADR-0025 and ADR-0023 pull in different directions.
- Should an explicit `-msse2` define `__SSE2__` once the family exists, or only after it meets the speed bar?
- Accepting SSE-family flags and target attributes reverses ADR-0002's hard error for those families.

## 6. Recommended changes to ADR-0025 and Sprint 20B

**ADR-0025 (recommendations, not made):**
1. **Point 2, scope the result promise.** "Same results as x64" applies to the intrinsic operations. Scalar FP is
   x87 on KNC (ADR-0003, audit row X9).
2. **Point 2, implementation wording.** Replace "generic vector code following the rs6000 precedent" with
   "generic vectors where exact, real builtins where GNU C is inexact or folded". The POWER headers are a
   precedent for the interface only: their float-to-int conversions saturate (`vec_cts`), their `_sd`
   operations are scalar C, and they have no MXCSR functions.
3. **Point 2, exactness details.** Float-to-int conversions carry a fix-up to x64's `0x80000000`. MXCSR is a
   translated view; exceptions cannot be unmasked; FTZ/DAZ effect is unmeasured.
4. **Point 3, name the two targets.** (a) 512-bit by lane-split loop copy for loops that can widen, with the
   128-bit loop as the fallback. (b) One IMCI instruction per SSE operation for everything else. 64-bit integer
   lanes are correct but outside the speed goal. Byte and word code targets parity with a literal translation.
5. **Point 4, provenance.** A header adapted from an FSF file keeps the FSF notice next to ours (ADR-0013 point 8
   says new files carry only ours). Golden results for x64 intrinsics come from the same test run on the x64
   host (ADR-0013 point 12 names only the card). `rcp`/`rsqrt` are checked by error bound and special values.
   SIMDe is not used.
6. **New point, build inputs.** The flag, attribute and `-march` rules of piece 1, as an amendment to ADR-0002.
7. **New point, contraction.** The barrier rule, once decided.

**Sprint 20B (recommendations):**
- **New story 0, pulled into S17:** build safety, includable helpers, integer negate, card facts job, x64-host
  golden harness, and the lane-split prototype with a go or no-go.
- **Story 1 splits in two:** (1a) SSE/SSE2 headers with the builtin set, conversion fix-ups and MXCSR translation;
  (1b) the 128-bit backend floor, including unaligned 16-byte access and the byte-vector ABI.
- **Story 2 becomes prototype-gated** and names the five rules: element-alignment versioning, no plans with
  interleave permutes or gathers, no strict-FP reductions, no mixed lane widths, reductions under autopar.
- **New story: byte and word lanes** as one package shared with the auto-vectorizer, opened by story 5's report.
- **Stories 3 and 4** stay "by measured use". No stubs in the meantime.
- **Story 5** adds: the pass's widened-or-refused record per loop, the alignment-test hit rate, lane-width shares,
  and the x64-host time.
- **Goal wording:** "at least as fast as their portable paths" holds for loops that can widen. For the rest the
  goal is the 128-bit floor. Say so, or the sprint cannot close on codec and hashing programs.
- **Entry:** add the prototype result and the card facts job to the two existing entry conditions.
- **First card run of the sprint:** the four-kernel set of section 5.

## Appendix: the challenges, checked

| Challenge | Check | Verdict |
|---|---|---|
| Widening evidence assumed element-aligned pointers | Rerun `approach-b/p10`: `andl $63` guard, "versioned for alignment". `A-header/sse_e.h` loads `loadu` through `double *` | Confirmed. Rule 1 |
| Autopar does not take vector accumulators | Rerun `skeptic/x_red.c`: default flags 1 parallel call (plain int sum only); `-ffast-math` 3, none for intrinsic forms | Confirmed. Rule 5 |
| Codec, hash and JSON shapes mostly do not widen | Rerun `skeptic/x_lowered.c`: 4 of 13 vectorized | Confirmed |
| Byte code collapses when operations are chained | Rerun `skeptic/x_bytes.c`: 7 / 44 / 120 / 112 / 38 / 32 / 17 instructions | Confirmed. Piece 5 |
| Lane typing was done by hand; strict-FP plan is worse than 128-bit | `sse_e.h` lines 44 to 47; rerun `approach-b/p06`: 626 instructions, 64 `vpermd`, 177 x87 | Confirmed. Rules 3 and 4 |
| 6x to 13x reflects today's backend, not the design | Twin summaries: 3.04, 3.26, 9.03, 32.5 cycles per double | Confirmed. About 3x |
| Policy alone is not "fast" for codecs and hashing | Flat byte loops not vectorized; my `f3` probe adds the missing negate | Confirmed |
| Float-to-int is not x64-identical | `card-runs-s5.md` lines 45 to 52 | Confirmed (card evidence) |
| `-ffast-math` folds C compares | Rerun `skeptic/s07`: 28 x87 compares, then 0 | Confirmed. Builtins |
| `_sd`/`_ss` run on x87 | Rerun `skeptic/s02`: 3 to 9 x87 instructions; `cvtss_si32` calls a library function | Confirmed |
| Raw MXCSR passthrough impossible | `for-the-other-agent.md`, `card-runs-s3.md` | Confirmed (card evidence) |
| "Vectorized" is sometimes worse | Rerun `skeptic/s06`: 210 `vpermd` against 0 in the C twin | Confirmed. Rule 2 |
| No 64-bit integer lanes, no `pshufb`, no SAD | Rerun `skeptic/s01_asm.s` with the k1om assembler | Confirmed. I add that the carry pair assembles |
| Trap stubs turn a build-time "no" into a run-time trap | Reasoning about build probes; no corpus project built | Plausible, unverified. I follow the safer rule |
| By-value 16-byte vectors already work | S14-01 approved 2026-11-18 21:57 EST | Confirmed for FP and 32/64-bit lanes; byte and word lanes still fail |
| Provenance gaps | rs6000 `emmintrin.h` lines 1 to 56; ADR-0013 points 8 and 12 | Confirmed |
| Estimates are human-calibrated and under-scoped | `git log` for S14-01 and recent approvals | Confirmed. Section 2 cost table |

Not done: no card run, no twin rerun, no corpus build, no prototype of the lane-split pass, no x64-host timing.
