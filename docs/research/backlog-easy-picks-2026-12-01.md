# Backlog easy picks for S17 (2026-12-01)

Scope: open tickets in `sprint: backlog` or `sprint: research` (66 tickets on 2026-12-01; S15-S21 sprint
tickets and in-flight work excluded). Scored against the owner's 2026-12-01 priorities: autopar and
optimization across the H/S/N/C/G/B strata with N first, x64-tuned code, established techniques, exact by
default. Every pick must still pass the ADR-0024 entry gate before implementation; single-core picks count
against its 10-20% capacity. Held-out units stay out of every census and A/B.

Bottom line: there is one clearly easy and valuable pick (S15-119). There is one small autopar-reach change
(S14-52 rescoped). There are two small carve-outs (S16-46, S16-45) to take only if capacity allows. Nothing else
in the pool is easy.

## Ranked picks

### 1. S15-119: hoist the loop-invariant vector shift count (add to S17 now)

- **What it does.** In a vectorized `y[i] = x[i] >> s` (also `<<`, signed `>>`, and rotates), GCC-KNC now
  stores `s` to the stack and re-broadcasts it on every iteration. That is 2 of 7 loop instructions. The fix
  broadcasts it once, before the loop. Cause: veclower (`gcc/tree-vect-generic.cc` ~2283-2292) rewrites
  `v >> {s,..,s}` to `v >> s`, but KNC has only the vector-count shift optabs (S15-118).
- **Who benefits.** N, B and G strata (hashing, bit packing and unpacking, rotates, generated code). x64-tuned
  code: GNU vector-extension and SIMDe-style `_mm_srl_epi32` shifts (S20B). Bit-plane kernels. Reproduced on
  2026-11-27 and 2026-11-30 compilers. The control case `x[i] + s` already broadcasts once, outside the loop.
- **Size and category.** 40-100 lines: 10-20 middle-end lines (fix a), plus a ~30-line T1 asm scan. Fix (b),
  a KNC-only `vec_duplicate:V16SI` from a GPR insn_and_split, is the fallback at 20-60 lines.
  Category A (integer, bit-identical). No ABI change.
- **Risks.** Fix (a) touches a target-independent file. It must keep the uniform vector only when the
  scalar-count optab is missing and the vector-count optab exists, and x86 must stay unchanged (lead runs the
  x86 identity check). S20B's 128-bit IMCI lowering may touch `tree-vect-generic.cc`, so coordinate the merge.
  The gain is ~1.3x at most on L1-resident loops and nothing on memory-bound loops.
- **Update the ticket before starting.** Set `sprint: s17`. Add the gate line: a static census over the S16-126
  corpus counting vectorized loops with a variable shift count (gate: smaller improvement across a population).
  Name fix (a) as primary and fix (b) as the fallback. Add the four extra shapes to the T1 scan (`<<`, signed
  `>>`, vector-extension `v16 >> s`, rotate). Add an x86 identity check to acceptance. Note the S20B file
  overlap.

### 2. S14-52 (rescoped): unswitching at -O2 when autopar is requested

- **What it does.** Turns on `-funswitch-loops` at `-O2` when the user passes `-ftree-parallelize-loops`.
  The strata audit shows that unswitching is what lets parloops take a loop with a debug print under an
  invariant flag (N20). It also restores the outer loop of flattened `-O2` nests (N23) and solves C5's matrix
  wrapper under default aliasing. At `-O2` today, all three are refused.
- **Who benefits.** N first (N20, N23: `-O2` is most build systems' default), C (C5), G, x64-ported code
  built at `-O2`. It increases autopar reach, the owner's principal objective (ADR-0020).
- **Size and category.** ~30-80 lines of option logic, plus one test file. It is the "-O2 half" of audit order
  8 (marked Small). Category A (unswitching is exact). This is an upstream option enabled under an upstream
  option, so it fits ADR-0023.
- **Risks.** Code size and compile time grow in serial loops of the same TU. It may slow loops that parloops
  then refuses anyway. If placed in common option handling it changes x86 `-O2 -ftree-parallelize-loops`, so
  prefer the KNC option override. It also touches S16-68 (doing), so sequence it after S16-68 merges or give
  it to the same engineer. The Fortran SELECT/IF non-firing case at `-O3` (WRF) has an unknown cause. Leave it
  out of this ticket.
- **Update the ticket before starting.** Retitle it to the -O2 enabling half and move the WRF -O3 diagnosis
  to a note or a separate research row. Set `sprint: s17`, depth light/standard. Acceptance: red-then-green
  on the N20, N23 and C5 audit probes, and a reach count on the S16-126 corpus (loops newly parallelized, with
  exact output). Add a text-size and compile-time check on the corpus. Gate: removes an autopar refusal cause.

### 3. S16-46 carve-out: merge-masked integer conditional add/subtract (take if capacity allows)

- **What it does.** Adds V16SI `cond_add`/`cond_sub` optabs on top of a masked `vpaddd`/`vpsubd`. The
  existing match.pd folds can then turn `c += (a[i] < t)` and masked updates into one merge-masked
  instruction instead of `vpcmpd + vpblendmd + vpsubd`. sse.md's integer `cond_` is gated on AVX512F, and
  imci.md has only the FP form.
- **Who benefits.** N and B (conditional counts, threshold filters, masked updates). It also benefits the
  serial part of loops that S16-123's histogram and count reductions parallelize.
- **Size and category.** 60-120 lines plus one T1 asm test. Category A (integer).
- **Risks.** Only the integer carve-out is easy. The kortest empty-mask guard and FP masked forms (flag
  behaviour, S14-01) stay out. Gains are U-slot savings in cache (HYPOTHESIS) and fade when the loop is
  bandwidth-bound. Single-core capacity applies.
- **Update the ticket before starting.** Split the carve-out into its own ticket and leave S16-46 in research.
  Add a census of vectorized conditional-count loops on the S16-126 corpus, and acceptance asm for
  `count_al`.

### 4. S16-45 carve-out: drop duplicate same-address prefetch hints (take if capacity allows)

- **What it does.** (a) When the near and far prefetch distances coincide (the S15-73 wide-step path in
  `tree-ssa-loop-prefetch.cc` ~3774), emit one hint, not `vprefetch1` + `vprefetch0` to the same address.
  ~10 lines; it still reproduces on f2d with the 2026-11-30 cc1. (b) Optionally, emit `vprefetche0`/`e1` for
  stores. That is the vendor practice in knc-microarch.md, but store hints have never been measured on the card.
- **Who benefits.** N and S streaming and wide-step loops, including parallelized loops built with
  `-fprefetch-loop-arrays`.
- **Size and category.** 40-80 lines for (a)+(b) plus 1-2 asm tests. Category A (hints only, results
  unchanged).
- **Risks.** (b) needs a card A/B (L1/L2/memory sizes, 1 and 4 threads per core), and prefetch policy changes
  regressed before (S15-73). Part (c), one hint per line, overlaps S16-48 and stays out. The evidence is static
  counts only.
- **Update the ticket before starting.** Limit it to (a), with (b) behind its own card A/B. Remove (c). State the
  share: how many hot corpus loops hit the near==far path. S16-62 depends on it, so record that.

### Considered and not picked

- **S16-03 (cmp/jcc adjacency):** not easy in practice. The hook cannot force the cmp to start its issue
  group, and the probe found pairs already adjacent in 5 of 6 cases. zlib regression risk; B stratum only.
  It needs a profile-weighted census first.
- **S16-16:** the small KNC tweak (drop the o3vals inline params under `-fprofile-use`) is easy, but it pays
  only for PGO users. Low value for N.
- **S15-53, S15-95, S15-45, S16-04, S16-47, S16-50, S16-57/58/60/62, S17-03/04:** medium or hard, or diagnosis
  and measurement first. None is a small self-contained implementation.

## Close as obsolete or duplicate

| Ticket | Reason |
|---|---|
| S16-10 | Duplicate of S16-123 (in S17): integer histogram reductions with bounded private bins. |
| S16-23 | Delivered: S16-107 (`GOMP_knc_sweep` runtime) and S16-108 (GCC recognizes CSR Gauss-Seidel sweeps), both done; audit row 41 marks SYMGS SUPPORTED. |
| S14-05 | Superseded by the 2026-12-01 strata audit's paired N/C/G probes with oracles and by S16-126's corpus reach harness. |
| S14-24 | Obsolete: Codex engineers now start through the lead's elevated-sandbox launcher, and the lead commits by hand. Eight sessions, open findings. |
| S14-22 | Moot: short card windows avoid the bug, and knc-boinc books its own windows. Reopen if the queue bug bites again. |
| S16-35 | Superseded: S16-102 calibrated and chose threads per core on the card; S16-61 covers 1-4 context rates. Record the screening numbers in `knc-machine.yaml` and close. |
| S16-19 | Fold into S17-05 (second sibling only where a crossover justifies it). Whole-card x87 rows lost at 2 threads per core. |
| S16-28 | Fails its own pre-registered kill test: no corpus program spends 3% or more of a run of 1 s or longer in a scanner. |

Also worth an owner look (not clear-cut): S15-43 (largely obsolete under ADR-0023's experimental-only
`-mphinix`), and S15-115/S16-31 (runtime JIT, outside static compilation and the "established techniques"
priority).
