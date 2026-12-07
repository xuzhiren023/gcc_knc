# "Scalar Escape" - future single-core research proposal (GPT 6.2 consultant), forwarded by the owner 2026-11-29

Owner: "i was asking gpt6.2 consultant what can we do to improve single core performance in future and I get a list
of this. Please review it with Fable 5.2 agent with max think depth to discuss how we can integrate it in project
sprint line properly."

Recorded as received, condensed. Input for review, not an adopted decision. External references are the
consultant's; they are not verified here and fall under ADR-0013 for any vendor material.

---

**Thesis.** Change future single-core research from "make scalar execution faster" to "escape scalar execution
wherever profitable". KNC pairs a strong 512-bit VPU with a weak in-order scalar core. The objective is maximum useful
VPU execution, not vectorization percentage: one-lane vector code, needless permutes or costly gathers can be slower
than scalar.

1. **The VPU as an alternative scalar FP engine.** ICC on KNC generated masked vector arithmetic for scalar code
   (Rahman 2013) but found per-value broadcast/store round trips inefficient. Proposal: keep scalar values resident in
   vector registers, run dependent arithmetic as masked IMCI, store only required results, so a value can later join
   a wider pack. Restrictions: integer and mask ops are 1-cycle on KNC while vector arithmetic is about 4 cycles, so
   moving scalar integer work is not inherently better; x87 extended precision differs from IMCI source precision;
   SIMD exceptions are masked and reported through flags. Preserve numerics, calling conventions and observable
   exceptions. Prototype a scalar-FP-to-IMCI path, not a blanket x87 replacement; compare long resident chains,
   independent chains, short expressions and call-heavy functions. Related: Vector Offloader (2021, RISC-V FPGA,
   1.31x average).

2. **Vectorize across a whole region (extended SLP).** Pack independent operations across basic blocks, functions,
   loop nests, different trip counts, with runtime guards. Evidence elsewhere: goSLP 2018 (+7.58% geomean over LLVM
   SLP, SPEC2017 FP), SuperVectorization 2022 (predicated SSA; 3.28x on a volume renderer), fine-grained program
   versioning 2025 (1.50x geomean over LLVM -O3 without restrict). First find what upstream GCC already does and where
   it fails; do not replace the vectorizer.

3. **Independent-output vectorization.** Keep each ordered FP reduction in its original order but run independent
   outputs (rows, columns, particles, channels, cells) in separate lanes. Intel 2015 (KNC): 2-D vectorization of
   paired 4x4 matrix ops 5.42x SP, 4.18x DP; S16-59 measured 3-7.5x on 4x4 kernels. S16-01, S16-02 and S16-07
   already cover parts; reassess them as one strategy rather than opening duplicates.

4. **GPU-like masked execution of irregular work.** Each lane carries independent state (searches, tree walks, hash
   probes, particles, interpreters); refill finished lanes (dynamic SIMD lane scheduling, evaluated on KNC/KNL;
   Huo, Ren and Agrawal 2014 runtime SIMD parallelization on Xeon Phi). KNC lacks AVX-512 compress/expand, so refill
   uses masks, permutes, loads and stores at their real cost. Compiler-generated code plus a small library; profitable
   only if refill costs less than the work saved.

5. **Parallel formulations of apparently sequential algorithms.** Exact integer prefix scans (unsigned addition is
   associative mod 2^32; 4-stage shifted adds per 16 lanes plus block carry; >3x reported on AVX-512); data-parallel
   finite-state machines (Microsoft, up to 3x on regex, Huffman, HTML tokenization); modular recurrences, some RNGs,
   transition composition, associative scans. Each needs its own legality proof; not legal for ordered FP sums.

6. **IMCI instruction synthesis.** Treat vectorization as instruction synthesis over small scalar computation graphs
   using VPERMD lookups, VPMADD231D, VADDSETSPS, swizzles, broadcasts, memory conversions and masks (VeGen 2021: 3x
   over LLVM on an x265 transform). Bounded search: extract a graph from GIMPLE/RTL, find IMCI equivalents, check
   semantics, cost them, pick the best; could use the twin and lower-bound analyzer.

7. **Recover vectorization by transforming data.** Automatic temporary packing, local AoS-to-SoA, tiling, array
   contraction, reuse of packed data; amortize conversion; keep public layouts, escaping pointers and aliasing valid.
   KNC gathers are costly, so layout can matter more than the instruction.

8. **What can be eliminated.** Scalar FP: IMCI lowering and packing. Independent integer: SLP and synthesis. Ordered
   FP reductions: independent outputs; reassociation only when authorized. Uncertain dependences: runtime guards.
   Irregular independent work: masks and lane scheduling. Composable recurrences: parallel formulations. Address
   arithmetic, arbitrary serial dependences, system calls, locks and side effects stay scalar. What matters is time
   share: 60% of time moved to IMCI at 4x gives about 1.82x whole program without threads.

9. **Proposed future research sprint "Scalar Escape - Advanced IMCI Execution".** Keep S17 and S18 unchanged;
   conditional on measured application bottlenecks. Priorities and first decisive experiments:
   1. scalar FP lowering to IMCI (register-resident x87 against single-lane IMCI under equivalent semantics);
   2. independent-output vectorization;
   3. cross-region SLP;
   4. runtime-guarded vectorization;
   5. IMCI instruction synthesis;
   6. dynamic lane scheduling;
   7. parallel recurrence recognition (exact integer scans).

   Do not run all seven at once. The first experiment inventories hot scalar regions in representative applications
   and which mechanism could replace them, reusing S16-39's vector-share measurement. For each region: time share,
   why vectorization failed, alternative legal strategy, numerical and ABI constraints, IMCI operations, packing,
   permute and memory overhead, headroom, smallest decisive experiment. Preserve ADR-0003 and GCC option semantics.
   Use one context first, then several contexts and whole card where justified. Success is whole-application time,
   unchanged-source applicability, numerical correctness and breadth, not vector instruction counts. Scalar execution
   stays a legitimate fallback. This is a future research proposal, not authorization to expand S17 or S18.

10. **References named by the consultant:** Rahman, Xeon Phi Core Microarchitecture; Effective SIMD Vectorization for
    Intel Xeon Phi Coprocessors (2015); Huo, Ren and Agrawal 2014; goSLP 2018; SuperVectorization 2022; Fine-Grained
    Program Versioning 2025; VeGen 2021; Data-Parallel Finite-State Machines; Vector Offloader 2021; Dynamic SIMD
    Vector Lane Scheduling.

**Consultant's conclusion.** The three most promising ideas are persistent scalar values in IMCI registers,
cross-region vectorization, and GPU-like masked execution of independent irregular work. They complement automatic
many-core parallelization. The published research gives credible mechanisms, not verified GCC-KNC gains; the
consultant did not audit the repository or run experiments.
