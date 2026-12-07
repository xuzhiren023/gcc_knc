# S16-256 · Where the virtual big core spends time

## Model before timing

Fixed work and placement follow the confirmed S16-254 run on the production 7120. Each estimate holds the other phases fixed. A phase taking C seconds in the **current** executable can save C(1 − 1/r) at regional speedup r. The Haswell targets are one-core launch-to-exit times.

| Program and work | Current KNC and matched phase | Haswell | Pre-run prediction |
|---|---|---:|---|
| OpenLB, 128 resolution, 1,281 steps, v2 at 32×1, 53-bit x87 precision | 6.392235 s median, 2.352911 s collision including waits and fold in a separate profile | 1.977100 s | 2.65× on that entire region would save 1.4650 s, reaching 4.9272 s (1.30×). The isolated S16-251 result covered eight interior sites. Scalar edges, the ordered fold, packing and waits reduce the transferable saving. |
| simdjson, one 41,351,298-byte DOM array, v2 at 16×1 | 1.893197 s median, 0.327333 s stage 1 in a separate profile | 0.528424 s historical, dispatch not recorded | Even 4× stage 1 saves only 0.2455 s. Reaching 1.53 s requires a 0.4843 s region at 4×. Time the other phases before choosing a candidate. |
| Random123, 80 M Threefry2x64 counters, two darts each, 60×2 | 0.173982 s median, 0.156457 s dispatched region | 1.214541 s | A direct static partition executes the same rounds over the same ranges. Expect similar compute time (within 15%). Even removing all 0.0175 s outside the old region would save only 10% of wall time. |

Only 8.45% of the original 23.4131 s OpenLB runtime and 23.1% of the original 2.2883 s simdjson runtime can be left untouched at parity. These are limits on the work a particular change leaves untouched. The old profiled v2 runs give conditional unchanged-work floors of 4.0873 s for collision-only OpenLB and 1.5411 s for stage-1-only simdjson. No isolated one-core prediction describes a full process with worker waits and file output. S16-254's knc-twin counter trace stopped at unsupported `ror`. Actual cache and DRAM traffic remain unknown. Application timing, phase attribution and logical transfer counts use separate units.

Sources are the S16-254 confirmed application profiles and S16-251 eight-site collision comparison. Use a 15% tolerance for the direct counter comparison. The OpenLB extrapolation is an optimistic transfer scenario, with no assumed overlap benefit.

S16-251 modeled the scalar and eight-site functions with knc-twin 0.4.0, one context, fixed L1, predicted branches and x87 control word 0x027f. Bounds and simulation returned `ok` with no unsupported forms. The conditional issue-spacing terms were 843 and 236.1 cycles/site. Predictions were 1,350 and 710.1 cycles/site. On that synthetic layout the measured times were 739.411 and 278.528 ns/site. S16-251 reported that the model exceeded its 25% tolerance. The integrated loop also reads a dynamics mask, handles cyclic columns and publishes statistics. The measured 2.65× is the ticket's transfer hypothesis. The full-card `stream_read_s11_09_bandwidth` in the machine file used a different page and access pattern. It cannot convert tile copy counts into DRAM seconds here.

## Haswell host checks

Times below are single instrumented launches in seconds on the E5-2690 v3. The scalar caller was pinned to logical CPU 4. Three-worker runs used CPUs 4–6 to exercise uneven ranges. Those rows are functional controls. Launch includes executable load, and the cold-load variation is large. Every share uses the wall time of its own launch. Timestamps charge the caller to exactly one phase at a time, using TSC deltas scaled to that process's monotonic interval. The launch column is the parent wall time less the sum of the in-process phases. Timer overhead stays in the phase data. The card batch also times each selected arm with phase accounting off.

### OpenLB

| Arm | Wall | Bulk | Propagation | Boundaries | Diagnostics | File output | Wait | Fold | Pack | Other | Launch |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| A · scalar | 2.710 | 1.210 | 0.00008 | 0.184 | 0.003 | 0.069 | 0.000 | 0.000 | 0.000 | 0.123 | 1.121 |
| B · v2 (3) | 2.371 | 0.771 | 0.00015 | 0.209 | 0.006 | 0.067 | 0.007 | 0.067 | 0.000 | 0.120 | 1.124 |
| C · eight sites | 3.001 | 0.904 | 0.00014 | 0.202 | 0.004 | 0.079 | 0.000 | 0.000 | 0.372 | 0.120 | 1.319 |
| D · v2 + eight sites (3) | 2.651 | 0.572 | 0.00019 | 0.228 | 0.007 | 0.069 | 0.002 | 0.067 | 0.255 | 0.123 | 1.327 |
| E · contiguous tile | 2.996 | 0.914 | 0.00012 | 0.201 | 0.004 | 0.068 | 0.000 | 0.000 | 0.145 | 0.119 | 1.545 |

All four comparisons matched A's two 17-digit energy lines, the timing-independent console and every byte of all 12 VTI files. Final energy was 0.00011056920941308933. A–E share the same instrumented application object and link different immutable arm settings. A and C fold samples as each site finishes. B and D use S16-254's persistent ranges and fold the stored statistics in original order. Boundary collision and post-stream processing retain the existing code. Wait measures the caller's exposed wait for helpers. Concurrent helper work is represented in elapsed time and is never summed across workers.

The three SIMD arms each processed **19,522,440 sites** in groups of eight. C gathers and scatters the nine population fields lane by lane. E copies each eight-value interval when its endpoints are contiguous in a cyclic direction column and falls back at a wrap. Both use the same S16-251 arithmetic and original propagation. At 144 logical population bytes/site, each moved **2,811,231,360 bytes** to and from the lattice. The tile adds 288 logical temporary bytes/site across packing, collision and unpacking before compiler optimizations. Cache, spill and DRAM transactions were not counted. Host packing fell from 0.3722 to 0.1453 s. Collision plus propagation fell from 1.3214 to 1.1052 s. The copy benefit occurred with a transient tile; each timestep still used the lattice's original layout. The native C/E comparison below measures the same change.

The first host type guard selected zero tiles. Matching OpenLB's CSE-wrapped bulk dynamics fixed dispatch. A second host build faulted in D on a 32-byte-aligned AVX spill at a 16-byte-aligned Cygwin worker stack address. C–E above use the same vector helper rebuilt with `-mno-avx` on Haswell. The KNC helper uses `vaddpd` and `vmulpd` with ZMM registers and explicitly aligns its stack to 64 bytes. All three subsequently matched the native binary64 reference.

### simdjson

The workload calls `simdjson::dom::parser::load(path).get(records)` once. It materializes one top-level array, accesses each object's name and integer value, and writes lines in order. The final host and KNC builds disable the x86 SIMD backends. The host printed `IMPLEMENTATION fallback` after the parse. The native batch recorded the same runtime report. S16-254 described normal host dispatch for its historical 0.528424 s baseline; that launch did not record an implementation name.

| Arm | Wall | Stage 1 | Tape | Unescape | Number | Allocate/copy | Input | Output | Wait | Other | Launch |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Scalar (1) | 0.661 | 0.072 | 0.073 | 0.064 | 0.013 | 0.004 | 0.046 | 0.222 | 0.000 | 0.066 | 0.100 |
| v2 (3) | 0.754 | 0.130 | 0.074 | 0.065 | 0.013 | 0.047 | 0.045 | 0.228 | 0.000 | 0.066 | 0.087 |
| Buffered output (3) | 1.185 | 0.133 | 0.068 | 0.060 | 0.012 | 0.043 | 0.040 | 0.048 | 0.000 | 0.066 | 0.713 |
| Plain-string fast path (3) | 0.732 | 0.125 | 0.070 | 0.087 | 0.012 | 0.042 | 0.043 | 0.205 | 0.003 | 0.061 | 0.085 |
| String-array tape path (3) | 0.686 | 0.117 | 0.065 | 0.058 | 0.012 | 0.042 | 0.037 | 0.204 | 0.000 | 0.063 | 0.087 |
| Short integer path (3) | 0.680 | 0.117 | 0.066 | 0.058 | 0.009 | 0.042 | 0.041 | 0.203 | 0.000 | 0.061 | 0.083 |
| Reserve range buffer (3) | 0.718 | 0.127 | 0.072 | 0.064 | 0.012 | 0.028 | 0.043 | 0.218 | 0.000 | 0.067 | 0.086 |
| Block punctuation masks (3) | 0.836 | 0.219 | 0.073 | 0.065 | 0.013 | 0.044 | 0.044 | 0.223 | 0.000 | 0.064 | 0.090 |

Each option reproduced all 6,700,800 stdout bytes. Output was the largest named phase on the host. Buffering complete lines in order and formatting integers with `to_chars` cut its measured region from 0.2281 to 0.0483 s. The separate launches did not show a whole-process win. Allocation/copy includes input-buffer and DOM capacity allocation, caller index-buffer growth and final caller index copies. Input covers opening and reading. Stage 1 includes classification and UTF-8 validation. Tape excludes measured string decoding and number parsing. Output includes formatting and the final flush. Other includes DOM field extraction. The batch selects the largest measured stage 1, tape, unescape, number, allocation/copy or output phase of the native v2 launch. It enables just that candidate. The index option preserves per-range output counts and ordered disjoint writes. The buffer option avoids repeated vector growth within the single load.

### Random123

| Arm | Wall | Caller counter | Team | Exposed wait | Reduction | Other | Launch |
|---|---:|---:|---:|---:|---:|---:|---:|
| Scalar (1) | 2.191 | 1.116 | 0.000 | 0.000 | 0.000 | 0.000 | 1.074 |
| Full v2 (3) | 0.686 | 0.596 | 0.006 | 0.006 | 0.000 | 0.001 | 0.078 |
| Direct static (3) | 0.423 | 0.333 | 0.006 | 0.003 | 0.000 | 0.000 | 0.080 |
| Generated worker (1) | 1.204 | 1.122 | 0.000 | 0.000 | 0.000 | 0.000 | 0.082 |

Each path produced all 306 host stdout bytes, with 125,665,131 hits. The corpus uses Threefry2x64, 20 rounds, a zero key and counter low words 1 through 80,000,000. The two darts per counter use the original circle test. Static workers derive counters directly from their global indexes, and the caller folds exact integer counts in range order before calling the original consumer. The forced arm requires width one and passes the very same `pi_range` callback to `vbc_run` as full v2. Its log identifies the generated kernel and 80,000,000 pairs. Philox is outside this workload.

### Recoverable seconds in current host v2 builds

| Program (profiled v2 wall) | Ranked measured regions and hypothetical seconds recoverable |
|---|---|
| OpenLB (2.3711 s) | Bulk 0.480 at 2.65×, boundaries 0.105 at 2×, file output 0.033 at 2×, ordered fold 0.033 at 2×. The inclusive collision measurement of 0.8893 s would save 0.554 s only if the entire region sped up by 2.65×. |
| simdjson (0.7543 s) | At 4×, output 0.171, stage 1 0.098, tape 0.055, unescape 0.049, allocate/copy 0.035, input 0.034 and number 0.009 s. |
| Random123 (0.6862 s) | At 2×, caller counter 0.298, exposed wait 0.003 and team 0.003 s. The forced one-worker counter took 1.122 s against 1.116 s for the original one-core loop. |

## Native results · production 7120

The exclusive card batch finished at 03:53 EST on 5 December 2026. All three sections exited zero. Raw output is in `.work/_shared/S16-256/card.out`. Each table uses seconds. Bare is an uninstrumented launch; profiled wall is the denominator for all phase shares. Launch is the residual outside the instrumented application. Rows with three uninstrumented counter launches use their median.

### OpenLB collision and packing

| Arm | Bare | Profiled wall | Bulk | Propagation | Boundaries | Diagnostics | File output | Wait | Fold | Packing | Other | Launch |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| A · scalar | 23.9217 | 23.9761 | 19.676 | 0.003 | 3.626 | 0.085 | 0.129 | 0.000 | 0.000 | 0.000 | 0.442 | 0.014 |
| B · v2, 32×1 | 6.5572 | 6.5497 | 1.199 | 0.006 | 3.550 | 0.073 | 0.128 | 0.236 | 0.920 | 0.000 | 0.424 | 0.014 |
| C · eight sites | 13.0866 | 13.4535 | 5.399 | 0.003 | 3.568 | 0.082 | 0.128 | 0.000 | 0.000 | 3.829 | 0.431 | 0.014 |
| D · combined, 32×1 | 6.2521 | 6.3285 | 0.869 | 0.004 | 3.624 | 0.076 | 0.129 | 0.143 | 0.920 | 0.105 | 0.444 | 0.014 |
| E · contiguous tile | 11.7795 | 12.1643 | 5.401 | 0.002 | 3.637 | 0.084 | 0.130 | 0.000 | 0.000 | 2.464 | 0.432 | 0.014 |

Every arm matched both energy lines and all 12 VTI files against the 23.4008 s precision-matched oracle. D was 3.83× faster than A and took 3.16× the historical one-core Haswell time. Before C and D, the batch predicted that B's 2.5124 s inclusive collision would save 1.5643 s at 2.65×. D saved 0.3050 s launch to exit against B. In the profiles collision fell to 2.2074 s, including a 0.9203 s fold. The 2.65× hypothesis overstated the saving by about fivefold.

Each vector arm processed 19,522,440 sites and moved 2,811,231,360 logical population bytes. C and E each used one core. E cut packing by 1.3652 s and collision plus propagation from 10.0151 to 8.6654 s. Bare wall fell from 13.0866 to 11.7795 s. The benefit was measured with a temporary eight-site tile rebuilt each timestep. A persistent tiled layout is unnecessary for this gain. Physical DRAM traffic was not measured.

### simdjson output and remaining work

| Arm | Bare | Profiled wall | Stage 1 | Tape | Unescape | Number | Allocate/copy | Input | Output | Wait | Other | Launch |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Scalar | 2.5975 | 2.8349 | 0.926 | 0.480 | 0.448 | 0.083 | 0.000 | 0.082 | 0.607 | 0.000 | 0.195 | 0.012 |
| v2, 16×1 | 2.0482 | 2.2685 | 0.229 | 0.487 | 0.450 | 0.083 | 0.061 | 0.085 | 0.610 | 0.064 | 0.186 | 0.015 |
| v2 + buffered output, 16×1 | 1.6893 | 1.9418 | 0.239 | 0.483 | 0.449 | 0.084 | 0.029 | 0.083 | 0.325 | 0.055 | 0.179 | 0.016 |

Both platforms reported `fallback` on the single-document DOM load. All 6,700,800 stdout bytes matched. The native oracle took 2.3136 s, against the historical one-core Haswell median of 0.5284 s. The native selector chose output at 0.6102 s. Batching lines reduced this to 0.3249 s. Bare wall fell by 0.3589 s (17.5%) to 1.6893 s, still 0.1593 s above the 1.53 s target. The buffered build ran 1.37× faster than that native oracle. The next two candidates are a guarded common-case unescape path and a shorter path through the DOM tape builder. Their current exclusive regions are nearly equal. The host plain-string variant took longer in its target region, so its native benefit remains open.

### Random123 static partition and compiler decision

| Arm | Bare | Profiled wall | Counter | Team | Wait | Reduction | Other | Launch |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Scalar | 11.0388 | 11.0324 | 11.028 | 0.000 | 0.000 | 0.000000 | 0.000 | 0.005 |
| Generated kernel, 1×1 | 11.0345 | 11.0436 | 11.039 | 0.000 | 0.000 | 0.000000 | 0.000 | 0.005 |
| v2, 60×2 | 0.1707 | 0.1576 | 0.115 | 0.025 | 0.003 | 0.000006 | 0.009 | 0.005 |
| Static, 60×2 | 0.1660 | 0.1512 | 0.118 | 0.020 | 0.009 | 0.000007 | 0.000 | 0.004 |

All arms matched the 307-byte native reference. The three bare static samples spanned 0.157600–0.167702 s; v2 spanned 0.162391–0.180105 s. The medians differ by 2.7%, inside the predeclared 15% matching band. The generated worker executed all 80 million counters at width one and took 11.0345 s, against 11.0388 s for scalar. **S19 should recognize independent counter loops as S16-253's second capability.** The static partition reproduced v2's speed at 60×2, and the forced-worker result gives no evidence of faster single-core codegen.

### Native recoverable seconds

| Current build and denominator | Largest recoverable regions, ranked | Interpretation |
|---|---|---|
| OpenLB D, 6.3285 s profiled | Boundaries 1.812 s at 2×, bulk 0.541 s at 2.65×, fold 0.460 s at 2× | Boundaries occupy 57.3% of this launch. This bucket includes post-stream work and the caller's off-mask collision. |
| OpenLB D-double-prime, 32×1, 2.3962 s profiled | Bulk 0.468 s at 2.65×, fold 0.301 s at 2×, other 0.215 s at 2× | At 1.238 GHz the fused build spends 31.4% of its own wall time in bulk and 25.1% in the ordered fold. Halving the remaining caller-side boundary time would save 0.100 s. |
| simdjson buffered, 1.9418 s profiled | At 4×, tape 0.362 s, unescape 0.337 s, output 0.244 s, stage 1 0.179 s | A 4× result in either leading region would exceed the remaining 0.159 s gap if the modeled saving transfers to bare wall. |
| Random123 static, 0.1512 s profiled | At 2×, counter 0.0590 s, team 0.0100 s, wait 0.0044 s | The same counter calculation dominates both parallel arms. Placement and thread lifecycle also contribute to the median. |

## D-prime model before timing

D took 6.2521 s bare. Its separately profiled 6.3285 s launch charged 3.6241 s to boundaries and 0.9203 s to the ordered fold. Holding other work fixed, shrinking the entire boundary bucket by 8.48× (S16-254 collision scaling) and the fold to 0.100 s predicts 2.235 s bare, about 13% above 1.9771 s on one Haswell core. At 4× boundary scaling the same calculation gives 2.714 s. These are optimistic transfer scenarios. The boundary timer covers post-stream communication and other operators as well as flat-wall updates. Four short wall-list dispatches per timestep and a dedicated tape consumer cost worker time. The 0.100 s fold is a hypothesis about exposed time. An asynchronous tape still executes both ordered sums.

S16-250's one-context tape model reported `ok`, no unsupported forms, fixed L1 and an unvalidated scenario estimate. It predicted 2.89 s for 210,832,767 EP records versus 2.928 s in the measured consumer. Transferring that measured rate gives about 0.28 s per 20 million records before row handoffs and maximum tracking. D-prime dispatches one sorted, deduplicated flat-wall list at a time. The straight-wall stencil reads interior velocities and the fixed velocity field on tangent boundary neighbours, then writes its own nine populations. It preserves the ordering between wall orientations and the corner operators. D had already distributed off-mask collisions within x ranges; the D-prime producers take rows round-robin and share those collisions too. The barrier separates post-stream operators. Within collision, rank zero consumes completed rows in increasing lattice order as workers map later rows. D-prime uses 31 or 59 producers at the requested 32×1 or 60×1 placement. Test the prediction against uninstrumented wall time and use separate fold, wait and straight-wall times to explain differences.

Recipes and batch files are in `.work/_shared/S16-256/`. From the ticket worktree, the preparation scripts under `src/` run in order: `prepare.py`, `prepare_apps.py`, `choices.py`, `index.py`. Build each host/mic unit with `build.py {host,mic} {S1,B5,H4}` and stage with `stage.py`. Use the bundled Cygwin Python through `tools/run.py`. Host stdout, phase data and identity comparisons are under `.scratch/checks/` and the wrapper logs under `.work/_shared/S16-256/run-state/logs/`.

### D-prime host check and staged run

Three Haswell contexts reproduced both energy lines, the stable console and all 12 VTI files. Helpers handled 435,880 of 651,256 straight-wall cell updates across 5,128 lists. The ordered consumer committed 21,300,480 valid 16-byte records in 165,120 rows. The SIMD collision processed 19,522,440 sites. Profiled wall was 3.2190 s, the exclusive fold took 0.0392 s, and exposed worker wait across collision and walls took 1.2361 s. Wall-list calls took 0.4434 s inclusive of their waits; adding this to the exclusive phases would double-count. This functional control used two row producers and one consumer.

The KNC build links the original S16-250 x87 tape replay under `-mpc64`. The host uses ordered binary64 additions over the same records. From the ticket worktree, after the original OpenLB build, use the bundled Cygwin Python on `../_shared/S16-256/src/prime.py`, then `../_shared/S16-256/src/build.py {host,mic} S1 prime`. Both build commands resolve their paths from the worktree. KNC lint and the eight-file staging check passed. Native timings and exactness follow.

## D-prime native results and D-double-prime prediction

Both placements matched both energy lines and all 12 VTI files. At 32×1 bare time fell from D's 6.2521 s to 4.6755 s, a 25.2% reduction across batches. The ordered fold fell from 0.9203 to 0.3668 s. At 60×1 bare time rose to 7.3540 s. The same 651,256 wall updates were spread over 5,128 dispatches at both widths, or 127 cells per call. That gives about four cells per worker at 32 cores and two at 60. Inclusive wall-list time rose by 2.220 s when the team widened, while the fold changed by only 0.030 s. Dispatch and synchronization are plausible contributors. The capture has no independent dispatch-only timer.

| Placement | Bare | Profiled wall | Boundaries | Inclusive wall lists | Bulk | Worker wait | Fold | Other |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 32×1 | 4.6755 | 5.0195 | 2.8534 | 2.9956 | 0.6836 | 0.3976 | 0.3668 | 0.4920 |
| 60×1 | 7.3540 | 7.5187 | 5.0543 | 5.2153 | 1.2421 | 0.2660 | 0.3367 | 0.4162 |

The unchanged single-core oracle took 33.1511 s in the 04:05 D-prime batch versus 23.4008 s in the original batch, a 41.7% increase. Both used the same executable, launcher and input and produced identical results. The lead confirmed that both ran at 1.333 GHz on the same boot (`f9225f4b`). The 33.1511 s result remains unexplained. Neither capture breaks down the oracle's phases or measures interference or I/O conditions. The 32-versus-60 comparison is within one batch. The 25.2% D-to-D-prime difference spans both. Source captures are in `.work/_shared/S16-256/{card,prime}.out`.

**Prediction before D-double-prime timing.** The original one-context C/E boundary bucket was about 3.6 s, an upper proxy for serial wall work. At ideal balance a team with 15 or 31 collision producers would spend around 0.24 or 0.12 s on that work. Keeping the two nearest flat cells at either end of each wall in the original stage costs roughly 0.11 s at uniform cell cost (16/508 × 3.6 s). Allowing for corners, communication and output drains, predict 0.15–0.40 s in the caller's exclusive boundary phase at both widths. Allow 0.22–0.55 s at 16 cores and 0.11–0.35 s at 32 cores on the slowest producer, accumulated across timesteps. These are distinct scopes. Queue setup, changed collision partition, tape handoffs and cache misses can affect wall time. Test both clocks and bare launch time; moving work into another timing bucket alone would not demonstrate a speedup.

At 32 cores D-prime spent 56.8% of profiled wall time in the exclusive boundary phase. Holding every other phase fixed gives a conditional unchanged-work floor of 2.1661 s and a 2.32× ceiling for removing that phase entirely. The forecast of 0.15–0.40 s leaves 2.32–2.57 s before any additional exposed producer or tape wait. There is no corresponding 16-core D-prime measurement.

### D-double-prime implementation and checks

The flat-wall stencil reads velocities after propagation. On this fixed, single-block cavity, each collision producer first completes its pending wall cells from the preceding stream. At a vertical wall it owns the same y interval in the wall column and both inward neighbour columns. In the middle of the block it owns complete columns, including their horizontal walls. Tangential boundary velocity comes from the prescribed velocity field. Corner operators and the two flat cells nearest each corner on each side execute in the original post-stream order. A lattice output or final read completes pending cells first. This arrangement adds no dispatch or barrier to the collision pass.

The consumer replays S16-250's compact records under `-mpc64`. It visits columns in the original order and consumes successive y intervals in order on the six partitioned edge columns. The profile counts wall updates handled by collision producers, updates left in the original stage and pending updates completed for reads. It also counts collision dispatches and compares them with the persistent team's epoch counter. The second wall clock sums the slowest producer's boundary time per collision dispatch and can overlap the caller's work.

On three Haswell contexts the fused build matched both energy lines, the stable console and all 12 VTI files byte for byte. The two producers handled 629,268 wall updates inside collision. Over 1,281 timesteps, 20,496 updates stayed in the original stage (16 per step) and reads drained 984. Initialization ran 508 cavity wall updates plus four one-cell operator probes. OpenLB's `core/introspection.h` runs each wall orientation on a temporary lattice to discover its fields. D-prime's list counter covered only lists large enough to dispatch. The revised profile accounts independently for all 651,256 updates on those lists and the four probes. The team advanced exactly 1,280 epochs for 1,280 collision dispatches. The consumer committed 21,300,480 records. In this functional control, profiled launch took 2.6753 s, exclusive boundaries 0.0223 s, and accumulated slowest-producer wall time 0.1400 s.

To reproduce from the ticket worktree with the existing S1 objects, run the staged `src/fused.py`, `src/build.py {host,mic} S1 fused` and `src/host.py S1 fused` via the bundled Cygwin Python and `tools/run.py`. The linted target executable, `fused.files` and `fused.sh` are in `.work/_shared/S16-256/`.

### D-double-prime native results at 1.238 GHz

**OpenLB took 2.4337 s bare at 32×1, a 10.4× speedup over its 25.2739 s single-core oracle at the same clock.** At 16×1 it took 2.5575 s (9.88×). Each placement had one bare launch and one profiled launch. All four matched both energy lines, the stable console and all 12 VTI files byte for byte under `-mpc64`. The batch finished at 04:23 EST. Raw timings, identity checks and frequency readings are in `.work/_shared/S16-256/fused.out`.

| Cores × contexts/core | Bare | Profiled wall | Bulk | Propagation | Boundaries | Diagnostics | File output | Worker wait | Fold | Packing | Other | Launch |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 16×1 | 2.5575 | 2.6115 | 0.4082 | 0.0038 | 0.1889 | 0.0423 | 0.1386 | 0.9215 | 0.4645 | 0.0045 | 0.4246 | 0.0146 |
| 32×1 | 2.4337 | 2.3962 | 0.7517 | 0.0046 | 0.1994 | 0.0506 | 0.1387 | 0.1990 | 0.6015 | 0.0045 | 0.4309 | 0.0153 |

The caller's exclusive boundary time fell within the 0.15–0.40 s forecast at both widths. Accumulated slowest-producer wall time was 0.2259 s at 16 cores (forecast 0.22–0.55 s) and 0.1585 s at 32 (0.11–0.35 s). That timer overlaps the exclusive phases. Both profiles recorded 629,268 wall updates inside collision, 1,280 team epochs for 1,280 collision dispatches, zero separate wall dispatches and 21,300,480 ordered records. Widening the team reduced exposed wait by 0.7225 s, while bulk and fold together grew by 0.4805 s. The two bare launches differed by 0.1239 s.

**Clock state limits the comparison.** The lead reported an unrequested reboot between 04:05 and 04:22 EST, from boot `f9225f4b` to `85ca08f2`. All earlier runs that night used 1.333 GHz with turbo enabled. After reboot, MicSmc reported 1.24 GHz with turbo disabled. The card logged 1,238,094 kHz on CPU 1 before and after the fused batch's oracle. These are observations on the production 7120. Its documented nominal clock is 1.238 GHz (verified, R15 Table I p. 1619, `knc-machine.yaml` entry `nominal_core_clock`). The measured speedup therefore uses the oracle from the fused batch. A same-clock D-prime versus D-double-prime speedup remains unmeasured.

**Turbo estimate only.** If every part of the 32-core launch scaled inversely with core frequency, 2.4337 × 1.238 / 1.333 would give **2.26 s**. I/O and synchronization can scale differently. Only the non-turbo result qualifies for the final comparison.
