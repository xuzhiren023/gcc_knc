# S16-254 · Virtual big core v2

On the production 7120, the persistent 60-core vector scanner processed 32 MiB in 2.72 ms. Of the three complete applications, Random123 beat one Haswell-EP core. The [confirmed application results](#confirmed-application-results) give the launch-to-exit comparisons and the precision setting required for exact OpenLB output.

## Model before timing, 2026-12-05

The fixed scanner work is one call over the 33,554,432-byte S16-252 escape input (seed 2901, 64 KiB boundary edits). The original function returns a count. A worker returns the count and exit state for *both* possible entry states. For the scanner the timed region is the entire call, p = 1. Before Phase 2, the earlier corpus profile gave p = 0.857 for OpenLB and approximately 1 for Random123.

| Term | Work and evidence | Prediction or conditional limit |
|---|---|---|
| Scalar scan | Production 7120, one context/core, S16-252 at -O2, 322 ms for one traversal | At ideal balance 20.1 ms at 16 cores and 5.37 ms at 60. These are scaling estimates. |
| Control | 512 block summaries in v1. With fixed ranges N workers publish N summaries. S16-106 reported 1.29–1.56 µs per **round trip**. | At 16 cores the old 30 ms leaves about 10 ms above ideal. A sequence slot and a warmed team should reduce this residual. A round trip includes observation and acknowledgment. |
| Data movement | At least 32 MiB logical input; actual DRAM traffic depends on residency. Machine file stream_read_s11_09_bandwidth = 189.06 GB/s on production 7120 with large pages. | Conditional 0.177 ms at that rate for a full cold read. This experiment does not request large pages. |
| One-core byte classification | Four groups of 16 bytes per 64-byte line. Widen each group, compare twice, transfer both masks; scalar operations resolve escape parity. R01 pp.19,23–24 (architectural, verified, stepping unspecified), thread_issue_interval = 2 cycles/bundle. | At least 12 vector instructions/line for loads and compares. At characterization_core_clock = 1.238 GHz (reported production 7120), issue alone gives 10.2 ms for 32 MiB, omitting mask transfers, branch, addressing and carries. |
| Parallel prefix | One inclusive prefix per worker. At N=60 the longest chain has six combines. | Tree can lose to serial fold for small N. Test it with the same kernel, slots and placement. |
| OpenLB | 29.44 s prior corpus serial; 25.22 s in collision. Ordered binary64 fold required. | With s=13 or 35 the Amdahl gains are 4.79× or 5.97×. Current A/C must be at most those values for Haswell parity. |
| Random123 | 80 M independent counter pairs, 160 M darts. Across a boundary the next counter is known; integer hit counts add exactly. | At p≈1 a regional gain of 15× would permit parity up to A/C≈15. |
| simdjson | Prior 34.7% region, B inherits parser state and output offset. | Unlimited regional speed yields at most 1.53× whole program. |

For warm scalar ranges predict 20–26 ms (16 cores) and 5.4–9 ms (60), assuming balanced compute and less than 3–6 ms dispatch, wait and commit. At 16 cores this would be 12–16× over original serial. Failure to close the gap with v1 implicates costs beyond its block handoffs. For the one-core vector scan, provisionally allow 60–180 cycles per line including mask transfers, carry arithmetic and issue stalls (25–76 ms at the reported clock). Branch prediction, page residency, effective clock and synchronization tails are unknown. Use 20% tolerance on predictions. The native comparison follows below. These are predictions, not card timings.

### Compiled one-core model

knc-twin 0.4.0, profile `card-7120-measured`, modeled the actual first 4,096 input bytes on one context. For the original scalar function its functional check passed. The trace executed 30,829 instructions. The conditional issue-spacing bound was 30,829 cycles and the prediction was 41,377 core cycles (`unvalidated_scenario_estimate`). The scenario assumes fixed memory levels, a resident instruction cache and no code-layout information in the compiler assembly. It omits prefix decode, padding and encoding limits on pairing. Dependency critical path is a cold-start estimate. Treating that prefix as representative and using 1.238 GHz gives a conditional 204 ms issue bound and a 274 ms prediction for 32 MiB, about 0.63 and 0.85 of the earlier 322 ms measurement. The full-card cold-read term would be 0.00055 of that measurement, under the quite different memory conditions in the model table.

The linked vector loop has four converted loads, eight comparisons with a broadcast constant, eight mask-to-register transfers, scalar shifts and ORs assembling the masks, escape arithmetic and one linked `__popcountdi2` call per 64 bytes. The compiler-assembly simulation reported `unsupported` for that external call. The linked-binary simulation included the actual callee. It reported `invalid_input` at 0x404061, treating the four-byte broadcast at 0x4061e8 as a 64-byte access. Disassembly retains `{1to16}`. The ISA specifies alignment by the memory size before conversion or replication (R27 p.25, verified architectural specification, early manual). No vector twin cycle result is available. Counting the mask assembly and popcount helper warrants widening the provisional one-core engineering estimate to 75–150 ms before card timing.

## Measured Haswell baselines

Xeon E5-2690 v3, logical CPU 4, bundled Cygwin GCC 14.4.0, `-O3 -march=native`. Scanner times cover one function call. Application times cover process launch through exit, including console and file output. The launcher sets and reads back its one-CPU affinity before spawning the application. Medians use six later calls for the scanner and all three process launches for each application. These were ordinary workstation runs. The scanner functional check overlapped the start of the scanner timing job, and the OpenLB build was active during the Random123 timing job.

| Work | Seconds, median | Observed range, seconds | Output |
|---|---:|---:|---|
| Original serial C, 32 MiB | 0.11605 | 0.11548–0.11867 | 7,461,986 |
| Portable C vector-kernel fallback, one core | 0.01142 | 0.01117–0.01279 | 7,461,986 |
| OpenLB cavity2d, resolution 128, PhysMaxTime 1 | 1.97710 | 1.88787–3.21658 | Two statistics lines, last step 1280, 12 VTI files |
| Random123 pi_capi, 160 M darts | 1.21454 | 1.20015–1.77159 | 125,665,131 hits, pi 3.141628275 |

OpenLB used the S16-214 round-2 sources with CPU_SISD, PARALLEL_MODE=OFF, binary64 and the S16-129 XML. The Cygwin build uses GNU C++20 for math constants, large COFF objects, system zlib, the bundled tinyxml2 source and a preincluded header to remove Cygwin macro collisions. The collision code is unchanged. Final avgEnergy was 0.0001105692094130894. GCC's vectorization report for Random123 identifies the missed loop at pi_capi.c:58 and zero vectorized loops in main.

**Coverage before porting.** Let A be the current KNC time and C the measured Haswell time. Required coverage is (1 − C/A)/(1 − 1/s). For OpenLB, plugging in the *earlier* 29.44 s serial observation as a proxy gives 101.1% at s=13 and 96.0% at s=35. Even removing the entire previously profiled collision loop leaves 4.21 s. For Random123 the previous 10.88 s with s=15 requires about 95.2%. Its independent counter ranges can plausibly cover that much. Both calculations need the Phase 2 `-mphinix` measurement before making a parity claim.

## Phase 1 batch and interpretation

Sources and build recipes are in `.work/_shared/S16-254/src/`. The driver uses the original input generator, forces the same 64 KiB boundaries, and checks the original count independently. For range and vector arms it also checks the count and exit state for both initial states. The card executable runs an additional differential check of shifted inputs, escape runs, vector boundaries and scalar tails before timing. Host functional checks passed, including three uneven ranges at both worker densities. The native checks also passed.

| Output arm | Work assignment, lifetime and commit |
|---|---|
| serial / one_vector | The unchanged serial function and the vector kernel each run directly on one pinned core. |
| v1 | The original generated merge wrapper with two slots per helper, creation and join per call. The added clock brackets acquisition of each helper result. |
| range / park | Each core owns one contiguous range. A condition variable publishes one summary per core. Range creates and joins every call. Park retains the same team, briefly spins, and sleeps on a per-worker semaphore between calls. |
| block_cond / block_slot | Two reusable slots per helper, cyclic 64 KiB blocks, ordered caller commit and the same persistent team. Only the slot protocol changes from mutex/condition to acquire/release sequence counters. |
| slot / prefix | Persistent scalar range workers publish a padded sequence slot per core. Slot folds N summaries on the caller. Prefix runs a parallel tree up-sweep and down-sweep, distributing the true prefix and acknowledging completion through the tree. The last rank holds the inclusive result. |
| vector_slot / vector_prefix | Same range protocols with the IMCI kernel. Use these as the multicore vector rows and slot/prefix as the matching multicore scalar rows. |

At two contexts per core the two range workers scan adjacent halves and combine locally before publishing one core summary. Each sequence slot starts on its own 64-byte line, separately from the command record. The IMCI kernel widens four naturally aligned groups of 16 bytes into 32-bit lanes, compares each group to backslash and delimiter, then resolves odd-length escape runs using mask arithmetic and the incoming carry. This includes classification, mask movement, the scalar prefix/tail and popcount in the measured call. The little-endian portable C fallback makes identical masks using 64-bit word arithmetic.

The batch prints placement, byte count, repetition, elapsed time and caller result-wait seconds. Wait measures acquisition of result slots and tree dependencies. The mutex arms include uncontended acquisition time. Dispatch, creation and joins contribute to elapsed time outside that wait metric. Repetition zero includes first-time team creation for persistent arms. Six later calls reuse workers, with 1 ms idle intervals. For v1 and range every call pays creation and teardown. The script checks physical core IDs for each of the two used logical CPUs on all 60 cores.

The 16-core crossover uses seven alternating-order pairs per size, doubles size from 64 bytes through 32 MiB, and refines the first observed winning interval. Preserve later reversals and the measured spread. Handoff timings cover 20,000 sequence publications and acknowledgments after a startup exchange, for siblings and separate cores at two control-line offsets. Only the initiator reads the clock. The reported interval is a round trip.

Raw host logs are in `.work/_shared/S16-254/run-state/logs/` (scanner timings `s254_scanner_hsw-20261205-020230.log`, OpenLB `s254_s1-20261205-020333.log`, Random123 `s254_h4-20261205-015727.log`). Host program outputs, including `pi.txt`, `vector.txt`, `console` and `tmp/`, are in the worktree under `.scratch/host/{H4,S1}/`. The staged native executable is `.work/_shared/S16-254/scanner.mic`.

## Phase 1 card results, 5 December 2026

Production 7120, exclusive batch, exit 0. All 32 MiB rows returned 7,461,986. The tables use milliseconds. The last column uses 60 physical cores with two contexts per core. Each warm cell gives median elapsed / median caller wait over six calls. Each cold cell gives the first elapsed / caller wait. The one-core vector scan took 96.0 ms against 321.8 ms for the original serial C (3.35×).

**Warm calls**

| Arm | 1 | 2 | 4 | 8 | 16 | 32 | 60 | 60×2 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| serial | 321.75 / 0.00 | — | — | — | — | — | — | — |
| one_vector | 95.99 / 0.00 | — | — | — | — | — | — | — |
| v1 | 321.71 / 0.00 | 162.13 / 0.64 | 82.34 / 0.74 | 47.26 / 0.82 | 29.90 / 0.80 | 24.39 / 1.20 | 26.41 / 2.07 | 43.79 / 4.80 |
| range | 321.75 / 0.00 | 181.62 / 19.87 | 111.73 / 29.78 | 71.69 / 29.12 | 44.51 / 20.28 | 27.38 / 10.40 | 23.91 / 5.57 | 39.13 / 5.85 |
| park | 321.91 / 0.00 | 161.44 / 0.31 | 80.97 / 0.31 | 40.91 / 0.49 | 21.03 / 0.60 | 11.00 / 0.33 | 6.64 / 0.36 | 5.76 / 0.78 |
| slot | 321.78 / 0.00 | 161.34 / 0.09 | 80.79 / 0.08 | 40.95 / 0.48 | 21.04 / 0.41 | 10.94 / 0.19 | 6.87 / 0.33 | 5.70 / 0.55 |
| prefix | 321.93 / 0.00 | 161.52 / 0.44 | 80.82 / 0.13 | 40.89 / 0.41 | 20.93 / 0.32 | 11.45 / 0.60 | 6.46 / 0.13 | 5.79 / 0.56 |
| block_cond | 322.15 / 0.00 | 162.35 / 0.53 | 82.59 / 0.93 | 42.13 / 0.98 | 24.35 / 0.67 | 11.61 / 0.47 | 10.81 / 0.65 | 10.11 / 0.40 |
| block_slot | 322.13 / 0.00 | 161.85 / 0.19 | 81.88 / 0.60 | 41.32 / 0.32 | 21.49 / 0.02 | 11.44 / 0.12 | 7.37 / 0.42 | 6.44 / 0.13 |
| vector_slot | 96.21 / 0.00 | 48.39 / 0.18 | 24.36 / 0.27 | 12.41 / 0.15 | 6.66 / 0.28 | 4.00 / 0.22 | 3.27 / 0.20 | 2.93 / 0.20 |
| vector_prefix | 96.26 / 0.00 | 48.43 / 0.28 | 24.41 / 0.22 | 12.48 / 0.30 | 6.76 / 0.46 | 4.07 / 0.44 | 2.72 / 0.07 | 2.98 / 0.23 |

**Cold calls**

| Arm | 1 | 2 | 4 | 8 | 16 | 32 | 60 | 60×2 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| serial | 321.59 / 0.00 | — | — | — | — | — | — | — |
| one_vector | 95.90 / 0.00 | — | — | — | — | — | — | — |
| v1 | 321.84 / 0.00 | 163.62 / 0.96 | 81.92 / 0.64 | 43.39 / 0.78 | 27.95 / 1.02 | 26.15 / 2.54 | 32.47 / 5.71 | 48.41 / 5.56 |
| range | 321.55 / 0.00 | 189.51 / 27.77 | 113.28 / 30.98 | 73.17 / 31.20 | 42.73 / 18.57 | 27.42 / 10.86 | 24.16 / 8.10 | 40.81 / 4.04 |
| park | 321.98 / 0.00 | 179.44 / 18.36 | 109.33 / 27.90 | 59.02 / 17.70 | 35.48 / 13.01 | 25.22 / 10.48 | 21.36 / 7.98 | 32.30 / 4.56 |
| slot | 322.77 / 0.00 | 179.00 / 17.50 | 109.68 / 28.48 | 58.18 / 16.21 | 37.88 / 15.62 | 26.25 / 12.23 | 23.06 / 10.57 | 35.58 / 6.10 |
| prefix | 322.10 / 0.00 | 179.94 / 18.43 | 109.42 / 28.15 | 58.24 / 16.53 | 37.36 / 15.11 | 26.27 / 12.08 | 32.83 / 18.82 | 36.97 / 10.38 |
| block_cond | 322.16 / 0.00 | 163.30 / 1.61 | 83.88 / 2.01 | 42.56 / 1.31 | 27.22 / 2.25 | 20.77 / 2.70 | 22.62 / 4.14 | 33.13 / 3.97 |
| block_slot | 321.99 / 0.00 | 178.62 / 16.77 | 98.92 / 17.56 | 56.21 / 15.09 | 36.15 / 13.50 | 26.28 / 12.15 | 22.78 / 9.80 | 36.71 / 8.86 |
| vector_slot | 96.46 / 0.00 | 69.28 / 20.96 | 38.89 / 14.07 | 28.78 / 15.35 | 37.71 / 29.78 | 34.94 / 28.61 | 17.48 / 9.86 | 31.67 / 8.40 |
| vector_prefix | 96.15 / 0.00 | 66.22 / 17.76 | 52.65 / 27.92 | 30.26 / 17.23 | 22.38 / 14.22 | 17.76 / 11.28 | 19.32 / 9.15 | 35.28 / 10.56 |

At 16 cores, persistent scalar ranges closed almost all of the v1 gap: 21.0 ms against 20.1 ms at ideal linear scaling and 29.9 ms for v1. At 60 cores scalar prefix took 6.46 ms, inside the predicted 5.4–9 ms interval. The fastest scalar placement took 5.70 ms (60×2, slot). The fastest vector placement took 2.72 ms (60×1, prefix), 118× original KNC serial and 4.20× the portable Haswell fallback. A second context per core slowed the vector-prefix arm. The pre-card one-core vector estimate of 75–150 ms included the observed 96.0 ms.

**Why the recreated ranges lost at narrow widths.** Range created each helper from the pinned caller, dispatched immediately, then ran rank zero’s contiguous share. Its helpers had to start, set affinity and catch up. v1 waited for helper arrival before opening a common gate. Its result-wait clock excludes this setup. The profiles measure aggregate elapsed time and result acquisition, so they do not distinguish scheduling delay from slower work on a late helper. At two cores range took about 182 ms, including about 20 ms caller wait; persistence brought elapsed time back to 161 ms. At 32 cores range was slower than v1 (27.4 versus 24.4 ms). At 60 and 60×2 it was faster.

**Small inputs.** The refined 16-core bracket was (81,920, 90,112] bytes for scalar slot and (73,728, 81,920] for vector prefix. At the upper vector endpoint the paired range crossed 1×, so individual calls could lose. A single 0.7 ms floor does not describe every size: at 64 bytes the medians were 0.378 ms (slot) and 0.478 ms (vector prefix). The driver slept 1 ms outside timing, then signaled 15 workers sequentially; the timed dispatch includes wake/scheduling, rank-zero work, and completion synchronization. Similar floors for both kernels support a fixed dispatch cost. The capture does not separate semaphore wake-up from fan-out and collection.

| Handoff round trip (20,000 exchanges) | Offset 0 | Offset 3 cache lines |
|---|---:|---:|
| Different cores, CPUs 1 and 5 | 664.84 ns | 1082.12 ns |
| Siblings, CPUs 1 and 2 | 51.52 ns | 50.84 ns |

These sequence-only round trips include acknowledgement. Earlier S16-106 payload-plus-ack exchanges cost 1.29–1.56 µs. Neither experiment directly times a one-way notification. Raw rows and all repetition ranges are in `.work/_shared/S16-254/phase1.out`.

## Phase 2 applications and measurement

The Phase 2 batch compares the unchanged application (A) with its transformed build (B). A separate executable (P) brackets only the original loop with a monotonic clock and retains the original loop body. Three uninstrumented launches determine A. P reports the accumulated loop time and call count; dividing by P’s launch-to-exit time gives the measured share f. The batch prints the required share against Haswell before screening the transformed widths, then recomputes it with the observed regional speedup at the winning width.

| Program | What a later range needs | Implementation and pre-card prediction |
|---|---|---|
| OpenLB cavity2d | No preceding cell result for collision. AVERAGE_RHO depends on two binary64 statistics sums in original cell order. | First call on the block uses the original loop. Later calls assign contiguous x columns, store valid/rho/uSqr per cell, then fold valid entries in x/y order on the caller. The earlier 25.22 s collision share leaves about 4.21 s outside the region even at infinite regional speed. At s=13–35, the prior whole-program estimate is 4.9–6.2 s before differences between builds. |
| Random123 pi_capi | The range’s first counter, followed by exact integer hit-count addition. Each counter generates two darts. | Jump to the first counter, execute the original transformation and circle test, then add padded per-worker totals. At s=15 and nearly full coverage the prior 10.88 s would become about 0.73 s. knc-twin rejected the compiled counter at 0x40050f because `ror` is unsupported. No simulated counter cycles are reported. |
| simdjson fallback stage 1 | Incoming lexical state, prefix count for the structural indexes, and the last error so far. | Six entries cover outside, primitive, string and one to three unchecked continuation bytes. An escape needs one skipped byte. The original UTF-8 validator checks a lead byte with bounded lookahead and sets how many following bytes to consume. Paths with equal state after the first four bytes share the suffix buffer. A parallel prefix selects the real path and output offset; the worker copies only that path’s structural indexes. Combine selects the later non-success error in input order. The original streaming finalizer is retained. |

OpenLB measures the whole collision branch including the ordered fold, and Random123 includes team creation and hit reduction. The simdjson region includes speculative scanning, scratch allocation, prefix and copying. Its in-string fast path widens 16 aligned bytes, then checks quotes, backslashes, controls and non-ASCII with IMCI comparisons. All other classification and UTF-8 handling are included. The prior B5 target wall time was 2.349 s and the prior share was 34.7%. At s=8 that gives 1.64 s overall, with 88.6% coverage needed for parity with the measured 0.5284 s Haswell time. Extra speculative work, indexes and memory traffic can erase the regional gain. The prior share sets a 1.53× whole-program ceiling even at infinite regional speed.

The B5 Haswell baseline used GCC 14.4, `-O3 -march=native`, CPU 4 and normal host implementation dispatch on the same 41,351,298-byte S16-215 round-2 corpus. Its three launch times were 1.01926, 0.52063 and 0.52842 s, including production of 6,700,800 stdout bytes. KNC uses the corpus fallback implementation. The OpenLB and Random123 Haswell medians above use the same launch-to-exit convention.

All KNC application builds use the slot 3 compiler stamped `2e522e3a1b96`, `-mphinix` and the same target headers and runtime libraries for A, P and B. The driver selected the generic KNC card model at cross-build time. OpenLB’s core is rebuilt in this mode; its embedded tinyxml2 and zlib archives are shared across arms. Sources, generation recipes and checks are in `.work/_shared/S16-254/p2src/`. Each application edit is confined to its hot function and associated includes/callbacks. The launcher, worker runtime and parser prefix have no changes to GCC.

The card runs fresh processes, keeps two output directories per application, and compares output after the timer stops. OpenLB requires exact 17-digit energy lines, the complete console after removing timer lines, and identical relative names and bytes for every VTI. Both directories start with the same output subdirectories. Random123 and simdjson require byte-for-byte stdout equality. Placement spans 1, 2, 4, 8, 16, 32 and 60 cores, plus 60×2. Random123 also tries 60×3 and 60×4. The confirmation compares three-launch medians at two selected placements per application and profiles the faster placement separately.

On the host, three unequal contiguous ranges reproduced all OpenLB outputs (two energy lines, 12 VTI files and the remaining console), all 306 Random123 bytes and all 6,700,800 simdjson bytes. A separate fallback comparison matched every structural index and final error across outside, primitive, string, escape and split UTF-8 boundaries, including errors in reversed block order.

## Phase 2 native screen

All times below are launch-to-exit seconds on the same input. A is the median of three unchanged KNC launches. Each B is one transformed KNC launch. C is the median for one pinned Haswell-EP core. The measured share uses the original instrumented region divided by that launch’s wall time. BusyBox rejected `head -2` after the placement sweep, so the capture contains no confirmation medians or winner profiles. Raw comparisons, placements and exit statuses are in `.work/_shared/S16-254/phase2.out`.

| Program | KNC output against A | Original region / profiled wall (s) | Share f | A (s) | B screen (s, physical cores × contexts/core) | C (s) |
|---|---|---:|---:|---:|---|---:|
| OpenLB cavity2d | Final energy and density differed at every width | 20.121717 / 23.610072 | 0.852251 | 23.580714 | No qualifying time | 1.977100 |
| Random123 pi_capi | All 307 stdout bytes matched at every width | 10.897796 / 10.902070 | 0.999608 | 10.897532 | 0.175439 at 60×2 | 1.214541 |
| simdjson records | All 6,700,800 stdout bytes matched at every width | 0.790569 / 2.299034 | 0.343870 | 2.288308 | 1.893197 at 16×1 | 0.528424 |

**Random123.** At 60 cores, one, two, three and four contexts per core took 0.225630, 0.175439, 0.183800 and 0.179867 s. The fastest screen completed 6.92× faster than one Haswell core and 62.1× faster than KNC A. The closeness of the two-, three- and four-context samples limits the placement claim. At 16×1 the program already beat Haswell at 0.757344 s. The native reference and every transformed run reported 125,665,131 hits from 160,000,000 darts.

**simdjson.** At 16×1 the whole program ran 1.21× faster than KNC A and took 3.58× as long as Haswell. At 8×1 it took 1.995788 s. The one-core transformation took 4.148620 s against 2.288308 s for A. One worker incurs the speculative scans, per-path buffer allocation, prefix selection and copying without sharing that work. The screen measures their combined effect. Even eliminating the original region entirely would leave about 1.50 s of work at the measured share.

**OpenLB.** The serial reference and all transformed widths agreed at step zero. At step 1280 the reference printed energy `0.00011056920941308943` and density `0.99999970896071644`. Every transformed width, including one worker, printed `0.00011056920941308966` and `0.99999970896072221`. The 6.732654 s and 6.396157 s samples at 16 and 32 cores both failed identity. The original comparator stopped at the energy mismatch before comparing the candidate VTI files. The serial repetitions and the original profile matched all 12 files. With the original share, even eliminating collision would leave about 3.48 s, above Haswell’s 1.98 s.

The OpenLB transformation preserves cell and fold order but stores each valid cell’s density and squared velocity in binary64 before the fold. The default KNC disassembly also shows different rounding of the running sums in the bulk ConstRhoBGK collision. A adds and stores each sum to binary64 in its cell loop (0x4d0de8–0x4d0df6). B reads binary64 samples but keeps both sums on the x87 stack across iterations of its separate fold (0x4d3ad3 and 0x4d3ad7). The precision experiment changed the arithmetic precision at startup with `-mpc64` in A, the original-region profile and B. GCC’s `gcc/config/i386/gnu-user-common.h` selects `crtprec64.o`, and `libgcc/config/i386/crtprec.c` sets the x87 precision-control field to 2 (53 significand bits).

A host control compiled only the collision and worker functions for x87 and ran the same cavity input with one worker. Switching the control word between 53 and 64 significand bits in the same executables preserved both energy lines, the stable console and all 12 VTI files at both settings. This host build did not reproduce the KNC difference. An earlier whole-application x87 host build faulted during geometry setup at both settings, before collision. The native precision-controlled pair is the deciding test.

## Confirmed application results

Random123 ran 6.98× faster on the card than on one Haswell-EP core. OpenLB and simdjson also produced exact KNC results and reduced whole-program time, but took 3.23× and 3.58× as long as Haswell. A and B below are three-launch median seconds for the original and transformed KNC program on the same input. C is the one-core Haswell median. The share f and the regional speedup come from separate profiled launches. All three application sections exited 0 in `.work/_shared/S16-254/confirm.out`.

| Program | Output equality on KNC | Original share f | A (s) | B (s) | Physical cores × contexts/core | C (s) | Region speedup | Whole-program speedup A/B |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| OpenLB cavity2d, both KNC builds with `-mpc64` | Both statistics lines, timing-independent console and all 12 VTI files matched | 0.852198 | 23.413100 | 6.392235 | 32×1 | 1.977100 | 8.48× | 3.66× |
| Random123 pi_capi | All 307 stdout bytes matched | 0.999608 | 10.897532 | 0.173982 | 60×2 | 1.214541 | 69.65× | 62.64× |
| simdjson records | All 6,700,800 stdout bytes matched | 0.343870 | 2.288308 | 1.893197 | 16×1 | 0.528424 | 2.42× | 1.21× |

**OpenLB precision.** Both 16×1 and 32×1 reproduced the precision-matched original, including final energy `0.00011056920941308933` and density `0.99999970896071644`. The caller and a worker both reported x87 precision field 2. This confirms a class E rounding-point difference for the default build on this input. The default one-worker run already showed the discrepancy, and fixing arithmetic precision alone restored native identity with the fold and cell order unchanged. The default A remains 23.580714 s and has no exact B result. The 3.66× speedup uses the matched precision setting throughout.

**Placement and coverage.** OpenLB at 16×1 took 6.742682 s. Random123 at 60×1 took 0.219093 s. simdjson at 8×1 took 1.969219 s. The winning regional times, original to transformed, were 19.948650 to 2.352911 s across 1,281 OpenLB calls, 10.897796 to 0.156457 s for Random123, and 0.790569 to 0.327333 s for simdjson. Random123’s independent counters and exact integer reduction covered 99.96% of the program. At the observed regional speedup it needed 90.15% coverage for parity. Its 69.65× regional gain exceeded the pre-card estimate of 15×. OpenLB and simdjson fell short of their assumed regional gains of 13× and 8×.

## What Haswell parity would require

**OpenLB.** At the measured 8.48× collision speedup, the required original share is 103.80%. Even eliminating collision entirely would leave about 3.46 s from the original profile, above the 1.977100 s target. In the winning profiled launch, collision and the ordered fold took 2.353 s, and the rest took 4.087 s. Each part individually exceeds the entire Haswell time. Wider IMCI processing of independent interior cells could reduce collision time while preserving the original statistics fold order and precision. Reaching parity also requires reducing work outside collision. Lattice streaming, setup and result writing are candidates for separate timing. The profile measures their combined cost with the rest of the program.

**simdjson.** Stage 1 would need 131.25% of original wall time at its measured 2.42× speedup. Eliminating it entirely would still leave about 1.50 s against the 0.528424 s target. The winning profile spent 0.327333 s in stage 1 and 1.541146 s outside it. Holding stage 1 fixed would leave 0.201091 s for everything else, requiring a 7.66× reduction in that remaining time. Wider byte classification and fewer speculative index copies can improve stage 1. Reaching parity also requires accelerating the path from input through stage 2 DOM construction, field extraction and ordered text output. The profile does not apportion those costs.
