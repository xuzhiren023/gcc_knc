# S16-184 | Concurrent small loops, forms (a) to (d)

**Decision, 5 December 2026.** (a) GO through the existing tickets S16-158, S16-159 and S16-111; no new ticket. (b) NO-GO. (c) NO-GO. (d) CONDITIONAL GO, as a measurement ticket first and a hand prototype second; no compiler pass yet. Phase 1 continues the [1 December note](s16-184-small-loops.md), which holds the lexical screen, the N11 pricing and the dependence reviews.

## Inputs and method

- S16-148 ledger: 83,908 loop keys, 46 development programs (N12, S7, H8, C3, G7, B9). Held-out units are not in it. G3 has no seconds (S16-149 unavailable).
- S16-149 `loop-seconds.tsv` and `programs.tsv`: exclusive CPU seconds from the packed serial screen. 1,337 keys carry seconds; 414 s of 641 s target is attributed. Inclusive seconds follow calls, not loop nesting, so they undercount nests.
- Script: `tools/devcorpus/small_loops_ledger.py --shared ../_shared --min-s 0.05` (host, seconds). It writes `.scratch/s184-lines.tsv` and prints every table below. Threshold: a loop line needs at least 0.05 s.
- Flags come from the L-arm diagnostics: serial means no "parallelizing" line; sibling nest means the vectorizer says "two or more consecutive inner loops" or "multiple nested loops"; x87 means "excess precision".
- The ledger has no trip counts, no per-call time and no invocation counts. "Small" is therefore not testable here; seconds below cover all hot serial loops of each shape, large and small. This is the main limit of the whole note.

Per-stratum totals (screen target seconds, attributed seconds): N 283.8/240.3, S 143.8/93.0, H 77.2/42.2, C 32.3/13.9, G 43.6/14.8, B 61.0/10.3.

## Counts and seconds per stratum

Share is of the stratum's total target seconds. A line is one source line with a loop; seconds are exclusive unless stated.

| Stratum | Programs | Hot loop lines | Seconds | Share |
|---|---:|---:|---:|---:|
| N | 12 | 140 | 236.4 | 83.3% |
| S | 7 | 71 | 89.2 | 62.1% |
| H | 8 | 70 | 39.7 | 51.4% |
| C | 3 | 35 | 12.9 | 39.9% |
| G | 6 | 32 | 13.5 | 30.8% |
| B | 8 | 51 | 9.3 | 15.2% |

**Form (a), serial sibling nests.** Nest seconds are the exclusive seconds of loop lines from the parent to the next parent (at most 150 lines), so they are an upper proxy. The script also prints a direct measure, the inclusive seconds of serial nest parents (lower bound: inclusive follows calls, not loop nesting). **The true value lies between the two.** The proxy also absorbs single innermost loops that are not nests (N2 `stb_image_write.h:862` 18.9 s, N5 `floyd_warshall.cpp:72` 19.1 s).

| Stratum | Direct: programs | Direct: parents | Direct s (share) | Proxy s (share) |
|---|---:|---:|---:|---:|
| N | 8 | 13 | 5.9 (2.1%) | 107.5 (37.9%) |
| S | 2 | 7 | 3.7 (2.6%) | 33.8 (23.5%) |
| H | 1 | 6 | 1.1 (1.4%) | 3.9 (5.0%) |
| C | 3 | 6 | 0.8 (2.5%) | 8.4 (26.0%) |
| G | 1 | 3 | 0.4 (1.0%) | 4.2 (9.5%) |
| B | 6 | 10 | 1.8 (3.0%) | 4.8 (7.9%) |

Proxy detail (programs, nests, seconds):

| Stratum | Programs | Serial nests | Nest seconds (proxy) | Share |
|---|---:|---:|---:|---:|
| N | 11 | 45 | 107.5 | 37.9% |
| S | 3 | 19 | 33.8 | 23.5% |
| H | 2 | 15 | 3.9 | 5.0% |
| C | 3 | 11 | 8.4 | 26.0% |
| G | 3 | 8 | 4.2 | 9.5% |
| B | 6 | 18 | 4.8 | 7.9% |

Five of six strata have 3 or more programs with such nests. Two parallelized sibling nests are already counted away (S6 11.7 s, H1 6.2 s). The largest serial nests:

| Nest | Seconds | Notes and route |
|---|---:|---|
| N6 `pamscale.c:1410` (loops 1330, 1427) | 26.3 | Two x87 ordered loops, unsupported control flow. 1330 alone is 35.6 s. Ordered fold: S16-14/S16-181 first, S16-158 for the sibling accumulators. |
| N5 `floyd_warshall.cpp:66` | 19.1 | Carried k loop, parallel i/j inside. S16-159 (outer reach, team clamped). |
| N2 `stb_image_write.h:780,973` | 24.4 | Output encoder, sibling loops in one row body. S16-158. |
| S6 `sparsemat.cpp:2498,2581` | 28.9 | Row loops with inner dot; 12.9 s sits on each inner line. S16-158/S16-159. |
| N7 `fast_gaussian_blur_template.h:396,538` | 12.3 | Row accumulators; routed in the 1 December note. S16-158. |
| C5 `matrix_default_mul.h:110` | 5.0 | Matrix kernel with sibling loops. S16-159. |
| N13 `minimp3.h:1624` | 3.9 | Decoder frames; call effects at inner calls. S16-111. |

Calls inside these nests (N10 genann, N11 llama2, B2 BLAKE3) go to S16-111 as before. The 1 December lexical screen found 268 nested sites in 24 programs across all strata.

**Form (b), runs of consecutive independent loops.** Proxy: two or more hot serial loop lines of one file within 40 lines. Nesting and disjointness are not checked, so this overstates. The saving bound is summed seconds minus the longest member per run (2 sections maximum, so also at most half the sum).

| Stratum | Programs | Runs | Summed s | Bound saving s | Share of target |
|---|---:|---:|---:|---:|---:|
| N | 9 | 21 | 107.8 | 14.7 | 5.2% |
| S | 5 | 9 | 32.6 | 4.5 | 3.1% |
| H | 4 | 9 | 5.8 | 1.5 | 1.9% |
| C | 3 | 3 | 1.5 | 0.5 | 1.4% |
| G | 4 | 4 | 9.6 | 1.2 | 2.8% |
| B | 5 | 7 | 2.9 | 1.4 | 2.2% |

The 1 December lexical screen lists 111 adjacent runs in 14 programs (74 from G4). Eleven were checked by hand as disjoint, across 9 programs and 6 strata.

**Form (c), repeated calls from a serial outer loop.** Unchanged from the 1 December note: 68 lexical leads in 14 programs; the strongest examples (N10 750,000 training calls, N11 token loop, G2 stage groups) have sample-to-sample or stage-to-stage dependence. No new data was needed.

**Form (d), ordered producer/consumer pipelines.** The ledger cannot see stage structure. The addressable ceiling is hot serial loops that the compiler refuses for control flow, which is where a loop-carried chain usually sits. Gain ceiling assumes a 1.4x loop speed-up (a 70/30 stage split at 10 us or more per batch, table below).

| Stratum | Programs | Hot serial loops (control-flow refusal) | Seconds | Share | Ceiling saving at 1.4x |
|---|---:|---:|---:|---:|---:|
| N | 11 | 41 | 86.4 | 30.5% | 8.7% |
| S | 5 | 14 | 30.1 | 20.9% | 6.0% |
| H | 4 | 7 | 2.4 | 3.1% | 0.9% |
| C | 2 | 5 | 0.6 | 1.8% | 0.5% |
| G | 4 | 13 | 3.8 | 8.7% | 2.5% |
| B | 7 | 17 | 3.7 | 6.0% | 1.7% |

Another 35.8 s in N (N6, N11) and 12.8 s in S (S10, S6, S7) are refused for held excess precision. They overlap the ordered-fold tickets. The named example, S1 OpenLB `ConstRhoBGK` collision, is 21.9 s of 29.5 s, but it is one straight-line body, not a producer/consumer loop; its route is S20B SIMD (S16-251 eight-cell arm 2.65x).

Line-level seconds inside loop bodies are not in S16-149 (samples sit on the loop line), so the producer/consumer time split of every hot loop is unmeasured.

## Six-strata ranking

Order: strata covered, N first, x64-written code, then seconds.

| Rank | Form | Strata with 3+ programs | N | x64-written code | Seconds proxy |
|---|---|---|---|---|---|
| 1= | (a) | direct: N, C, B (3 of 6, S 2 programs); proxy: 5 of 6 | direct 8 programs 5.9 s; proxy 11 programs 107.5 s | B2 portable fallback, H7 (x64 SIMD off) | direct 13.8 s to proxy 162.6 s |
| 1= | (d) | N, S, B, G (4 of 6) | 11 programs, 86.4 s ceiling | not identified | 127.0 s ceiling |
| 3 | (b) | all 6 | 9 programs, 14.7 s bound | B2 recursive halves | 23.8 s bound |
| 4 | (c) | 5 strata, lexical | dependence-blocked | none | unmeasured |

(a) and (d) tie: (a)'s direct seconds are below (d)'s ceiling and its proxy is above, so neither ranks first on this scan. (a) stays first for action because the tickets exist and outer parallelization saves far more per second than (b) or (d). (b) has the widest static breadth but the smallest gain bound. (d) has the second largest ceiling but no evidence of any legal split.

## Gain at the measured handoff

Handoff: other-core round trip 1.03 to 1.12 us, sibling 0.087 us (S16-251, spin wait). The OpenMP sections path is 2.2 us sibling and 4.5 us other core, and a futex wake is 60 to 330 us, so only spin queues pay. Measured balanced pairs (S16-251): other core 0.73x at 0.5 us per side, 1.02x at 1 us, 1.68x at 5 us, 1.94x at 32 us; sibling context 1.89x at 1 us. Teams cost 14 to 66 us per ready fork (S16-102), which is why (b) as sections on a team cannot win below 30 us per section.

Pipeline model, per batch of total work T, host arithmetic from the S16-251 handoff (not measured on a pipeline). Conservative column: a full 1.1 us round trip on the critical path, speedup = T / (longest stage + 1.1 us). Steady-state column: a queue of depth 2 or more overlaps the latency, so the period is the longest stage plus a one-way enqueue cost, speedup = T / (longest stage + 0.2 us). The assumed enqueue cost is 0.2 us, from the 190.6 to 195.0 ns remote-owner load in characterization C11 (cited in the S16-251 model); the one-way publish cost itself is unmeasured.

| Batch work T | 50/50 cons. / steady | 65/35 cons. / steady | 80/20 cons. / steady |
|---|---:|---:|---:|
| 2 us | 0.95x / 1.67x | 0.83x / 1.43x | 0.74x / 1.11x |
| 10 us | 1.64x / 1.92x | 1.32x / 1.50x | 1.10x / 1.22x |
| 50 us | 1.92x / 1.98x | 1.49x / 1.52x | 1.22x / 1.24x |

Conservatively (d) needs 10 us or more per batch and a split better than 80/20; with a depth-2 queue it can pay from about 2 us per batch (each stage still 1 us or more), if the 0.2 us enqueue holds. With 2 contexts per core, the sibling pair path (0.087 us) removes the batch floor but each context then issues about every second cycle; the S16-251 sibling 1.89x applies only to a payload of two independent integer or IMCI streams, not to a dependence chain, and is unmeasured for a queue. Form (b) follows the same row: two independent sections of 5 us each gain 1.68x, of 1 us gain nothing. A related measured case is I76 in the 24 November screening: with a 34% consumer share an ordered/routed fold reached 1.249x against a 1.5x ideal.

Program-level effect: the ceiling column above is the most (d) can give, 8.7% in N (1.095x) before legality and stage balance. For (b) the bound is 5.2% in N. For (a), outer parallelization has up to 60 cores and 2 contexts, so a serial nest of s seconds saves up to about 0.8 s, but s is between the direct and proxy values (2.1% to 37.9% in N).

## Per-form verdicts

- **(a) GO, existing tickets.** Evidence: serial sibling nests in 5 strata, 107.5 s (37.9%) in N across 11 programs. Route the site table above. Credit only nests that remain serial on the entry prefix. Add the ledger-based nest list as an input to S16-158 and S16-159 (no new ticket).
- **(b) NO-GO.** Evidence: bound 1.4% to 5.2% per stratum before disjointness, at most 2 sections each, a 1 December pair priced at 34.49 us on disjoint groups against 34.13 us as consecutive teams, and G2's short side at 0.49 us (below break-even). Reopen only if exclusive per-call times show runs with 5 us or more per section, called many times, and legality proven. **Unmeasured:** invocations per run and per-call seconds of every run; needs a card profile with call counts.
- **(c) NO-GO.** Strongest repeated examples are dependence-blocked; legal cases route to S16-111 and S16-158. **Unmeasured:** call counts per site.
- **(d) CONDITIONAL GO.** Evidence: a 127 s ceiling, 11 N programs, and a measured 1.0 us handoff that supports 10 us batches (conservative) or about 2 us (steady-state, enqueue assumed). No loop is yet shown to split 65/35 or better. **Unmeasured:** per-stage seconds of the top 8 loops (pamscale, force.F90, dens.F90, force.c, S6 sparsemat, S7, B1); this needs a card sampling run with line or address attribution inside loop bodies, and a queue prototype on the card. The hand prototype is the first card use.

## Draft tickets (the lead files them)

**Draft D1. S16-xxx, stage-split census of the top hot serial loops (research, no GCC slot, lane smallloops, depth standard).** Take the 12 loops from `.scratch/s184-lines.tsv` with the most exclusive seconds that have a control-flow refusal and no ordered-fold ticket (exclude N6 1330/1427 while S16-14/S16-181 are open). For each, read the body, classify it as one-way producer/consumer, ordered fold, carried state or none, and name the queue payload per iteration. Predict stage seconds with knc-twin (at 1.238 GHz) per item and batch size for 10 us per batch, and report the speed-up in both the conservative (1.1 us per batch) and steady-state (depth 2, 0.2 us enqueue) columns. Acceptance: a table of 12 rows with a predicted split and speed-up at the table above; go/no-go for D2; no card time. Tests: none beyond the scan script.

**Draft D2. S16-xxx, hand pipeline prototype on the best D1 site (research, card, gated on D1 reporting a 65/35 or better split with 10 us or more per batch).** Reuse the S16-251 spin-queue harness. Two arms: one thread against producer plus consumer on two cores (two contexts per core variant as a second arm), output bytes identical. Pass: 1.25x or more on the loop, 1.05x or more program level; kill: under 1.1x on the loop. Card request must be written by the engineer as a LEAD-REQUEST; no compiler change.

**No ticket drafted for (b) or (c).** Form (a) feeds S16-158, S16-159 and S16-111 through the site table.
