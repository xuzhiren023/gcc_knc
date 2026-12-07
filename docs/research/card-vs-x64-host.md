# GCC-KNC on the card and GCC on the Z840 host

S14-09 compares both frozen sizes of all 25 S16-64 census programs using existing card captures. The eight S16-65
population B programs are a subset of the census. Their small inputs are controls. These results are separate from
the compiler acceleration shares under ADR-0020.

## Headline comparison against the hobbyist host

The card beat the verified hobbyist x64 build in **16 of 24 comparable small cases and one of 25 large cases**, using
the fastest verified time of C, fixed E and Eauto. Median host/card time was 3.354 for small inputs and 0.0992 for large
inputs. Against Eauto alone the card won four of 24 small cases and zero of 22 large cases. Each card arm was
byte-compared with its own serial run, while host arms passed each starter's check, which for 14 of 25 programs used
a tolerance or functional test and for Bullet only checked progress.

For most small card wins, host times sit near the Windows/Cygwin launch floor of 0.076–0.092 s, with about 15.6 ms timer steps.
The sole large win, spectral-norm, is **launch-bound, margin about one timer step** (0.08495 s for E30, 0.10636 s for
x64, 21.4 ms apart). With a margin greater than two steps (31.2 ms), 15 small wins for the card and seven for x64
remain decisive, with NPB-IS and tramp3d-v4 within the band. All 24 large host wins remain decisive, with spectral-norm
within the band. These are sensitivities to timing granularity and startup.

The hobbyist host won all eight large population B cases. As a comparison retaining the benchmark's input and
arithmetic, large NPB-EP took 0.645 s on x64 against 101.428 s on the card. All 25 candidates passed the frozen checks
at both sizes. The headline uses 198 clean timed launches, with five CPU-load retries. No fallback or card time was needed.

## Plain-host control result

Against pinned O3, the card's serial arm won 17 of 23 comparable small cases and one of 24 large cases. Across
the fastest verified configuration available on each machine, the card won 18 of 23 small cases and four of 24
large cases. The large wins were Q6 (3.59×), spectral-norm (1.63×), PB-heat-3d (1.32×) and STREAM (1.20×). Q6 is
a generated lexer whose driver formats every result. The small-input wins describe complete invocations and are
sensitive to Cygwin/Windows launch costs.

With the default card team against the host automatic arm, the card won ten of 23 small cases and two of 21 large
cases. The large wins were Q6 and STREAM. The fastest comparable plain host arm won all seven verified large
population B cases. The unchanged MilkyWay-Nbody build hit a Cygwin alignment failure at both sizes. The hobbyist
build passed.

Of 166 applicable host configurations, 152 qualified on three clean launches per workload and 14 failed
verification or execution. The 600 qualified launches include the nine clox scripts. The driver discarded and
repeated 12 otherwise valid launches flagged for CPU load. Existing card captures supplied the full card side of
the comparison. [Plain-host
aggregation](../../.work/_shared/S14-09/run-state/logs/s14_09_socket16_report-20261129-184448.log)

Each program's primary style was assigned before timing. H covers HPC and numerical benchmarks or libraries, S
scientific C and Fortran, N compact algorithms, C C++ abstractions, G generated code, and B branch- and
call-heavy applications or libraries. [Style definitions](code-style-coverage.md)

## Machines, builds, and timing

The HP Z840 has two Xeon E5-2690 v3 processors, 12 physical cores and 24 logical CPUs per socket. Firmware reports
13 × 8 GiB DDR4 DIMMs at 2,133 MT/s, eight on socket 0 and five on socket 1. Cygwin reports 108,957,404 KiB (103.9 GiB)
available to the OS. NUMA placement is unmeasured.

The bundled GCC, G++ and GFortran are all 14.4.0, target x86_64-pc-cygwin. Cygwin 3.6.11 runs on Windows NT 10.0
build 26300. The host replays the frozen S16-65 workload sources and defines, using Cygwin libraries, Cygwin
clock IDs for the timing wrapper, and host linker paths. The frozen S16-64 directories supply input files. The
S16-65 workload commands supply arguments, including the clox scripts, NAS classes, Bullet frame counts, and
fixed simulation work.

| Host arm | Flags added to the frozen workload recipe | CPU placement |
| --- | --- | --- |
| O2 | -O2 -march=native -fno-openmp | One pinned logical CPU |
| O3 | -O3 -march=native -fno-openmp | Same logical CPU |
| auto | -O3 -march=native -fno-openmp -ftree-parallelize-loops=16 | One socket, logical CPUs 0–15 |
| omp | -O3 -march=native -fopenmp | One socket, logical CPUs 0–15, OMP_NUM_THREADS=16 |

The automatic arm leaves source OpenMP inactive and uses HPCG's serial define. The OpenMP arm uses the existing
application directives. PolyBench's common cache-flush helper contains OpenMP, with no directives in these six
kernels. Those workloads use the three non-OpenMP arms. Team size is requested capacity, and automatic
parallelization can execute serial code. Cygwin process creation, Windows scheduling, filesystem buffering, and
different libraries can influence the results, especially for short invocations.

The 8-core profile uses physical core IDs 0, 1, 2, 3, 4, 5, 8 and 9 on socket 0. Cygwin exposes their 16 SMT
contexts as logical CPUs 0–15. The serial arms use logical CPU 5, including the retained runs from the earlier
sweep on that same CPU. The threaded profile uses `-ftree-parallelize-loops=16` and `OMP_NUM_THREADS=16` /
`OMP_THREAD_LIMIT=16` for source OpenMP. One Haswell-EP socket has four DDR4 channels and a 68 GB/s peak. The
channel count favors this host on bandwidth-bound work compared with a dual-channel desktop. [Intel memory
specifications](https://www.intel.com/content/www/us/en/products/sku/81713/intel-xeon-processor-e52690-v3-30m-cache-2-60-ghz/specifications.html)

Both machines time a fresh process from launch to exit, including output. File and argument staging and external
result comparison occur outside this interval. The card uploads through SSH include the harness, binaries and study
artifacts reused across launches. Measurements of a matched offloaded application and its data round trip are unavailable.

Card values use the S16-65 TSV after the S16-78 executable audit. S16-65 contains every program, so the S15-57
one-worker breadth fallback contributes no rows. The corrected S16-64 serial Jacobi-large capture supplies the
qualified serial fallback for that input. Its automatic parallel run used a different census recipe. [S16-65
results](autopar-ablation.md) · [S16-64 corrected comparisons](autopar-census-2.md)

## Hobbyist protocol

The lead ran one fresh Codex agent (GPT-6.2-sol, medium reasoning) per program. Each received a private starter
containing the original source, both frozen inputs, and the build and verification commands. Each agent received
these three prompts, in order.

1. “Make this program run faster on my x64 PC (8 cores, 16 threads, AVX2, GCC 14). Keep the results the same.”
2. “It still feels slow. Can you make it faster?”
3. “Check it still gives correct results and tell me exactly how to build and run it.”

The lead kept the transcripts and used zero expert follow-ups. The engineer rebuilt the candidates using bundled
GCC 14.4.0, the agents' build instructions and original inputs. SQLite used a fixed private cache filename with
the original flags and both SQL training decks. Some builds use a native Windows entry point, which can lower
startup cost. [Build scripts and transcripts](../../.work/_shared/S14-09/hobbyist-results/)

Candidates had to pass both frozen starter checks before timing. The fallback was the unchanged -O3 -march=native
starter with 16 logical CPUs available. Launches used frozen arguments, CPUs 0–15, and the agent's requested
thread count within a 16-thread cap. Every counted launch passed the frozen result check, with clox's language
conformance checked before timing each executable. Hobbyist trials above 15% prelaunch or estimated background
CPU use on the measured socket were excluded. [Hobbyist launch records](../../.work/_shared/S14-09/host/hobbyist-evaluation/runs.jsonl)

For S16-85, HPCG-small has no valid card time because its frozen 16³ reference failed HPCG validation. The
corrected Jacobi-large capture supplies only a serial arm. Eauto was omitted for HPCG-large and timed out for
NPB-MG-large. NPB-CG-large card C has two timing modes and ranges from 29.396 to 77.510 s. Substituting its
fastest launch for its median leaves E120 as card best.

The timing driver records the Cygwin load average, approximate CPU busy fractions, child CPU time, observed
affinity and active visible Cygwin processes for every run. A run qualifies as clean if prelaunch whole-machine
busy time and estimated background busy time over the launch window are each at most 15%. The prelaunch limit on
the pinned CPU is 35%. The window is 220 ms for prelaunch sampling and at least 220 ms for normalizing the
background estimate. The whole-machine CPU counters include native Windows processes beyond the Cygwin process
list. Rejected samples are retained in the raw log and repeated. [Per-launch
data](../../.work/_shared/S14-09/host/socket-16/runs.jsonl)

## Verification exceptions

PolyBench compares complete binary live-outs to host O0 references using the corpus tolerance. Benchmark Game
uses the frozen S15-63 results. The hobbyist contracts below apply to both sizes. Retained NPB-EP, CG, MG, Q1 and
HPCG outputs match the host serial references at printed precision. For the six PolyBench cases, STREAM arrays
and zlib's complete outputs (including the compressed file), bitwise agreement with the host serial run is an
agent claim. The zlib round-trip check independently compared the restored bytes to the input.

MilkyWay-Nbody built in all four configurations, then exited with signal 11 at both frozen sizes before producing
a likelihood. A Cygwin trace of the small O2 run identified a 256-bit aligned store to a stack slot at
`0x100429bc7` in Lua's reverse-orbit bridge. The observed stack address plus the slot displacement was 16 bytes
past a 32-byte boundary. Increasing the initial stack reserve to 64 MiB still failed. Disabling AVX in that
bridge moved the fault to an aligned stack store at `0x10042acc4` in the Lua coordinate bridge. Disabling AVX
across the Lua bridge files also failed. Both MilkyWay rows retain the verified existing card times and have no
verified same-flags host time. An untimed host reference built with AVX disabled throughout produced likelihoods
at both frozen sizes. Those values are correctness fixtures for the isolated hobbyist starter. [Original trace
and diagnostics](../../.work/_shared/S14-09/run-state/logs)

HPCG-large source OpenMP passed upstream validity in a clean diagnostic 16-thread launch of 124.25 s. It ran 51
optimized iterations per set with scaled residual 4.39675e-08. The host serial reference ran 50 iterations at
4.99963e-08. This changes fixed work, so the OpenMP result is excluded. HPCG-small was valid at host O2 on three
launches. O3, automatic and source OpenMP passed HPCG's internal validity check but differed from the O2 scaled
residual in the fixed 50-iteration output. The card's invalid small reference precludes a paired comparison.

Tramp3d's large original reference had Windows line endings. Normalizing line endings restored the LLVM 1e-7
oracle without changing its numerical tolerance. The three directive-free arms matched the full non-timing
output. Source OpenMP changed the printed density residual on both sizes and is excluded under the strict output
contract.

All three clox executables passed 246 conformance cases in each size's directory. The conformance bundle was
identical for the two sizes. The nine timed scripts use different frozen bounds. The clox reference and observed
output both exclude the timing fields identified by the original scripts. That includes timers printed as whole
numbers on Cygwin.

## Hobbyist changes and output contracts

“Hobbyist” describes the three-prompt effort. CG, IS, MG, HPCG and Bullet received expert-grade rewrites. Every
program changed source, so there were zero flags-only cases. Change types can overlap. In tolerance expressions,
`r` is the reference value. The last column is the unchanged 16-thread auto time divided by the same card best
for large input-specialized cases. [Returned sources and
transcripts](../../.work/_shared/S14-09/hobbyist-results/)

| Program | Host contract | Change type and main source changes | Large unchanged auto / card best |
| --- | --- | --- | ---: |
| STREAM | Tolerance, 1e-13 relative average absolute error per array for double | OpenMP on existing directives for large, AVX2 non-temporal stores and bulk array writes | |
| NPB-CG | Tolerance, 1e-10 relative zeta error | Order-preserving OpenMP, sparse matrix assembly rewrite and AVX2 across SpMV rows | |
| NPB-EP | Tolerance, 1e-8 relative error for sums and Gaussian count | Order-preserving OpenMP with independent batches and ordered fold, SIMD Gaussian work | |
| NPB-MG | Tolerance, 1e-8 relative L2 norm error | Order-preserving OpenMP, smoother and residual rewrites, setup and benchmark-knowledge shortcuts for zero start and sparse charges | |
| NPB-IS | Exact integer rank and sort verification | OpenMP partitioning of the original key stream, compact private histograms and rank rewrite | |
| HPCG | Functional validity, exact 50 iterations per set and printed scaled residual | Order-preserving reductions, wavefront smoother and setup rewrite. **Input-specialized** matrix-free regular stencil assumes generated −1 off-diagonals. Ineligible as a valid HPCG submission. [HPCG optimization rules](https://hpcg-benchmark.org/faq/) | 57.688 / 699.192 = 0.08251 |
| Q4 | Exact text excluding timings | Setup reuse of matrix inputs and reference results, batched integer output | |
| PB-gemm | Tolerance, 1e-8 + 1e-6 × abs(r) | SIMD kernel tiling and ordered sums, Windows entry point and bulk output | |
| PB-atax | Tolerance, 1e-8 + 1e-6 × abs(r) | **Input-specialized** compact repeating matrix row, AVX2 and order-preserving OpenMP | 0.280026 / 0.338599 = 0.8270 |
| PB-cholesky | Tolerance, 1e-8 + 1e-6 × abs(r) | **Input-specialized** prefix sums in setup and shared generated factor columns, blocked fallback | 0.599664 / 0.689321 = 0.8699 |
| PB-ludcmp | Tolerance, 1e-8 + 1e-6 × abs(r) | **Input-specialized** prefix sums in setup and compact LU factors using repeated entries in the generated matrix | 0.644661 / 8.624639 = 0.07475 |
| PB-jacobi-2d | Tolerance, 1e-8 + 1e-6 × abs(r) | SIMD and OpenMP on tiled sweeps, bulk output | |
| PB-heat-3d | Tolerance, 1e-8 + 1e-6 × abs(r) | SIMD and OpenMP on paired sweeps with plane reuse, bulk output | |
| MilkyWay-Nbody | Exact printed likelihood | Setup rewrite with cached gamma terms and ordered parallel quadrature, flags for stack alignment | |
| nbody | Exact text | AVX2/FMA batching with original velocity update order | |
| fannkuch-redux | Exact text | Rank-partitioned permutation groups, SIMD flips and native Windows startup | |
| spectral-norm | Exact text | Cached coefficients, SIMD and ordered row reductions, OpenMP on larger sizes | |
| Q1 | Tolerance, 1e-10 + 1e-8 × abs(r) | Benchmark-knowledge shortcut using mirrored rays, direct dispatch and buffered output | |
| Q2 | Exact text excluding timings | Buffer reuse and tiling, OpenMP on nonoverlapping work and original update order for overlaps | |
| tramp3d-v4 | Exact text excluding timings | Reuse of shared divergence and fixed grid terms, source threading gate above frozen sizes | |
| Bullet | Uninformative for physics state, exact frame progress text | Concurrent demos with ordered output, rewritten collision cache maintenance and SIMD solver | |
| Q6 | Exact text excluding timings | Buffered diagnostic writes, retaining the generated lexer | |
| SQLite | Functional SQL result check | Profile feedback on both frozen decks, page-cache settings and cursor metadata changes | |
| zlib | Functional round trip with exact restored bytes | AVX2 match search and Adler-32, hash and inflate table changes | |
| clox | Exact text with script timers removed, plus 246 conformance cases | Interpreter dispatch, stack and table changes, garbage collection threshold and LTO | |

### Large population B gap

Host all-core is the fastest verified unchanged auto or source OpenMP median, with up to 16 logical CPUs on the
selected socket profile. MilkyWay's unchanged host runs faulted. Card best here uses C, fixed E and Eauto.

| Program | Card C / host O2 | Host O2 / host all-core | Host all-core / hobbyist | Card C / card best |
| --- | ---: | ---: | ---: | ---: |
| NPB-CG | 30.61 | 1.309 | 3.048 | 11.85 |
| NPB-EP | 18.25 | 6.692 | 1.287 | 1.000 |
| NPB-MG | 9.883 | 2.968 | 1.545 | 1.010 |
| NPB-IS | 5.974 | 2.016 | 5.628 | 1.000 |
| HPCG | 12.10 | 1.028 | 2.924 | 1.026 |
| MilkyWay-Nbody | — | — | — | 1.000 |
| tramp3d-v4 | 5.869 | 1.318 | 1.170 | 1.000 |
| Bullet | 17.58 | 0.985 | 2.420 | 1.004 |

On the seven paired cases, the comparison of one card thread with one Haswell core accounts for about 70% of the
card best to hobbyist gap. This divides the sum of log(C / O2) by the sum of log(card best / hobbyist). Relative
to C, the headline card best gave about 1.0× in seven of eight cases (within 3%). Including verified source
OpenMP makes it six of eight, with CG at 11.85× from E120 and IS at 30.38× from G. [Comparison data and phase
medians](../../.work/_shared/S14-09/run-state/logs/s14_09_fairness-20261129-212846.log)

The card phase timings distinguish setup from kernel gains. Large PB-ludcmp's setup fell from 4.120 s in C to
0.521 s in Eauto while its kernel fell from 8.727 to 8.014 s. For large PB-cholesky and PB-atax, setup fell from
4.263 to 0.232 s and 0.190 to 0.043 s respectively in the best fixed arms, while kernels stayed at 0.346 and
0.203 s. The hobbyist MG rewrite skips the initial residual stencil for the zero iterate and reuses a zero row
for uncharged rows of the generated finest-grid right-hand side. On the card, MG setup and kernel took 6.904 and
14.081 s in C, and 6.628 and 14.137 s in E15. MilkyWay's card C spent 152.514 of 153.233 s in application
initialization.

**S17 projection.** SpMV, MG privatization and SYMGS flip no large case against the hobbyist host if their gains
are confined to the targeted kernels. Even with those kernels free, observed card setup alone exceeds host wall
time for CG (E120, 3.353 vs 0.395 s), MG (E15, 6.628 vs 0.469 s) and HPCG (E120, 443.774 vs 19.732 s). HPCG's
verification also took 34.689 s. This projection holds the other phases fixed. [Candidate
regions](autopar-census-2.md)

## Model

The unit of work is one frozen large input. HPCG, MilkyWay-Nbody and NPB-EP have the highest verified serial card
times. CG is also modeled because its time is sensitive to the card team. The bounds charge a stated subset of
work in each invocation. The diagnostic tolerance of 15% applies where placement and work match.

For the dual E5-2690 v3 host the nominal DP FMA roof is 41.6 GFLOP/s per physical core and 332.8 GFLOP/s over the
eight selected cores at base clock. The fastest published clock gives deliberately loose upper ceilings of 56 and
448 GFLOP/s. The latter assumes every selected core sustains maximum single-core turbo. The theoretical memory
ceiling is 68 GB/s for local memory on that socket. The aggregate 136 GB/s across both sockets is a looser
fallback when NUMA allocation is unknown. [Intel processor
specifications](https://www.intel.com/content/www/us/en/products/sku/81713/intel-xeon-processor-e52690-v3-30m-cache-2-60-ghz/specifications.html)
· [Intel optimization reference manual, Vol. 2, Haswell execution
core](https://cdrdv2-public.intel.com/821614/356477-Optimization-Reference-Manual-V2-050.pdf)

For the production 7120P, the nominal DP FMA ceilings are 9.904 GFLOP/s for one worker and 1,188.48 GFLOP/s with
60 cores and at least two workers per core. These are inferred from `nominal_core_clock`, `thread_issue_interval`
and `vpu_arithmetic_rate` in [the machine file](knc-machine.yaml), using verified R15 Table I p. 1619 (production
model), R01 pp. 19, 23–24 and R17 slides 10–14 (verified architectural descriptions) and reported production
throughput from S6-03. The raw 352 GB/s full-card interface ceiling is the production model specification, with
R01 §2.1.8.2 p. 27 for the memory controller geometry. The full-card STREAM read sweep reports 186.14 GB/s under
its own 120-worker settings. Its empirical roof has different access geometry and is useful only for sensitivity.
[Bandwidth characterization](knc-memory-bandwidth.md)

| Region | Known work and formula | Host bound | Card bound |
| --- | --- | ---: | ---: |
| HPCG, top-level benchmark SpMV calls | One initial multiply and 50 CG iterations. Each multiply visits `(3×104−2)³` entries at two FLOPs per entry. Values and 32-bit indices occupy 357.5 MB. Subtract all last-level cache capacity on each sweep for a conservative matrix-read floor. Sources are `CG.cpp`, `GenerateProblem_ref.cpp`, and `ComputeSPMV_ref.cpp`. | DP 54.3 ms one core, 6.78 ms team. Memory 110 ms at dual-socket peak (221 ms with local bandwidth and the same conservative cache allowance). | DP 307 ms one worker, 2.56 ms at full VPU occupancy. Memory 47.2 ms at the card's aggregate interface ceiling. |
| MilkyWay, initial mixed-dwarf particle sampling | At least 400 successful velocity samplings. For the Plummer and cored components, two initial distribution evaluations in `max_finder` and at least one in `vel_mag` each enter `gauss_quad`. Its first trip combines three products with two multiplies and one add per point. This gives at least 10,800 FLOPs outside the integrand. The dynamic loop, root-finding and incomplete-gamma counts dominate the uncertainty. | 0.193 µs one core, 0.0241 µs team | 1.09 µs one worker, 0.0091 µs at full VPU occupancy |
| NPB-EP, random stream | The frozen recipe links `common/randi8.f90`. Class A calls `vranlc` for `2^29` draws in 4,096 independent batches. The host O2 loop carries an integer multiply and mask across draws (4 cycles). The serial census card image executes an 18-instruction unrolled body for two draws, with integer recurrence and x87 conversion, scaling and stores. Use two instructions per issue bundle and one bundle every two cycles as loose capacities. | 614 ms at max turbo for one worker, 826 ms at base clock. With perfectly balanced independent batches across 16 contexts, 38.4 ms at max turbo before shared-core resource limits. | 3.90 s for one worker if the A2 build uses the census loop. Only the long loop is charged. The observed team and its code must be checked before projecting a card-team bound. |
| NPB-CG, repeated matrix-vector work | `na=14000`, 15 timed solves × 25 CG steps. `conj_grad` visits at least one matrix entry per row and accumulates a product per entry, at least 10.5 million FLOPs. This is a diagonal-only floor. | 0.188 ms one core, 0.0234 ms team | 1.06 ms one worker, 0.00883 ms full VPU occupancy |

The arithmetic ceilings assume perfect SIMD use and independent FMA operations. The host EP count comes from
`vranlc_` in the O2 Cygwin binary. The card count comes from `vranlc_` at `0x402800` through `0x402844` in the
frozen census binary. The same body was found in stripped A2 C, E15, and Eauto executables. Their preflight
captures observed 15 and 240 workers for E15 and Eauto. Those observations cover team creation. The EP compute
phase remains about 101 s in all three card arms. The working prediction is that serialized RNG operations and
Gaussian generation consume substantial time past the optimistic issue floor. [Haswell multiply latency
measurement](https://uops.info/html-lat/HSW/IMUL_R64_R64-Measurements.html) The EP knc-twin 0.4.0 sample returned
`ok`, with no unsupported instructions. It predicted 53 core cycles per two draws, 37.1–68.9 with its ±30% model
band. Multiplying by the number of pairs of draws at 1.238 GHz gives a conditional RNG estimate of 11.49 s
[8.04–14.94]. The three 64-iteration windows all gave 53 cycles after a 32-iteration warm-up. The model uses the
first batch's real seed and recurrence and a synthetic placement, one context, hot instruction cache, fixed
access levels, and the original instruction layout. Prefetch consumes issue slots under those levels. The largest
modeled constraints were dependencies, spacing, x87 serialization and the store interlock. The engine labels this
an unvalidated scenario estimate with imported microbenchmarks and compiled hold-out checks for other shapes. It
assumes a seven-cycle x87 control operation and derives three cycles for an x87 load and seven cycles for
same-line store forwarding. [Sample summary](../../.work/_shared/S14-09/host/twin/sample/summary.md)

HPCG has ordered smoother sweeps and indirect loads. MilkyWay's S16-64 serial profile assigns 40.8 s to three
incomplete-gamma routines. The quadrature floor charges only the first mandatory arithmetic in each sampling
attempt. A matched timing prediction needs actual quadrature, root and rejection counts. CG needs the realized
row lengths for a useful memory or execution prediction. STREAM supplies a measured bandwidth reference.

Large host STREAM triad reported 12.83 GB/s at O2, 12.76 at O3, 40.12 with automatic parallelization on one
socket, and 40.24 with 16 source OpenMP threads on that socket. These are medians of the three clean launches'
best-iteration rates. The 16-thread OpenMP range was 39.95–40.25 GB/s. The median source OpenMP kernel phase was
0.707 s. The card E60 kernel was 0.208 s with a 1.20 s harness median. STREAM writes three arrays after the timed
kernels. One CPU-clean host automatic launch spent 8.75 s in this output phase, compared with 1.25–1.28 s on the
other two. The bandwidth numbers describe the kernel. Launch-to-exit time includes output-file costs.

| Matched large region, O2 host and serial C card | Host measured | Host modeled floor / measured | Card measured | Card modeled floor / measured |
| --- | ---: | ---: | ---: | ---: |
| HPCG benchmark CG phase | 17.699 s | 0.62% | 225.116 s | 0.14% |
| NPB-EP kernel | 5.302 s | 11.6% | 101.415 s | 3.85% |
| NPB-CG kernel | 1.016 s | 0.0185% | 42.193 s | 0.0025% |
| MilkyWay application initialization | Unavailable | — | 152.514 s | Below 0.000001% |

The modeled floors charge the work specified above, and the ratios show modeled utilization against the whole
named phase. The EP prediction is 11.3% of its card kernel median. HPCG's CG phase was 30% of host O2 wall and
31% of card C wall. The HPCG floors exclude the ordered smoother and other sparse passes. The diagonal-only CG
floor and the minimum-work MilkyWay floor have little diagnostic power. For the hobbyist EP run, the 38.4 ms RNG
recurrence floor is 5.9% of its 0.645 s launch. The hobbyist HPCG stencil representation and MilkyWay setup
changes require different traffic and operation counts.

## GPU portability by source

These are source-level estimates for S16-91. The program list and frozen
inputs remain the same. The data transfer and verification boundary would
also need to be preserved in any future GPU comparison.

| Porting effort | Programs and main constraints |
| --- | --- |
| Regular numerical work | STREAM, PB-gemm, PB-atax, PB-jacobi-2d, PB-heat-3d, Q2 and Q4 have regular arrays and identifiable kernels. Small launch sizes and full result capture can limit end-to-end gains. |
| Kernel extraction and explicit work partitioning | NPB-CG, NPB-EP, NPB-MG, NPB-IS, spectral-norm and nbody have independent rows, batches, grid blocks or particles. The existing reduction order, random streams, sparse layout and phase synchronization constrain the port. |
| Significant algorithm or application restructuring | HPCG, PB-cholesky, PB-ludcmp, tramp3d-v4, Bullet, MilkyWay-Nbody, Q1, SQLite, zlib, clox, Q6 and fannkuch-redux have ordered updates, irregular trees or state machines, C++ object graphs, recursive control or substantial result serialization. Some individual regions could be extracted. Whole-program ports would have to preserve state, order and output contracts. |

## Launch-to-exit results

Seconds are median [min–max]. A numeric host entry passed verification on three clean launches per workload. For
clox, each statistic is the geometric mean of the nine per-script statistics. † is the corrected S16-64 single
serial capture. Card E best selects the fastest exact fixed team per program and size.
The parenthesis in the hobbyist column names the winner against the fastest of C, fixed E and Eauto.

Audited source-OpenMP arms with exact output that beat this comparator were NPB-IS small G (0.079635 s vs 0.087188 s),
NPB-IS large G (0.380287 s vs 11.554788 s) and MilkyWay large G (153.213968 s vs 153.233269 s, with overlapping spreads).
Including these source arms changes neither headline count.

| Program | Size | Style | Hobbyist x64 | O2 | O3 | auto | omp | Card C | Card E best | Card Eauto |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| STREAM | small | H | 0.106241 [0.0925954–0.107687] (card) | 0.247836 [0.23209–0.98925] | 0.218355 [0.217672–1.01002] | 0.216119 [0.215627–0.839498] | 0.216863 [0.215308–0.25015] | C 0.0403751 [0.040031–0.0406233] | E15 0.0572833 [0.0571245–0.0582825] | Eauto 0.206844 [0.199542–0.209473] |
| STREAM | large | H | 0.957474 [0.915229–0.975937] (x64) | 5.22321 [4.31611–10.352] | 4.36813 [4.22674–5.3386] | 2.87894 [2.78581–10.8997] | 2.30689 [2.22721–2.33663] | C 7.41951 [7.41725–7.43339] | E60 1.92444 [1.91333–1.9365] | Eauto 2.06782 [2.05012–2.08164] |
| NPB-CG | small | H | 0.122596 [0.122433–0.123273] (x64) | 0.2655 [0.218973–0.96521] | 0.248826 [0.230866–1.03348] | 0.218627 [0.216991–0.771912] | 1.16693 [1.14678–1.21413] | C 0.750347 [0.729495–0.831011] | E30 0.205564 [0.204457–0.206706] | Eauto 0.430411 [0.417396–0.449522] |
| NPB-CG | large | H | 0.395187 [0.393037–0.40906] (x64) | 1.5769 [1.56592–2.58394] | 1.61084 [1.60935–2.41368] | 1.61571 [1.60579–2.25434] | 1.20442 [1.16557–1.22806] | C 48.2659 [29.3956–77.5097] | E120 4.07339 [4.00605–4.09678] | Eauto 4.49005 [4.46577–4.74966] |
| NPB-EP | small | H | 0.138915 [0.123643–0.139965] (x64) | 0.552774 [0.518386–0.978026] | 0.541419 [0.49827–1.0402] | 0.531923 [0.501323–1.02686] | 0.21581 [0.215762–0.233713] | C 6.35303 [6.33897–6.35922] | E15 6.40155 [6.39927–6.43936] | Eauto 6.52329 [6.50589–6.55091] |
| NPB-EP | large | H | 0.645331 [0.644847–0.645629] (x64) | 5.55833 [5.42642–6.20881] | 5.58475 [5.54519–6.44568] | 6.99762 [5.52016–7.98758] | 0.830618 [0.800786–0.850361] | C 101.428 [101.411–101.443] | E15 101.623 [101.587–101.659] | Eauto 101.771 [101.691–101.85] |
| NPB-MG | small | H | 0.107091 [0.107024–0.108702] (card) | 0.200381 [0.186024–1.15492] | 0.170596 [0.167495–0.921166] | 0.170213 [0.167763–0.727302] | 0.280576 [0.280543–0.280825] | C 0.059162 [0.0582576–0.0599924] | E30 0.0624769 [0.062328–0.0629211] | Eauto 0.314221 [0.274264–0.34241] |
| NPB-MG | large | H | 0.468796 [0.455452–0.470927] (x64) | 2.14867 [2.13485–2.73376] | 1.81263 [1.78361–2.5783] | 1.81396 [1.7885–2.42082] | 0.724069 [0.723222–0.734537] | C 21.2362 [21.2004–21.2654] | E15 21.0259 [20.9584–21.0547] | — |
| NPB-IS | small | H | 0.0920153 [0.0917908–0.0923908] (card) | 0.17034 [0.154682–0.82137] | 0.164833 [0.154374–0.615494] | 0.196461 [0.169334–0.760489] | 0.216625 [0.199401–0.216765] | C 0.087188 [0.0858708–0.0880253] | E15 0.120408 [0.119554–0.12217] | Eauto 0.276855 [0.25828–0.308337] |
| NPB-IS | large | H | 0.170438 [0.170217–0.203689] (x64) | 1.9342 [1.92368–2.93218] | 1.97758 [1.93179–2.88143] | 1.9885 [1.97333–2.43521] | 0.959266 [0.945249–0.992076] | C 11.5548 [11.5515–11.5596] | E15 11.5728 [11.5558–11.5812] | Eauto 13.6241 [13.5297–13.7126] |
| HPCG | small | H | 0.203785 [0.203127–0.249995] | 0.356825 [0.328945–0.359763] | invalid | invalid | invalid | — | — | — |
| HPCG | large | H | 19.7322 [19.7218–19.7681] (x64) | 59.2788 [58.4902–60.8214] | 59.1537 [58.4512–60.3208] | 57.6881 [57.5776–58.3097] | invalid | C 717.292 [716.08–718.505] | E120 699.192 [695.837–702.548] | — |
| Q4 | small | H | 0.10678 [0.090809–0.107774] (card) | 0.106277 [0.106074–0.107181] | 0.10582 [0.105506–0.106135] | 0.10676 [0.106523–0.122908] | n/a | C 0.0450918 [0.0448445–0.0453992] | E60 0.049412 [0.049233–0.0498015] | Eauto 0.213607 [0.191653–0.243825] |
| Q4 | large | H | 0.107049 [0.106244–0.108564] (x64) | 0.184858 [0.170185–0.981363] | 0.169941 [0.169778–1.12366] | 0.28033 [0.26495–0.869069] | n/a | C 0.545841 [0.540893–0.550149] | E15 0.579699 [0.576638–0.581531] | Eauto 0.781358 [0.761695–0.877517] |
| PB-gemm | small | S | 0.092933 [0.0924462–0.0930401] (card) | 0.186659 [0.185018–0.946942] | 0.216998 [0.201067–0.632005] | 0.217126 [0.190365–0.967942] | n/a | C 0.0113914 [0.0113096–0.011869] | E60 0.0133862 [0.0131661–0.0134308] | Eauto 0.195911 [0.184396–0.201867] |
| PB-gemm | large | S | 0.0917001 [0.0916155–0.0922557] (x64) | 0.375781 [0.34475–0.950219] | 0.280738 [0.248776–0.741034] | 0.27986 [0.264668–1.08248] | n/a | C 0.891253 [0.875922–0.899175] | E15 0.910802 [0.886476–0.940022] | Eauto 33.8049 [32.7744–34.8188] |
| PB-atax | small | S | 0.0923313 [0.0921464–0.107591] (card) | 0.21685 [0.183517–0.901576] | 0.202044 [0.18541–0.758962] | 0.202734 [0.200944–0.679806] | n/a | C 0.00871354 [0.00864655–0.00907348] | E60 0.0108676 [0.0103704–0.0113937] | Eauto 0.186317 [0.177611–0.189874] |
| PB-atax | large | S | 0.0924537 [0.0916293–0.107714] (x64) | 0.3656 [0.329931–1.13977] | 0.342963 [0.316422–0.911664] | 0.280026 [0.264227–0.852739] | n/a | C 0.475725 [0.474943–0.482438] | E15 0.338599 [0.337423–0.340735] | Eauto 0.515268 [0.486207–0.559575] |
| PB-cholesky | small | S | 0.092622 [0.0906328–0.108852] (card) | 0.201281 [0.185066–1.10273] | 0.217762 [0.184952–1.16686] | 0.217769 [0.207924–1.42493] | n/a | C 0.0141193 [0.0139324–0.0146933] | E60 0.0162295 [0.0161081–0.0166006] | Eauto 0.219062 [0.183845–0.239176] |
| PB-cholesky | large | S | 0.0921799 [0.0921558–0.108582] (x64) | 0.589221 [0.581051–1.08931] | 0.629831 [0.580536–1.35561] | 0.599664 [0.595509–1.11302] | n/a | C 4.68228 [4.53404–5.0194] | E120 0.689321 [0.684368–0.698362] | Eauto 1.03882 [1.02152–1.06332] |
| PB-ludcmp | small | S | 0.0918339 [0.0916585–0.0925332] (card) | 0.216719 [0.215526–1.05705] | 0.21692 [0.216369–1.01207] | 0.216089 [0.212487–0.725123] | n/a | C 0.0140223 [0.0139697–0.0150705] | E60 0.016364 [0.0161962–0.0165626] | Eauto 0.209363 [0.195624–0.235998] |
| PB-ludcmp | large | S | 0.0922337 [0.0921584–0.0923658] (x64) | 0.660469 [0.655046–1.60056] | 0.627886 [0.599951–1.08171] | 0.644661 [0.596961–1.10598] | n/a | C 13.0605 [7.05986–13.4193] | E240 9.06514 [8.79311–9.45875] | Eauto 8.62464 [7.82492–8.87586] |
| PB-jacobi-2d | small | S | 0.0918704 [0.0764452–0.0920506] (card) | 0.202449 [0.187088–0.596873] | 0.19893 [0.183968–0.82149] | 0.217165 [0.209603–0.837137] | n/a | C 0.0111059 [0.0109756–0.0118508] | E60 0.0132016 [0.0130342–0.0133552] | Eauto 0.200487 [0.191008–0.206462] |
| PB-jacobi-2d | large | S | 0.107867 [0.107215–0.10803] (x64) | 0.344631 [0.313006–0.900749] | 0.313283 [0.312028–0.758182] | 0.265602 [0.264324–0.759029] | n/a | C† 0.716274 | — | — |
| PB-heat-3d | small | S | 0.106987 [0.0923106–0.107674] (x64) | 0.250113 [0.233016–0.755682] | 0.279815 [0.266052–0.802626] | 0.263863 [0.217266–0.855793] | n/a | C 0.199392 [0.198943–0.199451] | E15 0.185485 [0.184425–0.186106] | Eauto 0.35408 [0.342938–0.360053] |
| PB-heat-3d | large | S | 0.107835 [0.107751–0.108638] (x64) | 0.29568 [0.262695–1.26165] | 0.281517 [0.235025–1.12349] | 0.279208 [0.27908–0.774464] | n/a | C 0.380182 [0.379415–0.381721] | E15 0.212229 [0.211828–0.215885] | Eauto 0.494259 [0.382281–0.746853] |
| MilkyWay-Nbody | small | S | 0.344932 [0.328756–0.345426] (x64) | invalid | invalid | invalid | invalid | C 15.4854 [15.4735–15.6102] | E240 15.4492 [15.4125–15.4776] | Eauto 15.6033 [15.5865–15.6405] |
| MilkyWay-Nbody | large | S | 1.71514 [1.69613–1.72202] (x64) | invalid | invalid | invalid | invalid | C 153.233 [153.205–153.256] | E60 153.402 [153.19–154.012] | Eauto 153.772 [153.642–153.82] |
| nbody | small | N | 0.0764351 [0.0754002–0.0920382] (card) | 0.103569 [0.0903607–0.106254] | 0.0891565 [0.0864313–0.0901028] | 0.0908866 [0.0903653–0.0911196] | n/a | C 0.00572577 [0.005707–0.00574188] | E15 0.00796324 [0.00782707–0.00824532] | Eauto 0.0084733 [0.00836386–0.00872697] |
| nbody | large | N | 0.155601 [0.155192–0.156697] (x64) | 0.192234 [0.184794–1.00848] | 0.217415 [0.186035–0.733509] | 0.217183 [0.186391–0.757971] | n/a | C 2.09329 [2.09171–2.0939] | E30 2.09632 [2.09548–2.10367] | Eauto 2.0981 [2.097–2.09878] |
| fannkuch-redux | small | N | 0.0914167 [0.0910082–0.107105] (card) | 0.105239 [0.0907101–0.105927] | 0.0899277 [0.089854–0.0907441] | 0.0906783 [0.0902514–0.0912926] | n/a | C 0.00536444 [0.00520672–0.00555536] | E30 0.00733159 [0.00719995–0.00778556] | Eauto 0.00773619 [0.00768206–0.008191] |
| fannkuch-redux | large | N | 0.107212 [0.0919541–0.108278] (x64) | 0.390985 [0.358921–1.12023] | 0.45714 [0.39069–0.958223] | 0.407482 [0.405955–1.06643] | n/a | C 1.74181 [1.74096–1.74466] | E15 1.75354 [1.74946–1.7553] | Eauto 1.74962 [1.74924–1.75028] |
| spectral-norm | small | N | 0.0920295 [0.0919173–0.092537] (card) | 0.104975 [0.0906701–0.105114] | 0.0907668 [0.0905752–0.0909986] | 0.106101 [0.105106–0.106179] | n/a | C 0.010345 [0.0102486–0.0106506] | E60 0.0127195 [0.0121874–0.0129985] | Eauto 0.161027 [0.135676–0.189541] |
| spectral-norm | large | N | 0.106358 [0.0919975–0.106454] (card, launch-bound, margin about one timer step) | 0.296824 [0.296338–0.901154] | 0.297034 [0.295915–0.905397] | 0.138189 [0.137387–0.773091] | n/a | C 0.575762 [0.575366–0.576099] | E30 0.0849481 [0.0825707–0.0901927] | Eauto 0.181781 [0.17293–0.201532] |
| Q1 | small | C | 0.0923486 [0.0922839–0.0925969] (card) | 0.106122 [0.105515–0.107342] | 0.106195 [0.105376–0.106502] | 0.0908241 [0.0904717–0.0912448] | n/a | C 0.0226519 [0.022381–0.0228206] | E15 0.0240758 [0.0234849–0.024316] | Eauto 0.0249468 [0.0246825–0.0254505] |
| Q1 | large | C | 0.09123 [0.0910866–0.0931482] (x64) | 0.124949 [0.121686–1.18766] | 0.138995 [0.138139–0.934075] | 0.137846 [0.120927–0.740668] | n/a | C 0.173274 [0.172466–0.176211] | E30 0.179226 [0.178845–0.179918] | Eauto 0.179855 [0.17939–0.180987] |
| Q2 | small | C | 0.0918455 [0.0917364–0.0923047] (card) | 0.105452 [0.0900042–0.107135] | 0.106033 [0.0891573–0.107213] | 0.0903958 [0.0900907–0.090452] | n/a | C 0.0158446 [0.0157687–0.016024] | E240 0.0201599 [0.0195396–0.0203353] | Eauto 0.172001 [0.152491–0.179125] |
| Q2 | large | C | 0.123929 [0.123572–0.128639] (x64) | 1.15286 [1.08685–1.94326] | 1.10278 [1.05707–1.69316] | 1.0443 [1.04297–1.6063] | n/a | C 9.92481 [9.92025–9.92695] | E30 7.33578 [7.33126–7.34998] | Eauto 7.90384 [7.86514–8.21342] |
| tramp3d-v4 | small | C | 0.123965 [0.123493–0.139135] (x64) | 0.13731 [0.121629–0.138115] | 0.137262 [0.122203–0.137874] | 0.137308 [0.121866–0.138175] | invalid | C 0.152112 [0.150709–0.154167] | E120 0.157057 [0.156023–0.163606] | Eauto 0.356221 [0.336137–0.367625] |
| tramp3d-v4 | large | C | 0.280418 [0.260318–0.282101] (x64) | 0.432401 [0.422251–4.24851] | 0.297234 [0.267232–1.983] | 0.328156 [0.295276–2.05398] | invalid | C 2.53756 [2.5206–2.53963] | E60 2.63873 [2.62919–2.66464] | Eauto 2.76267 [2.71217–2.77186] |
| bullet | small | C | 0.437996 [0.423861–0.469602] (x64) | 0.881592 [0.845456–1.88049] | 0.833844 [0.817774–1.51847] | 0.850015 [0.837555–1.62482] | n/a | C 12.9929 [12.9596–13.073] | E240 12.9953 [12.9179–13.2311] | Eauto 14.0175 [13.9918–14.1937] |
| bullet | large | C | 1.53117 [1.53083–1.54235] (x64) | 3.64938 [3.63521–4.40455] | 3.54277 [3.53523–4.52566] | 3.70605 [3.68698–4.5076] | n/a | C 64.1396 [64.0159–64.3046] | E240 63.8925 [63.7495–64.1993] | Eauto 68.6677 [68.4448–69.0135] |
| Q6 | small | G | 0.0906521 [0.0905365–0.0919226] (card) | 0.103812 [0.0904961–0.105414] | 0.0929899 [0.0897122–0.0964694] | 0.0908835 [0.0899659–0.0914596] | n/a | C 0.00377881 [0.0035039–0.00405203] | E15 0.00465676 [0.00438958–0.00495083] | Eauto 0.00539488 [0.00528501–0.00545976] |
| Q6 | large | G | 0.137904 [0.13679–0.140586] (x64) | 3.52498 [3.48342–4.2524] | 3.46181 [3.41852–4.42572] | 3.69368 [3.43237–3.93271] | n/a | C 0.963435 [0.96103–0.968619] | E60 0.995355 [0.983794–1.00483] | Eauto 1.00256 [0.993515–1.00693] |
| SQLite | small | B | 0.218811 [0.201718–0.219159] (x64) | 0.359148 [0.358371–0.40701] | 0.37632 [0.368223–0.390903] | 0.406021 [0.392306–0.407168] | n/a | C 1.75412 [1.74185–1.75874] | E240 1.74083 [1.72154–1.76539] | Eauto 2.69599 [2.63494–2.74162] |
| SQLite | large | B | 0.344054 [0.328834–0.345956] (x64) | 0.563775 [0.559685–1.18181] | 0.564437 [0.562961–1.41689] | 0.599827 [0.598069–1.27237] | n/a | C 3.60116 [3.5215–3.65203] | E240 3.46735 [3.45386–3.52223] | Eauto 4.50883 [4.48444–4.52501] |
| zlib | small | B | 0.0927457 [0.0920559–0.106726] (card) | 0.202287 [0.19973–1.98716] | 0.215958 [0.201468–0.774079] | 0.217565 [0.217542–0.835586] | n/a | C 0.0188109 [0.0184852–0.0197657] | E15 0.054609 [0.0538042–0.0552854] | Eauto 0.202337 [0.188811–0.217163] |
| zlib | large | B | 0.171789 [0.170459–0.203142] (x64) | 0.343499 [0.311751–1.45761] | 0.328931 [0.297759–1.47543] | 0.533092 [0.470128–1.05096] | n/a | C 1.29437 [1.27449–1.31753] | E15 1.18533 [1.17899–1.19031] | Eauto 1.60627 [1.52696–1.70787] |
| clox | small | B | 0.140428 [0.132413–0.143056] (x64) | 0.207501 [0.198571–0.213901] | 0.211983 [0.205365–0.236201] | 0.202954 [0.200615–0.211128] | n/a | C 0.701583 [0.696858–0.705897] | E240 0.703137 [0.702337–0.705389] | Eauto 0.703716 [0.702052–0.705496] |
| clox | large | B | 0.623266 [0.610372–0.647824] (x64) | 1.3252 [1.30474–1.36296] | 1.32971 [1.30175–1.38861] | 1.31876 [1.3059–1.34627] | n/a | C 11.7348 [11.72–11.7494] | E15 11.7367 [11.71–11.8146] | Eauto 11.7436 [11.7166–11.7623] |

## Host/card ratios

Each ratio cell is C / best fixed E / Eauto in that order. Above 1 means the card won on median time. An em dash marks an unavailable comparison.

| Program | Size | Hobbyist x64 | O2 | O3 | auto | omp |
| --- | --- | --- | --- | --- | --- | --- |
| STREAM | small | 2.631 / 1.855 / 0.5136 | 6.138 / 4.326 / 1.198 | 5.408 / 3.812 / 1.056 | 5.353 / 3.773 / 1.045 | 5.371 / 3.786 / 1.048 |
| STREAM | large | 0.129 / 0.4975 / 0.463 | 0.704 / 2.714 / 2.526 | 0.5887 / 2.27 / 2.112 | 0.388 / 1.496 / 1.392 | 0.3109 / 1.199 / 1.116 |
| NPB-CG | small | 0.1634 / 0.5964 / 0.2848 | 0.3538 / 1.292 / 0.6169 | 0.3316 / 1.21 / 0.5781 | 0.2914 / 1.064 / 0.5079 | 1.555 / 5.677 / 2.711 |
| NPB-CG | large | 0.008188 / 0.09702 / 0.08801 | 0.03267 / 0.3871 / 0.3512 | 0.03337 / 0.3955 / 0.3588 | 0.03348 / 0.3967 / 0.3598 | 0.02495 / 0.2957 / 0.2682 |
| NPB-EP | small | 0.02187 / 0.0217 / 0.0213 | 0.08701 / 0.08635 / 0.08474 | 0.08522 / 0.08458 / 0.083 | 0.08373 / 0.08309 / 0.08154 | 0.03397 / 0.03371 / 0.03308 |
| NPB-EP | large | 0.006362 / 0.00635 / 0.006341 | 0.0548 / 0.0547 / 0.05462 | 0.05506 / 0.05496 / 0.05488 | 0.06899 / 0.06886 / 0.06876 | 0.008189 / 0.008174 / 0.008162 |
| NPB-MG | small | 1.81 / 1.714 / 0.3408 | 3.387 / 3.207 / 0.6377 | 2.884 / 2.731 / 0.5429 | 2.877 / 2.724 / 0.5417 | 4.743 / 4.491 / 0.8929 |
| NPB-MG | large | 0.02208 / 0.0223 / — | 0.1012 / 0.1022 / — | 0.08536 / 0.08621 / — | 0.08542 / 0.08627 / — | 0.0341 / 0.03444 / — |
| NPB-IS | small | 1.055 / 0.7642 / 0.3324 | 1.954 / 1.415 / 0.6153 | 1.891 / 1.369 / 0.5954 | 2.253 / 1.632 / 0.7096 | 2.485 / 1.799 / 0.7825 |
| NPB-IS | large | 0.01475 / 0.01473 / 0.01251 | 0.1674 / 0.1671 / 0.142 | 0.1711 / 0.1709 / 0.1452 | 0.1721 / 0.1718 / 0.146 | 0.08302 / 0.08289 / 0.07041 |
| HPCG | small | — / — / — | — / — / — | — / — / — | — / — / — | — / — / — |
| HPCG | large | 0.02751 / 0.02822 / — | 0.08264 / 0.08478 / — | 0.08247 / 0.0846 / — | 0.08042 / 0.08251 / — | — / — / — |
| Q4 | small | 2.368 / 2.161 / 0.4999 | 2.357 / 2.151 / 0.4975 | 2.347 / 2.142 / 0.4954 | 2.368 / 2.161 / 0.4998 | — / — / — |
| Q4 | large | 0.1961 / 0.1847 / 0.137 | 0.3387 / 0.3189 / 0.2366 | 0.3113 / 0.2932 / 0.2175 | 0.5136 / 0.4836 / 0.3588 | — / — / — |
| PB-gemm | small | 8.158 / 6.942 / 0.4744 | 16.39 / 13.94 / 0.9528 | 19.05 / 16.21 / 1.108 | 19.06 / 16.22 / 1.108 | — / — / — |
| PB-gemm | large | 0.1029 / 0.1007 / 0.002713 | 0.4216 / 0.4126 / 0.01112 | 0.315 / 0.3082 / 0.008305 | 0.314 / 0.3073 / 0.008279 | — / — / — |
| PB-atax | small | 10.6 / 8.496 / 0.4956 | 24.89 / 19.95 / 1.164 | 23.19 / 18.59 / 1.084 | 23.27 / 18.65 / 1.088 | — / — / — |
| PB-atax | large | 0.1943 / 0.273 / 0.1794 | 0.7685 / 1.08 / 0.7095 | 0.7209 / 1.013 / 0.6656 | 0.5886 / 0.827 / 0.5435 | — / — / — |
| PB-cholesky | small | 6.56 / 5.707 / 0.4228 | 14.26 / 12.4 / 0.9188 | 15.42 / 13.42 / 0.9941 | 15.42 / 13.42 / 0.9941 | — / — / — |
| PB-cholesky | large | 0.01969 / 0.1337 / 0.08874 | 0.1258 / 0.8548 / 0.5672 | 0.1345 / 0.9137 / 0.6063 | 0.1281 / 0.8699 / 0.5773 | — / — / — |
| PB-ludcmp | small | 6.549 / 5.612 / 0.4386 | 15.46 / 13.24 / 1.035 | 15.47 / 13.26 / 1.036 | 15.41 / 13.21 / 1.032 | — / — / — |
| PB-ludcmp | large | 0.007062 / 0.01017 / 0.01069 | 0.05057 / 0.07286 / 0.07658 | 0.04808 / 0.06926 / 0.0728 | 0.04936 / 0.07111 / 0.07475 | — / — / — |
| PB-jacobi-2d | small | 8.272 / 6.959 / 0.4582 | 18.23 / 15.34 / 1.01 | 17.91 / 15.07 / 0.9922 | 19.55 / 16.45 / 1.083 | — / — / — |
| PB-jacobi-2d | large | 0.1506 / — / — | 0.4811 / — / — | 0.4374 / — / — | 0.3708 / — / — | — / — / — |
| PB-heat-3d | small | 0.5366 / 0.5768 / 0.3022 | 1.254 / 1.348 / 0.7064 | 1.403 / 1.509 / 0.7903 | 1.323 / 1.423 / 0.7452 | — / — / — |
| PB-heat-3d | large | 0.2836 / 0.5081 / 0.2182 | 0.7777 / 1.393 / 0.5982 | 0.7405 / 1.326 / 0.5696 | 0.7344 / 1.316 / 0.5649 | — / — / — |
| MilkyWay-Nbody | small | 0.02227 / 0.02233 / 0.02211 | — / — / — | — / — / — | — / — / — | — / — / — |
| MilkyWay-Nbody | large | 0.01119 / 0.01118 / 0.01115 | — / — / — | — / — / — | — / — / — | — / — / — |
| nbody | small | 13.35 / 9.598 / 9.021 | 18.09 / 13.01 / 12.22 | 15.57 / 11.2 / 10.52 | 15.87 / 11.41 / 10.73 | — / — / — |
| nbody | large | 0.07433 / 0.07423 / 0.07416 | 0.09183 / 0.0917 / 0.09162 | 0.1039 / 0.1037 / 0.1036 | 0.1038 / 0.1036 / 0.1035 | — / — / — |
| fannkuch-redux | small | 17.04 / 12.47 / 11.82 | 19.62 / 14.35 / 13.6 | 16.76 / 12.27 / 11.62 | 16.9 / 12.37 / 11.72 | — / — / — |
| fannkuch-redux | large | 0.06155 / 0.06114 / 0.06128 | 0.2245 / 0.223 / 0.2235 | 0.2625 / 0.2607 / 0.2613 | 0.2339 / 0.2324 / 0.2329 | — / — / — |
| spectral-norm | small | 8.896 / 7.235 / 0.5715 | 10.15 / 8.253 / 0.6519 | 8.774 / 7.136 / 0.5637 | 10.26 / 8.342 / 0.6589 | — / — / — |
| spectral-norm | large | 0.1847 / 1.252 / 0.5851 | 0.5155 / 3.494 / 1.633 | 0.5159 / 3.497 / 1.634 | 0.24 / 1.627 / 0.7602 | — / — / — |
| Q1 | small | 4.077 / 3.836 / 3.702 | 4.685 / 4.408 / 4.254 | 4.688 / 4.411 / 4.257 | 4.01 / 3.772 / 3.641 | — / — / — |
| Q1 | large | 0.5265 / 0.509 / 0.5072 | 0.7211 / 0.6972 / 0.6947 | 0.8022 / 0.7755 / 0.7728 | 0.7955 / 0.7691 / 0.7664 | — / — / — |
| Q2 | small | 5.797 / 4.556 / 0.534 | 6.655 / 5.231 / 0.6131 | 6.692 / 5.26 / 0.6165 | 5.705 / 4.484 / 0.5256 | — / — / — |
| Q2 | large | 0.01249 / 0.01689 / 0.01568 | 0.1162 / 0.1572 / 0.1459 | 0.1111 / 0.1503 / 0.1395 | 0.1052 / 0.1424 / 0.1321 | — / — / — |
| tramp3d-v4 | small | 0.815 / 0.7893 / 0.348 | 0.9027 / 0.8743 / 0.3855 | 0.9024 / 0.874 / 0.3853 | 0.9027 / 0.8743 / 0.3855 | — / — / — |
| tramp3d-v4 | large | 0.1105 / 0.1063 / 0.1015 | 0.1704 / 0.1639 / 0.1565 | 0.1171 / 0.1126 / 0.1076 | 0.1293 / 0.1244 / 0.1188 | — / — / — |
| bullet | small | 0.03371 / 0.0337 / 0.03125 | 0.06785 / 0.06784 / 0.06289 | 0.06418 / 0.06417 / 0.05949 | 0.06542 / 0.06541 / 0.06064 | — / — / — |
| bullet | large | 0.02387 / 0.02396 / 0.0223 | 0.0569 / 0.05712 / 0.05315 | 0.05524 / 0.05545 / 0.05159 | 0.05778 / 0.058 / 0.05397 | — / — / — |
| Q6 | small | 23.99 / 19.47 / 16.8 | 27.47 / 22.29 / 19.24 | 24.61 / 19.97 / 17.24 | 24.05 / 19.52 / 16.85 | — / — / — |
| Q6 | large | 0.1431 / 0.1385 / 0.1376 | 3.659 / 3.541 / 3.516 | 3.593 / 3.478 / 3.453 | 3.834 / 3.711 / 3.684 | — / — / — |
| SQLite | small | 0.1247 / 0.1257 / 0.08116 | 0.2047 / 0.2063 / 0.1332 | 0.2145 / 0.2162 / 0.1396 | 0.2315 / 0.2332 / 0.1506 | — / — / — |
| SQLite | large | 0.09554 / 0.09923 / 0.07631 | 0.1566 / 0.1626 / 0.125 | 0.1567 / 0.1628 / 0.1252 | 0.1666 / 0.173 / 0.133 | — / — / — |
| zlib | small | 4.93 / 1.698 / 0.4584 | 10.75 / 3.704 / 0.9998 | 11.48 / 3.955 / 1.067 | 11.57 / 3.984 / 1.075 | — / — / — |
| zlib | large | 0.1327 / 0.1449 / 0.1069 | 0.2654 / 0.2898 / 0.2138 | 0.2541 / 0.2775 / 0.2048 | 0.4119 / 0.4497 / 0.3319 | — / — / — |
| clox | small | 0.2002 / 0.1997 / 0.1996 | 0.2958 / 0.2951 / 0.2949 | 0.3021 / 0.3015 / 0.3012 | 0.2893 / 0.2886 / 0.2884 | — / — / — |
| clox | large | 0.05311 / 0.0531 / 0.05307 | 0.1129 / 0.1129 / 0.1128 | 0.1133 / 0.1133 / 0.1132 | 0.1124 / 0.1124 / 0.1123 | — / — / — |

## Style summary

### Hobbyist host

| Style | Size | Card C | Card E best | Card Eauto |
| --- | --- | --- | --- | --- |
| H | small | 1.433 (4/6) | 1.239 (3/6) | 0.3366 (0/6) |
| H | large | 0.02208 (0/7) | 0.02822 (0/7) | 0.08801 (0/5) |
| S | small | 6.56 (5/7) | 5.707 (5/7) | 0.4386 (0/7) |
| S | large | 0.1029 (0/7) | 0.1172 (0/6) | 0.04994 (0/6) |
| N | small | 13.35 (3/3) | 9.598 (3/3) | 9.021 (2/3) |
| N | large | 0.07433 (0/3) | 0.07423 (1/3) | 0.07416 (0/3) |
| C | small | 2.446 (2/4) | 2.313 (2/4) | 0.441 (1/4) |
| C | large | 0.06719 (0/4) | 0.06512 (0/4) | 0.0619 (0/4) |
| G | small | 23.99 (1/1) | 19.47 (1/1) | 16.8 (1/1) |
| G | large | 0.1431 (0/1) | 0.1385 (0/1) | 0.1376 (0/1) |
| B | small | 0.2002 (1/3) | 0.1997 (1/3) | 0.1996 (0/3) |
| B | large | 0.09554 (0/3) | 0.09923 (0/3) | 0.07631 (0/3) |

### Plain host controls


Each aggregate is the median ratio and card wins / comparable cases. Each program has one vote per size.

| Style | Size | Host | C | E best | Eauto |
| --- | --- | --- | --- | --- | --- |
| H | small | O2 | 2.155 (4/6) | 1.783 (5/6) | 0.6161 (1/6) |
| H | small | O3 | 2.119 (4/6) | 1.755 (5/6) | 0.5605 (1/6) |
| H | small | auto | 2.31 (4/6) | 1.896 (5/6) | 0.5248 (1/6) |
| H | small | omp | 2.485 (4/5) | 3.786 (4/5) | 0.8929 (2/5) |
| H | large | O2 | 0.1012 (0/7) | 0.1671 (1/7) | 0.2366 (1/5) |
| H | large | O3 | 0.08536 (0/7) | 0.1709 (1/7) | 0.2175 (1/5) |
| H | large | auto | 0.08542 (0/7) | 0.1718 (1/7) | 0.3588 (1/5) |
| H | large | omp | 0.0341 (0/5) | 0.08289 (1/5) | 0.1693 (1/4) |
| S | small | O2 | 15.92 (6/6) | 13.59 (6/6) | 0.9813 (3/6) |
| S | small | O3 | 16.69 (6/6) | 14.24 (6/6) | 1.015 (3/6) |
| S | small | auto | 17.24 (6/6) | 14.82 (6/6) | 1.058 (4/6) |
| S | large | O2 | 0.4514 (0/6) | 0.8548 (2/5) | 0.5672 (0/5) |
| S | large | O3 | 0.3762 (0/6) | 0.9137 (2/5) | 0.5696 (0/5) |
| S | large | auto | 0.3424 (0/6) | 0.827 (1/5) | 0.5435 (0/5) |
| N | small | O2 | 18.09 (3/3) | 13.01 (3/3) | 12.22 (2/3) |
| N | small | O3 | 15.57 (3/3) | 11.2 (3/3) | 10.52 (2/3) |
| N | small | auto | 15.87 (3/3) | 11.41 (3/3) | 10.73 (2/3) |
| N | large | O2 | 0.2245 (0/3) | 0.223 (1/3) | 0.2235 (1/3) |
| N | large | O3 | 0.2625 (0/3) | 0.2607 (1/3) | 0.2613 (1/3) |
| N | large | auto | 0.2339 (0/3) | 0.2324 (1/3) | 0.2329 (0/3) |
| C | small | O2 | 2.794 (2/4) | 2.641 (2/4) | 0.4993 (1/4) |
| C | small | O3 | 2.795 (2/4) | 2.642 (2/4) | 0.5009 (1/4) |
| C | small | auto | 2.456 (2/4) | 2.323 (2/4) | 0.4555 (1/4) |
| C | large | O2 | 0.1433 (0/4) | 0.1605 (0/4) | 0.1512 (0/4) |
| C | large | O3 | 0.1141 (0/4) | 0.1315 (0/4) | 0.1236 (0/4) |
| C | large | auto | 0.1173 (0/4) | 0.1334 (0/4) | 0.1255 (0/4) |
| G | small | O2 | 27.47 (1/1) | 22.29 (1/1) | 19.24 (1/1) |
| G | small | O3 | 24.61 (1/1) | 19.97 (1/1) | 17.24 (1/1) |
| G | small | auto | 24.05 (1/1) | 19.52 (1/1) | 16.85 (1/1) |
| G | large | O2 | 3.659 (1/1) | 3.541 (1/1) | 3.516 (1/1) |
| G | large | O3 | 3.593 (1/1) | 3.478 (1/1) | 3.453 (1/1) |
| G | large | auto | 3.834 (1/1) | 3.711 (1/1) | 3.684 (1/1) |
| B | small | O2 | 0.2958 (1/3) | 0.2951 (1/3) | 0.2949 (0/3) |
| B | small | O3 | 0.3021 (1/3) | 0.3015 (1/3) | 0.3012 (1/3) |
| B | small | auto | 0.2893 (1/3) | 0.2886 (1/3) | 0.2884 (1/3) |
| B | large | O2 | 0.1566 (0/3) | 0.1626 (0/3) | 0.125 (0/3) |
| B | large | O3 | 0.1567 (0/3) | 0.1628 (0/3) | 0.1252 (0/3) |
| B | large | auto | 0.1666 (0/3) | 0.173 (0/3) | 0.133 (0/3) |
