# KNC memory recipes — S16-217

## Corrected DRAM measurements

Completing every target-prefetch mask changed the random-read result. For 32-bit payloads, the fastest compiled arm beat hand IMCI at 60×1. At 60×4 hand IMCI led 7.29 to 5.82 GB/s. At 60×2 and 30×2 the timing ranges overlap. For 64-bit payloads hand IMCI led at all four placements. The largest indexed-write gains occurred at 60×1, where scatter reached 10.76 versus 1.68 GB/s and histogram reached 15.49 versus 2.87 GB/s.

All DRAM tables use the exclusive 2026-12-03 run on the production 7120 with GCC-KNC bd2f2d7d6f9. Its capture contains 80 BEST rows (20 workload shapes × four layouts) and END memroof. The job exited 0 in 12.49 card minutes with the same boot ID and no foreign processes or overlapping jobs. Turbo read 1,333,332 kHz at launch. Each timed candidate passed its scalar-oracle checks. The separate one-thread check of all 674 generated variants used the earlier binary. The corrected capture is `.work/_shared/S16-217/dram-full-prefetch.log`.

### DRAM bandwidth by team

Cells give **best hand / best compiled** useful GB/s and the compiled arm with the fastest median. O2 is explicit OpenMP at `-O2 -march=knc`. F adds `-ffast-math`, P adds `-mknc-indexed-prefetch`, and FP adds both. A is fixed-team GCC autopar at -O2. S is the scalar C oracle compiled at -O1 with vectorization disabled and parallel shards. All comparisons use the same operation, placement and timing scope. A dagger (†) marks overlap between the hand and compiled timing ranges. Compiled arm rankings also overlap except for stride 2 and 4 at every layout, stride 64 at 60×1, random 64-bit at 60×2, scatter at every layout, and histogram at 60×4.

| Access | 60×1 | 60×2 | 60×4 | 30×2 |
|---|---|---|---|---|
| Read + sum | 186.4 / 145.7 O2 | 183.8 / 170.9 F | 181.9 / 178.8 O2 | 125.2 / 119.9 FP† |
| Write | 178.5 / 76.0 A | 171.8 / 85.8 P | 165.7 / 92.8 P | 125.3 / 78.3 O2 |
| Copy | 165.6 / 122.9 FP | 173.8 / 133.9 A | 171.5 / 126.7 O2 | 130.9 / 111.4 A |
| Triad | 182.7 / 141.4 P | 105.0 / 73.8 P | 74.6 / 72.2 A | 54.6 / 37.0 F |
| In-place add | 187.2 / 181.6 FP | 196.4 / 196.1 FP† | 187.7 / 183.8 F | 168.7 / 166.4 A† |
| Stride 2 | 92.0 / 46.0 A | 90.5 / 65.1 A | 91.3 / 75.3 A | 62.1 / 43.1 A |
| Stride 4 | 49.8 / 24.7 A | 46.3 / 33.6 A | 45.0 / 39.5 A | 31.3 / 22.3 A |
| Stride 16 | 11.9 / 9.16 P | 10.2 / 10.7 O2† | 10.9 / 11.2 F | 7.72 / 7.46 P† |
| Stride 64 | 7.06 / 8.23 FP | 7.09 / 9.12 FP† | 5.00 / 8.84 FP | 5.27 / 6.98 FP |
| Random 32-bit | 5.09 / 5.98 FP | 6.64 / 6.67 P† | 7.29 / 5.82 FP | 3.55 / 3.55 FP† |
| Cluster 4 | 20.6 / 5.52 O2 | 24.5 / 10.3 O2 | 25.9 / 11.4 F | 12.0 / 5.40 F |
| Cluster 8 | 39.1 / 9.82 P | 50.7 / 18.2 O2 | 49.7 / 27.1 F | 25.3 / 9.65 F |
| Cluster 16 | 61.6 / 16.4 O2 | 92.5 / 29.2 F | 103.7 / 37.5 O2 | 44.7 / 14.9 F |
| Cluster 32 | 83.1 / 17.2 F | 135.4 / 31.0 O2 | 141.9 / 38.7 F | 62.8 / 15.8 F |
| Random 64-bit | 11.2 / 7.76 P | 11.3 / 9.02 FP | 10.4 / 8.96 P | 5.34 / 4.39 FP |
| Scatter | 10.8 / 1.68 S | 10.2 / 3.06 S | 10.8 / 3.96 S | 8.24 / 1.49 S |
| Histogram | 15.5 / 2.87 FP | 16.7 / 5.15 F | 17.7 / 5.75 S | 12.7 / 2.52 FP |
| 3-point stencil | 322.7 / 241.9 O2 | 345.9 / 266.0 O2 | 346.7 / 252.7 F | 244.7 / 209.7 P |
| 5-point stencil | 478.2 / 365.1 A | 517.5 / 399.9 O2 | 510.5 / 375.7 FP | 361.5 / 314.1 P |
| Transpose | 61.3 / 15.2 O2 | 103.0 / 15.9 O2 | 126.7 / 14.1 O2 | 57.5 / 9.18 P |

The S16-67 streaming table implied about 131/134/123 GB/s at 60/120/240 workers. Explicit O2 reads in this sweep reached 145.65/165.80/178.84 GB/s. Fixed-team autopar on the same source reached 38.35/49.10/71.70. Both compiler lowering and worker density affect the rate available to an application.

### Best-known hand recipes

Each row gives the recipe and layout with the highest median hand bandwidth. The last two columns show which other layouts overlap its measured bandwidth range and how many other recipes at that layout overlap its timing range. Each overlap leaves the ranking unresolved. Speedup and milliseconds saved compare with the fastest compiled arm at that layout. R is the common 186 GB/s reference. The sequence lists L1/L2 hint distances in vector groups and unroll (u). NTA uses a non-temporal near hint. Indexed recipes prefetch both future indices and their targets unless marked index only. Scatter and histogram use ordinary indexed stores. The 15% column counts hand variants whose median time is within 15% of the best at that layout. A low count indicates sensitivity within the tested range.

| Access | Layout | Sequence, L1/L2, unroll, store | Hand / compiled (% of R) | Speedup | ms saved/pass | Within 15% | Other overlapping layouts | Other overlapping recipes |
|---|---|---|---|---|---|---|---|---|
| Read + sum | 60×1 | memory add, 16/64, u4 | 100.2 / 78.3 | 1.28× | +0.40 | 2/14 | 60×2, 60×4 | 1 |
| Write | 60×1 | fill, 0/0, u4 median, u1/u2/u4 unresolved, NGO | 96.0 / 40.9 | 2.35× | +2.03 | 3/16 | 60×2 | 2 |
| Copy | 60×2 | copy, 8/32, u2, NGO | 93.4 / 72.0 | 1.30× | +0.92 | 3/16 | 60×1, 60×4 | 1 |
| Triad | 60×1 | triad, 8/32, u2, NGO | 98.2 / 76.0 | 1.29× | +1.29 | 2/15 | — | 1 |
| In-place add | 60×2 | add to destination, 8/32 NTA, u1, ordinary | 105.6 / 105.5 | 1.00× | +0.01 | 14/17 | 60×1, 60×4 | 9 |
| Stride 2 | 60×1 | strided-stream prefetch, 16/64 NTA, u1 (gather or line permutation unresolved) | 49.4 / 24.8 | 2.00× | +1.46 | 4/13 | — | 0 |
| Stride 4 | 60×1 | strided-stream prefetch, 8/32, u1 (gather or line permutation unresolved) | 26.8 / 13.3 | 2.02× | +1.37 | 6/13 | — | 3 |
| Stride 16 | 60×1 | fixed-index gather, 4/16, u1 | 6.4 / 4.9 | 1.30× | +0.43 | 3/12 | 60×4 | 1 |
| Stride 64 | 60×2 | fixed-index gather, 0/8, u1 | 3.8 / 4.9 | 0.78× | -0.13 | 3/12 | 60×1 | 1 |
| Random 32-bit | 60×4 | 32-bit gather, 0/8, u1 | 3.9 / 3.1 | 1.25× | +18.54 | 5/12 | — | 2 |
| Cluster 4 | 60×4 | 32-bit gather, 0/8, u1 | 13.9 / 6.1 | 2.27× | +26.35 | 5/14 | — | 1 |
| Cluster 8 | 60×2 | 32-bit gather, 0/8, u1 | 27.3 / 9.8 | 2.79× | +18.89 | 4/14 | — | 0 |
| Cluster 16 | 60×4 | 32-bit gather, 0/8, u1 | 55.8 / 20.1 | 2.77× | +9.15 | 3/14 | — | 0 |
| Cluster 32 | 60×4 | 32-bit gather, 0/8, u1 | 76.3 / 20.8 | 3.67× | +10.10 | 4/14 | 60×2 | 2 |
| Random 64-bit | 60×2 | 64-bit gather, 2/0, u1 | 6.1 / 4.9 | 1.25× | +8.85 | 2/12 | 60×1 | 0 |
| Scatter | 60×4 | scatter, 0/32, u1 | 5.8 / 2.1 | 2.73× | +86.05 | 6/12 | 60×1 | 0 |
| Histogram | 60×4 | tag, count, repair, 0/32, u1 | 9.5 / 3.1 | 3.08× | +94.60 | 6/12 | — | 0 |
| 3-point stencil | 60×4 | aligned loads + valignd, 8/32, u4, NGO | 186.4 / 135.9 | 1.37× | +1.15 | 4/16 | 60×1, 60×2 | 3 |
| 5-point stencil | 60×2 | split neighbour loads, 8/32, u1, NGO | 278.3 / 215.0 | 1.29× | +0.92 | 4/16 | 60×4 | 2 |
| Transpose | 60×4 | 16-row tile, 0/0, u1, NGO | 68.1 / 7.6 | 9.01× | +34.03 | 1/14 | — | 0 |

### What target prefetch adds

Each cell lists three hand rates (GB/s) in order — hints off, future index line only, and future index line **plus all target lanes**. Both hinted loops use unroll 1 and the same L2 distance of 16 groups, with the L1 hint off. Demand instructions and validation are the same across each triple. The completed target hint improved the median over the index-only hint at every placement for every shape in this table. The fastest distance for a particular team can differ from 16.

| Access | 60×1 | 60×2 | 60×4 | 30×2 |
|---|---|---|---|---|
| Random 32-bit | 1.45 / 1.53 / 5.05 | 2.81 / 2.95 / 6.43 | 5.45 / 5.74 / 7.28 | 1.43 / 1.50 / 3.55 |
| Cluster 4 | 5.92 / 5.94 / 18.57 | 11.18 / 11.38 / 23.67 | 18.53 / 21.53 / 25.80 | 5.49 / 5.59 / 11.90 |
| Cluster 8 | 11.40 / 11.35 / 36.56 | 22.08 / 21.98 / 45.98 | 40.30 / 40.81 / 48.36 | 11.26 / 11.29 / 25.29 |
| Cluster 16 | 21.75 / 21.59 / 60.80 | 41.19 / 41.62 / 89.06 | 73.99 / 74.41 / 91.75 | 20.66 / 20.56 / 42.26 |
| Cluster 32 | 23.84 / 23.98 / 77.59 | 45.27 / 45.78 / 122.45 | 81.12 / 81.53 / 129.66 | 22.45 / 22.94 / 59.80 |
| Random 64-bit | 2.17 / 2.27 / 7.22 | 4.19 / 4.40 / 9.52 | 8.10 / 8.45 / 10.33 | 2.04 / 2.14 / 4.71 |
| Scatter | 1.68 / 1.78 / 9.95 | 3.22 / 3.41 / 10.24 | 5.79 / 5.99 / 10.28 | 1.56 / 1.64 / 7.87 |
| Histogram | 2.70 / 2.82 / 14.42 | 5.11 / 5.40 / 16.61 | 9.44 / 9.87 / 17.26 | 2.46 / 2.60 / 11.53 |

**Random reads.** S16-221 should preserve the bounded lookahead already emitted in the signed-index OpenMP workers and extend it to missed forms. For 32-bit reads the P arm delivered 5.90/6.67/5.81 GB/s at 60/120/240 workers, against explicit O2 at 1.45/2.67/4.62. At 60×4 the hand loop prefetches the index line, loads its vector and drains the `vgatherpf1dps` mask eight groups ahead (S16-221 for emission, S16-218 for pricing). It then drains the demand `vgatherdps` mask and sums the data (S16-220). At 60×4 the three calls for the best hand recipe took 73.63–73.86 ms versus 92.20–92.27 ms compiled. At 60×2 the ranges were 80.82–81.33 and 80.17–81.48 ms. S16-218 should price the scalar and vector paths by density. The 30×2 medians both round to 3.55 GB/s.

For 64-bit payloads each `vgatherdpd` serves eight signed indices. The hand L1 target hint uses an eight-bit mask and scale 8. Two groups of lookahead gave the fastest median at 60×1, 60×2 and 30×2. At 60×4 the fastest median used L2 distance 16 and u2, with overlapping alternatives at L2 distances 8, 16 and 32 with u1. The peak hand and compiled rates both occurred at 60×2, at 11.25 and 9.02 GB/s respectively. This kernel sums both 32-bit halves of each loaded payload.

**Clustered reads.** S16-220 should recognize the vector gather/reduction and S16-221 should prefetch the target with mask completion. At 60×4, L2 distance 8 and u1 gave the highest median for all four run lengths. Other hint or unroll settings overlapped at run lengths 4 and 32. Useful bandwidth rose from 25.87 GB/s for four neighbours to 141.95 for 32. At 60×1 the run-32 median instead favoured aligned line loads and masked `vpermd` with 8/32 lookahead and u2 (83.11 GB/s). Its range overlapped gather and the u1 line permutation. The line permutation relies on the run and alignment guarantees used by this generator.

**Scatter and histogram.** Use `vscatterpf0dps` or `vscatterpf1dps` to request ownership ahead of indexed writes and retry until the mask clears. At 60×1, L1/L2 distances 4/16 gave the fastest median for both. At 60×4 both peaked with L2 distance 32 alone. At 60×2 the best medians used L2 distance 16 for scatter and 8 for histogram. Distances 8 and 16 overlapped for both. Lowering still needs disjoint worker destinations, plus duplicate-key handling for histogram. Its hand sequence gathers old counts, scatters lane tags, gathers surviving tags, restores old+1, and credits every duplicate. Scatter lowering with `vscatterpf` ownership hints needs a new ticket (lead). Duplicate-key histogram lowering needs a new ticket (lead), with S16-221 covering bounded lookahead in outlined loops. The compiled P arm at 60×4 reached 3.90 GB/s on scatter and 5.59 on histogram.

### Streaming, strided and transposed access

**Read and stride.** For the 60×1 reduction, folding the aligned memory operand into `vpaddd`, using four accumulators and prefetching 16/64 groups ahead reached 186.36 GB/s. The compiled arm reached 145.65. The streaming-read prefetch schedule needs a new ticket (lead). At strides 2 and 4, strided-stream prefetch brought gather to 91.97 and 49.81 GB/s, roughly twice autopar. With hints off, gather, line permutation and autopar gave 44.96/50.32/46.04 GB/s at stride 2 and 24.45/24.49/24.70 at stride 4. Line permutation was timed only with hints off, leaving the choice with prefetch unresolved. At stride 16 hand led at 60×1 and compiled led at 60×4. The ranges overlapped at 60×2 and 30×2. At stride 64 the corrected hand loop reached 7.09 GB/s at 60×2 versus 1.57 with hints off and 9.12 compiled. The compiled median was faster at every placement, with overlapping ranges at 60×2.

**Write, copy and triad.** S16-222 should establish aligned full-line writes, peeling where needed. This build’s `plain._omp_fn.1/.2` contain low/high pack stores for fill/copy. S16-219 should emit `vmovnrngoaps` for eligible cold, write-only destinations and fence on each issuing worker before synchronization. Ordinary, NR and NGO hand fills at 60×1 with u1 and no prefetch gave 56.73/31.52/173.58 GB/s. NGO u1/u2/u4 gave 173.58/175.47/178.48 with overlapping ranges, so unroll remains unresolved. Copy gave its highest medians with 8/32 source prefetch and NGO. Unrolls 1 and 2 overlapped at every placement, and hints off also overlapped at 60×4. Triad peaked at 60×1 with both inputs prefetched 8/32 and NGO, while ordinary stores led at denser teams. In-place add already reads its destination. At 60×2 the fastest hand ordinary-store median was 196.40 GB/s versus 196.14 compiled, with overlapping timing ranges.

**Stencils and transpose.** Both stencils benefited from a distinct streaming output (S16-219/S16-222). For three points the highest median used aligned source lines, register shifts (`valignd`), u4 and NGO at 60×4. For five points it used split neighbour loads, u1 and NGO at 60×2. Both used 8/32 input lookahead. The split and aligned sequences had overlapping timing ranges at each stencil’s selected layout. The 517.55 GB/s five-point rate counts reused logical reads and reaches 93% of the conditional 558 GB/s scenario. For transpose, tile 16 rows across 64 columns to reuse source lines, gather each column segment and stream its contiguous output. At 60×4 untiled NGO with hints off gave 6.52 GB/s. Tiled ordinary/NR/NGO gave 50.66/76.48/126.73. Transpose loop blocking needs a new ticket (lead). S16-220 covers the gather, S16-222 the alignment proof and S16-219 the store selection.

### Compiler flags at the peak hand layout

Each cell gives useful GB/s and percent of the access-specific conditional rate from the model below. The denominator assumes ideal source reuse and avoided destination reads for streams, or one cold target line per key for random access. Loaded latency, page effects and usable concurrency are unmeasured. Rates above 100% indicate that this traffic scenario or its empirical bandwidth reference is conservative for the case. Repeated histogram keys, for example, can reduce the number of target-line misses per update.

| Access | Conditional GB/s | Hand | O2 | F | P | FP | A |
|---|---|---|---|---|---|---|---|
| Read + sum | 186.0 | 186.4 (100%) | 145.7 (78%) | 143.7 (77%) | 143.8 (77%) | 143.1 (77%) | 38.3 (21%) |
| Write | 186.0 | 178.5 (96%) | 75.5 (41%) | 73.9 (40%) | 73.7 (40%) | 74.3 (40%) | 76.0 (41%) |
| Copy | 186.0 | 173.8 (93%) | 131.5 (71%) | 130.9 (70%) | 133.0 (72%) | 133.7 (72%) | 133.9 (72%) |
| Triad | 186.0 | 182.7 (98%) | 139.1 (75%) | 140.6 (76%) | 141.4 (76%) | 140.8 (76%) | 140.9 (76%) |
| In-place add | 186.0 | 196.4 (106%) | 195.2 (105%) | 194.9 (105%) | 191.3 (103%) | 196.1 (105%) | 191.5 (103%) |
| Stride 2 | 93.0 | 92.0 (99%) | 23.7 (25%) | 23.0 (25%) | 22.7 (24%) | 22.1 (24%) | 46.0 (50%) |
| Stride 4 | 46.5 | 49.8 (107%) | 19.1 (41%) | 19.5 (42%) | 19.4 (42%) | 19.7 (42%) | 24.7 (53%) |
| Stride 16 | 11.6 | 11.9 (103%) | 8.89 (76%) | 9.06 (78%) | 9.16 (79%) | 8.60 (74%) | 6.38 (55%) |
| Stride 64 | 11.6 | 7.09 (61%) | 8.94 (77%) | 7.50 (65%) | 9.06 (78%) | 9.12 (78%) | 1.57 (14%) |
| Random 32-bit | 21.9 | 7.29 (33%) | 4.62 (21%) | 4.62 (21%) | 5.81 (27%) | 5.82 (27%) | 4.59 (21%) |
| Cluster 4 | 74.4 | 25.9 (35%) | 11.4 (15%) | 11.4 (15%) | 11.4 (15%) | 11.4 (15%) | 11.3 (15%) |
| Cluster 8 | 124.0 | 50.7 (41%) | 18.2 (15%) | 18.1 (15%) | 18.1 (15%) | 17.9 (14%) | 17.5 (14%) |
| Cluster 16 | 186.0 | 103.7 (56%) | 37.5 (20%) | 37.3 (20%) | 37.0 (20%) | 36.7 (20%) | 34.4 (19%) |
| Cluster 32 | 186.0 | 141.9 (76%) | 38.5 (21%) | 38.7 (21%) | 37.9 (20%) | 38.3 (21%) | 35.3 (19%) |
| Random 64-bit | 32.8 | 11.3 (34%) | 4.06 (12%) | 4.05 (12%) | 8.81 (27%) | 9.02 (27%) | 4.06 (12%) |
| Scatter | 11.3 | 10.8 (96%) | 3.90 (35%) | 3.90 (35%) | 3.90 (35%) | 3.90 (35%) | 0.05 (0%) |
| Histogram | 16.9 | 17.7 (105%) | 5.60 (33%) | 5.59 (33%) | 5.59 (33%) | 5.59 (33%) | 0.08 (0%) |
| 3-point stencil | 372.0 | 346.7 (93%) | 250.1 (67%) | 252.7 (68%) | 248.1 (67%) | 249.0 (67%) | 248.3 (67%) |
| 5-point stencil | 558.0 | 517.5 (93%) | 399.9 (72%) | 398.6 (71%) | 398.0 (71%) | 398.9 (71%) | 395.0 (71%) |
| Transpose | 186.0 | 126.7 (68%) | 14.1 (8%) | 14.1 (8%) | 14.0 (8%) | 14.0 (8%) | 0.31 (0%) |

## Model before the card sweep

The experiment measures one pass over a fixed number of results on the production 7120 card with GCC-KNC bd2f2d7d6f9. The four placements are 60 cores with one, two or four workers each, and 30 cores with two workers each. The driver derives CPU IDs from the card's topology and prints the observed placement. Each L2 case targets 256 KiB of live arrays per core, rounded down to complete blocks. Each DRAM case addresses at least 256 MiB in the main stream. The row records the actual live bytes. Page allocation uses the runtime default. Page backing and cache hit fractions are unmeasured.

Each rate counts useful bytes per result. Let R = 186 decimal GB/s, the ticket's reference from the S11-06 read measurement. Let D be estimated off-card bytes per result. The conditional bandwidth time for n results is nD/R, with consistent byte units. For m target-line misses per result, loaded latency L ns, q concurrent target misses per core and C active cores, the concurrency time is nmL/(Cq) ns. Use the larger applicable term. R is an empirical reference, and raising or lowering it by 15% scales the bandwidth estimates proportionally. Loaded L and usable q are unknown on this card. Each row below states a traffic assumption to be tested.

| Access | Useful B/result | DRAM traffic scenario and prediction before measurement | Compiler use |
|---|---:|---|---|
| Streaming read reduction | 4 | D=4 with whole lines. Predict 160–190 GB/s with near/far hints and independent accumulators, from the prototype and S11-06. | Streaming-read prefetch schedule — new ticket (lead) |
| Streaming write | 4 | D=8 with ownership fetch and writeback, 4 when the fetch is avoided. The corresponding useful rates are 93 and 186 GB/s. S8-01 suggests a 1.8–2.5× completed-store gain with NGO. | S16-219, S16-222 |
| Copy | 8 | D=12 or 8 with ordinary or no-read destination. Predict up to 1.5× from avoiding ownership fetch. | S16-219, S16-222 |
| Triad | 12 | Two input streams and one output give D=16 or 12. Predict up to 1.33× from a no-read store. | S16-219, S16-222 |
| In-place add | 12 | Read source and destination, write destination. D=12 even with a no-read store. Predict a smaller store-kind gain than copy. | S16-219 control |
| Constant stride 2/4/16/64 | 4 | With one pass and no inter-line prefetch waste, D=8/16/64/64. Conditional useful rates are 93/46.5/11.6/11.6 GB/s. Strides 2 and 4 compare full-line loads plus permutation against gather. | Strided-stream prefetch at strides 2/4. Gather or line permutation with hints unresolved. |
| Random gather | 8 (12 for 64-bit payloads) | D=4+64m. With one target miss per key the bandwidth term gives 21.9 GB/s for 32-bit data. Predict sensitivity to indexed lookahead or context count before approaching this rate. | S16-218, S16-220, S16-221 |
| Clustered gather | 8 | For distinct cold runs of 4/8/16/32 neighbours, m≈1/4, 1/8, 1/16, 2/32 respectively. Conditional rates are 74/124/186/186 GB/s. Predict fewer retries or a whole-line permute win as runs lengthen. | S16-218, S16-220 |
| Scatter | 8 | D≈4+128m for cold partial-line updates with eventual writeback. At m=1 the useful rate is 11.3 GB/s. Destination ownership and outstanding writes can lower it. | Scatter lowering with `vscatterpf` ownership hints — new ticket (lead) |
| Histogram | 12 | D≈4+128m with reuse of a fetched bin line. At m=1 the useful rate is 16.9 GB/s. Repeated keys lower m but require extra work. Predict a smaller vector gain than scatter and compare against scalar updates. | Duplicate-key histogram lowering — new ticket (lead). S16-221 for outlined loops, S16-218 for hint policy. |
| 3-/5-point neighbour reads | 16/24 | Full input reuse gives D=12 or 8 depending on destination ownership. At D=8 the logical rates are 372/558 GB/s. Test split loads against aligned line loads and register shifts. | S16-219, S16-222 and stencil lowering |
| Column read with transposed output | 8 | At one input line per result and a no-read destination D=68. A 16-row tile reusing all input lanes can reduce D to 8. Predict the largest blocking gain in DRAM. | Transpose loop blocking — new ticket (lead). S16-219 for stores. |

For an optimistic sensitivity check, 356.53 idle TSC ticks at the characterization TSC frequency of 1.232 GHz give 289 ns. At that latency, 60 cores and q=4/8/16 imply 6.6/13.3/26.6 useful random-gather GB/s before the bandwidth term. Thirty cores halve the concurrency rates. The q values are scenarios. Sibling contexts share the core's queues. For the prediction, independent workers can overlap stalls up to q, and scalar issue and mask retries can extend the time. Neither the prototype's indexed addresses nor its zero checksum establishes the result for this sweep.

Machine inputs are `cache_line_bytes`, `memory_load_latency_idle`, `characterization_tsc_clock`, `memory_load_latency_loaded`, `production_usable_outstanding_lines`, `stream_sweep2_bandwidth`, `c1_completed_store_bandwidth` and `gather_core_reciprocal_throughput_endpoints` in `knc-machine.yaml`. Cache geometry comes from R01 pp. 22–23 (verified early architectural description). The service rates are reported production measurements. S6-03 measured 7.02 versus 126.70 TSC ticks per completed one-line versus sixteen-line gather per core at four contexts. R05 Table II p. 4 reports the completion distinction on a production 5110P. The scatter and histogram rows use their own traffic assumptions.

### One-core L2 prediction

knc-twin 0.4.0 analyzed the linked plain hand read body, symbol `mr_0`, on `card-7120-measured` with one context, 32 aligned lines, all accesses assigned to L2 and an exit-mispredicted loop. The input contains the sweep's first 512 words and independent expected values for all 16 accumulator lanes. Function import and functional check returned `ok`, with no unsupported forms. For 163 dynamic instructions:

| Result | Cycles for 32 lines | Interpretation |
|---|---:|---|
| `conditional_bound`, status `ok` | 163 | Per-context issue spacing binds. Core issue contributes 82, memory concurrency 99 and the L1 port 34. The 154-cycle cold dependency estimate does not establish a steady-state floor. |
| `unvalidated_scenario_estimate`, status `ok` | 1,059 | 33.094 predicted cycles per line. First-cause stalls include 800 context cycles on misses, 103 on spacing, 5 on branches and 2 on store interlocks. |

The twin assumes additive vector load-to-use cost beyond L1, eight outstanding misses in the bound and a hot instruction cache. The fixed-level scenario charges prefetch issue without changing residence. The front end uses the listing's prefix delays, no line-crossing penalty, a one-cycle taken-forward-transfer bubble and a predicted return to the prior site. Dependencies become ready at their modeled latency. Consult the `assumptions`, `unsupported`, `parameters_used` and `calibration_status` fields in the worktree's `.scratch/twin/{bounds,simulate}/result.json` for the exact run. No card-wide prediction is derived by multiplying the single-core result.

### Timing and decision rules

Before the rerun, the modeled stride-64 ceiling remains 11.6 useful GB/s (4 bytes per 64-byte source line). At 120 threads, matching the initial compiled 9.03 GB/s would require about 78% of that ceiling. For random 32-bit keys, completion may expose more misses in parallel, but it also pays a mask test and branch on each retry. Compare completed target hints against index-only and no-hint loops at the same layout to distinguish the net benefit. The DRAM concurrency and bandwidth scenarios above remain the comparison points.

The scalar oracle uses the same C operations in a separate translation unit compiled at -O1 with vectorization disabled. Read trials sum mixed, distinct 32-bit words modulo 2³² and reject a zero reference. Gather trials use signed indices. Writes start with position-dependent poison and compare every result and both end guards. Histogram keys include within-vector duplicates and cross-vector repeats in worker-owned bins. The hand loop restores counts after tagging duplicate lanes. Every NGO writer orders its stores before returning (R27 p. 396, verified instruction semantics from the early ISA specification).

The corrected generator reloads the active mask for each target vector (eight bits for 64-bit payloads, sixteen otherwise) and retries each gather/scatter prefetch until the mask clears. Both cache levels cover every unrolled group within the lookahead guard. For stride and untiled column traversal it issues a scalar hint for each distinct source line touched. Indexed-prefetch completion semantics are verified from R27 pp. 303, 310, 601 and 608 (early ISA specification). The rerun uses DRAM footprints only. The original small-footprint calls included roughly 55–150 µs of whole-team elapsed time and provide no verified L2 ranking.

Each timed candidate gets one checked warmup, then three complete parallel calls. Rows give minimum, median and maximum seconds, median useful GB/s, exact iteration count and working footprint. Reset and comparison are untimed. Times include team entry, the issuing workers' fences, join and reduction. The baseline arms are explicit static OpenMP at -O2, fast math alone, indexed prefetch alone and both flags together, plus ordinary C at -O2 with fixed GCC autopar for the requested team size. A serialized loop in the latter counts at its actual time. Indexed cases also run the scalar oracle with explicit shard parallelism.

Recipe fields give method, L1 distance, L2 distance, unroll and store instruction. Distances count groups of 16 results (8 for 64-bit gathers). Zero disables that hint. The coarse sweep compares mechanisms and store kinds. The second pass varies nearby distances or unroll at the fastest coarse setting where applicable. The 16-row transpose compares three store kinds directly. The capture records the exact hand recipe for every cell on its BEST line under the corresponding PLACEMENT. Compare hints at fixed layout and footprint. Treat nearby medians with overlapping ranges as unresolved. A difference below 15% is a flat neighbourhood for this screen. Report each winner against the same-layout compiled time, its useful GB/s divided by R, and its ratio to the applicable traffic bound. The latter two ratios can differ substantially for stencils and gathers.

### Existing application evidence

S16-49's fixed-build 8 MiB indexed sum went from 0.039638 to 0.007698 seconds (0.03194 s saved). Its 8 and 32 KiB on/off ratios were 0.996 and 0.995. Random-update savings at one/two/four workers were 0.22328/0.11039/0.03310 s on 4 KiB pages and 0.21379/0.11050/0.04586 s on 2 MiB pages. These are kernel times. Only 1/175 breadth binaries changed at -O2. The five-workload matrix also found unchanged join and CSR bodies. Evidence is in `.work/_shared/S16-49/{outlined-fixed-report,random-fixed-report,matrix-report}.txt`.

S16-148's pre-entry ledger has source keys (program, file, line, col). S16-149 supplies exclusive hot seconds, and S16-69 C2 supplies same-head E60/E120/E240 and adaptive times. For each S16-153 hot loop, `store_bound_share` and `gather_bound_share` are fractions of that loop's exclusive seconds attributable to each bottleneck. Multiply by the loop's share of program time to get the program contribution p. Unknown attribution stays missing. For a validated p and a matched recipe speedup s, recoverable seconds are program seconds × p × (1−1/s), with Amdahl cap 1/(1−p+p/s). Team-arm differences alone do not identify the memory mechanism. The lead confirmed that the per-loop seconds were unavailable (LEAD-ANSWER-1). At report time C2 still had no captured results. The two census columns and program-level recoverable seconds await those inputs.

**Decision on the available application evidence (2026-12-03).** The gate requires three programs across two strata, each with at least 5% of program time covered.

| Ticket | Current decision | Programs with ≥5% demonstrated | Strata demonstrated | Evidence needed to reopen |
|---|---|---:|---:|---|
| S16-218, default indexed prefetch | NO-GO pending attribution | 0 | 0 | Match signed/unsigned and outlined loop forms to hot seconds. Compiled P accelerates random reads over O2. S16-49 found 1/175 changed binaries. Application-level shares remain unknown. |
| S16-219, automatic store strategy | NO-GO pending attribution | 0 | 0 | Match full-line write-only streams and reuse distance to hot seconds. The measured fill saves 2.03 ms per pass at 60×1. A program saving needs the loop's actual volume and execution count. |
