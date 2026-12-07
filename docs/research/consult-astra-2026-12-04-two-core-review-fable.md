<!-- Claude Fable 5.2 subagent, maximum effort, read-only review of consult-astra-2026-12-04-two-core.md, 2026-12-05 00:0x EST. Saved by the lead without edits apart from this line. -->
# Review of the Astra consultation on two-core execution (2026-12-04)

Read-only review: nothing changed, no card job, no build.

## Verdict

- The arithmetic and most hardware facts hold, but the lead proposal (a caller plus one persistent worker for independent calls) is S16-184 form (b), already held as "no-go on present evidence" and capped at 2x on a share nobody has found hot.
- Its placement table repeats S16-106's experiments on this card, which were negative.
- It cites S16-56 backwards, and its vector-log gains assume a kernel the project lacks: today's is no faster than scalar libm in the latest probe.
- It does not name the larger levers: a whole-card ordered commit for EP, a real IMCI math kernel, and the programs' own x64 SIMD paths, which the corpus builds switch off.
- Six small card experiments follow. EP's ordered commit and the log kernel are the likeliest survivors.

## Claim-by-claim review

| Claim | Verdict | Project evidence | Consequence (benefit, risk, rules) |
|---|---|---|---|
| Revision 1: the 24% straight-line time needs call context | Correct | `.work/_shared/S16-149/regions.tsv`: 129.1 of 543.5 application s, led by leaves called per cell, ray or block: OpenLB CSE collide 21.87 s, four small c-ray functions 14.8 s, BLAKE3 portable compress 8.17 s. | This time belongs to the calling loops (S16-111, S16-98), not to call pairs. |
| Revision 2: library time and parallel time overlap | Correct | Exclusive rows are disjoint (98.1 + 414.4 + 129.1 = 641.7 s), but the 19% census omits callee time and inclusive rows double count (N2: 126 s on 78.4 CPU s). | Do S16-97 step 2 (call paths) before sizing anything across calls. |
| Revision 3: "70% of the gap" is not established | Partly | `docs/research/card-vs-x64-host.md:209` is a matched-build split over seven programs, but its per-thread factor includes x87, libm and compiler residue (ratios 5.9 to 30.6). | Keep the number. "Mostly hardware" is unproven. |
| KNC facts: issue rule, private L2, remote-line cost, address sensitivity | Correct | `docs/research/knc-machine.yaml` `thread_issue_interval` 2; C11 190.6-195.0 ns per remote line, about 240 cycles; S16-106 +21% from the control-line address. | Two omissions matter: the x87 multiplier and divider are shared per core (2.00 and 37.94 ticks per op), and masked-off lanes set FP flags (S14-01). |
| Two-core execution of independent calls | Partly | `docs/research/s16-184-small-loops.md` (branch `s17/S16-184`): 111 lexical runs in 14 programs, 74 in G4; 11 reviewed across all six strata, mostly initializers and short copies, none shown hot; N11's pair priced 34.49 µs against 34.13 µs for row teams. Spinning round trip (S16-106): 86 ns to a sibling context (106 cycles), 1.29-1.56 µs to another core (1,600-1,930 cycles). Parked 15-thread team: 9.7-10.0 µs (S16-67, S16-243). | Worthwhile overlap is about 4-5 µs per side on another core. At most 2x on the paired share, so a 1.1x program gain needs 18% of time in balanced pairs. Risks: a guarded dispatch on short calls repeats the S16-239 serial-path losses; FP flags, errno and malloc addresses must be preserved. Needs the generality gate. |
| Placement table: producer and consumer on two cores; sibling helper for early addresses | Partly, contradicted where tested | `docs/research/feasibility-followup-answers.md`: sibling pipeline 1.04x at 1.92x context-time against an interleaved serial loop; the other-core pipeline never broke even (316.7-318.1 against 286.6-304.7 ns/value). | The alternate issue cycle is real (2.08 against 2.07 ticks per op at one and two threads), but a value crosses contexts through memory in about 43 ns, so only independent tasks of 0.3 µs or more qualify. |
| EP: jump-ahead generation | Correct, already in the source | `.work/_shared/S16-65/build/NPB-EP-large/C/ep.f90:132-138,162-175` seeds each of 4,096 batches by binary jump; `vranlc` (`randi8.f90`) is an integer recurrence, exact under any regrouping. Generation: 3.6 s priced, 8.4 s sampled. | The batch loop is the unit. Blockers: calls in another file, the shared `x` scratch, the histogram, two ordered sums. |
| EP: a vector log recovers the 35 s | Not with today's library | 35.51 s is a priced term (210.8M calls × 168.4 ns, `docs/research/xcost-s19-pilot.md`) matching the 36.8 s sample. But `__knc_vmath_log_8` costs 204 ns per element in `tools/xcost/machines/knc-7120-runtime.json` (S12-18 had it 1.31x faster than scalar), and S15-123's compaction with vector log ran 102.84 s against 97.45 s. The caller transform (51.2 s sampled) exceeds log. | One core: 0.95x today. My estimate is 2-3x with a new kernel and a whole-transform vector path. Allowed at `-O3` by ADR-0014. |
| EP: per-term contributions with an ordered fold | Correct | Screening prototype I75: 20.24 s against 100.16 s (4.95x), exact, bound by its synchronous fold (inferred; `.work/_shared/screen-codex/card-30-out/I75-A-split.txt`). The S16-14 pass declines unmodified EP because the x87 rounding point is not explicit. | My estimate is 20-30x with a batch-level map and a compact fold; two cores give at most 1.9x. Category A if a binary64 commit buffer counts as class E. Bin counts are integer-valued, so exact in any order; block partial sums are category B. |
| Short-vector SLP in place of x87 | Partly | The caveats are right; the S16-56 citation is backwards. The masked 7-tap tail took 108.6 ns against 80.2 ns scalar, and the fix was a scalar cleanup (`work/tickets/S16-56.md`). S16-105: one lane ties x87 (4.03 against 4.09 ticks), staged lanes lose (0.49-0.96x), real SpMV 1.01x. | Four lanes reach 1.25x near 8 resident steps (interpolated from S16-105). No corpus region is shown to qualify. Stays behind the S16-70 gate; binary64 vectors for x87 code are class E (S16-220). |
| Pointer chasing and interleaved probes; HELIX and speculation ranked low | Correct | S16-106 on the NPB-IS scatter: inline prefetch 27.87, sibling helper 30.53, other-core helper 421.4 ns/key. S16-22 screen: 1.90x on a memory-bound walk, 0.974x once nodes carry work. S16-49: 5.15-7.49x on one-hop probes, opt-in. | Inline prefetch only; the next step is S16-218 (on by default), not a runtime. I agree on HELIX and speculation: S16-14 and S16-107 are the ordered forms worth having. |

**Missed by the consultation**

- Whole card instead of two cores: the same independence proofs serve the 60-core selector, where HPCG went from 662 s to 94 s.
- The programs' own x64 SIMD paths: at least 13 of 46 corpus recipes switch off the main kernel's SIMD or assembly path (OpenLB, BLIS, PFFFT, BLAKE3, simdjson and others; `docs/research/devcorpus-build-report.md:13-72`). Those programs hold about 116 of 642 corpus CPU s. This is ADR-0025 and S20B.
- Library residue: 98.1 s (15.3%), led by `__printf_fp` and `vfprintf` (16.6 s) and `memcmp` and `memcpy` (12.7 s).
- Tiny callees across files (45% of c-ray) and in-thread interleaving (545 to 305 ns/value in S16-106).

## Ranked prototypes

None needs compiler work (C, pthreads or OpenMP, GCC vector extensions, inline assembly). Run each experiment's arms in one card session.

| # | Experiment | Baseline, variants, placement | Measured | Pass / kill | Expected, and why | Justifies |
|---|---|---|---|---|---|---|
| 1 | EP batch-level map with ordered commit | Extend `.work/_shared/screen-codex/screens/I75/class_a.c` (baselines: stock serial 93.2 s, I75 20.24 s) with per-batch jump-ahead seeds and private scratch. Fold (b): asynchronous, 16-byte binary64 records, prefetched. Fold (c): per-batch sums on the running sum's ulp grid (note below). Workers on separate cores: 2, 15, 60, 60×2. | Launch-to-exit s, fold s; counts; sums bit-compared with the serial build under `-mpc64` | Pass ≤ 6.2 s (15x). Kill ≥ 12 s. | (b) 3-5 s, (c) 1.5-2.5 s: the map is 93 s over 60 cores, about 1.5 s, and I75's fold of padded records took about 10 of its 12.4 s (inferred). Two workers ≤ 1.9x. | Reopening S16-14 under class E, then S16-181 |
| 2 | Handoff ladder and pair break-even | Extend `research/s16-106/probe.c` (branch `research/S16-106`). Worker on a sibling context and on another core. Waits: spin, DELAY 32 and 128, `omp sections num_threads(2)` on the project libgomp, futex. Paired tasks of 0.25-256 µs: integer, x87 add, x87 multiply and divide, IMCI, L2-miss. | Round trip median and p99; pair speedup | Pass: other core ≤ 2 µs and ≥ 1.5x at 5 µs per side; sibling ≥ 1.4x at 1 µs. Kill: other core > 5 µs; sibling < 1.2x. | Other core 1.3-1.6 µs (about six line transfers at 190-195 ns); libgomp pair 2-10 µs; sibling 1.5-1.9x, about 1.0x on x87 multiply. | S16-184 phase 2, only with its hot-site join |
| 3 | IMCI `log` for 8 doubles | Table-free, from getmant, getexp and FMA, in the S10 qualification harness. Baselines: libm 168.4 ns, current vector 204 ns per element. One context. | ns per element; worst ULP over 10^8 inputs; special values and flags | Pass ≤ 34 ns and ≤ 1 ULP. Kill > 84 ns. | 10-25 ns: about 30 vector instructions per 8 lanes; today's kernel spends 243 instructions in its entry adapter alone (S12-18). | A libknc_vmath kernel ticket: log, then sin and cos (also slower than scalar, S16-243) |
| 4 | EP vector transform on one core | Uses 3. Masked radius test, vector divide and sqrt, ordered scalar replay of sums and bins. Baselines: 93.2 s, and S15-123's 102.84 s. | Whole EP s; exact check as in 1 | Pass ≤ 62 s. Kill > 80 s. | 30-45 s: the transform and log shrink; generation and the ordered replay stay scalar. | Guarded math loops (S15-123 proposal 1) with S16-172 |
| 5 | c-ray (N8) built with `-flto` | Flags only. Baseline 32.67 CPU s. | Whole program s; identical output | Pass ≥ 1.25x. Kill < 1.1x. | 1.3-1.8x: four small functions hold 45% of the time. | S19 story 19-E before new analyses |
| 6 | Straight-line SLP on OpenLB's D2Q9 collide (S1) | As compiled (x87); hand IMCI across the 9 directions of one cell, replicated lanes; hand IMCI across 8 cells. One context. | ns per cell; results compared under `-mpc64` | Pass: one-cell form ≥ 1.25x (S16-105 reopening gate). | 1.0-1.4x within a cell, since packing cost 16-25 ticks per output in S16-105; 4-6x across cells. | A partial-pack SLP ticket if it passes; otherwise S20B (OpenLB's own SIMD platform) |

Note on fold (c), my own idea, not project evidence. While an ordered sum stays in one binade and its terms are far smaller than the sum, each add moves the sum by the term rounded to the sum's ulp grid. Rounded terms add exactly in any order, so a batch reduces to one number; ties and binade crossings (about 1% of EP's batches) fall back to ordered replay, and the result is the strict binary64 serial fold bit for bit. A host simulation found no mismatch in 4,674 blocks (`C:\Users\user\AppData\Local\Temp\claude\232c48a02f0d4dab\caaa49ba-6559-4014-b110-bc07c12c8160\scratchpad\gridsum_check.py`). It needs a proof before any ticket.

Experiment 2 prices only the handoff. Reach is a host job: finish S16-184's join against the S16-149 seconds, which landed on 2026-12-04.

## Next sprint (S19, after S17B)

In, each conditional on its pass line:

- S16-14 reopened under class E, then S16-181, with S16-111 and S16-113 as prerequisites.
- A libknc_vmath kernel ticket; EP's vector transform only after it.
- S16-184 phase 2: the hot-site join now; a pair entry point only if experiment 2 passes and a site reaches 5% of an important program or three programs.
- S16-97 step 2, which revisions 1 and 2 both need.
- S16-247 first, as the consultation says.

Out:

- Any two-core or sibling "big core" runtime, pipelines and helper threads.
- HELIX and speculation.
- A general x87-to-IMCI SLP effort before experiment 6 and S16-39.

## Open questions for the owner

1. Is a binary64 commit buffer for an ordered fold class E? It is bit-identical to the serial build under `-mpc64`.
2. May a new vector log within 1 ULP bind at `-mphinix`, as ADR-0014 allows today?
3. Does "unchanged source" allow `-flto` and a program's own SIMD configuration, as an x64 user would choose?
4. If fold (c) is bit-exact on the card, is exact parallel summation worth a research ticket?
