# S15-54: initial alignment-peel census and gate evidence

2026-11-27. Model-first artifact, standard tier. The lead accepted the existing
GEMM and Jacobi profiles as descriptive evidence to select both for a candidate
and card A/B. No held-out unit was opened or scanned.

## Census

Read-only evidence: S6-04's reporting contract; existing profiles in
`docs/research/m4-baseline.md` (Hot functions, sampled regions and code properties)
and `.work/_shared/S15-83/report.md`; archived `knc-ser` build logs and binaries
under `.work/_shared/S15-83/build/knc-ser/`. Compiler for the latter: installed
16.2.0-5, strict `-O3 -march=knc -g`, one serial worker. Disassembly excerpts are
in `.scratch/{gemm,jacobi,heat}.asm`, generated with the project cross objdump.
No new compilation was used to reconstruct a historical executable's decisions.
S6-04 reports costed candidates, not selected machine loops; it supplies neither
trip counts nor dynamic residency. Historical selected-loop diagnostics are not
available in these three build logs.

| Program / region | Trip count | Unaligned pairs per 8-double output group | Useful bytes/output at L1 | Residency evidence / limitation | Existing p |
|---|---:|---|---:|---|---|
| PB-gemm inner update | 512 | 2 load pairs + 1 store pair | 24 (B read, C read/write) | Two 4 KiB rows fit L1 geometrically; full three-matrix set 6 MiB. B row reuse at higher levels must be accounted separately. | S15-83 83.3% sampled; M4 qualified estimated CPU exposure 0.719 s / 0.89267 s = 0.8054, not an exact elapsed fraction |
| PB-jacobi-2d, both sweeps | 510 | 5 load pairs + 1 store pair; emitted body is unrolled | 48 (five reads, one write) | Three input rows plus output row = 16 KiB, fits L1 geometrically; two full arrays = 4 MiB. Layer reuse is plausible, not a measured cache-hit fraction. Two shifted streams cannot co-align with the center. | S15-83 41.2% + 38.2% sampled; M4 80.88% of 68 PCs, explicitly underqualified |
| PB-heat-3d, both sweeps | 62 | 7 distinct source streams + 1 store pair per vector output group in source; archived code has load pairs, FMA reuse and substantial unrolling (not yet fully counted) | 64 (seven distinct reads, one write, before cache reuse) | Three input planes plus output plane = 128 KiB; L2 candidate, not a wholly L1-resident kernel. Full arrays 4 MiB. Short row magnifies entry cost. | S15-83 33.3% + 33.3% sampled; M4 63.27% of 49 PCs, explicitly underqualified |
| PB-atax update | 4096 | M4 confirms vector FMA update; exact pairs not counted here | 24 for y += tmp*A | 32 KiB A row plus 32 KiB y; L2 candidate, full matrix 128 MiB. Matrix traffic remains unchanged. | M4 5.38% of 93 PCs; S15-83 7.3% at source update; small and uncertain |
| STREAM scale/add/triad | 16777216 | M4 reports vector arithmetic and non-temporal stores; no evidence that peel can remove the existing aligned store | 16 / 24 / 24 | Three arrays 384 MiB: streaming control. Do not credit issue savings as bandwidth savings. | M4 three vector loops 55.08% of PCs, estimated exposure 4.289 s |

Pairs are two instructions each, not two logical streams. The heat source-stream
count is not an executed-instruction census. GEMM's actual archived body is
`0x4014c8..0x401507`: four loadunpack, one FMA, two packstore, add, compare,
branch; no prefetch, call or stack reference inside. The broadcast/x87 bridge
at `0x4014a6..0x4014c4` is outside the body and receives no gain credit.
Jacobi's first vector output group begins at `0x400d50`: ten loadunpack,
four adds, multiply, two packstore. Later groups repeat this shape. Aligning
the output does not prove input co-alignment; the +/-1 streams remain shifted.

Other profile screening (not new assembly scans): PB-cholesky/ludcmp's M4 hot
initialization/reductions are scalar x87; NPB-CG and HPCG's leading sampled
regions are indexed ordered reductions; NPB-EP is scalar recurrence/libm;
NPB-IS is indirect integer work. None supplies a second established cache-hot
unaligned-vector case from those profile classifications alone. This is not a
claim that these programs contain no eligible cold vector loop.

## Model

Fixed work: one double output (8-double group for counts), one serial worker on
production project 7120, full runner profile; historical profiles and installed
compiler above. Evidence date: 2026-11-27 census, historical measurements retain
their own configurations. Uncertainty: at least 20% on transfer to these shapes;
no selection between variants within 20% on twin predictions.

| Term | Formula / input | Value and qualification |
|---|---|---|
| Thread issue | 2 cycles * legal bundles / 8 outputs | Machine `thread_issue_interval`; architectural V, R01 pp.19,23-24 / R17 slides 10-14, architectural overview, not stepping-qualified production measurement. GEMM five U-only operations alone require >=10 cycles/group = 1.25 cycles/output; ignores store/control constraints, so only a weak resource bound. |
| Core issue | bundles / (1 bundle/core cycle) | Machine `core_bundle_rate`, V, R01 p.19 / R02 pp.34,56; architectural description, not production timing. Do not count all packstores as U-only. |
| Cache capacity | live rows/planes versus 32 KiB L1, 512 KiB L2 | Machine cache geometry V, R01 pp.22-23; geometric inference, not measured residency. |
| L2 empirical load term | transferred lines/output * 5.96 TSC ticks/line | Machine `l2_effective_load_reciprocal_throughput`, R, production 7120 at four threads/core, S6-03. Not a proven link roof and not matched to these single-thread kernels. Exact transferred lines unknown; no numeric single-thread bound inferred. |
| Card memory empirical roof | useful bytes / matched sustainable bandwidth | Machine `stream_sweep2_bandwidth`: read 186.14, write 169.74, copy 163.90, triad 168.23, rmw 179.39 decimal GB/s, R, production 7120 full-card S11-06. Different winning configurations; cannot apply to serial loop time. Traffic count conventions exclude RFO/ECC. |
| Serial memory load throughput | lines * 19.48 TSC ticks/line | Machine `memory_effective_load_reciprocal_throughput`, R, one core/four contexts. Also unmatched to one context. Loaded latency unknown, not zero. |
| G2 body prediction, reused | unaligned / target-aligned / co-aligned | S15-51 twin 0.4: one context 1.504 / 1.254 / 0.879 core cycles/float; four contexts 0.691 / 0.566 / 0.390. Status ok; class unvalidated_scenario_estimate; functional exact on that input only. L1 fixed-level, all branches predicted, 256 floats/context, +4-byte pointers, prefetches retained. No unsupported forms/status reported in the archived summary. These are body predictions, not measurements or bounds for stencil/GEMM. |
| Entry and peel | H cycles per entry, including masks, address adjustment, masked arithmetic/accesses and new tail behavior | Unknown until generated candidate. Neither mask cost nor peel is free. Also must preserve FP exceptions and page safety. |

For G2 only, body-savings break-even is N > H/0.250 (one aligned, one context)
or N > H/0.625 (co-aligned). The four-context per-output equivalents are
H/0.125 and H/0.301 only if H uses the same aggregated accounting. There is no
justified numeric compiler threshold yet. No value is proposed from body-only
figures or from a guessed mask setup cost.

Ticket-capped optimistic regional s: at most 1.2 for one stream and 1.7 for
co-aligned streams, only when issue-bound. At s=1.2, p must exceed 0.17476 to
reach 1.03 whole-program; at s=1.7, p must exceed 0.07074. The Jacobi/heat
all-streams-aligned case is impossible because of shifted reads.

| Candidate | Illustrative p | Upper scenario s | Amdahl scenario, excludes H | Gate status |
|---|---:|---:|---:|---|
| GEMM | 0.8054 estimated CPU exposure / wall reference | 1.2 | 1.155 | Plausible first candidate; exposure and working-set evidence support investigation, not measured improvement |
| Jacobi | 0.794 sampled fraction | 1.2 | 1.153 | Plausible second candidate, but no qualified elapsed exposure/residency or shape-matched prediction |
| Heat | 0.666 sampled fraction | 1.2 | 1.125 | L2 and short-row uncertainty, overhead not priced |
| ATAX update | 0.0538 sampled fraction | 1.2 | 1.009 | Cannot meet 3% even under this optimistic one-stream scenario |
| STREAM | any p | 1.0 bandwidth-bound scenario | 1.000 | Regression control, not an implementation-gate win |

T_lb: GEMM U-only weak bound 1.25 core cycles/output for one context; other
terms unknown or not matched. No complete per-program lower bound claimed.
T_pred: G2 reused estimates above; unknown for actual census kernels.
T_meas: existing whole-program runs are not regional cycles/output. No matched
candidate measurement. Term/T_meas, T_lb/T_meas and T_pred/T_meas: unknown,
including L2 and memory utilization. FLOP roof is not the identified lever.
Diagnosis: issue-slot reduction is plausible. The lead accepted the descriptive
shares for implementation on 2026-11-27 (`LEAD-ANSWER-1.md`). At the sampled p
values, the required *net* regional time reductions for 1.03x overall are about
3.6% for GEMM and 3.7% for Jacobi (including peel and tail costs). The card A/B
decides whether both meet 3%. Reject a candidate if any memory-bound control
slows beyond the measured noise.

## Existing compiler mechanism and next decision

Current GCC already has `vect_use_loop_mask_for_alignment_p` in
`gcc/tree-vectorizer.h` and `vect_prepare_for_masked_peels` in
`tree-vect-loop-manip.cc`. The latter aligns data-reference initial addresses
down and records skipped lanes. It requires a fully masked loop, so it does
not by itself guarantee an unmasked aligned steady-state body or cheap entry.
KNC currently defaults `vect-max-peeling-for-alignment=0` in i386-knc.cc.
Simply lifting that default risks the x87 prologue the ticket forbids.

The archived corpus recipes do not pass the inter-array padding option to
PolyBench. Its allocator uses `posix_memalign` with 4096 bytes, and both tested
kernels have 4096-byte rows. GEMM's two hot stream bases therefore start
co-aligned, although the optimizer cannot see the allocation guarantee across
the call. Jacobi starts each row at column 1. Its center and adjacent-row
streams share the destination's runtime residue, while the horizontal
neighbors do not. An implementation that aligns just the destination cannot
assume the same gains as one that also exploits this relationship. It must
prove the relationship or test it, and account for both paths.

The existing AVX-512-style mask control understands skipped lanes in the first
iteration. Applying it throughout would also leave masking in the main loop.
On KNC, unknown-alignment masked memory becomes gather/scatter. An aligned
destination alone therefore does not justify selecting an all-iterations
masked loop for Jacobi or GEMM. The useful implementation needs masked edge
iterations and full-vector body accesses, with the existing legality checks
for masked operations retained.

## Red checks and card preparation

The installed 16.2.0-5 compiler at `-O3 -march=knc` compiled
`tests/t1/knc-mask-align-peel.c`, then failed the expected scan for a masked
aligned move in `peel_long`. In `.scratch/knc-mask-align-peel.s`, the long
backedge contains a load-unpack pair and a pack-store pair. The short fixture
also emits the pairs. This was a scan failure after successful compilation.
Log `../_shared/S15-54/run-state/logs/S15_54_red-20261127-184732.log`.

`tests/regress/knc-mask-align-peel-card.c` calls the same optimized long kernel
on 511 floats ending exactly at an unmapped page. It checks all elements and
the word immediately before the array. Its separate `-O0` driver supplies
exact dyadic inputs and a scalar expected value. The lead's native run printed
`S15-54 page-end PASS`.

## Candidate and timing threshold

The opt-in setting is `--param=vect-masked-alignment-peel=256`. The off
arm uses 0 on the same slot-1 build. It accepts fixed-trip, forward,
contiguous, naturally aligned scalar streams with a fixed 64-byte vector
width. It chooses the stream with the largest net reduction in bytes
accessed through unaligned vectors, preferring a store on ties. It uses the
existing data-reference proofs to recognize co-alignment. Independent bases
receive no runtime co-alignment check in this ticket.

The initial gate budgets 48 core cycles for the G2 example on one context.
At two cycles per issued bundle that is eight bundles for address and count
setup, eight for the two masks, and eight for the extra costs of the two
masked edges. These are engineering estimates pending generated assembly.
The G2 one-stream prediction saves 0.250 core cycles per output, giving an
estimated entry break-even at 192 outputs. The 256-iteration threshold
allows 16 cycles beyond that entry estimate in the G2 case. The vectorizer
also charges for the masks, address and count operations, and edge memory
operations. The assembly and card results will establish whether the entry
estimate transfers to GEMM and Jacobi. STREAM is the memory control.

The prologue starts at the aligned line using a first-iteration mask. The
epilogue uses the final vector's active lanes, including all lanes when
the adjusted count is a vector multiple. The intended middle loop uses a
constant full mask. If ordinary partial-vector legality fails, analysis
retries the existing vectorization path. Ordinary `-O3` leaves the candidate
off pending the four-arm comparison.

The GEMM, Jacobi and STREAM plans under `../_shared/S15-54/` run a
byte-for-byte output precheck before recording six samples per arm. The
launcher pins a single worker to the first CPU granted on one physical
core. The inputs are GEMM 512 cubed, Jacobi 512 squared for 100 steps, and
STREAM 16,777,216 doubles per stream. STREAM records its own kernel timings
so capture-file materialization does not enter the bandwidth comparison.
The old arm is installed GCC-KNC 16.2.0-6 while the frozen S16 prefix is
pending. The GCC 5.1.1 `-O3` arms are the existing S15-90 binaries.
The `-6` GEMM and Jacobi binaries built and passed lint. The lead built and
linted the `-6` STREAM arm after the engineer's compile failed reading the
installed `syslimits.h`. Log `../_shared/S15-54/run-state/logs/S15_54_baselines_stream_lead.log`.

The lead built GCC commit `540231d9d60` in slot 1. Its T1 scan with the peel
enabled failed on the expected masked aligned move. The vectorizer dump
selects `*_3` for the 511-iteration loop and then rejects the peel at
`cannot form masked alignment peel`. KNC supplies `WHILE_ULT` mask controls,
while the first implementation required vector-compare controls. The compiler
falls back to unpack/pack pairs on the long backedge. T1 log
`../_shared/S15-54/run-state/logs/S15_54_green-20261127-194832.log`.

GCC commit `bd9b52d9568` uses the existing `WHILE_ULT` controls for the first
and last vectors and charges for their scalar mask setup. It requires one
full-width mask per vector iteration. The lead's slot-1 build passed (log
`.work/_state/logs/s15_54_gcc_build2_lead-20261127-195848.log`). T1 passed on
that build with the 256-iteration threshold, covering the masked aligned
edge, aligned long-loop backedge, absence of x87 in the fixture and unchanged
unaligned accesses in the short fixture. Log
`../_shared/S15-54/run-state/logs/S15_54_green-20261127-200727.log`.

## Staged code and native handoff

The guard-page witness and both on/off arms for GEMM and Jacobi built and
passed `knc_lint`. Logs under `../_shared/S15-54/run-state/logs/` are
`S15_54_stage_guard-20261127-200827.log`,
`S15_54_stage_polybench_peel-20261127-200827.log` and, for the two completed
off arms, `S15_54_stage-20261127-200737.log`.

| Region | Off | On |
|---|---|---|
| GEMM inner update | `0x4014c8..0x401505`, two load pairs and a store pair per eight outputs | `0x401760..0x401802`, four-way unrolled. Per eight outputs, one load pair for B, an aligned memory add and `vmovapd` store for C. The body uses separate multiply and add where the off body uses FMA. The masked edges retain FMA and use gather for B. |
| Jacobi sweeps | Five load pairs and one store pair per eight outputs | `0x400ea0..0x400f0d` and `0x4011c0..0x401228`. Per eight outputs, three aligned input loads, two load pairs for the shifted inputs and one store pair. Both masked edges use gathers for shifted inputs and scatter for the output. |

The vectorizer dumps are `vect.peel.189t.vect` in the two workload stage
directories. The A/B measures the full code-generation change, including
GEMM's change in contraction and unrolling and Jacobi's edge overhead.

The engineer's STREAM off-arm compile stopped at
the slot-1 build's `gcc/include/limits.h:34` because the sandbox could not
read `gcc/include/syslimits.h`. The stage log above records the failure.
The lead built and linted both slot-1 arms
(`S15_54_stage_stream_lead.log`), and ran all four card plans.

## First native results

One worker, six samples per timed arm. Times are wall seconds and the old
comparison arm in this first run is the installed GCC-KNC 16.2.0-6.

| Workload | Off | Peel | GCC-KNC -6 | GCC 5.1.1 -O3 | Output |
|---|---:|---:|---:|---:|---|
| GEMM | 0.8883 | 0.8844 | 0.8908 | 2.3947 | Exact in all samples |
| STREAM | 7.3975 | 7.3994 | 7.4028 | 24.39 | Exact in all samples |
| Jacobi | — | — | — | — | GCC-KNC arms exact in the precheck. The GCC 5.1.1 output differed and the driver exited before sampling. |

GEMM's 0.4% decrease is within noise. STREAM's Copy, Scale, Add and Triad
kernel averages differ by at most 0.3% between the two slot-1 arms. Logs under
`../_shared/S15-54/` are `guard-page.txt` and each workload's `card.txt`.
The Jacobi follow-up reports a GCC 5.1.1 output mismatch
and skips that arm's samples. GCC-KNC mismatches and unverified executions
still stop the plan. Both follow-up plans use the frozen S16 baseline
`7fabe5e308c` for the before arm. The host driver check exercised both the
GCC 5 mismatch and a failing peel precheck.

## L1 add Model

`bench/whole_programs/knc-alignment-peel-l1.c` repeatedly adds 1.0 to
4,095 floats starting four bytes into a 64-byte-aligned 16 KiB array. Each
call has one read and one write per element, eight useful bytes per element
at L1. The one worker reuses the same array for 65,536 calls. The read and
write of each element share an address, so the peel can align both. L1 fit
is inferred from `cache_line_bytes` and `l1_data_capacity` (R01 pp.22–23,
R17 slides 13–14, verified architectural geometry). The warm model assigns
no L2 or memory demand traffic. Native residency, clock and the timed
region's share of wall time remain unmeasured.

One context on the `card-7120-measured` profile, slot-1 compiler
`bd9b52d9568`. The model inputs are linked `add_one` functions, including
entry, edges and return, with the first call's array and exact expected
output. The off and frozen before backedges at `0x400918..0x40094d` issue one
load-unpack pair, one pack-store pair and two prefetches per vector group.
The peel backedge at `0x4009a0..0x4009c3` issues an aligned `vmovaps` load and
store with no prefetches. Its trace includes the mask setup, masked
prologue, and masked epilogue. This comparison includes differences in
software prefetching as well as aligned moves.

| Term, core cycles per 4,095-float call | Formula / source | Off and frozen before | Peel |
|---|---|---:|---:|
| Thread issue spacing | Optimistic twin bundles at the machine's two-cycle same-context spacing (R01 pp.19,23–24 and R17 slides 10–14, verified architectural description) | 2,565 | 2,089 |
| Core issue | Twin minimum issue events at one per cycle (R01 p.19 and R02 pp.34,56, verified architectural description) | 1,283 | 1,045 |
| L1 port | Twin trace accesses at one per cycle in this profile | 1,025 | 519 |
| L2 prefetch issue | Trace prefetches × profile occupancy | 510 | 0 |
| Gather occupancy | Tail line completions × profile occupancy | 7 | 0 |
| Conditional bound | Maximum resource floor above | 2,565 | 2,089 |
| Timing prediction | knc-twin 0.4 whole-function simulation | 4,371 | 3,404 |

Both twin commands returned `ok` and exact outputs for all three arms,
with no unsupported forms. Bounds are `conditional_bound`. The simulator
reports `unvalidated_scenario_estimate` for this shape. The model assumes
L1 hits and hot instruction cache, correctly predicted branches, and the
profile's load/store pairing, prefix, forwarding and interlock rules. It
initializes adapter placeholder vectors to zero and uses the binary's
constants. The off and frozen tails use one-line gather/scatter mask
completion per execution. Spacing and dependency waits dominate the
prediction. The cold-start dependency estimates (283 and 269 cycles) are
excluded from the resource floors. The model log is
`../_shared/S15-54/run-state/logs/S15_54_l1_model-20261127-214437.log` and
the assumptions and parameter reports are in `.scratch/l1-*/summary.md`.

Prediction before timing is **22.1% lower kernel time (1.28x)**. For a
measured wall share `p` of calls to the kernel, the predicted wall-time
reduction is `0.221 × p`. This shape lies outside the validated compiled
families and the card decides whether the gain clears 2%. Native timing,
spread and bound-to-measurement ratios are pending.
