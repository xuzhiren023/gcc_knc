# S15-22: recent compiler-optimization research (2023-2026) that fits KNC

Engineer survey, 2026-11-19. Sources were public abstracts, program pages and project docs, read online. Every paper
line below is a paraphrase. Nothing here was measured. Every estimate is a model-first sanity figure built from
`docs/research/knc-machine.yaml` and earlier project records.

## Conclusion

Most of the 2023-2026 compiler literature targets out-of-order x86/AArch64 cores, GPUs, ML compilers or LLVM-only
infrastructure. Little of it moves GCC-KNC. Three ideas are new for this project and fit the core well enough to ticket:

1. **Merge consecutive OpenMP parallel regions** in the compiler. LLVM's OpenMPOpt has this pass and GCC has none. It
   matters more on KNC than elsewhere because an empty fork still costs 146 us at 240 threads after S15-17, against
   about 12 us for a barrier.
2. **Vectorize exact integer linear recurrences** (linear congruential generators and integer prefix sums) by
   parallel prefix or jump-ahead. This was S12-19's top missed-loop group (NPB-EP `randi8`, 13.5 estimated CPU
   seconds) and has never been ticketed. Neither GCC nor LLVM does it automatically.
3. **Measure how much alias precision is worth on an in-order core** before anyone spends effort on it. PLDI 2025 and
   CC 2026 found that it barely matters on SPEC with LLVM. An in-order core cannot reorder loads past stores in
   hardware, so the answer may differ here, and one cheap experiment settles it.

A knc-twin concept check backs each of the three (reduced hand-written kernels on the 7120 profile, all
`unvalidated_scenario_estimate`). Merging two regions cuts a stub-dominated step from 178 to 97 cycles per element of
work when each loop has 1,024 doubles per thread. The jump-ahead LCG runs at 1.50 cycles per state against 16.0 for
the scalar loop at one thread, and 0.57 against 5.50 at four, bit-exact. Hoisting loads above a store once alias is
proven takes an unrolled axpy from 1.63 to 0.94 cycles per element at one thread, and from 0.47 to 0.38 at four.

Five more ideas survive at low value. Four others are useful only as inputs to tickets that already exist (S15-10,
S15-15, S15-21, S12-20). Everything else was dropped for the reasons in the last table. Two kinds of idea did not
survive at all. No 2023-2026 paper adds a floating-point rewrite that keeps exact results beyond what GCC 16 already
does. No recent in-order scheduling or register-allocation work beats the project's own negative results (S14-03,
S15-04).

## Method and filter

- **Searched:** program pages of CGO 2024/2025/2026, CC 2024/2025/2026 and PLDI 2024/2025; OOPSLA 2024 items; arXiv
  cs.PL/cs.PF/cs.DC topic searches; the LLVM Developers' Meeting 2025 program; LLVM OpenMP docs and 2026
  openmp-commits; topic searches for the Cauldron vectorizer talks and the IPDPS/IWOMP OpenMP runtime work. The
  `gcc.gnu.org/wiki` Cauldron pages refused automated access and were not retried.
- **Topics covered:** vectorization (VPlan, early exit, SLP, control flow, gather/scatter cost), learned and
  analytical cost models, MLGO, scheduling and pairing, register allocation, software prefetch and data layout,
  superoptimization and equality saturation, loop nests (polyhedral, unroll-and-jam), OpenMP runtime, and
  floating-point exactness.
- **Dropped:** anything that needs out-of-order hardware, AVX-512 features KNC lacks (CD, VL, BW, 64-bit lane
  multiply), a GPU, LBR/branch-trace profiling (not available on the card, S9-19), or fast-math permission, and
  anything a current ticket already covers.
- **KNC limits used** (machine file keys): `thread_issue_interval` 2 cycles, `core_bundle_rate` 1,
  `vector_arithmetic_latency` 4, `vector_long_latency` permute 6, `scalar_add_dependency` 2.08 ticks at 1 thread,
  `x87_dependency` add 3.02 and divide 39.25 ticks, and four contexts per core. Project records used: S15-17
  (fork/barrier at 240), S12-19 (missed-loop groups), S9-20 (scheduling effect), S8-09 (alias versioning), S15-04
  (x87 limits).
- **GCC check:** only one claim was probed, region merging. Host GCC 14.4 at `-O3 -fopenmp` on two adjacent
  `parallel for` loops emits two `GOMP_parallel` calls. GCC 16's KNC compiler was not run (no GCC slot in this
  ticket), so D1 repeats the probe there.

## Ranked survivors

| Rank | Idea | Paper | Venue, year | Link | What it does | KNC fit | GCC 16 | Existing tickets | Gain class | Model-first estimate |
|---|---|---|---|---|---|---|---|---|---|---|
| 1 | Merge consecutive OpenMP parallel regions | OpenMPOpt parallel region merging (remark OMP150); origin in the FAROS work, IWOMP 2020 | LLVM OpenMP docs, current 2025-26 | https://openmp.llvm.org/remarks/OMP150.html | Fuses adjacent parallel regions into one team, putting a barrier and a single-thread guard around the sequential code between them | yes: one fork at 240 threads costs 146 us after S15-17 against about 12 us for a barrier, and every fork is paid on an in-order core with no overlap | no (host GCC 14.4: two adjacent regions give two GOMP_parallel calls; GCC 16 to recheck) | S15-17, S15-20, S15-21 are runtime-side; none touches the compiler | medium | Saves about 146-12 = 134 us per merged pair at 240 threads. MilkyWay has 9 regions per 60 ms step, so at most 1.8% if all merged. NPB-MG fork share after S15-17 is about 15% of npb_time (170 regions x 146 us of about 0.17 s, derived from S15-17 A/B), but the mergeable fraction is unknown |
| 2 | Exact integer linear recurrences (LCG, prefix sum) by jump-ahead or parallel prefix | Compiling Recurrences over Dense and Sparse Arrays; Parallel Prefix Sum with SIMD | arXiv 2023 (both) | https://arxiv.org/abs/2309.04660 and https://arxiv.org/abs/2312.14874 | First compiles recurrence equations to loops; second compares horizontal, vertical and tree SIMD prefix sums with cache-sized partitioning | yes for integers: modular arithmetic is exact, so lanes can start from jumped states; IMCI has 32-bit multiplies, carries (S4-04) and lane permutes. FP scans need reassociation and are dropped | partial (only explicit omp scan in simd loops; no automatic recurrence vectorization) | none: S12-19 candidate 1, never ticketed | medium | NPB-EP randi8: 864 samples, 13.5 est. CPU s (S12-19). Scalar recurrence is bound by the 64-bit imul chain, about 11+ cycles per element at 1 thread (imul latency unknown in machine file). Vector jump-ahead: about 10 ops per 8 states, about 2.5 cycles per element at 1 thread, so 2-5x on the loop. Program share p unknown |
| 3 | Alias-precision sensitivity on an in-order core | Relaxing Alias Analysis: Exploring the Unexplored Space; HORIZON: Estimating Alias Analysis Precision Bounds | PLDI 2025; CC 2026 | https://pldi25.sigplan.org/details/pldi-2025-papers/9/Relaxing-Alias-Analysis-Exploring-the-Unexplored-Space and https://researchr.org/publication/ChitreKP26 | First removes alias information from LLVM and finds little effect on SPEC CPU 2017; second bounds what more precision could buy | partial: the studies used LLVM with out-of-order hosts; on KNC only the compiler can move a load above a store, so alias facts may matter more for scheduling and vector versioning | yes (TBAA, tree PTA, optional IPA PTA); the question is value | none (S14-07 LTO is related) | enabler | Bounded by what alias facts feed: S9-20 measured scheduling at 1 thread per core worth 4-12% on vector kernels and within 1% at 4; S8-09 runtime alias versioning moved corpus vectorized loops 17 to 64 together with the cost model. Expect 0-5% per program; a census decides |
| 4 | Guarded-batch (control-flow) vectorization | Retrofitting Control Flow Graphs in LLVM IR for Auto Vectorization | arXiv 2025 | https://arxiv.org/abs/2510.04890 | Adds structured-CFG and dependence IR layers so more grouped instructions vectorize; reports up to 53% over LLVM and 58% over GCC | partial: KNC masks make predicated lanes free, but S12-19's only hot case had 7 samples | partial (if-conversion with masked loads/stores; refuses loops with calls on side paths) | S12-19 candidate 3, never ticketed | small | NPB-MG mg.f90:1145-1160, 7 samples / 2.45 est. CPU s, weak evidence. Scalar test costs about 5 extra ticks per branch at 1 thread (c10_branch_pattern_delta); a no-hit 16-lane batch takes 2-4 vector ops. Loop up to about 10x if almost no lane hits, program share unknown |
| 5 | Run-time invariant function specialization | RIFS: Run-time Invariant Function Specialization | CC 2026 | https://conf.researchr.org/details/CC-2026/calls/7/RIFS-Run-time-Invariant-Function-Specialization | Profiles argument values that stay fixed at a call site and clones the callee for them; 5.3% over LLVM -O3+PGO | partial: constant strides or trip counts remove versioning checks and scalar tails, which an in-order core pays for in full | partial (IPA-CP clones on proven constants; value profiling only for division, modulo and indirect calls) | S14-07 (LTO/IPA), S11-17 (PGO) | small | KNC whole-program PGO gave 0.7-0.9% (S11-17), so expect 1-2% at most |
| 6 | Superoptimizer-mined peepholes for scalar integer code | Minotaur: A SIMD-Oriented Synthesizing Superoptimizer; Hydra: Generalizing Peephole Optimizations with Program Synthesis | OOPSLA 2024 (both) | https://arxiv.org/abs/2306.00229 and https://2024.splashcon.org/details/splash-2024-oopsla/27/Hydra-Generalizing-Peephole-Optimizations-with-Program-Synthesis | Synthesize and verify rewrites missed by LLVM; Minotaur gave 1.5% mean on SPEC CPU 2017 | partial: integer programs gain only 5-15% at M4 (zlib 1.06x, SQLite 1.05x), but the tools are LLVM-IR based and need porting to match.pd by hand | partial (match.pd has many; none mined for k1om) | none | small | Minotaur 1.5% mean on x86; expect at most 1-2% on zlib/bzip2/SQLite |
| 7 | Scalar interpolation in integer vector loops | Scalar Interpolation: A Better Balance Between Vector and Scalar Execution for SuperScalar Architectures | CGO 2025 | https://2025.cgo.org/details/cgo-2025-papers/37/Scalar-Interpolation-A-Better-Balance-Between-Vector-and-Scalar-Execution-for-SuperS | Runs one extra loop iteration with scalar instructions alongside each vector iteration to use idle scalar units | partial: only integer loops (KNC scalar FP is x87), and only if the scalar ops pair in the V pipe beside U-pipe vector ops (pairing by encoding still unmeasured, S15-03 E02) | no | none (S15-03 E02 probe) | small | At most 1 extra element per 16 per bundle, so at most 6% on issue-bound integer vector loops; few such loops are hot in the corpus |
| 8 | Loop-nest normalization before scheduling (maximal fission, stride minimization) | A Priori Loop Nest Normalization: Automatic Loop Scheduling in Complex Applications | CGO 2025 | https://arxiv.org/abs/2412.20179 | Canonicalizes nests so one recipe applies, giving 10% on ECMWF CLOUDSC over tuned Fortran | partial: CLOUDSC resembles WRF microphysics, but on KNC the gain must come through vectorization of the normalized nests | partial (loop distribution and interchange exist, -O3 only) | S15-10, S15-15 | small | WRF mp_thompson share 5.81% (S15-10 profile); even at 2x on it, at most 3% of WRF. Input to S15-10, no new ticket |
| 9 | Unroll-and-jam factor from an analytical register/stream model | Multi-Strided Access Patterns to Boost Hardware Prefetching; Register Blocking: A Source-to-Source Analytical Modelling Approach | arXiv 2024; ACM TECS 2025 | https://arxiv.org/abs/2412.16001 and https://researchportal.plymouth.ac.uk/en/publications/register-blocking-a-source-to-source-analytical-modelling-approac/ | First interleaves several strided streams per loop to raise memory concurrency; second derives blocking factors and loop order analytically | partial: KNC has 32 zmm registers and 8 outstanding L1 misses per core (r08_l1_misses); software prefetch already covers streams | partial (unroll-and-jam pass, -O3, no KNC model) | S15-10 | small | Bounded by the measured triad bandwidth of 168 GB/s (stream_sweep2_bandwidth) on memory-bound nests. Input to S15-10 factor choice |
| 10 | Distributed fork/join barrier for large teams | LLVM openmp: distributed fork/join barrier by default for teams above 32 threads; GNU OpenMP distributed tree barrier and lock-less load balancing | LLVM openmp-commits 2026; IPDPS 2025 | https://lists.llvm.org/pipermail/openmp-commits/2026-May/034075.html and https://datasys.cs.iit.edu/publications/2025_IPDPS-gnu-xtask-paper.pdf | Replace one central barrier with per-group flags so large sleeping teams wake and synchronize faster | yes: 240 threads, wake after the spin timeout cost 4.1 ms (S15-17) | no (libgomp flat barrier; S9-09 grouped barrier was slower) | S15-21 (tree wake), S9-09 | small | Barrier is already about 12 us at 240; the gain is in the wake after an idle gap (4.08 ms vs 0.31 ms active, S15-17). Input to S15-21 |
| 11 | Correctly rounded float functions | Fast Polynomial Evaluation for Correctly Rounded Elementary Functions using the RLIBM Approach; RLIBM rounding-mode-independent libraries | CGO 2023; PLDI 2025 | https://people.cs.rutgers.edu/~sn349/rlibm/ | Generate polynomials over rounding intervals so float results are correctly rounded, with Estrin and FMA kept safe | partial: libknc_vmath float members already run a double kernel and round once (vmath_v1b.h), so the gain is a provable contract, not speed | no (glibc gains CORE-MATH float functions; libknc_vmath is ours) | S12-20 (vmath contract) | enabler | No speed change expected; RLIBM also evaluates in double. Input to S12-20 only |

## Ticket drafts

The lead turns these into tickets. Ids, lanes and deps are left for the lead. The owner's 08:00 EST note puts them in
sprint s15 as ready tickets.

Each draft carries a knc-twin concept check. The kernels are hand-written GAS that keep only the mechanism.
`docs/research/s15-22-twin-checks.py` regenerates every kernel, input and host-computed expected output and runs the
twin (knc-twin 0.4.0, profile `card-7120-measured`, L1-resident fixed-level scenario, all branches predicted, no code
layout). Every number is an `unvalidated_scenario_estimate`: none of these shapes is a validated twin shape, and D1
uses costed stubs. They are predictions, never measurements, and they come before any card run. Each draft also
names the knc-optimize skill rule it relies on (`skills/knc-optimize/references/practices.md`) with that rule's
sources and local verdict.

### Draft D1 (rank 1)

```yaml
title: Consecutive OpenMP parallel regions merged into one team on KNC (fork 146 us vs barrier 12 us at 240 threads), census and model first
state: ready
depth: deep
type: code
sprint: s15
gcc: yes
new_test_files: 2
```

**Why.** After S15-17, an empty parallel region at 240 threads costs 146 us and a barrier about 12 us (S15-17 A/B,
S13-16). An in-order core overlaps none of the fork. LLVM's OpenMPOpt merges adjacent regions (remark OMP150) and
puts a barrier and a single-thread guard around the sequential code between them. GCC has no such pass: host GCC 14.4
emits two `GOMP_parallel` calls for two adjacent `parallel for` loops. Programmers and translators (Fortran
`!$omp parallel do` in sequence, WRF tile loops) often write regions back to back.

**Do.** (1) Repeat the two-region probe on the KNC compiler at -O2 and -O3, C and Fortran. (2) Census of the OpenMP
corpus units (NPB-MG, NPB-CG, MilkyWay, WRF, knc-boinc, HPCG): for each hot function, count parallel regions per call
or step that are adjacent in one function after -O2 inlining, record the sequential code between them, and check that
clauses match (num_threads, if, proc_bind). (3) Model. (4) Only if the gate passes: a GIMPLE pass before OpenMP
expansion merges regions with identical team clauses. It wraps the code between them in `GOMP_single`-style guards
with a barrier, keeps data-sharing semantics (values the sequential code writes become shared; firstprivate values
are captured at the original point) and refuses on threadprivate/copyin, an `omp_get_*` call in the gap, or
non-identical clauses. Shared, target-independent change, so x86 output must change only where it merges (the lead
decides whether x86 gets it too, ADR-0006). (5) Card A/B on the programs named in the census.

**Concept check (knc-twin).** Kernels `d1_two_regions` and `d1_merged`, one context standing for one of the 240
threads. A step has two vector-add loops of 1,024 doubles per thread. In the before kernel each loop is its own region,
a costed `GOMP_parallel` stub of 180,748 cycles (146 us x 1.238 GHz, S15-17 A/B). In the after kernel there is one
region stub with a `GOMP_barrier` stub of 14,856 cycles (12 us) between the loops. Before: 178.1 cycles per element.
After: 97.1. The stubs make up 98-99% of both, and the loops alone take about 1.6 cycles per element. Class:
`unvalidated_scenario_estimate` (stub costs carried over from measurements, not simulated). This only confirms the
arithmetic of the mechanism. Merging pays when each region's per-thread work is small next to 146 us, and does
nothing once a region's work runs to milliseconds, so the census must record per-thread work per region.

**KNC rule (knc-optimize).** Practice P2, "Enlarge useful parallel regions and remove only redundant barriers" (R08
slides 17-18; R18 pp.59-61; R20 pp.3-6; R23 p.33), local verdict untested. The fork and barrier costs come from S15-17
on the production 7120. `openmp_barrier_cost` in knc-machine.yaml is still unknown, so the ticket should propose the
S15-17 value as its first measured row.

**Model-first gate.** The Model table gives, per program at 240 threads, mergeable pairs per step times (T_fork -
T_barrier) over measured step time, with T_fork 146 us and T_barrier 12 us from S15-17 (or their remeasure). Stop
after the census if no two programs reach a modeled 3% of OpenMP run time. Write the prediction before the card A/B.
Reject the mechanism if the merged build's per-step time falls by less than half the modeled saving.

**Acceptance.** Merge-positive and merge-refused T1 tests: adjacent regions merge, and regions with different
clauses, a threadprivate, or an omp_get_num_threads call in the gap stay separate. A T3 card test shows the merged
program's results are bit-identical, including with sequential code in the gap. Card A/B meets 3% on two OpenMP
programs, or the census and model are recorded as a no-go.

### Draft D2 (rank 2)

```yaml
title: Exact integer linear recurrences (LCG state updates, integer prefix sums) vectorized by jump-ahead or parallel prefix on KNC, census and model first (S12-19 candidate 1)
state: ready
depth: deep
type: code
sprint: s15
gcc: yes
new_test_files: 2
```

**Why.** S12-19's largest missed-loop group was NPB-EP `randi8.f90:59-62` (serial and OpenMP; also NPB-MG): 864
samples and 13.5 estimated CPU seconds of the 26.6 in its three candidates. The loop is a masked 64-bit
multiplicative recurrence. Integer prefix sums (bucket offsets in NPB-IS, cumulative counts in bzip2) have the same
form with multiplier 1. Modular integer arithmetic is exact, so lane j can start from state x_(i+j) computed by
multiplying by a^j (affine recurrences compose). Results stay bit-identical. The 2023 recurrence-compilation and
SIMD prefix-sum papers (survey row 2) give the evaluation schemes. GCC and LLVM vectorize only first-order
recurrences that shift values, and GCC also handles explicit `omp scan`.

**Do.** (1) Fresh profile at the M5 configuration: the recurrence loops' share p in NPB-EP, NPB-MG, NPB-IS and bzip2,
plus any other corpus loop the vectorizer refuses with a recurrence or unsupported-use reason. (2) Model scalar and
vector forms on knc-twin. Scalar: imul latency from S12-21's characterization, at 1 and 4 threads per core. Vector:
low 64-bit product from 32-bit pieces (vpmulld, vpmulhud, shifts, carry add), mask, and the integer-to-double
conversion EP applies afterwards. (3) Only if the gate passes: recognize `x = (a*x + c) & mask` and `s += v[i]`
integer recurrences with loop-invariant a, c and mask in the vectorizer. Use unsigned wrapping semantics (equal to the
masked result because the mask is below 2^64), a vector of jumped multipliers computed in the preheader, a lane
shift-and-add tree for prefix sums (valignd or vpermd, from the ISA manual), the final state extracted for the
epilogue, and a scalar path for tails. Never for floating point.

**Concept check (knc-twin).** Kernels `d2_lcg46_scalar` (the randi8 form: `imul`, `and` with 2^46-1, 64-bit store)
and `d2_lcg46_vec16`. The vector kernel keeps 16 states as two 32-bit limbs and advances each lane by a^16 mod 2^46
using `vpmulld` x3, `vpmulhud`, `vpaddd` x2 and `vpandd`, with no carry instruction, because the high product
supplies the carry. Both use 256 states with NPB's multiplier 5^13 and host-computed expected states, and the twin
reports both bit-exact. Scalar: 16.0 cycles per state at one context (bound by the imul chain, imul latency 10,
documented) and 5.50 per state of core time at four. Vector: 1.50 at one context and 0.57 at four (issue bound).
That is about 10x on the recurrence itself. Class: `unvalidated_scenario_estimate` (no validated shape, L1 asserted).
Not modeled: EP's conversion of each state to double, and the int64 interleave if the program keeps the state array
in 64-bit layout. Both add vector work and belong in the ticket's model.

**KNC rule (knc-optimize).** Practice V10, "Interleave independent recurrences when legal" (R01 pp.19,23-24; R02
pp.165-166; R07 pp.139-140), local verdict untested at low density. Jump-ahead makes the 16 lane chains independent
without reordering any one chain. Practice V8, "Keep loop-carried state in registers" (confirmed locally, C9), also
applies: the vector form keeps the state in zmm registers across iterations.

**Model-first gate.** Recurrence loops must cover p of at least 10% in one program and at least 3% in a second,
different program, so the change is not tuned to one benchmark. The modeled loop speedup s must be at least 1.5x at
the density each program runs. The Amdahl cap 1/(1-p+p/s) is written with the prediction before any card run. Stop
after the census otherwise.

**Acceptance.** Exactness tests over seeds, multipliers, masks, lengths 0-70 and every tail, comparing output
sequence and final state with the scalar loop. A legality twin (non-invariant multiplier, or float sum) must stay
scalar. A T1 scan finds vector multiplies in the recurrence loop, and a T3 card run is bit-identical. Card A/B
matches the prediction within its range, or a recorded no-go.

### Draft D3 (rank 3)

```yaml
title: How much alias precision is worth on KNC's in-order core - relaxed and tightened alias analysis compared on the corpus, census first (PLDI 2025, CC 2026)
state: ready
depth: standard
type: research
sprint: s15
gcc: no
new_test_files: 1
```

**Why.** Two recent studies (survey row 3) removed or bounded alias information in LLVM and found little performance
effect on SPEC CPU 2017. Their hosts reorder loads past stores in hardware. KNC does not, so a load the compiler
cannot hoist above a possibly aliasing store waits for it. Alias facts also decide KNC's runtime-checked vector
versions (S8-09). Nobody knows whether alias work pays here. The answer decides whether later tickets (restrict
propagation through LTO, cheaper alias checks) are worth writing.

**Do.** Use dev units only: PolyBench dev set, NPB-CG/MG, HPCG, zlib, SQLite, MilkyWay, with no held-out unit.
(1) Compile-only census at -O2 in three arms: default; relaxed (`-fno-strict-aliasing -fno-tree-pta`); tightened
(`-fipa-pta`, plus LTO where S14-07 has landed). Per hot loop from existing profiles, record vectorized or not,
runtime alias checks, and changed instruction order in the scheduled loop body. (2) Use knc-twin on each hot loop
whose code differs between arms, at 1 and 4 threads per core. (3) Only if the gate passes: the lead runs a paired
card A/B on the two or three programs with the largest modeled difference.

**Concept check (knc-twin).** Kernels `d3_axpy_mayalias` and `d3_axpy_noalias`: `y[i] += a*x[i]` on doubles,
unrolled by two, with the x load folded into the FMA as GCC-KNC emits it (S8-06). Before: the second half's loads
wait behind the first half's store, the order a scheduler must keep when x and y may alias. After: both y loads and
both FMAs issue ahead of the stores, legal only with an alias proof. Results are bit-exact with host-computed
outputs. 1.63 against 0.94 cycles per element at one context. The before kernel is bound by the FMA-to-store
dependency and shows a store interlock. At four contexts, 0.47 against 0.38. Class: `unvalidated_scenario_estimate`.
This is a best case, a short dependent body with nothing else to fill the gap. S9-20 measured the whole scheduler's
effect at 4-12% on vector kernels at one thread, so whole loops will gain far less than this kernel's 1.7x.

**KNC rule (knc-optimize).** Practice V2, "Express proven non-aliasing" (R02 p.162; R08 slide 12; R19 pp.303-305),
local verdict untested: no isolated local measurement of what an alias contract buys. In-order issue (machine file
`thread_issue_interval` 2, `core_bundle_rate` 1) is why the order the compiler leaves is the order that runs.

**Model-first gate.** Model table: for each changed hot loop, twin cycles per arm times the loop's profile share. If
no program's modeled difference between default and either arm reaches 2%, stop. Record "alias precision is not a
KNC lever at -O2" with the census as evidence. Otherwise write the predicted per-program difference before the card
run, and reject the hypothesis if the measured difference is under half of it.

**Acceptance.** `docs/research/` note with the census table (unit, loop, share, per-arm vectorized/checks/order
change, twin cycles), the decision, and, if run, card results against the prediction. One host test checks that
every hot-loop row has all three arms. No GCC change.

## Dropped

| Idea | Source | Why dropped |
|---|---|---|
| ML-guided inlining and eviction (MLGO), RL register allocation | LLVM MLGO docs; RL4ReAl, CC 2023 | LLVM-only hooks and a training corpus; reported gains up to about 1.5%; x87 stack allocation is outside their model |
| Learned basic-block cost models | Context-aware BB timing with transformers, CC 2024; data-efficient performance modeling, CC 2025 | knc-twin already predicts our compiled loops at 3.1% median error; a learned model needs card traces we do not have at scale |
| Equality saturation for instruction selection | DialEgg, CGO 2025; Slotted E-Graphs, PLDI 2025; Parallel and Customizable Equality Saturation, CC 2026 | No path into GCC's RTL selection; IMCI folding (broadcast, memory operands) already done in S8-06 |
| Profile-guided runtime prefetch | RPG2, ASPLOS 2024 | Needs BOLT and x86 hardware profiling; the card has no LBR (S9-19); deeper static prefetch already measured flat (S11-06) |
| Indirect software prefetch | Ainsworth and Jones, CGO 2017 and TOCS 2019 (2.7x on in-order Xeon Phi) | Older than the window and already implemented as S12-30 |
| Fusion-aware scheduling | Compiler-Assisted Instruction Fusion, CGO 2026 | KNC has no instruction fusion; the nearest analogue, U/V pairing, was a no-go in S14-03 |
| Early CFG flattening | If-Convert as Early as You Must, CC 2024 | Branch-evasive targets; S14-06 found no branch-cost or if-conversion cap that changes a KNC hot loop |
| Early-exit loops with stores, check-first | LLVM early-exit vectorization RFCs, 2024-2025 | GCC 16 already vectorizes early breaks at -O3; S15-09 measures it |
| Strided-access vectorization cost | LLVM Dev Meeting 2025 stride-access talk | Covered by S15-13 |
| Optimal stack-machine code | SuperStack, PLDI 2024 | The x87 analogue is fxch removal; S15-04 counted 6 fxch in 112 x87 ops on the hottest loop, and stack depth 8 is an ISA limit |
| Spill-free live-range reduction | Affine live-range reduction, CGO 2026 | Built for dataflow accelerators; S15-04 showed x87 spills come from an 8-deep stack, not from code order |
| Exact combinatorial scheduling | Instruction Scheduling for the GPU on the GPU, CGO 2024 | GPU occupancy model; KNC's scheduler refresh (S14-03) gained nothing |
| Annotation-guided AoS to SoA | Semi-manual AoS-to-SoA with data views, PPAM 2024 and arXiv 2025 | Needs C++ source annotations; AoS to SoA is parked with reasons (knc-optimization-gaps.md section 3) |
| LLM-driven vectorization and optimization | LLM-Vectorizer, CGO 2025; LLM Compiler, CC 2025 | Not a compiler pass; outputs need per-program verification |
| Numerical rewriting for accuracy and speed | Thinking Fast and Correct, CGO 2026 | Changes results; needs explicit fast-math-like permission |
| Dynamic-programming kernel vectorization | Vectron, CGO 2025 | Python/Codon domain-specific kernels |
| Post-increment addressing, code-size outlining | Postiz, CGO 2025; post-link outlining, CC 2025 | KNC has no post-increment addressing; code size is not a corpus limit |
| Context-sensitive sampling PGO | CSSPGO, CGO 2024 | Context profiles need branch-stack sampling, absent on the card; instrumented PGO already works (S11-17) |
| Faster polynomial evaluation (Estrin, FMA) for vmath | RLIBM, CGO 2023 | The Arm-derived double kernels already evaluate in a parallel form (e_log.c); kept only as row 11's contract input |

## Older idea worth a note (outside the window)

Division by a loop-invariant divisor while keeping correct rounding: take q = a*RN(1/b), then one FMA remainder and
one FMA correction. This is Brisebarre, Muller and Raina, IEEE Transactions on Computers 2004. It has a compile-time
test that decides which constant divisors are safe. No 2023-2026 paper extends it, so it is not ranked. It fits
vector code only, because KNC's x87 has no FMA. With an invariant b, GCC's RTL loop-invariant motion should already
hoist the reciprocal half of the S5-10/S10-09 expansion. That leaves about 17 instructions per vector against about 3
plus range checks. It matches BACKLOG E4-03, which the lead could ticket on a census of vector loops that divide by
an invariant.

## Limits

- Abstracts and program pages only. No full paper was read, so a paper's caveats or hardware details may be missing.
- Gain classes and estimates are sanity bounds from the machine file and project records. None is a measurement, and
  program shares marked unknown need the profiles the drafts ask for.
- GCC 16 status is from the project records and one host GCC 14.4 probe, not from the KNC compiler.
- Cauldron 2023-2025 talk pages could not be read (automated access refused), so GCC-side talks are covered only
  through search results (the all-SLP vectorizer work, which GCC 16 already contains).
