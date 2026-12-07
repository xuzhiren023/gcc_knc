# S14-06: branch cost and if-conversion, model before red (2026-11-18)

## Verdict (evening, G07 data): gate not met, no red

No change of the if-conversion caps or of `branch_cost`, at any threads-per-core value, can give 5% whole-program
on any development unit. Across zlib, SQLite, NPB-IS, HPCG and MilkyWay nbody, moving the unpredictable cap from
0 to 64, the predictable cap from 0 to 32, or `-mbranch-cost` from 1 to 5 flips only branches in cold code or
per-opcode-constant selects; no hot loop changes. FP selects stay branches at any cap (no CMOV/FCMOV; x87 compare
plus jump). The one hot data-dependent select found, zlib `slide_hash` (`m >= wsize ? m - wsize : NIL`, 17.4% of
zlib PCs), stays a branch at every cap: GCC has no non-CMOV sequence for `x = c ? a - b : 0`, so it is not a
threshold question; modeled, even a forced sbb-mask form gains at most about 1.4% of zlib at one thread. Below.

Compiler for the census: installed `gcc-knc-16.2.0` prefix, `-O2 -march=knc` (corpus primary flags); the ifcvt
cost code is unchanged on `knc` head 04233740366 (`i386.cc:26152` `ix86_max_noce_ifcvt_seq_cost`, KNC
`branch_cost` 3 in `i386-knc.cc:203`, `br_mispredict_scale` 8). Census scripts and outputs:
`.work/_state/s14-06/census/` (`census.py`, `*.txt`); slide model `.work/_state/s14-06/slide/`.

### 1. What G07 says (S15-03, MPSS 3.8.6, `.work/_state/s15-03-card/g07-t{1,4}.out`)

Kernel (`tools/s15_03/gen.py`): 64 sites of `testb $1,i(%rdi); jz L; incl %eax; L: jmp next`, so 4 instructions
and one or two taken branches per site. Units: TSC ticks per site **per thread** (ticks = core cycles within 0.5%).
Spacing 0, entry offset 0, best of 3:

| Pattern | 1 thread | 4 threads (per thread) | 4 threads (core cycles per site) |
|---|---:|---:|---:|
| constant | 6.22 | 27.09 | 6.77 |
| alternate by site (each site fixed) | 6.45 (+0.23) | 33.03 (+5.94) | 8.26 |
| pseudorandom | 11.82 (+5.60) | 33.69 (+6.60) | 8.42 |
| alternate by call | 12.29 (+6.08) | 34.00 (+6.92) | 8.50 |

Reading: at 1 thread a random branch costs 5.6 ticks (11.2 per miss if half miss). At 4 threads the per-thread
loss is 6.6 but only 1.65 core cycles per site: siblings fill most of the refill. At 4 threads a per-site-fixed
pattern costs as much as random. Two explanations fit and G07 cannot separate them (no miss counter, G06 not
run): sibling threads thrash a shared predictor, or taken branches cost about 3 core cycles at 4 threads
(alt-by-site adds half a taken `jz` per site; all threads see identical data, which argues against thrash).
Either way a non-constant branch loses about 6 per-thread ticks at 4 threads. At 64 B and 1 KiB spacing every
pattern costs 1.5-2.5 (1 thread) or 4-9 (4 threads) more than constant, including alt-by-site at 1 thread.

### 2. Break-even as a function of threads per core

Convert when the branchless sequence adds fewer per-thread ticks than the expected branch loss:
`dT_seq(T) < f * L(T)`, f = miss fraction relative to G07 pseudorandom (f = 1 at 50% miss).

| | 1 thread/core | 4 threads/core | Source |
|---|---|---|---|
| L, unpredictable edge | 5.6 | 6.6 | G07 random minus constant |
| L, predictable but not constant | 0.23 | 5.9 | G07 alt-by-site minus constant |
| cost c of one extra instruction | 1-2 ticks (issue interval 2 per bundle) | 0 (idle slots) to 2-4 (core saturated, 1 bundle/cycle) | `thread_issue_interval`, `core_bundle_rate` [V] |
| extra on a dependency chain | adds latency, can exceed c (slide: +4.1 for under one extra instruction) | mostly hidden by siblings (slide: +1.9) | knc-twin below |
| break-even extra instructions at f = 1 | 2.8-5.6 | 1.6-3.3 if issue-bound, more if latency-bound | |
| GCC absolute cap (orig. 2-3 insns + extra, x4) | about 20-34; today 24 is inside | about 16-24 if issue-bound | |
| predictable-edge cap | 0 (today 0) | same as unpredictable (today 0) | |

So the formula would be: unpredictable cap unchanged at 1 thread and equal or slightly lower at 4; predictable cap
0 at 1 thread and raised to the unpredictable value at 4. The only qualitative change G07 supports is the
4-thread predictable cap, and section 3 shows it flips nothing hot. The issue/latency split at 4 threads is
twin-predicted, not measured.

### 3. Corpus census (static, development units only)

Function rows whose conditional-jump or set/sbb counts change against the default (`--param=max-rtl-if-conversion-
{un,}predictable-cost`, `-mbranch-cost`; 5 is the option's maximum). Profile shares from `docs/research/m4-baseline.md`.

| Unit (hot functions, M4 PC share) | Unpredictable cap 32-64 | Predictable cap 24-32 | `-mbranch-cost=5` | Cap 0 |
|---|---|---|---|---|
| zlib (deflate_slow 34%, slide_hash 17%, inflate_fast 12%) | deflateBound, scan_tree, send_tree (cold) | none | cold setup functions; inflate_fast loop-exit `&&` combined (predictable) | deflate_slow, deflate_fast +1 jcc |
| SQLite (VdbeExec 29%, vdbeSorterCompareInt 6%) | 20-24 functions, 1-5 jcc each; VdbeExec 3 of 1138 (OP_Null `p1 ? :` per-instruction constant, savepoint path) | 5 cold functions | VdbeExec 14 of 1138, SorterCompareInt 1 | VdbeExec +7 |
| NPB-IS (rank 47%) | none | none | rank 1 (`&&` combine outside the bucket loop) | full_verify +1 |
| HPCG ref kernels | none | none | not run | none |
| MilkyWay nbody grav/tree/plain | nbGravMap 1: a context-flag constant select | none | not run | none |
| PolyBench, STREAM, NPB-CG/EP/MG, WRF | not compiled: FP/vector hot loops; FP selects have no branchless form at any cap (checked on a `x>0?x:0` kernel) | | | |

Upper bound of a threshold change: no flipped site is in a hot loop with data-dependent direction, so the
whole-program effect is below 0.5% on each unit (VdbeExec sites run at most once per opcode and are per-instruction
constant). Gate needs 5% on two units: not met.

### 4. Model: zlib slide_hash, the one hot data-dependent select

Region: `slide_hash` loops (17.36% of zlib PCs, serial, 1 thread). Work: one 16-bit entry. Today (all caps):
`movzwl; subq; xorl; cmpl; jb; movw; subl; cmpq; movw; jne`. Forced branchless (hand-written, no GCC sequence
exists): `movzwl; subq; subl; sbbl; notl; andl; cmpq; movw; jne`. knc-twin 0.4.0 `card-7120-measured`, L1, 256
entries, per-context buffers, `unvalidated_scenario_estimate` (not a validated shape); branch loss added from G07
because the twin hides the 4-thread refill.

| Variant | 1 thread (ticks/entry) | 4 threads (per thread) |
|---|---:|---:|
| branch, predicted (twin) | 13.86 | 24.06 |
| branch, at G07 random loss (f = 1) | 19.46 | 30.66 |
| sbb mask (twin) | 17.92 | 26.00 |
| break-even f | 0.73 (miss rate about 36%) | 0.29 (about 15%) |

For the M4 input (random data, `head`/`prev` entries above `wsize` with probability about 0.4-0.6) f is unknown,
at most 1. At 1 thread the mask wins at most 8% of the region, 0.17 x 0.08 = **1.4% of zlib**; it loses up to 29%
of the region if the data are predictable. The 4-thread column does not apply (zlib runs serial). One program,
below 5%, within the twin's 20% decision band, and it needs a new noce sequence rather than a threshold.
Better lever, for a vectorization ticket: the loop is a plain 16-bit map (unpack-load, 32-bit compare/mask,
pack-store).

### 5. Not proven

- Miss rates: no counter (G06). Whether the 4-thread alt-by-site loss is predictor sharing or taken-branch cost.
- WRF and PolyBench were not compiled for the census (argued from FP selects having no sequence).
- Nothing ran on the card; twin rows are estimates.
- Census compiler is the installed prefix; its exact revision is not recorded (same version string). The zlib
  census (all 8 variants) is identical with the slot 1 xgcc rebuilt at `knc` 04233740366; the other units were
  not rerun.

Process note: the first census pass also compiled held-out units (bzip2 sources, Q3 `md.cpp`, Q5 `smallpt.cpp`)
by mistake. Their outputs and the extracted bzip2 tree were deleted and are not used here; the lead should
record the exposure.

## Morning model (C10 and twin, before G07)

Engineer note. All numbers are predictions (knc-twin 0.4.0, `card-7120-measured`, unvalidated scenario
estimates, fixed L1, 256 iterations) combined with the measured C10 loss. Nothing here ran on the card.
Scratch: `.work/_state/s14-06/` (kernels `k2.c`, `k3.c`, runner `run_k.py`).

## What GCC does today

- KNC `branch_cost` is 3 ("retain generic", `i386-knc.cc`), `br_mispredict_scale` is COSTS_N_INSNS(2) = 8.
  `ix86_max_noce_ifcvt_seq_cost` returns `BRANCH_COST * scale`: 24 for an unpredictable edge, 0 for a
  predictable one (edge within 2% of 0 or 1). The cap is on the **absolute** cost of the branchless
  sequence, not on its extra cost over the branch.
- No CMOV: only arithmetic forms exist (setcc/sub/and mask, sbb). Probed with the slot-3 xgcc (tree at
  s12/S12-30, the ifcvt code is the same as `knc`), `-O2 -march=knc -mtune=knc -fno-tree-vectorize`:
  `s += c ? a : 0` converts (sequence cost 24); `s += c ? 7 : 100` stays a branch (cost between 28 and 32);
  `c ? a : b`, `max`, `s += c ? 3*x+1 : 0` stay branches at any cap (no sequence exists).
  An edge with `__builtin_expect_with_probability(c,1,0.995)` is predictable and keeps every branch;
  `0.5` and no hint behave the same (both unpredictable).

## Model (core cycles per iteration; at 4 threads per iteration of all four threads)

| Kernel, variant | 1 thread | 4 threads |
|---|---:|---:|
| cond_add, branchless (today) | 13.05 | 24.12 |
| cond_add, branch, predictable | 9.05 | 17.97 |
| cond_add, branch at the C10 pseudorandom loss | 14.10 | 28.71 |
| sel_const, branch (today), predictable | 10.12 | 20.11 |
| sel_const, branch at the C10 loss | 15.17 | 30.85 |
| sel_const, branchless (forced) | 12.04 | 20.11 |

The branch loss is the measured C10 delta (5.05 ticks at one thread; 10.74 per four-thread iteration, 2.7 per
branch per core), added to the twin's predictable figure, because the twin charges its mispredict penalty to one
context and hides it at 4 threads (+0.56 where C10 measured +10.74). Miss rate was not separated (S12-13), and
S12-12 G07 is a layout/footprint family, so no miss-rate data exists on this host.

Break-even, as a fraction f of the C10 loss: cond_add 0.79 (1 thread) and 0.57 (4 threads); sel_const 0.38 (1)
and 0.0 (4). Bounds: the branchless form adds issue slots, so it cannot beat the branch when the branch is
predictable (cond_add +44% at 1 thread, +34% at 4); at the C10 pattern it wins by 7% / 16% (cond_add) and
20% / 35% (sel_const).

## Reading

1. Today's cap is wrong in shape: it admits cond_add (extra cost 4.0 ticks, 24) and refuses sel_const (extra
   1.9 ticks, cost 28 to 32). Because sel_const is cheaper in cycles but dearer by instruction count, no
   single prior on predictability makes both choices right (cond_add needs f >= 0.79, sel_const f <= 0.38).
2. For an unpredictable edge (hint 0.5) the model says convert both, so a cap of about 32 to 40 would be
   right (extra cost under the 5 ticks of loss at one thread). That cap would also convert **unhinted** sel_const,
   which costs +19% at one thread if the data are in fact predictable (and nothing at 4 threads).
3. Unhinted code is the usual case and the compiler cannot tell predictable from random data without a
   profile; the predictable-side downside (+34 to +44% for cond_add today) is larger than the random-side gain
   (7 to 16%). That favours a **lower** unhinted cap with a higher cap only for edges the user hinted
   (`__builtin_expect_with_probability` near 0.5) or profile-measured. That is a policy decision, not a measurement.
4. Whole-program gain (the 5%-on-two-corpus-programs gate) is unknown: no profile says how many hot
   data-dependent selects milkyway-nbody or WRF have, so p is not established. Without it the gain is
   unproven, not zero.

## Proposed red T1 if the lead wants it (no test written yet)

Four kernels, asm structure only (count conditional jumps besides the back edge), `-O2 -march=knc -mtune=knc`:
two hinted 0.5 (`s += c ? 7 : 100`, 64-bit `c ? 9 : 40`) expected branchless: fail today, since the cap 24 refuses
them; two hinted 0.995 (`if (c) s += a[i]`, `c ? 7 : 100`) expected branch: pass today, kept as guards against
over-conversion. The green is a cap near 32 to 40 for unpredictable edges (`branch_cost` 4 or 5). Only the
unpredictable pair is red; no predictable kernel is wrong today. The card A/B would run the four kernels at
1 and 4 threads per core, judged by cycles.
