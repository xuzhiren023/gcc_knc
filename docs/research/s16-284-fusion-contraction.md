# S16-284: producer-consumer fusion with array contraction (consultant round 4)

**Verdict (round 4, card, 2026-12-06): the mechanism passes, exact everywhere. Four programs in three strata, every kept file byte-identical to base.**

| Program (stratum) | Best arm | Base s | Arm s | Speed-up |
|---|---|---|---|---|
| N7 (N) | P6: vertical passes, no flips | 20.01 | 9.31 | **2.15x** |
| S2 (S) | ring: stream fused into collide, in place | 12.94 | 7.11 | **1.82x** |
| G1 (G) | rank2g: rank-2 dgetf2 with a 256-row guard | 7.26 | 5.28 | **1.38x** (orders 96 and 224 within 1% of base) |
| N5 (N) | k-pair over the hoisted l3 arm (l3 itself is 3.50x over base 20.26 s) | 5.78 (l3) | 4.18 | **1.38x** |

- The consultant's 1.5x per well-matched program is reached by N7 and S2. It is not reached by G1 or N5.
- The ranked compiler work is at the end of the note ("Round 4 results and close-out"). Every pass is under the hard rule: every statement keeps the base build's evaluation class.

Round 1 covers steps 1, 2 and 4: the census, the per-site model and gate, and the GCC probes. Step 3, the card prototypes, is proposed in `.work/S16-284/LEAD-REQUEST-1.md`. Nothing is staged and no card time has been used.

**Result so far:**
- **Two sites pass the 1.10x site gate, in two strata.**
  - S2 (bgk2d): stream `movef` then collide `col`, f = 83.6%, modelled 1.23-1.34x.
  - G1 (CLAPACK): consecutive `dger` rank-1 updates in unblocked `dgetf2`, f = 96.7%, modelled 1.36-1.41x.
- **The mechanism gate is still open: it needs a third program.**
  - N5 (Floyd-Warshall, fusing two k steps) is borderline: 1.08-1.15x. It passes only if the fusion alone reaches r >= 1.19.
  - N7 (fusing flip, blur and flip) passes on the census profile (1.38x). However, S16-273 found that profile unverified for the current build (7.71 s against 19.93 s).
  - 10 of the 13 programs added by S16-280 have no profile yet.
- **PNG filter selection is real but small.** Its share is 11.6% of N2-cpp, 11.1% of N2-fortran and 16.4% of N7. That is above the ticket's 5% bar for a prototype, but the model gives 1.02-1.04x per program, so it cannot reach the gate.
- **The 1.5x claim is plausible only for G1 and S2, and only at full realization.**
  - At d = 1 the predictions are 1.77-1.91x for G1 (rank-2) and 1.47-1.84x for S2.
  - At the memo's d = 0.6, only G1 with a rank-4 update reaches 1.5x (1.71x).

## Method

- **Base.** S16-149 confirm profiles, as in S16-282: `regions.tsv` per line and function, `loop-seconds.tsv` per loop. T1 is from S16-273 `census.tsv`. Candidate loops are the 294 that reach at least 1% of T1 (S16-282 `hot.tsv`).
- **Programs S16-273 left out.** S16-280's profile run (`.work/_shared/S16-280/prof/A.out`, read 2026-12-06 00:17 EST) has finished C1, C2 and C3. C4 is still running. C7, S8, B3, H6, H10, H11, N9, S9 and S5 have no profile: B.out was refused by the ledger, and B3 hung earlier.
- **Inputs.** Each site uses the gate input from `compare-*.sh` and the S16-214 stage:
  - S2: 384 x 384 grid, 640 steps.
  - G1: order 1,728.
  - N2: 2000 x 2000 grid, 100 steps, 3 PNGs (RGB, 6,000 bytes per row).
  - N7: 4096 x 4096 grayscale.
  - N5: V = 1,280.
- **Gate.** S = 1/(1 - d f (1 - 1/r)) with d = 0.6, where f is the region's share of T1 and r its modelled regional speed-up. A site passes at S >= 1.10x. The mechanism needs 3 programs in 2 strata.
- **Machine inputs.** All from `docs/research/knc-machine.yaml`:
  - `characterization_core_clock` 1.238 GHz [R]
  - `characterization_tsc_clock` 1.232 GHz [R]
  - `memory_effective_load_reciprocal_throughput` 19.48 TSC ticks per line = 15.8 ns, one core at 4 threads [R]; used only as a conditional bound
  - `l2_physical_capacity` 512 KiB [V]
- **knc-twin.** Engine 0.4.0, profile `card-7120-measured`, run as `bounds --loop --trace-source static` on the compiled inner loops: the census binaries, plus the current installed compiler `gcc-knc-16.2.0-ce1f78844d1` for the arms.
  - Every twin number is a `conditional_bound` with status ok.
  - The twin's own `simulate` predictions were not run. The loops' block-entry state (13-17 pointer live-ins plus pointers spilled to the stack) is not built, so `simulate` would return `invalid_input`.
  - The memory terms below therefore come from the model, not from the twin.
  - Files: `.work/_shared/S16-284/twin/`.

## Census (all 61 gate pairs)

A row is a hot region (at least 1% of T1) that writes data another loop or function then rereads.
- "Visible": whether the intermediate is visible outside the region (or after the call).
- "Reuse now/after": where the reread is served today and after fusion.
- "Seconds": non-overlapping seconds from the S16-149 confirm profile.

| Program (stratum) | Producer -> consumer (source) | Intermediate size vs L1 32K / L2 512K | Visible? | Reuse now / after | Legality blockers | Seconds (f) |
|---|---|---|---|---|---|---|
| **S2 (S)** | `movef` (`movef.F90:46-53`, 8 shifted copies `b = a(i±1, j±1)`) -> `col` (`col.F90:49-57` reads `b01..b17`) | 8 arrays x 386^2 x 4 B = 4.8 MB. The whole sweep touches 17 arrays, 10 MB | No. `b` is read only by `col` (grep: only alloca, dealloca, storage, movef, col and col_MC name it) | memory / register (pull) | Pulling from `a` while `col` writes `a` in place needs a second buffer (upstream `-DFUSED` swaps pointers) or a one-row delay ring of 8 x 386 floats (12 KB). Boundary conditions write `a`'s halo before propagation, so they are unchanged. Arithmetic is identical: the non-LES body of `col_MC` equals `col`'s. No callbacks, no FP-exception change | col 6.67 + movef 4.15 = 10.82 s (83.6%) |
| **G1 (G)** | `dger` at step k -> `dger` at step k+1 through the trailing matrix A, in `dgetf2` (`dger.c:160`). The workload runs unblocked: dgetf2 7.04 s, no dgemm in the profile | (n-k)^2 x 8 B, up to 23.9 MB. 99.7% of updates have n-k > 256, so A is outside L2 | A is the result, but its state between steps k and k+1 is not | memory / register (rank-2; rank-4) | **One-column lookahead:** update column k+1 by step k first, then `idamax`, then the row swap. The swap commutes because `dswap` swaps whole rows, x_k included. **Then:** row k+1 by step k, then scaling (keep `dscal` against the sfmin divide). **Per element:** keep the `y(j) != 0` skip for each update. **Rounding path:** the census `dger` has both a vector FMA path (`.L12`) and x87 paths (`.L24/.L25`), so each element must stay on the path the base uses; the current compiler's `dger1` probe has a masked vector epilogue and no x87 | 7.02 s (96.7%) |
| N5 (N) | `FloydWarshall` step k -> step k+1 (`floyd_warshall.cpp:72`) | 1280^2 x 4 B = 6.5 MB | No (printed at the end) | memory / register | Exact only when `dist[k][k] >= 0`, so it needs a runtime guard with the original loop as fallback. Do row k+1 by step k first, and row k by step k+1 last. Integer arithmetic; same sums | 19.07 s (93.7%) |
| N7 (N) | `flip_block` -> 3x `horizontal_blur` on the flipped image -> `flip_block` (`fast_gaussian_blur_template.h:787-795`) | 16 MB transposed image | No | memory / an accumulator row of 4096 ints | This is fusion plus interchange into a vertical pass over the original layout. Same per-pixel sums and order along each column. No callbacks | flip 9.31 + vertical half of blur 1.57 = 10.88 s (54.6%, census). **Unverified:** the S16-273 base on the head build ran 7.71 s in total |
| N2-cpp, N2-fortran, N7 (N) | `stbiw__encode_png_line` for 5 filters -> score loop (`stb_image_write.h:1119-1122` -> `:1158`), then re-encode the winner and `memmove` it into `filt` | `line_buffer` 6,000 B (N2), 4,096 B (N7): L1 | No | L1 / register | Pure byte code. Row 0 uses `firstmap` {0,1,0,5,6}. Ties: `est < best` in filter order. Each byte's signed char goes through `abs` | N2-cpp 2.90 + 2.42 = 5.33 s (11.6%); N2-fortran 1.97 + 1.55 = 3.52 s (11.1%); N7 2.10 + 1.17 = 3.27 s (16.4%) |
| N2-cpp, N2-fortran (N) | `evolve` step t -> step t+1 (`core.cpp:21`, `core.F90:34`) | 2002^2 x 8 B = 32 MB | Every 100 steps (`write_field`) | memory / 3 rows | In place with a one-row delay is legal. x87 (cpp): the intermediate must be stored as a double. The memory term is small next to compute | cpp 27.79 s (60.3%), fortran 19.21 s (60.6%) |
| S10 (S) | `gather_stencil` -> `ctoprim` -> `calc_uslope` -> `trace2d` -> `riemann_llf` -> `godfine1` (MUSCL) | NVECTOR = 32, 2D: about 36 KB per array; the pipeline is L2-resident | No | L2 / register | Built with `-fno-tree-vectorize`, x87 compute | 6.24 s (67%) |
| C5 (C) | `img2col` -> `default_matrix_multiply` (dlib con 8x3x3) | im2col matrix | No | L2 / memory | An implicit GEMM reads the image with a 3x3 halo. dlib's generic multiply | 1.15 + 6.87 = 8.02 s (94%); at most 1.15 s removable |
| C2 (C, S16-280) | Eigen `gemm_pack_lhs` -> `gebp_kernel` (Davidson, n = 4,096) | Packed block in L2 | No | L2 (the packed block is the reuse buffer) | Packing is the first touch of the 134 MB matrix. Contracting it gives up the L2 reuse | 33.1% + 39.6% of samples |
| C6 (C) | `BinaryLogloss::GetGradients` -> `DenseBin::ConstructHistogram` | gradients and hessians, num_data x 8 B | No | memory / - | Several consumers (one per feature group), so it cannot be contracted | 0.50 + 0.51 s (9.7%) |
| H2 (H) | residual SpMV -> restriction SpMV (amgcl `cycle`) | vector, n x 8 B | No | L2 | Matrix bytes dominate vector bytes | <= 1.62 s (16.9%) |
| H7 (H) | IDCT pass 1 -> workspace -> pass 2; FDCT -> quantize | 64 ints: L1 | No | L1 | Integer DCT compute | <= 1.56 s (39%) |
| B5 (B) | simdjson fallback `stage1` -> structural index -> `stage2` | about 4 B per structural character | No | L2 / memory | Branchy compute in both stages | 0.77 + 0.68 s (62%) |
| G6 (G) | builder -> emitter (`flatcc_emitter`, `memcpy`, `memset`) | page buffers | Through an emit callback (function pointer) | - | The callback blocks it; this is copy elision by library design, not loop fusion. **Not credited** | <= 2.24 s (34%) |
| C1 (C, S16-280) | `ResidualBlock::Evaluate` scratch -> `DenseJacobianWriter`; `InvalidateArray` -> `IsArrayValid` | 1x1 residual blocks | Validity checks are the library's contract | L1 | Per-call overhead. **Zero credit** | about 28% of samples, upper bound |
| H5, N12, N13, H8 | FFT, codec and DSP stage buffers | KB, L1/L2 | No | L1/L2 | Compute-bound (x87 or vector FFT) | - |
| S1 (S) | OpenLB stream | - | - | - | Streaming is a pointer shift with no pass; the profile is the collide (`CSE` 21.9 s) | none |
| N6 (N) | pamscale horizontal -> vertical | row window | - | already row-contracted upstream | - | none |

**No hot producer-consumer intermediate** (zero credit, including pointer walks and interpreters): N1, N3, N4 (bcf2ss arrays are L1-sized; x87 PCG), N8, N10, N11 (activations are L1-sized; the weight stream dominates), H1, H3 (the output array is the program output), H4, H9, B1, B2, B4, B6, B7, B8, B9, B10, G2, G4, G7, G8, C8, S3, S4, S7, C3 (S16-280 profile: pbrt intersection). S6 (mfem) sources are not readable to this account. Its Gauss-Seidel sweeps fail the definition (S16-282); `forall.hpp:1110` (25.4%) is unclassified.

**Pending (no profile):** C4 (running), C7, S8, B3, H6, H10, H11, N9, S9, S5. From the source alone:
- S5 (ecrad: gas-optics optical-depth arrays -> solver) is the only likely site.
- H6 (dav1d) already pipelines its filters per superblock row upstream.
- The others are not expected to have a site.

## Model per site

Model inputs are seconds from S16-149 confirm, line counts from the source, and twin issue bounds per loop. The time unit is ns per cell or per update. Measured per-line rates are fitted from the base, by subtracting the twin's issue bound from the measured time. That makes them a prediction input, not a bound.

**S2, per cell-step** (94.4M cell-steps: 384^2 x 640).

| Term | Base: movef + col | Arm A: pull with double buffer (upstream FUSED form) | Arm B: pull in place, one-row ring |
|---|---|---|---|
| Lines per 16 cells (R + W + RFO) | movef 8+8+8, col 9+9+8 = 50 | 9+9+8 = 26 | 9+9+0 = 18 (+ ring in L1) |
| Twin issue bound, cycles per 16 cells | 88 (`movef .L7`) + 332 (`col .L8`) = 420 | 332 (`col_pull .L8`, the same 294-instruction body as `col`) | 332 + about 16 for the ring copy |
| T_lb (max of issue and lines x 15.8 ns) | max(21.2, 49.4) = 49.4 ns | 25.7 ns | 17.8 ns |
| T_meas | 114.6 ns (col 70.7 + movef 43.9) | - | - |
| T_pred: issue + lines at the fitted 26.3-33.2 ns per line | - | 59-73 ns | 47-57 ns |
| Regional r | - | 1.57-1.94 | 2.0-2.4 |
| Gate S (f = 0.836, d = 0.6) | - | 1.23-1.27 | 1.30-1.34 |
| Whole program at d = 1 (T1 12.94 s) | - | 7.7-8.8 s, 1.47-1.68x | 7.0-7.9 s, 1.64-1.84x |

Bound utilization of the base is 0.43, so it is far from its bound.
- **What the fusion removes:** all of movef's traffic (24 lines per 16 cells) and 88 issue cycles. Col's traffic stays.
- **How it is rejected:** if arm A measures below 1.35x whole-program (r < 1.4), the per-line fit is wrong, for example because the 16-stream movef pays for stream count rather than bytes.

**G1, per element update** (1.72e9 updates, n^3/3).

| Term | Base: rank-1 `dger` | Rank-2 with lookahead | Rank-4 |
|---|---|---|---|
| Lines per 8 updates (R + W) | 2 | 1 | 0.5 |
| Twin issue bound | 16 cycles per 8 = 2.0 per update (`f2c_dger .L12`; current-compiler `dger1 .L6`: the same) | 70 per 64 = 1.09 (`dger2 .L32`) | 30 per 32 = 0.94 (`dger4 .L95`) |
| T_lb | max(1.62, 3.95) = 3.95 ns | 1.98 ns | 0.99 ns |
| T_meas | 4.08 ns (7.02 s / 1.72e9) | - | - |
| T_pred | - | 2.0-2.2 ns | 1.0-1.3 ns |
| Regional r | - | 1.85-2.0 | 3.1-4.0 |
| Gate S (f = 0.967) | - | 1.36-1.41 | 1.64-1.73 |
| Whole program at d = 1 (7.26 s) | - | 3.8-4.0 s, 1.80-1.91x | 2.0-2.5 s, 2.9-3.6x |

The base runs at its conditional memory bound (T_lb/T_meas = 0.97). Under model-first that means only fewer bytes help, and fusion removes bytes. The lookahead work (one column and one row per step) is O(n^2), under 1%.

**N5.** The base is a scalar, branchy loop of 11-12 instructions per update (12 ticks per update, S16-273). Fusing two k steps saves the load and store of `d[i][j]` and half the loop overhead, about 3-4 instructions, plus half the 6.5 MB row stream. That gives r = 1.15-1.3 and S = 1.08-1.15: borderline. Hoisting `dist[i][k]` is S16-273's L3 lever (measured 3.50x with vectorization) and is not credited here. After L3, this loop becomes G1-like (memory-bound) and fusion would pay more, but that is conditional on L3.

**PNG (N2-cpp)** (36M bytes: 3 images x 2000 x 6000).

| Term | Base: 5 encodes + 5 scores + re-encode + memmove | One pass: 5 scores, then emit the winner |
|---|---|---|
| Twin issue bound, cycles per byte (sum of loop MIIs; both arms of each branch counted) | filters 10+12+12+40, scores 5 x 10, re-encode about 15, memcpy and memmove about 1: about 140 | `score5 .L5` 78 + re-encode about 15 + memmove about 1: about 94 |
| T_meas | 148 ns per byte, 183 cycles (bound/meas 0.76) | - |
| Regional r | - | 1.4-1.5 |
| Gate S | N2-cpp 1.023, N2-fortran 1.022, N7 1.032 | |
| Whole program at d = 1 | N2-cpp 46.06 -> 44.3-44.5 s (1.035-1.04x) | |

The score loop is not vectorized at -O2 (probe p4). Vectorizing the fused loop is a separate lever.

**N2 two-step stencil.** S16-273 measures the memory term at 7.3 ticks per cell, against 92.6 (cpp) and 64 (fortran) ticks per cell. Fusing two steps saves half of it: r = 1.041 (cpp) and 1.06 (fortran), so S = 1.014 and 1.021. **Fails.** It becomes worth doing only after L1 (cpp `-DNDEBUG` form) or L4 (fortran divide) has made `evolve` memory-bound.

## Gate

| Program (stratum) | Site | f | r (model) | S, d = 0.6 | Verdict |
|---|---|---|---|---|---|
| S2 (S) | stream and collide fused (pull) | 83.6% | 1.57-1.94; 2.0-2.4 in place | 1.23-1.34 | **pass** |
| G1 (G) | rank-2 / rank-4 LU update with lookahead | 96.7% | 1.85-2.0; 3.1-4.0 | 1.36-1.73 | **pass** |
| N5 (N) | FW k-pair | 93.7% | 1.15-1.3 | 1.08-1.15 | borderline (needs r >= 1.19) |
| N7 (N) | flip + blur + flip -> vertical blur | 54.6% (census; unverified) | about 6 | 1.38 (census); < 1.05 if the batch-1 build is right | conditional on a current profile |
| C5 (C) | img2col + GEMM | <= 13.5% removable | <= 1.17 on 94% | <= 1.089 | fail |
| S10 (S) | MUSCL pipeline | 67% | about 1.1 | 1.04 | fail |
| C2 (C) | pack + gebp | 73% | <= 1.1 | <= 1.04 | fail |
| N2/N7 | PNG filter selection | 11.1-16.4% | 1.4-1.5 | 1.02-1.03 | fail (prototype only, for the share rule) |
| N2 | two-step stencil | 60% | 1.04-1.06 | 1.01-1.02 | fail |
| B5, C6, H2, H7 | as in the census | - | <= 1.1 | <= 1.03 | fail |

**Mechanism verdict: open.** Two programs in two strata pass (S2, G1). The kill rule needs a third program.
- **Cheapest decisive checks:**
  - a current-build profile of N7 (one run);
  - a hand N5 k-pair prototype (r >= 1.19 passes);
  - profiles of the pending 10 (S5 is the likely site).
- **1.5x (consultant).** G1 and S2 both have f >= 74%. At the memo's d = 0.6, only G1 rank-4 reaches 1.5x (1.64-1.73x). At d = 1 the predictions are G1 rank-2 1.80-1.91x and S2 1.47-1.84x. These are predictions; neither has a KNC timing.

## GCC probes (step 4)

Probe compiler: the installed `gcc-knc-16.2.0-ce1f78844d1` (no isl). Graphite runs used `gcc-knc-16.2.0-5`, which has isl.
- Flags: `-O2 -mphinix -fno-tree-parallelize-loops`; also `-O3`, and `-O3 -floop-unroll-and-jam -ftree-loop-distribution`.
- Probe sources: `.work/_shared/S16-284/probes/` (`p1_lbm.c` S2 shape, `p2_rank.c` G1 shape, `p3_heat.c` N2 shape, `p4_png.c` PNG shape, plus the arm kernels).

| Site | Inlining | Loop distribution / partition fusion | Unroll-and-jam | Graphite (`-floop-nest-optimize`, prefix -5) | What is missing |
|---|---|---|---|---|---|
| S2 shape (p1: movef and col in one TU) | both inlined into the time loop | Both loops vectorized and kept separate; the 32 `b` stores remain. At -O3 the "Fuse partitions" lines concern `col`'s own partitions. GCC has no pass that fuses two loop nests | not applied | turns movef into 8 `memcpy` calls per row; no fusion | Fusion of conformable nests with shifted reads (distance ±1 in i and j), deadness of `b` after `col` (module globals, so whole-program/LTO), and contraction to a row ring |
| S2 real source, upstream `-DFUSED` (`col_MC`) | - | **Not vectorized** at -O2 -mphinix: "Loop costings may not be worthwhile" with 17 pointer arrays | - | - | With `-fvect-cost-model=unlimited` it vectorizes but gathers each lane with x87 `flds/fstps` (144 per 16 cells): the Fortran pointer stride is not known to be 1 despite `CONTIGUOUS`. The same body with explicit-shape dummies (`col_pull.F90`) vectorizes to exactly `col`'s 294 instructions. **Missing:** stride-1 for CONTIGUOUS pointers, and alias facts between distinct pointer targets |
| G1 shape (p2: rank-1 stream; triangular LU) | n/a | the inner loops vectorize; no fusion | not applied: GCC jams only the loop around the innermost (j), never k; dependences `scev_not_known` | "optimized schedule is identical to original schedule" | Outer (k) unroll-and-jam with a dependence-carrying lookahead. In the real program `dger`, `idamax`, `dswap` and `dscal` are f2c calls in an archive, so it would also need LTO of BLAS and pivot-dependent control. **Not a realistic compiler pass**; the practical route is a blocked or rank-k library LU |
| N2 shape (p3: two sweeps per time loop) | yes | none | not applied | rescheduled, and vectorization lost (no FMA in the asm; as S15-15) | Time-skewed fusion with a delay buffer; no GCC pass exists |
| PNG (p4) | `enc` inlined into `pick` (3 sites at -O2, 5 at -O3) | the 5 switch-specialized loops and the score loop stay separate; the score loop is **not vectorized at -O2** (vec = 0; 2 loops at -O3) | not applied | unswitching only | Full peeling of the 5-iteration filter loop, fusion of 10 conformable loops, scalar replacement of the malloc'd `line_buffer`, and recomputation of the winner |

**Compiler work implied, if the card confirms the predictions:**
1. A **loop fusion pass with shifted fusion and array contraction** (S2 class; also N2's two steps and N7). GCC has none, and loop distribution only merges partitions within one loop.
   - Scope: legality from dependence distances; deadness of the temporary; contraction to a row or plane ring; a cost model that weighs lines against L2 capacity.
   - Size: about 2,000-3,000 lines.
   - Contraction of module or global arrays (S2's `b`) also needs LTO deadness, about 300-500 more lines.
2. **Fortran CONTIGUOUS-pointer stride-1 and pointer alias facts** in the vectorizer. Without these, even a source-fused S2 runs scalar x87. About 200-400 lines, and useful beyond fusion.
3. **PNG-type conformable-loop fusion after full peeling**, about 800-1,200 lines, for 1.02-1.04x. Not worth it alone.
4. **G1:** none recommended. A compiler cannot reach the rank-k lookahead LU across f2c BLAS calls with pivoting. A library route (blocked or rank-k `dgetf2`/`dgetrf`) is the realistic way to deliver it.

## Round 2: prototypes built, host-checked, staged (2026-12-06)

The lead approved P1a, P1b, P2, P3 and P4. P5 (sigprof) was refused and replaced by a timing-only N7 share estimate.

**Locations:**
- Sources and build scripts: `.work/_shared/S16-284/src/{s2,g1,n2,n5,n7}/`.
- Builds: `.work/_shared/S16-284/build/`.
- Card stage: `.work/_shared/S16-284/card/` (driver `s284.sh`, `s284.jobs`, `files.txt`).
- Predictions and card lines: LEAD-REQUEST-2.

**Compiler:** current, `gcc-knc-16.2.0-ce1f78844d1`.

**Probe for S17C: GCC-KNC runs S2's fused loop as scalar x87.**
- **Source.** This is upstream BGK2D `col_MC.F90` under `-DFUSED`. The serial path is `do concurrent (j=1:m, i=1:l)` with reads such as `x01 = a01(i-1,j+1)` ... `x19 = a19(i,j)` and writes `b01(i,j) = x01 - omega*(x01-e01) + ...`. The arrays are module variables `real(mystorage), dimension(:,:), pointer, CONTIGUOUS :: a01, ..., b19` (`storage.F90:87-100`). They are deferred-shape pointers, not dummy arguments.
- **Command.** `k1om-mpss-linux-gfortran -O2 -mphinix -fno-tree-parallelize-loops -cpp -DKNC_NO_QUAD -DFUSED -S col_MC.F90 -fopt-info-vec-missed`, run in `.work/_shared/S16-284/s2fused/fused/`.
- **Result.**
  - `col_MC.F90:293:43: missed: couldn't vectorize loop` / `missed: Loop costings may not be worthwhile.`
  - `col_MC.s` has 0 `vfmadd` and 132 x87 `fld/fstp`.
  - With `-fvect-cost-model=unlimited` the result is `col_MC.F90:293:43: optimized: loop vectorized using 64 byte vectors and unroll factor 16`, but each lane is loaded element-wise with x87 (144 `flds/fstps` per 16 cells).
  - The same body with explicit-shape dummies (`col_pull.F90`) vectorizes to `col`'s 294-instruction body.
- **Missing in the compiler:** stride 1 for CONTIGUOUS pointers, and alias facts between distinct pointer targets.

**S2 (P1a pull, P1b ring).**
- **pull:** `-DFUSED` storage with upstream's pointer swap. `col_MC` calls `col_pull` (explicit shape).
- **ring:** `col` calls `col_ring`, which works in place with a one-row ring of the pulled populations; `movef` is removed.
- **diagno format:** `diagno.F90` is changed to 17 digits in all three builds.
- **Host check:** all outputs byte-identical (`hostcheck/s2`). Host times 14.1 / 10.6 / 8.2 s.
- **KNC instruction counts:** `col_` 1749 (72 vfmadd), `col_pull_` 1461 (72), `col_ring_` 2784 (72).
- **Twin:** `col_ring .L80` 332 cycles per 16 cells.

**G1 (P2): exact by construction against the KNC base.**
- **The base classes.** The base `dger` (current compiler, unit stride, distinct columns) gives position p of a call of length M one of two classes:
  - FMA (`vfmadd231pd`) if p < 8*(M>>3), or if the tail M - 8*(M>>3) is at least 4 (masked vector tail).
  - x87 otherwise, for a tail of 1-3 (`fld x; fmul t; fadd a; fstp`: extended product and sum, one rounding to double). Lengths of 1-3 are all x87.
  - Source: `dger.s` blocks `.L12`, `.L10`/`.L56`, `.L34`. The alias check `a - x - 8 <= 48` never fires for distinct columns.
- **The arm keeps each class per update:**
  - Step k is a call of length m-k over rows k+1..m. Step k+1 is a call of length m-k-1 over rows k+2..m.
  - Rows that are FMA in both calls go through `bulk2`. It is vectorized with prefetch and has no scalar path: IPA-known multiple-of-8 count, 72 cycles per 64 updates.
  - Other rows use `fma_e` (one lane of a vector FMA) or `x87_e` (the base's x87 statement) per update.
- **Swaps.** Step k+1's row swaps are deferred per column, so the pivot row keeps its step-k position:
  - The left columns and column k+1 are swapped at once.
  - Each trailing column gets step k on rows k+1 and p, then the swap, then both updates.
  - Column k is swapped last.
- **The earlier commuted-swap arm** (`dgetf2_r2_v1.c`) passed on the host but could put the pivot row in a different class on KNC.
- **Checks:**
  - `dger_model.c` emulates the KNC classes on the host (x87 as long double). `hosttest.c` has 50 cases, including pivots in the tail rows.
  - Equal in normal and `-DEXAGGERATE` modes.
  - The exaggerated mode catches 3/3 seeded bookkeeping mutations.
  - The order-1728 solve is equal on the host.

**N2 (P3).**
- `patch_onepass.py` computes all five estimates in one pass (`stbiw__score5`) for rows y > 0. It then encodes the winner once. Row 0 keeps the original code (firstmap).
- **Checks:**
  - Host run: equal PNGs.
  - `pngtest.c`: 448 cases equal (n = 1-4; random, smooth, edge).
  - Mutations caught: filter-3 estimate (`pngtest`) and tie order (program run).
- **KNC:** the score loop is scalar (`.L6038`, 78 cycles per byte).

**N5 (P4).**
- **Guards and order:**
  - `dist[k][k] >= 0`: step k leaves row and column k unchanged.
  - Lookahead: row k+1 gets step k first.
  - Then `dist[k+1][k+1] >= 0`.
  - Every other row gets steps k and k+1 per element, with `dist[i][k]` taken before the pass and `dist[i][k+1]` after step k.
  - Row k gets step k+1 last.
  - Any failed guard runs the original loops.
- **Effect of the hoist:** the hoist the fusion needs makes the loop branch-free and vectorized (`.L98`, 34 cycles per 32 updates). So the batch also carries S16-273's L3 arm (`.L79`, 22 per 16), and fusion is credited as pair vs l3.
- **Host check:** equal on the corpus graph and on 12 random graphs with negative edges.
- **Host times:** 6.3 / 4.2 / 2.1 s.

**N7 share estimate.** `patch_share.py` makes two arms: `flip2` runs every `flip_block` twice, and `vert2` runs each vertical-pass `horizontal_blur` twice. Each repeat rewrites the same output. T(flip) = flip2 - base and T(vertical) = vert2 - base. If (T(flip) + T(vertical)) / T1 >= 30%, the N7 fusion prototype is added.

## Round 2 card results and round-3 analysis (2026-12-06)

Card results (LEAD-ANSWER-3: three packs, boot b5e1dacd, medians of 3):

| Arm | Base s | Arm s | Speed-up | Predicted | Output |
|---|---|---|---|---|---|
| S2 ring | 12.96 | 7.11 | **1.82x** | 1.64-1.84x | EQUAL |
| S2 pull | 12.96 | 8.26 | 1.57x | 1.47-1.68x | diagno.dat DIFF (cause below) |
| G1 rank2 | 7.19 | 5.99 | **1.20x** | 1.80-1.91x | EQUAL |
| N5 pair vs l3 | 5.78 | 4.18 | **1.38x** | 1.45-1.65x | EQUAL (l3 3.50x over base 20.26) |
| N2 onepass | 45.89 | 44.02 | 1.042x | 1.035-1.04x | EQUAL (screening) |
| N7 flip2 | 20.10 | 29.46 | flip = 9.36 s (47%) | 20-45% | EQUAL |
| N7 vert2 | 20.10 | 20.09 | **not a measurement** (see N7) | - | EQUAL |

**Gate:** S2 (S), G1 (G) and N5 (N) pass 1.10x on the card. That is three programs in three strata.

**S2 pull's diagno.dat: the cause is the storage declaration, not the fused arithmetic.**
- `-DFUSED` turns every population array in `storage.F90` from allocatable into a `pointer, CONTIGUOUS` module array. So every routine that uses `storage` is compiled differently, not only the collision.
- `diagno.F90` computes per-cell rho, u and v and sums them.
  - Base and ring: it is vectorized in single precision (`vaddps`/`vmulps`, rcp + Newton for 1/rho; 2,003 asm lines). The sums are taken in x87.
  - Pull: with pointer arrays it is not vectorized, and runs entirely in scalar x87 (699 lines, 0 vector ops). rho, 1/rho, u and v keep extended precision instead of being rounded to single per cell.
- Ring keeps the allocatable storage, and its diagno is identical to base, which is why ring is EQUAL.
- **Round-3 check:** `nvd` is base with only `diagno.F90` built with `-fno-tree-vectorize`. Prediction: nvd differs from base in diagno.dat only, and pull's diagno.dat equals nvd's (both scalar x87). The per-file compare also shows whether prof_i/j, u_med, probe and vtk are equal for pull; the round-2 driver stopped at the first differing file.
- **Legality finding for a compiler pass:**
  - The double-buffer fusion itself does not change any per-cell arithmetic.
  - But a source-level change of storage class (allocatable to pointer) moves unrelated reductions between vector single-precision and scalar x87. On KNC's x87 scalar path that changes printed results.
  - A compiler pass must keep each statement's evaluation class (vector single or double versus x87 extended) exactly as the base build has it. That is the same per-element class rule that G1 needed.

**G1: why 1.20x and not 1.8x (partial; round 3 measures the rest).**
- **Bytes:** A's traffic does halve. Base 1.72e9 updates x 16 B = 27.5 GB; arm 13.8 GB.
- **Rows re-read:** none from memory. Each trailing column is read once per pair. Column k+1 and the column-end rows are touched element-wise, but they are already in L1/L2.
- **Element-wise cost (the x87 tail and the column ends):** this is a prototype artifact.
  - rank2 updates about 15 elements per column per pair one at a time. That is 1.19e7 element-wise updates, plus 7.5e5 on column k+1, each a non-inlined call.
  - `fma_e` uses static buffers with memory barriers, a masked store, then a full vector load (store-forwarding).
  - Host proxy (L2-resident orders, `g1l2.c`): rank2 is 3.2x slower than base at order 96 and 1.8x slower at order 224. That is about 13-17 ns per element-wise update on the host.
- **rank2b, the new arm:**
  - It batches the column-end FMA-class updates (one 8-lane FMA per batch, with flushes between steps k and k+1).
  - It does step k on column k+1 with the base `dger` itself (same call shape, so the same classes).
  - It cuts the element-wise calls from about 15 to about 2 batched plus about 3 x87 per column.
  - Host: 1.23x at order 96 and 0.83x at order 224, against base.
  - Exactness: equal on the KNC-class host emulation (50 cases, normal and `-DEXAGGERATE`), 4/4 seeded mutations caught, and the order-1728 solve equal on the host.
- **Arithmetic on the miss:** the measured arm is 3.4 ns per update in the region. Fitting base = memory + rest and arm = memory/2 + rest + element-wise, with element-wise about 0.2-0.7 ns per update, gives a memory-scaled part of about 2.0-2.8 ns and a part that is not memory-scaled of about 1.3-2.1 ns per update.
  - The 1.8x prediction assumed the whole base was memory-bound. That was only about half true.
  - The part that does not shrink is the per-update issue and L2 x-vector traffic: the base re-reads x from L2 for every column, and the arm reads x_k and x_k+1 from L2 for every column, the same 8 B per update.
- **Round-3 diagnostics:**
  - G1 base, rank2 and rank2b at order 1728. Prediction for rank2b: 4.6-5.6 s, 1.28-1.56x.
  - G1L2 at orders 96 and 224, which separates the bulk per-update cost from the element-wise cost.

**N7.**
- **Flip:** flip_block takes 9.36 s of the 20.10 s single-thread run (47%).
- **vert2 is void:** passes = 3 takes the specialised `fast_gaussian_blur<T,P>` (boxes[0..2]). vert2 patched the unused N-template loop, so its +0.0 s says nothing about the vertical passes. `vert3` patches the three transposed passes of the path that is actually used; it is in round 3.
- **The S16-273 7.71 s base was not single-thread.** It was built by `gcc-knc-16.2.0-6`, whose code honours the `#pragma omp` regions: 140 `GOMP_parallel` calls in its asm, none in the current build. The current single-thread 20.1 s agrees with the census (19.93 s).
- **Re-model:**
  - The fusion removes both flips and replaces the three transposed horizontal passes (cost H_t, measured by vert3) with three vertical passes on the original layout (V).
  - The vertical passes vectorize across columns with int accumulators, so V is about 0.1-0.5 s.
  - T_arm = 20.1 - 9.36 - H_t + V, which is about 8.5-10.5 s for H_t of 0.5-2.5 s. That is **1.9-2.4x**; at d = 0.6 it is about 1.4x. It clears 1.10x.
- **Exactness rule for the arm:**
  - The base horizontal pass is scalar x87: `fild acc; fmul iarr; fadd 0.5; fistp` (truncating).
  - acc*iarr + 0.5 is exact in extended precision (acc <= 255*(2r+1), iarr is a float), so the vertical arm must compute it exactly too (in double) and truncate.
  - Mirror borders as the row version.

**N5:** 1.38x over l3, slightly below the 1.45-1.65x prediction, and exact. The pair loop is at 34/32 issue cycles per update; the remaining gap is the per-row guard and lookahead work plus the row k+1 and row k passes.

**Compiler work (step 4, sized with the card results):**
**HARD REQUIREMENT for every pass below (accepted by the lead, LEAD-ANSWER-4): every statement keeps the base build's evaluation class (vector or scalar, and precision).** A transformation that moves a statement between vector single/double and scalar x87 extended, or that changes the code generated for statements it does not transform (for example by changing a storage class), is not legal, even when the transformed arithmetic is identical. S2 pull (bcond_driven and diagno moved to x87) and G1 (the x87 tail of the f2c dger) are the measured cases.

1. **Shifted producer-consumer fusion with array contraction** (S2 class: 1.82x measured, exact). About 2,000-3,000 lines, plus 300-500 for LTO deadness of module arrays.
   - The pass must keep every statement's evaluation class (vector single or double, or x87 extended) as in the base build.
   - Where it changes a storage class (S2's pointer swap), other routines' codegen changes. So the in-place ring form is the one to generate.
2. **Outer-loop pair fusion with lookahead and runtime guards** (N5: 1.38x over l3, exact). It needs a guard on `dist[k][k] >= 0` and `dist[k+1][k+1] >= 0` with versioning to the original loop, and the hoist of `dist[i][k]` before the pass. About 1,500-2,500 lines within one function. G1's form is the same idea, but it runs across f2c BLAS calls with pivot-dependent swaps; it remains a library route (rank-2 or blocked `dgetf2`), not a pass.
3. **Transpose-blur-transpose to a vertical pass** (N7, round 3 if approved). This is an idiom rewrite of one program, about 1,500-2,500 lines. An alternative with wider reach is a faster `flip_block`, because flip alone is 47% of T1: vectorize byte transposes in GCC-KNC.
4. **Fortran CONTIGUOUS-pointer stride-1 and pointer alias facts** (the S17C probe above). About 200-400 lines.
5. **PNG one-pass scoring:** 1.042x measured, below the bar. Not recommended.

## Round 3 card results and round-4 analysis (2026-12-06)

Card results (LEAD-ANSWER-5: one pack of 4 jobs, boot b5e1dacd, LF rerun; medians of 3, G1L2 from reps 1-2 because rep 3 is noisy):

| Job | Base s | Arm s | Result | Predicted | Output |
|---|---|---|---|---|---|
| G1 rank2b | 7.25 | 5.27 | **1.37x** | 1.28-1.56x | EQUAL |
| G1 rank2 | 7.25 | 6.04 | 1.20x | 5.95-6.05 s | EQUAL |
| G1L2 order 96 | 8.29 | rank2 16.07, rank2b 13.60 | 1.94x / 1.64x slower | 1.5-3.5x / 0.8-1.4x | EQUAL |
| G1L2 order 224 | 7.07 | rank2 9.44, rank2b 8.13 | 1.33x / 1.15x slower | 1.2-2x / 0.7-1.0x | EQUAL |
| N7 vert3 | 20.07 | 21.63 | H_t = **1.56 s** | 0.5-2.5 s | EQUAL |
| S2 nvd | 12.98 | 13.10 | DIFF diagno.dat only | same | as predicted |
| S2 pull | 12.98 | 8.26 | 1.57x | - | DIFF diagno, prof_i, prof_j, u_med, probe; diagno differs from nvd's |

**S2 pull: the cause is `bcond_driven` under pointer storage (asm and source, no card time).**
- **Arithmetic and data flow are the same as base.** Host builds (SSE single, no x87): base, pull, pullma and ring are EQUAL on all six files. Pull reads only `a` (the eight moving populations at the upstream neighbour, `a19` at the cell) and writes only `b` and `a19(i,j)`, after reading it in the same iteration. No population is read after it was overwritten in the same step. Every halo cell that pull reads (corners included) is written by `bcond_driven` in every step, as in base, where `movef` reads the same cells.
- **What changes on KNC is the evaluation class of routines outside the fused loop.** `-DFUSED` makes every population a `pointer, CONTIGUOUS` module array, and GCC-KNC does not vectorize their loops:
  - `bcond_driven`: base is vector single (220 vector ops). Under FUSED it is scalar x87 (48 vector ops left, the moves). `force = u00/6.0` is computed by `fdivs` and kept on the x87 stack, then `a12(j,m) + force` and `a03(j,m) - force` are done with `fadd/fsub %st(1)` in extended precision and rounded once. Base rounds `force` to single and adds in vector single. The lid populations differ from step 1, so every later field differs: prof_i, prof_j, u_med and probe.
  - `diagno`, `prof_i` and `prof_j` also go to scalar x87 (diagno: 394 to 18 vector ops). That is why pull's diagno.dat differs from both base and nvd.
  - The collision kernel itself has the same class: `col_pull` and base `col` compile to the same op counts (114 FMA, 9 rcp, 135 add/sub; V16SF).
- **Round 2 ring comparison:** the round-2 driver stopped at the first differing file, but ring had no difference, so all six files were compared and were equal. Pull's round-2 report (diagno.dat) was only its first difference. Ring is rerun in round 4 on the all-files driver.
- **pullma (round 4):** the same `col_pull` on the base's allocatable storage, with `move_alloc` swapping `a` and `b` (O(1), no copy) and `movef` removed as in ring. Every object except `col.o`, `propagation.o` and the new `col_pull.o` is byte-identical to base (53 of 56). Prediction: EQUAL on all six files, 7.9-8.4 s (1.54-1.64x).

**G1: what is left of the per-element cost, and the library route.**
- Residual (reps 1-2): rank2b costs 1.33 ms more per solve at order 96 and 3.2 ms more at order 224. Per trailing-column visit of a pair step (about n^2/4 visits per solve) that is 0.58 us and 0.26 us, about 300-700 cycles. The base's own work per visit at these orders is 6-14 vector FMAs.
- The cost is per column, not per element: the plan and its 8-row runs, 2-3 non-inlined calls (`bulk`, `fma_n`), the column-end batch through a static buffer (store, vector op, reload), the x87 tail calls and the deferred-swap bookkeeping. Halving A's traffic only pays when the trailing matrix does not fit in L2.
- **Library route:** a blocked `dgetf2`/`dgetrf` with `dgemm` changes the order of the sums, so it is not exact against base and is out. The rank-2 route can be exact at every order if it is guarded: pair steps only while the trailing column has at least 256 rows (trailing matrix over 512 KB, the L2). Below that, every step is the base's own step (the same `dger_` call), so small orders run the base code. At order 1728 the guard gives up 0.3% of the dger work ((256/1728)^3).
- **rank2g (round 4)** is rank2b with that guard (`-DS284_CUT=256`). Host KNC-class emulation: 50 cases EQUAL for cut 0, 40 and 256, normal and `-DEXAGGERATE`. Prediction: order 1728 5.20-5.40 s (1.34-1.39x); orders 96 and 224 within 3% of base.
- **A compiler pass must not slow down small matrices:** the same guard is the rule for a pass (version on the trailing size at run time).

**N7: P6 and the transpose-only arm.**
- **GCC-KNC vectorizer findings** (probes `probes/n7/*.cpp`, `-O2 -mphinix`):
  1. No byte vector modes and no widening uint8 loads, so every byte loop stays scalar (flip_block, a byte-wise vertical pass).
  2. int to float/double and float to int conversions do not vectorize.
  3. **C++ FP loops do not vectorize under `-std=c++17`:** the same loop vectorizes with `-std=gnu++17` (6 loops against 0) and in C. Strict ISO C++ implies `-fexcess-precision=standard`, and on this x87-scalar target that blocks the vectorizer. N7 is built with `-std=c++17`. This is general: it affects every C++ program built with a strict `-std`.
- **P6 avoids all three.** The vertical passes work on 32-bit words (four columns per word), add and subtract the four byte lanes in integer accumulators (V16SI), and get the output byte from a table of 255*(2r+1)+1 entries, filled with the base's own output statement for every accumulator value (one gather per lane group). The table is exact in any evaluation class: acc*iarr + 0.5 needs at most 48 bits and is exact in double and in x87 extended, and the truncation is the same. The byte path stays as the fallback (width not a multiple of 4, unaligned rows, other types).
  - Host: 256 cases EQUAL (8 images: 1-4 channels, widths 1-301, sigma 0.4-200) and blur.pgm EQUAL. Two seeded mutations in the word path (a table index and a lane shift) are caught on the 8 images and on blur.pgm. A third (0.4999 for 0.5 in the table statement) survives and is equivalent: acc/(2r+1) has no fractional part in [0.5, 0.5001) for r < 2500.
  - KNC asm: the step loop is 16 words (64 pixels) per iteration: 6 unaligned loads, 8 stores, 4 table gathers and integer ops.
- **Model (single thread, base 20.07 s, flip 9.36 s, H_t 1.56 s):**

| Arm | Removes | Adds | Twin | Predicted |
|---|---|---|---|---|
| P6 | both flips (9.36 s) and the three transposed horizontal passes (1.56 s) | three vertical passes V | static bound 92 cycles per 64 pixels at one line per gather (conditional_bound); host count on blur.pgm 6.05 lines per gather, so 92 + 4 x 5.05 x 7 = 233 cycles; `simulate` 158 cycles per iteration with zero data (unvalidated_scenario_estimate) | V = 786,432 iterations x 233 cycles = 0.15 s, range 0.15-0.45 s; **9.30-9.60 s, 2.09-2.16x** |
| flipt (32x32 tiles, scalar) | the miss-bound flips | F = tiled flips | static bound 6 cycles per byte; `simulate` 7.0 cycles per byte (unvalidated) | F = 2 x 16.8 M bytes x 6 = 0.16 s, range 0.16-0.85 s (TLB: a tile touches 64 pages); **10.87-11.56 s, 1.74-1.85x** |
| vectorized flip (modelled only) | the same | F_vec, memory-bound: 67 MB moved | - | F_vec 0.02-0.1 s; at most 0.8 s (7%) better than flipt |

- **Transpose-only alternative:** almost all of the flip's 9.36 s is locality (279 ns per byte: DRAM latency on every byte from L1-set, L2-set and DTLB thrashing at a 4096-byte stride over 256 rows). Tiling removes it; vectorizing the transpose adds at most 7% on top. No hand arm for the vectorized form: GCC-KNC cannot express it (finding 1), and inline asm with the uint8 conversions and a 16x16 transpose network is well over 60 lines for at most 0.8 s.
- **Compiler work, item 3 revised:** for N7 the general and cheap change is the locality of `flip_block` (loop tiling of a transpose copy: GCC's own loop-blocking is the natural place; no new legality question, a permutation copy has no arithmetic). It gives about 1.8x here. The vertical-pass rewrite adds the rest (2.1x) but is an idiom rewrite of one program. Findings 1-3 are separate GCC-KNC vectorizer gaps; finding 3 should be its own ticket.

## Round 4 results and close-out (2026-12-06)

Card results (LEAD-ANSWER-7: one pack of 4 jobs, boot b5e1dacd, medians of 3). Every arm is EQUAL on every kept file:

| Arm | Base s | Arm s | Speed-up | Predicted | Verdict |
|---|---|---|---|---|---|
| N7 p6 | 20.01 | 9.31 | **2.15x** | 2.09-2.16x | hit |
| N7 flipt | 20.01 | 12.01 | 1.67x | 1.74-1.85x | slight miss |
| S2 ring | 12.94 | 7.11 | **1.82x** | 1.80-1.85x | hit (all six files now compared) |
| S2 pullma | 12.94 | 7.67 | 1.69x | 1.54-1.64x | above |
| G1 rank2b | 7.26 | 5.28 | 1.38x | 1.37x | hit |
| G1 rank2g | 7.26 | 5.28 | **1.38x** | 1.34-1.39x | hit |
| G1L2 g96 / g224 | 8.28 / 7.30 | 8.32 / 7.26 | 0.995x / 1.005x | within 3% | hit |

- **flipt's miss:** the tiled flips took 1.36 s, not the 0.16-0.85 s modelled. A 32x32 tile touches 64 pages (32 rows read, 32 written), the whole 64-entry DTLB, so page walks remain. Shorter tiles (16 rows) or 2 MB pages are the fix.
- **pullma is above its prediction:** vector `bcond_driven`, `diagno` and `prof_*` saved 0.6 s more than modelled. Pullma being EQUAL confirms the cause: pull's differences came only from the pointer storage moving other routines to x87.

**Compiler work, ranked by programs and strata reached.** The hard requirement above applies to every item: each statement keeps the base build's evaluation class. Sizes are lines of GCC code.

1. **Outer-step pairing with lookahead and runtime guards** (unroll-and-jam of two consecutive outer steps, one pass over the data): **2 programs, 2 strata.**
   - N5: 1.38x, a pass of 1,500-2,500 lines within one function, with versioning on `dist[k][k] >= 0` and `dist[k+1][k+1] >= 0`.
   - G1: 1.38x, as a library route, not a pass. The deferred row swaps and the per-element classes of the f2c `dger` call make it a library change (about 300 lines of C).
2. **Shifted producer-consumer fusion with array contraction, in-place ring form** (S2: 1.82x): **1 program, 1 stratum.** 2,000-3,000 lines, plus 300-500 for LTO deadness of module arrays.
   - The ring form is the one a pass generates. It keeps the base storage, so no other routine's code changes.
   - The double-buffer pull form (pullma, 1.69x) is legal only on unchanged storage. The `-DFUSED` storage switch is not legal under the hard rule.
3. **Transpose-copy tiling** (N7 flipt: 1.67x): **1 program, 1 stratum, but the most general form.** Any loop nest that copies a transpose gets it. It is a permutation copy, with no arithmetic and so no evaluation-class question. About 800-1,500 lines: recognize a transposing copy and block it for the L1, L2 and DTLB (tiles of 16 rows on KNC, from flipt's miss).
4. **Transpose-blur-transpose to a vertical pass** (N7 P6: 2.15x): **1 program, 1 stratum.** An idiom rewrite, 1,500-2,500 lines. It needs the integer word form and the table output, because of the vectorizer gaps below.
5. **Fortran CONTIGUOUS-pointer stride-1 and alias facts:** 200-400 lines. It enables the vectorizer on pointer-storage code such as S2 `-DFUSED`. It has no measured program of its own.
6. **PNG one-pass filter scoring:** 1.042x measured. Not recommended.

Separate GCC-KNC vectorizer gaps found here: no byte vectors or widening uint8 loads; no int/float vector conversions; C++ FP loops blocked under `-std=c++17` (lead ticket S17C-07).

- **G1's library route:** a rank-2 `dgetf2` that pairs consecutive steps only while the trailing column has at least 256 rows is exact at every order. It gives 1.38x at order 1728 and stays within 1% of base at L2-resident orders, so it never slows small matrices.
- **N7's form:** P6 is a vertical-pass rewrite of one program's blur (2.15x). flipt is the general transpose form, which any program with a transposing copy gets (1.67x here).
