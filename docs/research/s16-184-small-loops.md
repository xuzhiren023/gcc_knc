# S16-184 | Running small loops together

**Phase 1 decision, 1 December 2026.** Pursue independent outer iterations through S16-158, S16-159 and S16-111. Hold a new sibling-sections pass. The best naive-code example can beat serial in a warm-team model, but competing outer-row parallelism costs about the same or less. Hold cross-invocation batching where the caller carries state. S16-149 has yet to supply exclusive region seconds, so the hot-site counts and final ranking remain open.

## Development corpus screen

The population is the 60 IDs in `tools/devcorpus/programs.tsv`. For each ID, read its par60 build log from S16-131, S16-129 or S16-126, in that preference order. These are build attempts, including partial builds and library targets. The compiler was GCC-KNC 975d3a900ea at `-O2 -march=knc -ftree-parallelize-loops=60`. S16-149 scopes its first attribution batch to 46 built programs. The extra dozen await S16-150/151 and their S16-182 profiles.

The reproducible screen joins GCC's report of 2–120 iterations completely unrolled in at least one compiled version to a source loop header. The 120 cutoff screens for short trips at 60 cores × 2 contexts. Profitability also depends on work per trip. Unrolling preserves work and can remove the source loop itself. A function containing such a loop supplies same-file call leads. For each ID we exclude observed outlined headers and their recognized descendants. We retain the closest recognized enclosing loop (a), maximal adjacent sequences of two or more recognized loops/calls (b), and calls inside an enclosing loop (c).

| Stratum | Logs | Programs with resolved short-loop files | (a) Nested sites | (b) Runs | (c) Caller sites |
|---|---:|---:|---:|---:|---:|
| N, naive | 13 | 9 | 50 | 7 | 18 |
| S, scientific | 10 | 7 | 182 | 14 | 28 |
| H, hand-tuned | 11 | 6 | 2 | 4 | 6 |
| C, C++ | 8 | 7 | 17 | 9 | 12 |
| G, generated | 8 | 5 | 15 | 74 | 0 |
| B, branch-heavy | 10 | 6 | 2 | 3 | 4 |
| **Total** | **60** | **40** | **268 in 24 programs** | **111 in 14 programs** | **68 in 14 programs** |

487 of 498 per-program diagnostic filenames with a short-loop marker resolved inside the build or source tree. The remaining 11 were outside the selected roots, missing or ambiguous. The table counts nominations. Source order cannot establish the selected template/inline path, effects, aliasing, runtime trips, execution frequency or which path an iteration guard takes. Name matching misses cross-file calls, and macro-generated control flow, labeled Fortran DOs and dynamic extents have incomplete coverage. In particular N10/N11 had no matching short-loop file, while source review found small live workloads in both. G4 alone supplies all 74 G runs.

Run the following from the ticket worktree with the project Cygwin environment and an existing `.scratch/`. The TSV keeps file, line and site evidence for every nomination.

```sh
python3.12 tools/run.py --name s16_184_scoped_calls --inputs tools/devcorpus/small_loops.py tools/devcorpus/programs.tsv -- bash -c 'python3.12 tools/devcorpus/small_loops.py --shared ../_shared > .scratch/sites.tsv'
```

## Dependence and reach

**(a) Outer iterations.** Eight targeted translation units across all six strata have local opt-info and parloops2 details in `.scratch/{N7,N10,N11,S2,H3,C8,G2,B2}.{opt,parloops2}`. The strongest cases for the existing tickets are:

| Site | Work and reason the compiler stops | Disposition |
|---|---|---|
| N7 FastGaussianBlur, `fast_gaussian_blur_template.h:396` | Each mirror-blur row uses its own accumulator and output row, with several inner loops sharing that accumulator. The 1-channel kSmall outer loop reports failure to analyze data dependencies. The driver allocates separate input/output buffers. | S16-158, prove cross-row independence across every sibling while preserving their order within a row. |
| N10 genann, `genann.c:238,264` | Two executed neuron loops in the 4-input, 4-hidden, 3-output workload each enclose a 4-term strict dot product. The dump rejects neuron-loop iteration counts and rejects the inner FP reduction. An indirect activation, advancing pointers and a shared output buffer need proof. | S16-111 for known activation effects, S16-159 for short outer extent only after legality. |
| N11 llama2.c, `run.c:222,224` | 48- or 96-row projections contain 48-term ordered dots. The standalone outer loop has unknown input/output dependence and the inner sum fails reduction recognition. In the S16-147 pre-entry L dump (4baa063d400), two inlined outer instances at 222:19 already outline with two range checks. An active team selects their serial version. | S16-159 for guarded, profitable row work. Retain inline context and the actual entry-prefix path when crediting new reach. |
| B2 BLAKE3, `blake3_portable.c:145–160` | Output advances 32 bytes per input. The legacy and pre-entry L dumps stop at the inlined key-to-local copy clobber. Full chunks carry chaining state through 16 blocks internally. The portable dispatch width also limits the actual outer trip. | S16-111 if output versus indirect inputs can be proved disjoint and enough inputs arrive. Preserve block order. |

In S16-148's two-program pilot ledger, N7's 13 nominations map to four enclosing headers. Twelve map to 138:19, 271:19 and 396:23, all carrying the vectorizer's sibling-nest diagnostic. The parloops dump independently shows the row-dependence analysis failure at the mirror specialization. The thirteenth maps to 653:31, where the L arm already outlines with an alias guard. Multiple channel counts and border modes occur in the build; only the one-channel mirror mode applies to the staged input.

N7 has an actual card timer around the entire blur. It reported **13.058 s and 13.157 s** across serial/par60 on a 4096² one-channel image. These are enclosing times including all passes and transposes. The seconds attributable to the row refusal are unknown. [Workload](../../tools/devcorpus/compare.sh) · S16-129 card capture `card-results/N7.log`, job `claude-96fbdeb84aff47e8a900bcd2fc7bcebc`.

**(b) Sibling runs.** Manual review identified the following 11 runs with disjoint writable ranges across nine programs and all six strata. This is a selected inventory, including dynamic-size and recursive calls outside the lexical screen. For shared reads, only intersection with a write blocks concurrent execution. Side effects, FP environment, exits and the chosen profile path still need checking.

| Stratum and sites | Runs | Reads, writes and useful-work limits |
|---|---:|---|
| N11 `run.c:260–262,334–335` | 2 | Query/key/value share the normalized input and read distinct weight ranges. Their outputs are a separate allocation and slices of separate key/value caches. The FFN pair shares the input and writes separately allocated hidden buffers. Both groups join before their consumers. |
| N8 `lodepng.c:2801` | 1 | Two sets of three stores initialize separate struct members. This is initializer work. |
| S6 MFEM `fe_coll.cpp:1794,1798` | 1 | Constructor clears distinct embedded segment and triangle pointer arrays of lengths two and six. |
| H7 libjpeg-turbo `jcapimin.c:74`, `jdapimin.c:73` | 2 | Separate quantization and Huffman table slots initialized once per compressor/decompressor creation. The build disables x64 SIMD. |
| C3 pbrt `loopsubdiv.cpp:67,71` | 1 | Triangle vertex/face pointers and four child pointers are separate fields. The staged scene contains a sphere. |
| G4 acados `casadi_erk4_chain_nm2.c:323–325` | 1 | Three six-element copies from workspace offsets 131, 137, 143 into offsets 6, 42, 70. All six ranges are disjoint. |
| G2 KPP `corpus_Integrator.c:625–632` | 1 | Treat each initializer and its stage loop as one section. Both read stage vectors K. One writes local Ynew and the other local Yerr. The error norm consumes both. Within either section, successive WAXPY calls update the same vector in order. |
| B2 BLAKE3 `blake3.c:318,320` | 1 | Portable branch of an x64-dispatched implementation. Recursive children read adjacent input subranges and a common key, write separate chaining-value ranges and return distinct counts. The parent consumes both. The staged driver feeds at most 4 KiB per update. |
| B3 libsodium `kem_mlkem768_ref.c:582–583` | 1 | Two in-place transforms on separate local polyvectors. The staged signing driver never calls ML-KEM key generation, so this region contributes **0 s** by control flow. |

Examples rejected on review include N6 `dng.c:36,39` (sum consumed by normalization), H8 Opus `shell_coder.c:89–92` (every output feeds the next call), S2 `bcond.periodic.F90` (perpendicular halo loops share corner elements), and B3 `ed25519_ref10.c:209–210` (both calls update the same field element). C8's CBOR and MessagePack checks share a read-only JSON value, but the second conversion is short-circuited and can allocate or throw. These receive no independent-run credit.

**(c) Repeated invocations.** Besides the 68 lexical leads in five strata, G2 has two call sites at lines 627 and 632, each invoked six times per Rodas4 step attempt. N10 makes **750,000** training calls (5,000 passes × 150 samples) through one static site at `example4.c:96`. Each call updates weights consumed by the next sample. Its 150 evaluation calls at line 103 share mutable neuron scratch. N11's token loop at `run.c:746` consumes the preceding sample and grows attention history. None of those serial caller iterations can simply be assigned to different workers. G2 does permit overlap *between* its two stage groups, already counted in (b).

## Model

One invocation of either N11 group in one layer is the accounting unit. Staged shape from `tools/devcorpus/stage_ns.py`: two layers, four heads, 48 input coordinates and 96 hidden coordinates. Preserve per-row summation order. Consider an already-bound team with two contexts per active core and one fork/join per group. Any per-section nested fork is extra. Compare against both serial execution and independently parallelized output rows.

| Term | Input and scope | Value |
|---|---|---|
| One core, one row | knc-twin 0.4.0, `card-7120-measured`, linked N11 serial `matmul`, 0x403a68–0x403b65, three vector trips. The standalone row models inlined work. | 172 dynamic instructions, 673 predicted cycles. The 206-cycle dependency term includes cold start. The strongest remaining floor is 171 cycles for issue spacing. |
| One core, two rows | Shared read-only input, separate weights and stacks, 48 unit inputs and weights 1 or 2. Expected x87 sums 48 and 96 passed. | 344 instructions, 270-cycle conditional L1-port bound, 674 predicted cycles for the pair. Leading stall is serialized x87 work. |
| Clock and overlap | 1.238 GHz nominal on production 7120P, verified R15 Table I p.1619. Single-context issue spacing from R01 pp.19,23–24, verified architectural guide, stepping unspecified. Machine keys `nominal_core_clock`, `thread_issue_interval`. | 0.544 µs per solo row or per pair on one core in this scenario. |
| Team cost, production 7120, reported | S16-67 `autopar_runtime_costs`. At 15/30/60 cores ×2, parked medians are 12.35/29.57/68.59 µs. Sleeping medians are 0.859/1.581/3.116 ms. | S16-102 round-five settled dispatch 14.264/31.688/65.578 µs, creation increment 5.153/11.100/25.855 ms. Fork includes join. |
| Useful work by placement | S16-102 `autopar_useful_time` reports compute cost multipliers 1.287/1.160/1.039 at 15/30/60 cores ×2. | Apply 1.287 to the two-row time per wave for each 15-core subgroup. This transfers a compute calibration to another workload. |

The twin reports `timing_prediction: ok`, functional exactness, `unvalidated_scenario_estimate` for both densities, and no unsupported row instructions. Fixed L1 data, resident code, predicted branches, actual instruction layout, private aligned stacks and no inter-core contention are scenario assumptions. The input values are synthetic. Copy guards, partition setup, per-row entry/exit, cache misses and barriers inside a group are unpriced. The two source streams read 384 bytes per row before reuse, in addition to stack traffic from moving vector products into the ordered x87 sum.

| Per layer and group | Serial row estimate | One team split into disjoint groups | Alternative: consecutive 15×2 row teams |
|---|---:|---:|---:|
| Q/K/V, 3 × 48 rows | 78.28 µs | 60×2 fork, three 15-core groups, 15 idle cores. Two waves each. **66.98 µs, 1.17×** | Three forks, two waves per fork. **47.00 µs** |
| FFN, 2 × 96 rows | 104.37 µs | 30×2 fork, two 15-core groups. Four waves each. **34.49 µs, 3.03×** | Two forks, four waves per fork. **34.13 µs** |

The twin counts 135 L1 port accesses per row. With whole rows assigned to 15 cores, at least one core gets four Q/K/V rows or seven FFN rows. Their conditional useful-work floors are 540 and 945 cycles (0.44 and 0.76 µs). Dispatch is empirical. The price uses two or four waves, including the partial last wave. Equal balance and the same cost for a partial wave are approximations. With section calls executed serially on two different cores, the FFN pair costs about 14.264 + 52.19 = 66.45 µs on a warm 15×2 team. The row-partitioned price needs explicit subgroup worksharing.

A sleeping dispatch alone exceeds both groups' serial estimates. At ±25% on warm dispatch, the two FFN row-parallel strategies overlap. N11's existing serial decoder reported 66.458 tokens/s (15.05 ms per timed token). The two groups across two layers represent an estimated 0.365 ms/token, about 2.4% of that time. The modeled grouped saving is 0.162 ms/token, roughly 1.01× at program scope under these assumptions. The profile share, native region time, bound/measured and prediction/measured ratios remain unknown. [Calibration](s16-102-selector.md) · [Dispatch measurement](autopar-runtime-costs.md) · S16-129 `card-results/N11.log`.

G2 provides a second-program check on balance. Rodas4 runs six WAXPY stages, all six solution coefficients nonzero, but five of six error coefficients zero. The serial binary's complete `WAXPY` at 0x422540, N=74 and disjoint unit-stride arrays, took **339 predicted cycles** for a nonzero coefficient and **54** for zero. Both modeled paths passed expected outputs (`unvalidated_scenario_estimate`, fixed L1). The adapter flagged missing scatter occupancy on an untaken path. At nominal clock the six calls on the short side total about **0.492 µs**, before its initializer and caller overhead. Reordering two whole sections can save only the shorter side. A new 14.264 µs ready fork has no supporting case here.

## Ranked decisions and remaining evidence

1. **(a) Go through existing tickets.** Six-strata static breadth, 50 N sites, a 13-second N7 enclosing measurement and a portable x64 fallback in B2. S16-158 should take N7 row nests, S16-159 should price N10/N11 outer work with team size capped by trip count, and S16-111 should inspect effects at N10/B2 calls. Require disjoint outputs and exact order inside each dot, row or chain. Credit only paths still serial on the entry prefix.
2. **(b) No-go for implementation on present evidence.** Independent writes occur in all six strata, including N11 and x64-oriented B2/H7. The calibrated cases give no clear advantage over the cheaper existing outer-loop work. Reopen if exclusive profiles show repeatable hot groups and a speed advantage beyond the model uncertainty over the best legal competing plan. N11's two groups and B2's left/right call pair are the first attribution requests.
3. **(c) No-go for a separate batching pass.** Route legal outer calls to S16-111. Real sample-to-sample or stage-to-stage dependence persists in the strongest repeated examples. Any proposal to change scratch ownership or parallelize across dependent invocations needs a separate legality argument and measured seconds.

**Attribution still required.** The summed measured seconds for (a), (b) and (c), and counts of independent runs confirmed hot, are unknown. Join the S16-148 program/file/line/column and inline context to S16-149 exclusive intervals. Assign each interval once across a sibling group; retain unresolved samples, library time and overlapping (a)/(c) alternatives separately. Confirm regions above the collector's 5% threshold. Do the same for the conditional dozen after onboarding. The existing scope timers, zero-workload cases and predictions above cannot fill that column.
