# Owner brief, 2026-11-27: evidence-based ICC optimization for GCC-KNC (condensed copy)

The owner's brief, kept for S16-54 and the ADR-0019 tickets. Numbers and sources as the owner gave them; all are
HYPOTHESIS for GCC-KNC until measured on our card.

**Objective.** Reproduce documented Intel compiler techniques on KNC with GCC-KNC 16.2, from published research,
documented hardware behavior and our own KNC measurements (no ICC binaries). Improve automatic single-thread
performance under ordinary -O3: no source changes, extra threads, relaxed numerics or PGO.

## A. Scalar FP through IMCI (priority 4, experimental)
- Rahman 2013, ch. 4 (Code Listing 4-1, Figs 4-3, 4-4): ICC can run scalar FP on the VPU (broadcast, masked vector
  op, store the scalar). ICC -O3 -mmic, 1.1 GHz, DP: 1 thread scalar 0.66 GFLOPS, vector 8.70 (13.18x, 98.9% of
  8.80 peak); 2 threads scalar 1.45, vector 17.50. Does NOT show scalar IMCI beats x87; no such comparison found.
- Proposed: cost-based alternative scalar-FP lowering through IMCI (values kept in vector registers, fewer x87
  stack moves/stores/reloads, broadcasts and masks, SLP of independent scalars, independent accumulators where
  legal, few x87/IMCI transitions, ABI/spill/register-pressure costs, long double and FP exception/rounding/excess
  precision preserved). Never replace x87 wholesale.
- Experiments: x87 vs scalar IMCI for dependent/independent fp32 and fp64 adds, mul and multiply-add, div and
  sqrt, reductions, polynomials, compares and branches, register-pressure-heavy functions, calls and returns;
  latency, throughput and whole time; one hardware thread, other contexts idle.
- Source: https://link.springer.com/chapter/10.1007/978-1-4302-5927-5_4

## B. Hardware-thread-aware scheduling (priority 2)
- ICC -opt-threads-per-core=1..4 (later -qopt-threads-per-core) feeds code-generation scheduling. ICC DP SIMD:
  8.7 GFLOPS at 1 thread, 17.5 at 2 (core peak 17.6). One context cannot issue in consecutive cycles. No published
  benchmark isolates the option's speedup.
- Proposed: occupancy-aware scheduling and costs (issue rules, U/V pairing, latencies, resource occupancy,
  load-use, mask dependencies, register pressure and spills, memory request queue). Single thread: fill stalls
  with independent work, pair when legal, hoist safe loads, renaming, software pipelining, pressure-aware unroll,
  independent accumulators where legal, scheduling before and after RA, keep later passes from undoing it.
  Tuning profiles for 1-4 contexts; ordinary -O3 single-thread result measured on its own. No extra threads.
- Experiments: integer and vector dependency chains and independent streams, load-to-use, U/V pairing, branchy
  loops, register-pressure loops, software-pipelined loops; measured cycles into KNC scheduling tables.
- Sources: https://www.ichec.ie/academic/national-hpc/documentation/quick-reference-guide-optimization-intel-c-and-fortran-compilers/optimizing-intelr-xeon-phi-coprocessor ; Rahman ch. 4 (above).

## C. Advanced IMCI auto-vectorization (Tian et al. 2013, Sections III-V, Figs 6.1-6.4; expanded 2015)
- **C1 masked short loops and remainders (P1).** 31-element three-array add, ICC 13 native, vs non-vectorized:
  int 2.89x conventional / 6.57x masked (2.27x more); fp32 3.32x / 7.68x (2.31x); fp64 3.06x / 3.28x (1.07x).
  ConvolutionFFT2D 7-iteration fp64 loops ~2-5x over scalar. GCC-KNC: extend partial-vector support, constant
  and runtime trip counts, test every trip count 1..several VF, cost masks/memory/loop control/scalar fallback,
  proven-safe masked memory only, never out-of-bounds.
- **C2 alignment (P1).** With alignment information vs unaligned: int 1.45x, fp32 1.41x, fp64 1.32x. Instructions:
  vmovaps, vmovapd, vloadunpackld/hd, vpackstoreld/hd, vgatherdps, vscatterdps. GCC-KNC: alignment propagation
  through pointer arithmetic and inlining, runtime checks and aligned/unaligned versions, peel only when
  profitable, true unpack and gather costs, correct for any valid pointer.
- **C3 safe padding (P3).** ~10% on BlackScholes and some MD kernels from ICC's explicit padding contract.
  GCC-KNC: compiler-proven padding, object-size analysis, safe internal allocation; otherwise safe sequences or
  an explicit opt-in; never assume 64 bytes of padding under ordinary -O3.
- **C4 2D small-matrix vectorization (P1).** vs optimized scalar: single 4x4 fp32 0.48x conventional / 1.15x 2D;
  fp64 0.50x / 1.04x; paired 4x4 with transpose fp32 1.06x / 5.42x, fp64 0.93x / 4.18x. GCC-KNC: detect small
  constant-size nests, keep 2D dependence info, compare loop vec, SLP, 2D and scalar, IMCI swizzle/shuffle/
  permute/broadcast/mask, keep CSE and scalar replacement, reject when rearrangement costs too much, generalize
  beyond 4x4, no benchmark-only recognizer.
- **C5 masked control flow (P3).** SIMD+OpenMP vs OpenMP without SIMD (not single-thread): 2D convolution 10.39x,
  back projection 4.27x, N-body 10.52x, radar convolution 12.45x, tree search 2.25x. GCC-KNC: profitable
  if-conversion with masks; costs for predictability, divergence, active lanes, masks, gather/scatter,
  speculation legality, early exit, side effects and exceptions; no dependent pointer chasing.
- Sources: https://doi.org/10.1109/IPDPSW.2013.245 ; https://doi.org/10.1155/2015/269764 ;
  https://onlinelibrary.wiley.com/doi/10.1155/2015/269764 . Thread occupancy not verified for every measurement.

## D. Architecture-aware software prefetch
- **D1 (Krishnaiyer et al. 2013).** 5-81% over hardware-only prefetch on prefetch-sensitive codes; CG ~50% from
  indirect prefetch; memory-to-L2 64 iterations and L2-to-L1 8 iterations ahead on some loops (workload-specific);
  parallel workloads. GCC-KNC: separate L1/L2 cost models, distances from loop time and latency, no universal
  fixed distance, indirect detection, duplicate elimination, short-loop suppression.
- **D2 two-stage coordinated prefetch (P1; Fang et al. 2014, Section 7, Fig. 10; Mehta et al. 2014).** One thread,
  SPEC, dense matmul, SpMV: geomean 1.55x over hardware-only, 1.30x over ICC 13 software prefetch (ROSE
  source-to-source). Measured L1 ~8 and L2 ~56-60 outstanding misses, memory ~318-346 cycles, L2 hit ~22-23.
- **D3 proposed.** Estimate cycles per iteration, unique lines, streams, reuse, L1/L2 request availability,
  working set, hardware-prefetch effect, prefetch overhead, register pressure and address cost. Distance =
  latency / cycles per iteration, then bounded by request capacity, cache capacity, streams and measured
  profit; separate L1 and L2 distances; do not flood L1 to hide memory latency; affine and indirect separate;
  recalibrate from measurements.
- **D4 indirect (P1; Ainsworth and Jones 2019).** ~2.7x average on first-generation Xeon Phi for their
  memory-bound set (not general, not ICC). Recognize data[index[i]], load future indices early, staged
  prefetches where bounds and dependences allow, reject unprofitable cases; inspect the published algorithm first.
- **D5 profitability (P2).** Intel's sequential KNC matmul: one SIMD version ~10x slower than scalar (cause not
  established); better prefetch likely explained another version's lead. Vectorization reports are not
  measurements; more prefetches are not always faster; suppression is first-class; cache-resident loops get
  none; every prefetch change needs on/off timings.
- Sources: https://doi.org/10.1109/IPDPSW.2013.231 ; https://doi.org/10.1145/2687356 ;
  https://zhenman.github.io/files/J1-TACO2015-uBench-XeonPhi.pdf ;
  https://experts.umn.edu/en/publications/multi-stage-coordinated-prefetching-for-present-day-processors/ ;
  https://doi.org/10.1145/3319393 ;
  https://www.intel.com/content/www/us/en/developer/articles/technical/recognizing-and-measuring-vectorization-performance.html

## Priority and acceptance
P1: C1, C2, C4, D2, D4. P2: B, D5. P3: C3, C5. P4: A. Audit existing GCC-KNC capability before new passes; extend
existing machinery. Baselines: frozen pre-sprint GCC-KNC and onboard GCC 5.1.1 (current: S15-90 one-worker -O3
median 0.970x small, 1.015x large; M4 -O2 median 2.19x). The 14 acceptance requirements are in ADR-0019.
