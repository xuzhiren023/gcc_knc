# GCC-KNC on the card versus a same-era Kepler GPU

S16-91 · 2026-11-30

The comparison covers both frozen inputs for all 25 S14-09 development
programs. The measured card intervals start with the binaries and data
already on the Xeon Phi 7120P. The Kepler estimates charge CUDA context
creation in the fresh case and host/device copies in both cases. CUDA port
success rate is unknown because zero ports were attempted, so source lines
changed are also unavailable. [S14-09 comparison and captures](card-vs-x64-host.md#launch-to-exit-results)

Ten small cases favor the resident card against a fresh CUDA context.
The measured card times are 3.8–15.8 ms, below the model's 20 ms startup
floor. These are millisecond-scale startup advantages. All ten become
unclear with a warm context or with symmetric staging costs, leaving no
demonstrated compiler or compute advantage. Small NPB-EP favors Kepler
in both models. The x64 CPU control beats four other small cases.

For large inputs, eight favor Kepler with a fresh context and nine with
a warm context. Of the rest, the measured x64 CPU is faster than the card
in eleven fresh comparisons and ten warm comparisons. Six remain unclear
under either context. Large nbody is faster on the measured x64 CPU alone
and the CUDA verdict depends on how the port schedules steps. Large
Jacobi-2d has one eligible serial card capture and stays out of the
Kepler win count. The hybrid Kepler estimates include host work, so they
leave the GPU's incremental contribution over x64 unquantified.

## Hardware and comparison boundary

| Model | Era | GDDR5 capacity | Peak GB/s (ECC off) | Peak FP64 / FP32 TFLOP/s | Host link |
| --- | ---: | ---: | ---: | ---: | --- |
| Tesla K40 | 2013 | 12 GB | 288 | 1.43 / 4.29 | PCIe 3.0 ×16 |
| Tesla K20X | 2012 | 6 GB | 250 | 1.31 / 3.95 | PCIe 2.0 ×16 |

Use the K40 as the primary historical reference because it is the 2013
double-precision Tesla and has the stronger host link. The K20X provides a
sensitivity comparison. GPU Boost, ECC, negotiated PCIe generation and the
host platform can change achieved rates. No driver or CUDA version was selected
for an experiment. Where published settings were available, they belong to
the respective study below. [NVIDIA Kepler datasheet, p. 2][spec] ·
[K40 introduction][k40] · [K20X announcement][k20x]

The card time is the fastest eligible median of serial C, fixed-team E and
default-team Eauto, all on unchanged application source under the S14-09
numerical contract. These are selected configurations, with different worker
counts across rows. Fixed teams use the indicated worker count, C uses a
single worker, and the default team can use 240. The production 7120P runner
exposes up to 60 compute cores from 61 physical cores, with four hardware
contexts per core. The nominal 1.238 GHz and physical core count are verified
for the production model in R15 Table I p. 1619. The runner policy comes from
the `runner_compute_cores` audit in the machine file. The main captures use
GCC-KNC `7fabe5e308c`. The large Jacobi value (C†) is a single corrected
serial capture, and small HPCG has no eligible measurement. Clox uses the
geometric mean across nine script launches. [Machine inputs](knc-machine.yaml) ·
[R15 and source status](knc-references.md) ·
[Capture configuration](autopar-ablation.md) ·
[S14-09 timing and exceptions](card-vs-x64-host.md#machines-builds-and-timing)

The resident card launcher measures from fork through waitpid, with the
binary and input already uploaded. Host-side dispatch, SSH staging and
post-exit return of results sit outside that interval. The GPU scenario
starts on its host with the frozen files already locally available. It
charges GPU launches, PCIe transfers, in-process verification and local
output. The fresh case includes context creation, and the warm sensitivity
excludes the 20–250 ms startup term while keeping launches, transfers and
host work. Neither interval includes external result comparison. The
archive does not provide a matched per-invocation card dispatch and
staging time. For a symmetric host-to-accelerator boundary, add that
nonnegative cost to the resident card time. Each resident card advantage
is unclear under this boundary (asterisks in the table). [S14-09 timing](card-vs-x64-host.md#machines-builds-and-timing) ·
[Resident launcher boundary](../../tools/corpus/README.md)

A valid port would retain the benchmark's own checks and S14-09's output contract,
including all materialized arrays and required printed results. The original
NPB checks, numerical tolerances on captured arrays and exact-output
requirements apply where specified. Preserve reduction order or show the
original check still passes. Use the same HPCG residual and fixed CG set,
the complete rendered output at Q1's specified tolerance, Bullet's
existing progress check (which does not validate physics state), and an exact
round trip through a zlib-compatible stream. The file materialization
for STREAM in particular writes every final array, about 403 MB on the large
input. [Per-program output contracts](card-vs-x64-host.md#hobbyist-changes-and-output-contracts) ·
[STREAM output driver](../../tools/corpus/stream_capture.c)

## Historical GPU evidence

Figures below are published observations of those implementations. Expert
results are upper references for the performance a crude port might attain
on the *published* work. They are mostly warm kernel or benchmark-phase
figures. A proxy with different arithmetic, input, or verification cannot
bound launch-to-exit time for the frozen program. Software version means the
named implementation when the authors give no release identifier.

| S14-09 program | Published historical result and scope | Implementation and comparability |
| --- | --- | --- |
| STREAM | K40 249 GB/s, K20X 209 GB/s, STREAM Triad. ECC-on figures are 218 and 182 GB/s. | Tuned CUDA study, device steady state. Different version or input size from STREAM 5.10 with full result capture. [Phillips and Fatica, Fig. 4][hpcg] |
| NPB-CG | Class A NPB took 0.94 s on K40, 0.59 s on GTX Titan and 1.41 s on KNC 5110. Expert OpenCL and OpenACC ports both took 0.36 s on K20. | The paired results use compiler-generated Fortran-DVMH NPB 3.3 (CUDA 8.0, GPU ECC off). R32 verifies the production-model 5110 result, stepping unspecified. In the separate expert FP32 HISQ CG test, K40 and 7120P reach about 1.4× and 1.2× K20 throughput. R33 verifies ECC on, K40 boost at 875 MHz, CUDA 6.0 and hand-written KNC intrinsics with ICC 14.0/MPSS 3.3 on a production-model 7120P, stepping unspecified. [DVM System (2017), R32, Table 1][dvm] · [Xu et al. (2015), Table 1][npb] · [Kaczmarek et al. (2014), R33, §3, Fig. 4][hisq] |
| NPB-EP | K40 0.12 s and KNC 5110 0.77 s for class A. Tesla K20 class A, 0.27 s OpenCL and 0.49 s OpenACC, benchmark phase. | NPB 3.3 Fortran-DVMH with the verified production-model KNC configuration above, and the expert Xu ports. The same class offers a useful scale for batch generation. [DVM System (2017), R32, Table 1][dvm] · [Xu et al. (2015), Table 1][npb] |
| NPB-MG | K40 0.16 s and KNC 5110 0.54 s for class A. Tesla K20 class A, 0.13 s OpenCL and 0.24 s OpenACC, benchmark phase. | NPB 3.3 Fortran-DVMH with the verified production-model KNC configuration above, and the expert Xu ports. Application costs outside those timers are extra. [DVM System (2017), R32, Table 1][dvm] · [Xu et al. (2015), Table 1][npb] |
| NPB-IS | Tesla K20 class A, 0.04 s OpenCL and 0.06 s OpenACC, benchmark phase. | Expert NPB ports, with separate serial key generation or final verification outside timed ranks in the frozen program. [Xu et al., Table 1][npb] |
| HPCG | K40 26.7 GFLOP/s and K20X 23.1 GFLOP/s, ECC off. | Expert CUDA HPCG with graph coloring and custom ELLPACK. The score includes convergence and optimization overhead under that release's rules. The local HPCG 3.1 launch runs fixed work at 16³ or 104³. [Phillips and Fatica (2014), Fig. 3][hpcg] |
| Q4, PB-gemm | K40m about 1.20 TFLOP/s FP64 DGEMM at base clock with ECC on. | Expert cuBLAS 7.5 throughput reference. Q4 has six small products, transpose choices, padding and output checks. PB-gemm uses PolyBench/C 4.2.1-beta with in-place, ordered accumulation. [NVIDIA CUDA performance report, DGEMM][dgemm] |
| PB-atax, spectral-norm | K20c DGEMV approaches 43.8 GFLOP/s in the large-matrix limit, ECC off. | Expert KBLAS and cuBLAS 5.5, Fig. 9 and Table 4. Dense matrix-vector proxy. ATAX does two passes and spectral-norm generates matrix entries and divides inside the loop. [Abdelfattah et al.][gemv] |
| PB-cholesky | K40c about 640 GFLOP/s for full-GPU DPOTRF near order 10,240, read from the plot. | Dong et al.'s own expert all-GPU factorization, with MAGMA hybrid as comparator. The frozen input is much smaller. [Dong et al. (2014), Fig. 11][potrf] |
| PB-ludcmp | K40 40.6 ms for Rodinia LUD at 2,048, versus 111.1 ms for the Futhark port. | Expert shared-memory-blocked reference and compiler-generated GPU code. Local n=512 LU also has triangular solves. [Henriksen (2017), §10.1, Table 4][rodinia] |
| PB-jacobi-2d | GTX 680 (Kepler family, smaller GK104) 0.23 ms hand-tuned versus 0.37 ms hand-specialized for one 2,048² FP32 Jacobi kernel. | 2014 CUDA implementations of the same stencil family. The local program iterates two FP64 sweeps and captures an array. [Köster et al., Table 2][jacobi] |
| PB-heat-3d | K40 179.0 ms for the Parboil default 3D stencil, 253.7 ms for Futhark. K20X reaches about 1.5–2× the sample KNC on tuned stencils and about 1.3–1.5× without data reuse. | Parboil uses different boundaries and precision. R34 verifies the pre-production 7110A sample card, stepping unspecified. The reported 188 GB/s on K20X used bandwidthTest, and the 159 GB/s on MIC used STREAM. [Henriksen (2017), §10.1, Table 4][rodinia] · [Gan et al. (2014), R34, §§III.A and III.C, Table II, PDF pp. 2–3, and §VII, PDF p. 7][stencils] |
| MilkyWay-Nbody, nbody | K40 559 ms for the 100,000-particle Accelerate N-body workload, 127.6 ms for Futhark. | Expert high-level GPU implementations. MilkyWay spends most of the large input in sampling. The Benchmarks Game program has five bodies and one million dependent steps. [Henriksen (2017), §10.1, Table 4][rodinia] |
| fannkuch-redux | K40m about 150 million nodes/s for the tuned BP-DFS queens15 case. | Pessoa's CUDA backtracking implementation, Fig. 12a at 128 threads/block. Search nodes are only a proxy for variable-length permutation/flip work. [Pessoa][permutation] |
| Q1 | GTX 680, 245.4 million diffuse rays/s for the Conference scene. | Expert BVH traversal, 2012 Kepler addendum to the Aila–Laine traversal code. Traversal throughput alone omits the frozen driver’s shading, recursion and output. [Aila et al., Table 1][ray] |
| Q2 | K40 249 GB/s device Triad. | Tuned STREAM proxy for disjoint vector loops only. It says little about overlapped buffers, the ordered dependence or the driver's reference checks. [Phillips and Fatica, Fig. 4][hpcg] |
| tramp3d-v4 | K40 2.894 s for the Rodinia CFD reference on fvcorr.domn.193K. | Reference GPU code compared with Futhark's 3.488 s. An explicit fluid-update proxy with a different mesh, work and verification. [Henriksen (2017), §10.1, Table 4][rodinia] |
| Bullet | GTX 680, roughly single-digit ms per frame in the lower-body-count chart of Coumans’ 2013 demonstration. | Author's preliminary OpenCL rigid-body pipeline, 1,000 stacked bodies on smaller Kepler. Different solver/scenes and per-frame boundary. [Coumans, Performance slide][bullet] |
| Q6 | K40c up to 64 GB/s for the 8-character DRK pattern. | Expert string matcher and regular byte-stream traversal proxy. The generated lexer pays for short records and host formatting. [Ashkiani et al. (2016)][lexer] |
| SQLite | K40 over 240 GB/s for a MapD filter/count query on a GPU-resident column. | Expert LLVM-generated column scan. SQLite also has recursive generation, state updates, B-tree work and transactions. [Şuhan and Mostak (2015)][sqlite] |
| zlib | K40 Gompresso roughly 2× the block-parallel multicore zlib decompression comparator on two datasets. | Expert LZ-family decoder with its own stream format. The comparison covers decompression. [Sitaridi et al. (2016)][zlib] |
| clox | K20m Jacc averaged 19× serial Java across eight Java benchmarks. | Expert managed-language offload framework that compiles selected regions into GPU kernels. Single-script interpreter timing is unavailable. [Clarkson et al. (2017), §4][jacc] |

## Model

One region is charged per case as described below. The accounting unit is one
frozen invocation, except rows explicitly limited to a region. S16-64's large
serial card profiles attribute about 86% to CG's row loop, 72% to MG's `resid`
and `psinv`, 55% to EP's batch loop, 35% to IS's key count alone and 55% to
tramp3d's computational regions. These shares belong to that serial profile.
Their infinite-speed Amdahl caps are about 7.0×, 3.6×, 2.2×, 1.5× and 2.2× if
only those regions change and the remainder stays on the same card processor.
They neither price an x64 residual nor imply whole-program GPU acceleration.
Other matching region shares are unknown. MilkyWay large is unusual. Roughly
152.5 s of 153.2 s in S14-09 was initialization, so improving gravity alone
could save at most about 0.5% on that execution. [Frozen region
selection](autopar-target-population.md) · [S14-09 phase evidence](card-vs-x64-host.md#model)

| Term | Formula and inputs | Interpretation |
| --- | --- | --- |
| Device FP | `F / (eta_F × FP_peak)` | Modeled add/multiply work at the frozen FP64 precision. FMA peak counts two FLOPs. Divide, sqrt and special-function service use a separate estimate where possible. Integer-only rows use no FP term. |
| Device memory | `B / (eta_B × BW_peak)` | Low traffic assumes reuse, high traffic assumes less reuse. Bytes describe the listed implementation scenario, including device intermediates. Real transactions, ECC and cache residency can change them. |
| Host link | `D / BW_link` | Nonoverlapped sum of H2D and D2H with the same effective rate in each direction. K40 5–10 GB/s, K20X 3–6 GB/s, scenario assumptions for large blocks. Peak-term floor uses signaling after encoding, about 15.75 or 8 GB/s, before protocol overhead. |
| Launch and control | `L × 5–20 µs` plus any listed integer, dependency or special-function term | Dependent launches serialize. Independent arithmetic, memory and extra device terms overlap at the fast endpoint. The slow endpoint adds the extra term to the larger of the FP and memory terms. |
| Startup and host residual | 20–250 ms in the fresh case, zero for warm context, plus `0–H` for remaining host work | Startup is a sensitivity assumption. `H` is S14-09's verified unchanged one-worker -O3 wall median (or -O2 if needed) on the Z840, the study's proxy for the GPU system's host. The budget includes the old CPU kernel, setup, validation and output. GPU-specific repacking or slower storage could overrun it. |

The peak-term floor is `max(F/FP_peak, B_low/BW_peak) + D/PCIe_peak` under
the listed transfer schedule and traffic assumption. It is a partial
resource floor conditional on those inputs. Unknown traffic or span can
raise the estimate. The low and high columns apply efficiencies, launch,
extra device work and the host allowance as given above. Scoped ranges stop
at the region boundary, with their charged copy and launch where specified.
The measured columns refer to the card. GPU peak utilization requires a
comparable GPU measurement.

Regular/coalesced ports use 25–70% of bandwidth peak and 3–45% of FP peak.
Phillips and Fatica's tuned STREAM reaches about 84–86% of ECC-off peak.
Hand-specialized Jacobi reaches about 62% of hand-tuned stencil throughput.
Nugteren's naive K40m SGEMM hits 139 GFLOP/s, about 3% of FP32 peak and
1/22 of cuBLAS. The clBlas baseline is about one-sixth of cuBLAS. The 3%
endpoint carries the naive fraction into the FP64 model as a sensitivity
assumption. The 45% upper endpoint is an assumption for regular FP64
ports. Selected Xu OpenACC ports reach 54–100% of the OpenCL rate.
The irregular band (7–35% bandwidth and 2–20% FP peak) is an unanchored
sensitivity assumption. K40 copies at roughly 10 GB/s and K20 at roughly 5.7 GB/s in the Dell
CUDA 5.5 test. The K20X endpoints are inferred from its Gen2 link and that
K20 result. Kernels on a K40 in the launch-latency study incur several
microseconds of latency/setup. Fresh-process startup depends on host and
driver state. An earlier CUDA startup study reported 65–250 ms on its own
host. The 20 ms lower endpoint deliberately tests a faster startup. [CUDA
HPCG][hpcg] · [Jacobi comparison][jacobi] · [SGEMM tuning][sgemm] ·
[Naive SGEMM results][sgemm-naive] · [NPB ports][npb] · [PCIe test][pcie] ·
[Launch study][launch] · [Context startup study][startup]

### Per-program work and port feasibility

Inputs separated by a slash are small/large. `F` counts ordinary FP64
operations. `B` is modeled device traffic, `D` is total PCIe payload, and
`L` counts dependent launch or transfer groups charged as launches. The
rates above and the formulas below reproduce the comparison to rounding.
FLOP work counts and traffic scenarios come from the frozen build recipes
and drivers S14-09 used. Every row includes one clue about how a crude port
would preserve its input and output contract.
[Frozen inputs and source pins](autopar-target-population.md) ·
[S14-09 exact workload setup](card-vs-x64-host.md#machines-builds-and-timing)

| Program and language | Fixed work and dominant term in the modeled port | PCIe and launch assumption, with port feasibility |
| --- | --- | --- |
| STREAM, C | Three arrays of N=65,536 / 16,777,216 doubles and 20 rounds. F≈80N and B≈1,600N for the four operations. The small case allows 24N at the low end if reused. Device bandwidth and output dominate large. | D=24N back after device initialization, L=82 including support. Straight array loops. Returning all three arrays and writing them makes the headline sensitive to file I/O. |
| NPB-CG, Fortran | 1,400/14,000 rows, 15 solves, 26 matrix visits per solve including residual. Estimate 56/144 entries per row using the generated NONZER support (the large value is the squared support cap before duplicate removal). Each entry has 2 FLOPs and 12–20 logical bytes, less 1.5 MiB cache from the low-case matrix bytes per sweep. Sparse memory and reductions dominate. | Upload CSR plus vectors, D≈12×entries+8×(2N+1), L≈1,875 (five launches per inner CG step). Matrix construction remains on the host. The GPU can retain the sum order within each row. |
| NPB-EP, Fortran | 2²⁵/2²⁹ draws. Charge 3 ordinary FLOPs per draw as a lower-work proxy for scaling and the rejection calculation. Keep batches resident, B≈128 B to 128 B per 2¹⁷ draws for summaries. RNG integer recurrence and Gaussian log/sqrt dominate, estimated at 0.5–4 ns/draw effective GPU time from the class-A ports with a broader slow end. | D≈128 B for seed and result summaries, L=2. Run independent batches with the frozen stream, retain ordered combination and verification. |
| NPB-MG, Fortran | N=32/256, four cycles and F≈58×4N³ by the benchmark's operation convention. B≈64–192 B per cell per cycle for the staged stencil passes (small low case allows cache reuse down to 16N³). | Device-generated field, D≈128 B for parameters and norms, L≈120/192 from six launches per level per cycle. The port can extract the stencil and reductions while preserving class and final norm. |
| NPB-IS, C | 2¹⁶/2²³ keys, ten rank passes plus warm-up. Model 44–88 B/key, with small low traffic of 4 B/key if resident. F=N/A. Integer random draws, histogram and verification span get 2–20 ns/key effective time, anchored to the 2015 rank figures with allowance for extra work. | D≈128 B with device key generation and retained verification, L≈46. Integer histograms and prefix scans are plausible but hot-bin contention changes rates. |
| HPCG, C++ | 16³/104³ fixed set. The 51 top-level SpMVs visit `51(3N−2)³` entries at 2 FLOPs and 12–20 B per entry, less 1.5 MiB cache per low-case sweep. Only the top-level SpMV is priced. | CSR upload, 16N³ B vector round trip per multiply, 4(N³+1) B row offsets, L=51. Extracting SpMV is possible. Sparse ordered smoothing, validation, setup and any representation change require separate work to preserve the residual. |
| Q4, Fortran + C++ | Scale S=1/4, six products with dimensions 17S × 31S × 9S and padded leading dimension 40S. F≈12×17×31×9×S³, B≈6×(40S)²×8–32 B. Host checks and formatted output matter more than small GEMMs. | D≈6×32×(40S)², L=6. Keep padded sentinels, integer-exact values, transpose variants and reference computations. |
| PB-gemm, C | N=64/512. F≈2N³+N² if the row-invariant alpha product is reused. B≈32N² to 16N³+16N² for tiled or direct loads. Compute or inefficient loads dominate the device region. | D=32N², L=1. Straight kernel offload or tiling can preserve the per-element reduction order. |
| PB-atax, C | N=64/4096. Two matrix-vector products cost 4N² FLOPs. B≈16–24N² for large, small allows retention down to 8N². Memory and the matrix upload dominate. | D=8(N²+2N), L=2. Keep reductions and materialize the result. A full matrix transfer is charged. |
| PB-cholesky, C | N=64/512, F≈N(N−1)(N+1)/3+N(N−1)/2 ordinary FLOPs inside the factorization. B≈8N² to 8F+16N² depending on reuse. Sequential pivots and special operations make this a crude row/column schedule. | D=16N², L≈2N. The port must keep sqrt and pivot order. Dong et al.'s full-GPU DPOTRF rate reflects expert blocking. |
| PB-ludcmp, C | N=64/512, F≈2N³/3+2N² including solves. B≈8N² to 8F+16N². Ordered factorization is the device bottleneck with percent-of-peak and launch penalties. | D=16N², L≈3N. Porting requires staged factor updates, ordered solves and preserved divisions. |
| PB-jacobi-2d, C | 64²×10 / 512²×100 steps. U=2×steps×(N−2)², 5 FLOPs/update, B≈16–48U (small low case 16N²). Device memory dominates large. | D=24N², L=2×steps. The two sweeps map to separate kernels and retain fixed halos. |
| PB-heat-3d, C | 64³×10 / 64³×40 steps. U=2×steps×(N−2)³, 15 FLOPs/update before common subexpressions, B≈16–64U. Device memory and host setup/output matter. | D=24N³, L=2×steps. Retain floating-point precision and halo contents. |
| MilkyWay-Nbody, C + Lua | 40/400 particles, including 4/36 light. Initialization lower-work proxy only, at least 27 ordinary FLOPs per sampled particle outside the dynamic integrands, and 56–112 B/particle for one device-state materialization. Quadrature, rejection, root finding and special functions dominate. | Sample-only row has no explicit copy or launch charged because the CPU-side Lua and sampler/offload split is unknown. A full port would also need to preserve RNG order, tree evolution, progress through the workunit and the printed likelihood. |
| nbody, C | Five bodies, 1,000/1,000,000 steps. Each step has ten pairs and roughly 310 ordinary FLOPs including updates, plus ten sqrt and ten divides. A peak-rate calculation misses the sequential step dependency. | D≈560 B, L=steps in the one-kernel-per-step model. This is launch-dominated. A persistent single-block implementation avoids repeated launches, with unknown ordered divide/sqrt time. |
| fannkuch-redux, C | 7!/10! permutations and data-dependent flip counts. F=N/A, B≈128 B for minimal and final reduction state with permutation scratch in registers/local memory. Proxy range 1.5–75 million permutations/s uses 1/100–1/2 of the 150 Mnodes/s backtracking result. | D≈64 B, L=2. Rank-partitioned generation and reduction can preserve exact output. The integer proxy carries large uncertainty because a node is a different unit of work. |
| spectral-norm, C | N=100/1000, 40 dense implicit matrix-vector products and 40N² reciprocal terms. F≈80N² ordinary FLOPs, B≈8N×41 to 8×40N²+8N×40. Price divide and derived integer addresses with 5–200 Gterms/s as a sensitivity range (upper end allows reuse or precomputing each coefficient once). | D≈16 B if vectors initialize on device and scalars come back, L≈41. Port rows independently while preserving the inner sum and printed check. |
| Q1, C++ | 768/12,288 pixels, two spheres, depth cap of five. Charge 32 ordinary FP64 ops/pixel as a first-hit floor, B≈24–64 B/pixel and allow up to 0.3 µs/pixel for recursion and special arithmetic. | D=24 B/pixel for double RGB, L=1. A small driver can flatten the fixed scene and still has to match the checked hit/rejection paths and output. |
| Q2, C++ | Sum permitted lengths N=342/1,048,918. Offload six independent equal/disjoint batches per length. Charge 36N FLOPs and 384N device bytes. Keep four partly overlapping cases and the independent reference checks on the host. | D≈384N bytes from old input/output to result, L≈72/78. Transferring many small arrays and processing ordered overlaps on the host dominate offload costs. |
| tramp3d-v4, C++ | 16³×2 / 32³×10 cell-steps. The scoped estimate prices one double field read and write at 16 B/cell-step. Full field evaluation, Euler flux, abstraction changes and FP counts are unknown at this scope. | D≈16N³, L=steps for that one field only. A crude port may extract field evaluations, but full mesh and result contracts require significant restructuring. |
| Bullet, C++ | Seven scenes, 10/100 frames each. Contacts, broad-phase pairs, constraint-graph topology and iteration counts determine bytes and mixed arithmetic. Dynamic counts and an equivalent device representation are unknown. | Transfer requires per-scene state and results, sizes unknown. The crude-port task is a physics-engine port with more state than the progress check observes. |
| Q6, C | 9 / 36,864 independent lexer calls, integer branches within each record. B≈4 B/output plus up to 1,152 B for the record table, with integer span unpriced. | D=1,152+4×calls, L=1. Possible as one thread per invocation. Keep all printed statuses on the host in order. |
| SQLite, C | Two integer values per row for one 100,000-row aggregate, idealized B=1.6 MB excluding record metadata, index traversal and transaction work. The large deck also generates a 400,000-row temp table. F=N/A. | A GPU-resident scan proxy only, D≈24 B for count and two sums, L=1. A whole port needs VM, B-tree and transactional state or a different database engine. |
| zlib, C | 64 KiB / 8 MiB input, DEFLATE and inflate. One input read and one restored-output write give B=2N as a transfer-only floor. Match lookups, Huffman state and dependency costs are unknown without a compatible design. | D=2N if compressed bytes stay on device during the round trip. Retain stream compatibility and restored bytes. Arbitrary partitioning changes the output stream structure and may change work. |
| clox, C | Nine scripts (9,066/9,077 input bytes total). Source bytes are known. Dynamic bytecode, allocations, stack/control work and device traffic are unknown. F=N/A for interpreter dispatch. | No defensible PCIe or launch count for a crude implementation of the full language runtime. Concurrent independent scripts are a different launch boundary. |

## Per-program comparison

A modeled win clears a 15% margin against both GPU intervals and the card
spread. Warm verdicts subtract 0.020 s from the fresh low and 0.250 s from
the fresh high for complete models. Scoped estimates already exclude
startup. An asterisk marks a cold-context advantage over a pre-staged card
run. The symmetric boundary leaves every such case unclear. Startup
decides the small resident card wins. The upper roofline work, transfers
and host budget decide Kepler wins. Where the device comparison stays
unclear, `host CPU wins` means the card's observed low time exceeds the
measured x64 median by at least 15%. The measured x64
control uses unchanged one-worker O3 (O2 when needed), except MilkyWay,
whose applicable verified host timing uses the hobbyist changes after the
plain builds faulted. A ‡ flags a host spread that crosses the margin.
Other unclear cases have overlapping estimates or incomplete evidence.
[S14-09 controls and observed spreads](card-vs-x64-host.md#launch-to-exit-results)

| Program | Style | Input | GCC-KNC measured (s) | x64 CPU measured (s) | K40 peak-term floor (s) | K40 fresh estimate (s) | K20X fresh estimate (s) | Fresh verdict | Warm verdict |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: | --- | --- |
| STREAM | H | small | 0.0404 C | 0.218 O3 | 0.000105 | 0.0206–0.472 | 0.0207–0.472 | unclear | unclear |
| STREAM | H | large | 1.92 E60 | 4.37 O3 | 0.119 | 0.194–5.07 | 0.241–5.18 | unclear | unclear |
| NPB-CG | H | small | 0.206 E30 | 0.249 O3 | 0.000104 | 0.0297–0.567 | 0.0298–0.572 | unclear | unclear |
| NPB-CG | H | large | 4.07 E120 | 1.61 O3 | 0.0322 | 0.119–2.68 | 0.134–2.81 | Kepler wins | Kepler wins |
| NPB-EP | H | small | 6.35 C | 0.541 O3 | 7.04e-05 | 0.0368–0.929 | 0.0368–0.93 | Kepler wins | Kepler wins |
| NPB-EP | H | large | 101 C | 5.58 O3 | 0.00113 | 0.288–8.04 | 0.288–8.04 | Kepler wins | Kepler wins |
| NPB-MG | H | small | 0.0592 C | 0.171 O3 | 5.32e-06 | 0.0206–0.423 | 0.0206–0.423 | unclear | unclear |
| NPB-MG | H | large | 21 E15 | 1.81 O3 | 0.0149 | 0.0423–2.25 | 0.0455–2.27 | Kepler wins | Kepler wins |
| NPB-IS | H | small | 0.0872 C | 0.165 O3 | 9.18e-07 | 0.0204–0.417 | 0.0204–0.417 | unclear | unclear |
| NPB-IS | H | large | 11.6 C | 1.98 O3 | 0.00128 | 0.037–2.43 | 0.037–2.44 | Kepler wins | Kepler wins |
| HPCG | H | small | — | 0.357 O2 | 0.000294 | 0.000742–0.00685 (SpMV only) | 0.00105–0.0082 (SpMV only) | unclear | unclear |
| HPCG | H | large | 699 E120 | 59.2 O3 | 0.144 | 0.308–1.76 (SpMV only) | 0.421–2.16 (SpMV only) | host CPU wins | host CPU wins |
| Q4 | H | small | 0.0451 C | 0.106 O3 | 1.98e-05 | 0.0201–0.356 | 0.0201–0.356 | unclear | unclear |
| Q4 | H | large | 0.546 C | 0.17 O3‡ | 0.000316 | 0.0205–0.421 | 0.0209–0.422 | Kepler wins | Kepler wins |
| PB-gemm | S | small | 0.0114 C | 0.217 O3 | 8.78e-06 | 0.02–0.467 | 0.02–0.467 | card wins* | unclear |
| PB-gemm | S | large | 0.891 C | 0.281 O3 | 0.000721 | 0.0213–0.562 | 0.0219–0.568 | Kepler wins | Kepler wins |
| PB-atax | S | small | 0.00871 C | 0.202 O3 | 2.26e-06 | 0.02–0.452 | 0.02–0.452 | card wins* | unclear |
| PB-atax | S | large | 0.339 E15 | 0.343 O3 | 0.00946 | 0.0348–0.625 | 0.0439–0.644 | unclear | unclear |
| PB-cholesky | S | small | 0.0141 C | 0.218 O3 | 4.27e-06 | 0.0206–0.47 | 0.0207–0.47 | card wins* | unclear |
| PB-cholesky | S | large | 0.689 E120 | 0.63 O3 | 0.000298 | 0.0257–0.919 | 0.026–0.922 | unclear | unclear |
| PB-ludcmp | S | small | 0.014 C | 0.217 O3 | 4.29e-06 | 0.021–0.471 | 0.021–0.471 | card wins* | unclear |
| PB-ludcmp | S | large | 8.62 Eauto | 0.628 O3 | 0.000329 | 0.0284–0.945 | 0.0287–0.951 | Kepler wins | Kepler wins |
| PB-jacobi-2d | S | small | 0.0111 C | 0.199 O3 | 6.51e-06 | 0.0201–0.449 | 0.0201–0.449 | card wins* | unclear |
| PB-jacobi-2d | S | large | 0.716 C† | 0.313 O3‡ | 0.00329 | 0.0258–0.603 | 0.0268–0.609 | host CPU wins | host CPU wins |
| PB-heat-3d | S | small | 0.185 E15 | 0.28 O3 | 0.000664 | 0.0211–0.536 | 0.0216–0.537 | unclear | unclear |
| PB-heat-3d | S | large | 0.212 E15 | 0.282 O3 | 0.00146 | 0.0225–0.551 | 0.0232–0.555 | unclear | unclear |
| MilkyWay-Nbody | S | small | 15.4 E240 | 0.345 hobbyist | 7.78e-09 | 2.22e-08–2.22e-07 (initialization floor only) | 2.56e-08–2.56e-07 (initialization floor only) | host CPU wins | host CPU wins |
| MilkyWay-Nbody | S | large | 153 C | 1.72 hobbyist | 7.78e-08 | 2.22e-07–2.22e-06 (initialization floor only) | 2.56e-07–2.56e-06 (initialization floor only) | host CPU wins | host CPU wins |
| nbody | N | small | 0.00573 C | 0.0892 O3 | 2.52e-07 | 0.025–0.359 | 0.025–0.359 | card wins* | unclear |
| nbody | N | large | 2.09 C | 0.217 O3 | 0.000217 | 5.02–20.5 | 5.02–20.5 | host CPU wins | host CPU wins |
| fannkuch-redux | N | small | 0.00536 C | 0.0899 O3 | 4.51e-09 | 0.0201–0.343 | 0.0201–0.343 | card wins* | unclear |
| fannkuch-redux | N | large | 1.74 C | 0.457 O3 | 4.51e-09 | 0.0684–3.13 | 0.0684–3.13 | host CPU wins | host CPU wins |
| spectral-norm | N | small | 0.0103 C | 0.0908 O3 | 5.6e-07 | 0.0202–0.342 | 0.0202–0.342 | card wins* | unclear |
| spectral-norm | N | large | 0.0849 E30 | 0.297 O3 | 5.59e-05 | 0.0204–0.56 | 0.0204–0.561 | unclear | unclear |
| Q1 | C | small | 0.0227 C | 0.106 O3 | 1.23e-06 | 0.02–0.356 | 0.02–0.356 | unclear | unclear |
| Q1 | C | large | 0.173 C | 0.139 O3‡ | 1.97e-05 | 0.02–0.393 | 0.0201–0.393 | host CPU wins | Kepler wins |
| Q2 | C | small | 0.0158 C | 0.106 O3 | 8.79e-06 | 0.0204–0.358 | 0.0204–0.358 | card wins* | unclear |
| Q2 | C | large | 7.34 E30 | 1.1 O3 | 0.027 | 0.0627–1.44 | 0.0898–1.5 | Kepler wins | Kepler wins |
| tramp3d-v4 | C | small | 0.152 C | 0.137 O3 | 4.62e-06 | 1.72e-05–5.49e-05 (one field pass per step) | 2.17e-05–6.39e-05 (one field pass per step) | unclear | unclear |
| tramp3d-v4 | C | large | 2.54 C | 0.297 O3 | 5.15e-05 | 0.000128–0.000378 (one field pass per step) | 0.000167–0.000459 (one field pass per step) | host CPU wins | host CPU wins |
| bullet | C | small | 13 C | 0.834 O3 | — | — | — | host CPU wins | host CPU wins |
| bullet | C | large | 63.9 E240 | 3.54 O3 | — | — | — | host CPU wins | host CPU wins |
| Q6 | G | small | 0.00378 C | 0.093 O3 | 7.56e-08 | 0.02–0.343 | 0.02–0.343 | card wins* | unclear |
| Q6 | G | large | 0.963 C | 3.46 O3 | 9.95e-06 | 0.02–3.71 | 0.02–3.71 | unclear | unclear |
| SQLite | B | small | 1.74 E240 | 0.376 O3 | 5.56e-06 | 1.29e-05–4.22e-05 (one aggregate scan) | 1.41e-05–4.56e-05 (one aggregate scan) | host CPU wins | host CPU wins |
| SQLite | B | large | 3.47 E240 | 0.564 O3 | 5.56e-06 | 1.29e-05–4.22e-05 (one aggregate scan) | 1.41e-05–4.56e-05 (one aggregate scan) | host CPU wins | host CPU wins |
| zlib | B | small | 0.0188 C | 0.216 O3 | 8.78e-06 | 1.44e-05–3.27e-05 (data movement only) | 2.33e-05–5.12e-05 (data movement only) | unclear | unclear |
| zlib | B | large | 1.19 E15 | 0.329 O3‡ | 0.00112 | 0.00184–0.00419 (data movement only) | 0.00299–0.00655 (data movement only) | host CPU wins | host CPU wins |
| clox | B | small | 0.702 C | 0.212 O3 | — | — | — | host CPU wins | host CPU wins |
| clox | B | large | 11.7 C | 1.33 O3 | — | — | — | host CPU wins | host CPU wins |

## Results by stratum

Ratios use fresh GPU endpoints divided by the selected card median, with
one launch per step for nbody. The four tally fields count card wins at
the resident boundary (C), modeled Kepler wins (G), measured host CPU wins
when Kepler is unclear (H), and genuinely unclear comparisons (?). For
large Jacobi-2d, the fresh K20X slow end clears the 15% rule by about 2–3
percentage points against a single corrected serial capture (C†), with
no matched threaded arm. The large tally uses the measured host result
and leaves the Kepler verdict unclear in both contexts. [Style definitions](code-style-coverage.md) ·
[Jacobi capture](autopar-census-2.md)

| Style | Input | Complete modeled pairs | Median fresh GPU/card ratio range | Fresh C / G / H / ? | Warm C / G / H / ? |
| --- | --- | ---: | ---: | ---: | ---: |
| H | small | 6/7 | 0.291–5.97 | 0 / 1 / 0 / 6 | 0 / 1 / 0 / 6 |
| H | large | 6/7 | 0.0162–0.45 | 0 / 5 / 1 / 1 | 0 / 5 / 1 / 1 |
| S | small | 6/7 | 1.63–37 | 5 / 0 / 1 / 1 | 0 / 0 / 1 / 6 |
| S | large | 6/7 | 0.0366–1.09 | 0 / 2 / 2 / 3 | 0 / 2 / 2 / 3 |
| N | small | 3/3 | 3.74–62.7 | 3 / 0 / 0 / 0 | 0 / 0 / 0 / 3 |
| N | large | 3/3 | 0.24–6.6 | 0 / 0 / 2 / 1 | 0 / 0 / 2 / 1 |
| C | small | 2/4 | 1.08–19.2 | 1 / 0 / 1 / 2 | 0 / 0 / 1 / 3 |
| C | large | 2/4 | 0.0621–1.24 | 0 / 1 / 3 / 0 | 0 / 2 / 2 / 0 |
| G | small | 1/1 | 5.29–90.8 | 1 / 0 / 0 / 0 | 0 / 0 / 0 / 1 |
| G | large | 1/1 | 0.0208–3.85 | 0 / 0 / 0 / 1 | 0 / 0 / 0 / 1 |
| B | small | 0/3 | — | 0 / 0 / 2 / 1 | 0 / 0 / 2 / 1 |
| B | large | 0/3 | — | 0 / 0 / 3 / 0 | 0 / 0 / 3 / 0 |
| All | small | — | — | 10 / 1 / 4 / 10 | 0 / 1 / 4 / 20 |
| All | large | — | — | 0 / 8 / 11 / 6 | 0 / 9 / 10 / 6 |

### Card model check

The following resource ratios show how weak kernel floors can be against
matched card phases. They use S14-09's serial C region medians. The 7120P
per-worker DP FMA roof is 9.904 GFLOP/s inferred from
`nominal_core_clock`, `thread_issue_interval` and `vpu_arithmetic_rate`
with R15 Table I p. 1619 (production model), R01 pp. 19, 23–24 and R17
slides 10–14 (architectural descriptions), plus reported S6-03 production
arithmetic throughput. The 352 GB/s production-model memory interface ceiling
uses the R01 §2.1.8.2 p. 27 geometry, as cited by S14-09. Project
`stream_sweep2_bandwidth` and `stream_triad_baseline_bandwidth` are
reported empirical rates for their own production-card sweeps. The latter
is useful for STREAM sensitivity, with different traffic and thread count
from serial C. [Machine file](knc-machine.yaml) · [KNC source index](knc-references.md) ·
[S14-09 card phase calculations](card-vs-x64-host.md#model)

| Large region | Card time | Card peak-term or conditional floor | Floor / card time |
| --- | ---: | --- | --- |
| NPB-CG timed kernel, serial C | 42.193 s | 1.06 ms DP for diagonal-only work | 0.0025% FP. Sparse traffic and reduction dependencies are missing. |
| NPB-EP timed kernel, serial C | 101.415 s | 3.90 s thread-issue floor for the frozen RNG body | 3.85% issue. Scalar random-state and rejection/math service are additional limits. |
| HPCG benchmark CG phase, serial C | 225.116 s | 307 ms DP and 47.2 ms memory for top-level SpMV only | 0.136% FP, 0.021% memory. The peak-term maximum is 0.136%. No modeled smoother span. |
| MilkyWay initialization, serial C | 152.514 s | 1.09 µs DP from the ordinary-operation minimum | Below 0.000001% FP. The dynamic integrands and rejection work are missing. |
| STREAM four operations, serial C | about 5.44 s | 76 ms device interface on 26.84 GB logical traffic, assuming it reaches memory. About 164 ms at the empirical card Triad rate of 163.70 GB/s. | 1.4% at interface peak, 3.0% at empirical Triad rate. The empirical prediction applies to a different team. |

There is no candidate code change in this study. Matching the GPU ranges
against a future CUDA measurement would require pricing the remaining host
work and device span separately and passing the frozen numerical checks
before claiming a measured speedup.

[spec]: https://www.nvidia.com/content/PDF/kepler/Tesla-KSeries-Overview-LR.pdf
[k40]: https://nvidianews.nvidia.com/news/nvidia-launches-world-s-fastest-accelerator-for-supercomputing-and-big-data-analytics
[k20x]: https://nvidianews.nvidia.com/news/nvidia-unveils-worlds-fastest-most-efficient-accelerators-powers-worlds-no-1-supercomputer
[hpcg]: https://www.dcs.warwick.ac.uk/pmbs/pmbs14/PMBS14/Workshop_Schedule_files/8-CUDAHPCG.pdf
[npb]: https://www.researchgate.net/publication/268521444_NAS_Parallel_Benchmarks_for_GPGPUs_Using_a_Directive-Based_Programming_Model
[dvm]: https://dvm-system.org/en/performance-nas-nbp-3-3-2017/
[hisq]: https://arxiv.org/html/1411.4439#S3
[dgemm]: https://developer.download.nvidia.com/compute/cuda/compute-docs/cuda-performance-report.pdf
[gemv]: https://arxiv.org/html/1410.1726
[potrf]: https://icl.utk.edu/files/publications/2014/icl-utk-656-2014.pdf
[rodinia]: https://futhark-lang.org/publications/troels-henriksen-phd-thesis.pdf
[jacobi]: https://graphics.cg.uni-saarland.de/papers/koester-2014-ppl.pdf
[stencils]: https://www.comp.nus.edu.sg/~youy/publications/icpads2014.pdf
[permutation]: https://repositorio.ufc.br/bitstream/riufc/29142/3/2017_tese_tcpessoa.pdf
[ray]: https://research.nvidia.com/sites/default/files/pubs/2012-06_Understanding-the-Efficiency/nvr-2012-02.pdf
[bullet]: https://storage.googleapis.com/google-code-archive-downloads/v2/code.google.com/bullet/GDC2013_ErwinCoumans_GPU_rigid_body_simulation.pdf
[lexer]: https://escholarship.org/uc/item/2d46g741
[sqlite]: https://developer.nvidia.com/blog/mapd-massive-throughput-database-queries-llvm-gpus/
[zlib]: https://arxiv.org/abs/1606.00519
[jacc]: https://pure.manchester.ac.uk/ws/files/56393599/jacc_europar.pdf
[sgemm]: https://cnugteren.github.io/tutorial/pages/page1.html
[sgemm-naive]: https://cnugteren.github.io/downloads/GPU101_handouts.pdf
[pcie]: https://www.oscer.ou.edu/Symposium2014/oksupercompsymp2014_talk_gold_dell_20140924.pdf
[launch]: https://www.iue.tuwien.ac.at/pdf/ib_2016/hashed_links/p54PC0rcQOaqwqrCY_us.pdf
[startup]: https://www.macs.hw.ac.uk/~jh2054/downloads/andreasresios-msc.pdf
