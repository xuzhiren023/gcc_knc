# S16-281: staggered indirect prefetch on KNC (C1), CPA-R4

Status: complete, review round 1 applied. One card batch (boot 36cc7bae, workers=1, all 20 runs exact). Serial
results: hand `l1` 1.047x, staggered 1.047x, S16-272's pass 1.010x. The gap is coverage, not distance or staggering. No
arm reached 1.05x, so there is no second program. All figures and expectations in this note are serial (workers=1).
At 120 workers S16-272's pass gave C1 0.989x (its batch 3); a parallel result for any form here is an open risk.

Inputs: S16-268 note (`l1`, `pf1` arms), S16-272's installed compiler (`.work/_shared/S16-272/pfx`, pass always on,
installed before the default-off param), its control C1 build (`control/new/C1`, devcorpus round 2, `-mphinix`) and
batch 4 (`b4.out`, workers=1: base 12.638 s, pass 12.471 s, 1.013x). Consultant method as stated in the memo (round 3,
item 3); the paper itself was not read.

## 1. Diagnosis: why the pass gives 1.013x and the hand `l1` 1.077x

The hand arm `l1` has two prefetch sites; the pass reproduces only one of them.

| Site | Hand `l1` | S16-272 pass |
|---|---|---|
| `Program::NumResiduals` (`program.cc:485`, about 9.5% of the profile) | `prefetch(a[i+16])`, guard `i+16 < n` | fires: `*a[min(i+16, n-1)]`, distance 16 (the cap of `MAX(2, MIN(16, far*6/time))`) |
| per-block loop in `ProgramEvaluator::Evaluate` (`program_evaluator.h` lambda, the 55% chain) | `prefetch(a[i+8])` plus the next line when the 32-byte `ResidualBlock` straddles | **does not fire** |

- **Evaluate site missed: the load and the loop are in different functions.** C1 solves with `DENSE_QR`
  (`curve_fitting.cc:155`), so it runs the `ProgramEvaluator<ScratchEvaluatePreparer, DenseJacobianWriter, ...>`
  instantiation. Its Evaluate lambda is compiled out of line and handles one `i`: it calls
  `Program::residual_blocks()` through the PLT and loads `[i]` from the result (`.work/_shared/S16-281/c1/ev-orig.s`
  lines 20389-20392). The per-block loop is in the caller, `.L6311` (lines 39845-39853). That loop is innermost, but it
  holds only the IV and the call to the lambda. No loop holds both the pointer load and `i`, so the pass cannot match
  the site, and visiting non-innermost loops would not change that. `-fopt-info` on `evaluator.cc` shows no pointee
  prefetch for this site. (Round 1 said "not innermost". That was wrong: the inner loops seen in the source are inside
  the out-of-line lambda, not in the loop.)
- **NumResiduals: the same prefetch.** Both emit `vprefetch0` (L1), distance 16, on the `ResidualBlock` object. The
  pass adds a second prefetch at `+31` (size 32 > alignment 8, so it may straddle) and computes the clamp with a
  compare and branch: 14 instructions per iteration against `l1`'s 11 (asm in `.work/_shared/S16-281/c1/pr-orig.s`,
  `pr-l1.s`). The pass's loop is also autopar-outlined with a serial path (one call of setup per walk, not per element).
  At about 2 ticks per issued instruction on one thread this is about 6 ticks per iteration against an iteration
  bound by one memory miss: under 2% of this loop, under 0.2% of the program.
- **Extra `a[i+d]` load.** Both read `a[i+16]` with a demand load; neither prefetches the pointer array itself (the
  aprefetch array pass emits nothing for it in either build). The array is 274,432 pointers, 2.2 MB, unit stride.
- **What neither prefetches.** `NumResiduals` makes two dependent misses per block: `b->cost_function_` and
  `cf->num_residuals_` (S16-268: 369 and 290 of 662 samples). A one-level pointee prefetch removes only the first.
  S16-268's `pf1` (adds `a[i+8]->cost_function()`) gave 1.102x against `l1`'s 1.077x.

## Model (before the first timed run)

KNC values from `docs/research/knc-machine.yaml`: L2 hit 24.4 ticks, memory 356.5 ticks (idle, one thread), 16 L2
hardware stream prefetchers per core, no L1 hardware prefetcher, `vprefetch0` about 1.1 ticks per hint (hot).

| Term | Per iteration | Effect on C1 |
|---|---|---|
| Evaluate loop body | about 1100 ticks (S16-268 profile) | one pointee miss (356) per block if not prefetched; d = 1 already covers it, so d = 8 is ample |
| NumResiduals after the pointee prefetch | at least one memory miss (the cost function), about 360+ ticks | d >= 2 covers the block; larger d changes nothing |
| `a[i+d]` demand load (what staggering removes) | one new line per 8 iterations: 24/8 = 3 ticks if the L2 streamer has it, at most 356/8 = 45 if not | Evaluate: 0.3% to 4% of the loop; NumResiduals: up to about 12% of the loop, about 1% of C1 |
| Instruction difference pass vs `l1` in NumResiduals | about 3 instructions | under 0.2% of C1 |

Predictions (serial, workers=1): `l1` reproduces about 1.07x; pass about 1.01x (`l1` over pass about 6%, the Evaluate site); staggered
(`st` = `l1` plus `prefetch(&a[i+2d])` at both sites) within 0 to 2% of `l1`, because the pointer array is unit
stride and the L2 streamer should already cover it. The distance sweep is predicted flat for d from 4 to 32 at both
sites (both loops are far longer than latency/d). Twin not used: the loops are call-heavy C++ bodies outside its
validated shapes.

## 2. Batch 1: measured (lead's run, `.work/_shared/S16-281/b1.out`)

One batch, one thread, same boot: base (S16-272 b4 base binary, S16-253 knc head), pass (S16-272 control objects,
relinked like the hand arms), `l1`, `st` (`l1` distances plus `prefetch(&a[i+2d])`: pointee 16 / array 32 in
NumResiduals, pointee 8 / array 16 in Evaluate). Hand arms: `program.cc`, `evaluator.cc` and `problem_impl.cc`
recompiled with S16-272's compiler (recipe check: the recompiled `program.cc.o` disassembles identically to the archive
member) and linked ahead of the control `libceres.a`; `.work/_shared/S16-281/c1/arm.sh`. 5 rounds, rotated order.

| Arm | Rounds (s) | Median | vs base | vs pass |
|---|---|---|---|---|
| base | 12.519, 12.624, 12.815, 12.659, 12.632 | 12.632 | 1.000 | |
| pass | 12.465, 12.604, 12.528, 12.503, 12.494 | 12.503 | 1.010 | 1.000 |
| `l1` | 11.993, 11.994, 12.068, 12.263, 12.069 | 12.068 | 1.047 | 1.036 |
| `st` | 12.063, 12.057, 12.076, 12.074, 11.992 | 12.063 | 1.047 | 1.036 |

- The model held. `l1` beats the pass by 3.6% (predicted about 6%), so the kill rule does not apply. The difference
  between them is the Evaluate site only.
- Staggering adds nothing: `st` equals `l1` (0.04%). The unit-stride pointer array is already covered (L2 streams), so
  the extra `a[i+d]` load does not stall here. The distance sweep (d = 8, 16, 32) was not run: both loops are far longer
  than latency/d, so the model predicts it flat, and with `st` equal to `l1` it cannot reach the 1.05x gate.
- No arm reaches 1.05x, so there is no second program and no batch 2 (ticket step 3).

**Why `l1` gives 1.047x here and 1.077x in S16-268.** Same boot (36cc7bae) and the same source change, but different
builds:

| | S16-268 | S16-281 |
|---|---|---|
| base binary | S16-247 serial arm, 12.139 s | S16-272 b4 base (S16-253 head, devcorpus round 2, `-mphinix`), 12.632 s |
| hand-arm compiler | S16-247 head through `-B` | S16-272 installed compiler, pass on in the rest of `libceres.a` |
| `l1` time, saving | 11.275 s, 0.86 s | 12.068 s, 0.56 s |
| `program.o` / `evaluator.o` (l1): autopar symbols, `vprefetch` | 0 / 0, 85 / 288 | 20 / 33, 325 / 472 |

The `-mphinix` build wraps the hot loops in autopar dispatch and issues many more compiler prefetches. That makes the
base 0.49 s slower, and the same hand prefetch saves 0.30 s less. These runs do not separate those two effects. The
ratio to compare with S16-272's gate is this batch's: 1.047x for `l1`, 1.036x over the pass.

## 3. Implication for S16-272's pass

S16-272 stays as submitted, behind its default-off param. Serial, the missing 3.6% (`l1` over the pass) is the Evaluate
site. The pass cannot reach it in its current form, because the pointer load (in the lambda, indexed by its parameter
`i`) and the loop (a call-only loop in the caller) are in different functions. Visiting non-innermost loops finds
nothing here.

**What would reach it.** Each option needs a prefetch form that is legal for this site (next paragraph).
1. **Inline or clone the lambda into the call-only loop.** A KNC heuristic would inline the single callee of a
   call-only counted loop when that callee loads `A[param]`. The body is about 1100 ticks and mostly calls, so code
   growth is one copy per instantiation. The existing pass then sees `p = base[i]`, with the base still from a
   `residual_blocks()` call each iteration.
2. **An interprocedural form keyed on the parameter `i`.** If every call site passes the IV of a unit-stride loop with a
   known bound, the callee prefetches `*A[i+d]`. That needs an IPA summary of call sites and the bound, and no such
   summary exists today. It is harder than option 1 and gives no more on this site.

**Legality.**
- **The clamp.** `a[MIN(i+d, end-1)]` is safe only if the loop is certain to read up to `end-1`. A call in the body that
  may not return (`exit`, `longjmp`, a `noreturn` function, a throw) breaks that, because the loop may stop before
  `end-1` and `end` alone does not prove the memory is readable. Every call-heavy target, Evaluate included, has such
  calls, so the clamp is not a legality proof there. S16-272's pass as submitted also accepts a body that passes `p`
  to a call (its `walk_call` test), so the same caveat applies to it behind the default-off param.
- **The base changes each iteration.** In Evaluate the base is a fresh call result, so it is not loop-invariant.
- **The rule for the page form.** Once the lambda is inlined, its early `return` (the `abort` test) means the load no
  longer dominates the latch, so "dominates the latch" is the wrong test. The right one: put the extra load of
  `base[i+d]` beside the load of `base[i]` that is executed, in the same block and from the same base SSA name, and
  only when `&base[i+d]` is in the same 4 KB page as `&base[i]` and `i + d < n`. Then the extra load reads a page the
  program has just read, so it cannot fault. At d = 8 it skips the prefetch on 64/4096 = 1.6% of iterations, and the
  loaded value feeds only the prefetch.

**Size.** S16-272 was estimated at 250 lines and came in at about twice that. On that basis:
- page-guarded variant-base form in the existing pass: about 250 lines;
- inline or clone heuristic for call-only loops: about 300 lines;
- T1 tests (positives, the `noreturn`, early-return and page-crossing negatives) and a card kernel: about 250 lines.

That is about 800 lines, deep, best split into the two compiler changes. I give no expected C1 figure for the compiler
form. The hand bound is `l1`, 1.036x over the pass (serial), below the 1.05x gate, and it is not known how much of it an
inlined, page-guarded form keeps. The parallel effect is open: at 120 workers the pass gave 0.989x (S16-272 batch 3).

**Second level.** In NumResiduals the second dependent miss, `cost_function_->num_residuals_`, is not prefetched by any
one-level form. S16-268's `pf1` prefetched the pointee at `i+16` and the field target `a[i+8]->cost_function()` at
`i+8` in NumResiduals only. It gave 1.102x against `l1`'s 1.077x (serial, S16-268 build), about 2.4% more. A second
level everywhere was negative in S16-268: `pf2`, which also prefetched the field chain in the Evaluate loop, gave 1.080x
against `pf1`'s 1.102x (its batch 2). So a field chain could pay off only in a loop like NumResiduals, which has no
stores or calls and reads every element's field. That loop also has the invariant base and the clamp the pass already
handles.

Staggering in the consultant's form (array line plus pointee) is not needed on KNC for unit-stride pointer arrays:
`st` equals `l1`.
