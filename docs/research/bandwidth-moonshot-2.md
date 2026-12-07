# S15-68: bandwidth moonshot 2, from the request pool up

2026-11-20 (Eastern). Research, model, staged probes and their first card run. Sections 1 to 4 were written
before any run (commit 7026d26f); the lead's review corrections were applied before the results were read
(8711aac9) and are marked "Corrected". The lead ran the four probe jobs at 07:33-07:39 EST and the `fronts`
follow-up at 08:12-08:14; the verdict below, section 5 and the result in section 6 are written from those
numbers. Predictions, decision rules and kill rules were not edited after a run. A third probe, `fixed`
(section 7), followed the lead's review of the channel-affine result and ran at 11:20-11:22 EST. Independent of S14-68's framing ([knc-bandwidth-moonshot.md](knc-bandwidth-moonshot.md)).

Labels: **V** read in the cited source for this ticket (page given); **R** project measurement or a figure
reported second-hand (source named); **E** estimate or inference from the numbers beside it. Vendor facts are
in my own words (ADR-0013). R-numbers are those of [knc-references.md](knc-references.md).

## Verdict (final, after three card rounds)

Card runs 2026-11-20, 07:33-07:39, 08:12-08:14 and 11:20-11:22 EST: Turbo on (1.333 GHz in every reading), ECC
on, 2 MiB pages, boot 7947cfd6, all six jobs exit 0, every case valid. Numbers in this section are R from
those runs unless marked. Every comparison is inside one job; none is against the 188 GB/s of S15-29 (Turbo
off, small pages), which the block reference here does not contradict.

1. **250-300 GB/s is not reachable from software on this card with ECC on.** The best read rate for a loop
   that reads every line once is block ownership at 60 cores x 2: 199 GB/s (203 as a time-boxed sum). No
   software change tried here beats it on fixed work.
2. **Why: the ceiling is 16 channel servers fed by 24 lines per core.** Physical lines go to 16 classes in
   runs of 62 lines (period 16 by a direct test). One class serves at most 13.5-15.4 GB/s of reads and
   11.6-13.1 GB/s of NGO writes, whether 4 or 60 threads ask: 61-70% and 53-59% of a channel's 22 GB/s pin
   rate [E on R]. A saturated class slows no other class (a random read takes 1394 ns on it, 256.6 ns on the
   other channel of the same controller, idle 255.9). The channels sum to 16 x 15.44 = 247 GB/s read and
   16 x 12.66 = 203 GB/s write [E]. A core holds 24.0 lines in flight alone (5.33 GB/s x 287.6 ns) and 24.1-24.3
   under full load [E on R]; a sibling, twice the hint distance and the two other far-hint instructions do not
   change it. 60 cores x 24 lines is half of what would saturate 16 channels.
3. **Channel-affine ownership is NO-GO.** Giving each thread the runs of one class raises the time-boxed sum
   by 6.5% to 12% (221.5 against 203.1 at 60 x 2), and the wrong-map controls show the map is the cause (a
   shuffled class map loses 5% to 16%; a half-run shift gives about half the gain). But a loop that reads every
   line once ends with its slowest class, and 60 cores cannot give 16 classes equal supply: on fixed work the
   best case at 60 x 2 is +0.1% (static -3.6% and -9.1%), at 56 x 2 -0.6%. Only 48 x 2, three whole cores per
   class, gains: +7.0% (192.6 against 179.9), which is still below block with all 60 cores (199.0). By the rule
   fixed before the run: no fixed-work win near the full card, so no runtime ticket.
4. **Writes queue like reads; the "server reached by half the cores" hypothesis is refuted.** NGO write at
   15/30/45/60 cores: 73.4 / 126.3 / 153.1 / 171.6 GB/s (time-boxed); 30 cores deliver 73.6% of 60 (predicted
   88-99%: missed).
5. **Reads and writes hurt each other only on a shared channel.** 30 reading and 30 writing cores deliver
   165.8 GB/s on shared channels (59.4 read + 106.3 write; alone 134.7 and 126.1) and 173.4 on disjoint channel
   sets (87.4 + 86.0): +4.6% in total, NO-GO by the 5% rule, though +47% for the readers. A random read under a
   172 GB/s write load takes 966 ns, 3.45 times idle. All time-boxed.
6. **Levers that remain: none in software for the full card; two for the owner.** Closed by measurement:
   channel affinity on fixed work, fronts per channel, a second request class, the far-hint class, hint
   distance, bank spacing (8%), ring distance (0.6% under load), read/write segregation (4.6%). Admin: Turbo
   (on in these runs; +3.2% read in S15-33) and ECC off (+4% to +12% in R09's six pairs). A usage note only: a
   team limited to 48 cores reads 7% faster with channel-affine ownership.
7. **The most informative next run is the owner's: ECC off, then `card.sh map` and a fixed-work block case,
   then ECC back on (B8).** The per-channel rate, 13.5-15.4 GB/s with ECC on, is the one number that sets the
   ceiling; R09 says ECC off moves bandwidth 4-12%, and the per-line-burst reading of section 1 (low
   confidence) would show as a per-channel rate at least 1.25 times higher.

## Pre-run verdict (06:56 EST, with the lead's review corrections)

Review corrections, applied 07:50 EST before the card results were read, are marked "Corrected".

1. **With ECC on and stock settings, 250-300 GB/s is not reachable by tuning requests.** A model with a fixed
   pool of lines in flight per core and a latency that rises with load reproduces the S15-29 curve within
   4.3% [E on R]. In it, twice today's pool per core (48 lines) gives 209-241 GB/s, and 264 GB/s needs today's
   half-load latency (343 ns at 264 GB/s; it is 339 ns at 130 GB/s and 477 ns at 188 GB/s) [E]. My judgment
   [E]: under 10% for 250 GB/s read from software alone, about 20-25% for 220 GB/s.
   Corrected: the 4.3% agreement checks only that the lines in flight per core stay constant from 15 to 60
   cores. It does not test the latency shape that gives 209-241, and the 220 GB/s capacity is a fit
   parameter, not a measurement. The latency in the model is that of a random-line chase, a different request
   class from stream lines; S15-29 declined to equate them.
2. **Hypothesis, not a finding: writes may be at a server limit.** 171-176 GB/s is 49-50% of the 352 GB/s pin
   rate [E on R]. Corrected: the argument "one core alone writes 6.3 GB/s, so 60 cores offer 378 GB/s" is
   withdrawn; the same reasoning would make reads a server (282-288 offered, 188 delivered). C1's own run at
   60 cores x 4 threads gave 226.1 GB/s worker-median and 204.5 slowest-worker with NGO stores [R,
   knc-characterization.md C1], above the envelope sweeps' 171-176; that discrepancy is open (P8, S15-36).
   B4 decides.
3. **No second requester adds much bandwidth.** The system agent (DMA) may hold 128 requests against about
   1,400 held by the cores, at most 9% more lines in flight [V R01 pp.19-20, E]. Corrected: the claim that the
   indexed SCIF source copies same-node transfers with the CPU is withdrawn. That override is in the host-only
   branch of `micscif_rma_copy`; on the card side a same-node transfer uses the DMA engine in 3.6.1 [V R25b],
   and the installed 3.8.6 is unverified. DMA is closed only as a bandwidth source, on the request count. Its
   use as a requester outside the core pools, to tell a server from a pool, is deferred.
4. **What could move the ceiling:** (a) ECC off (owner, B8). Corrected: every ECC on/off pair in R09 gains 4%
   to 12% triad (159/171, 150/168, 174/181, 164/178, 174/181, 177/192 GB/s) [R, R09 pp.4-5, pre-production],
   so the expected read gain is +4% to +12%. The +31% of the burst-per-line scenario below is low confidence;
   it would overturn this bound only if the per-channel read rate with ECC off is at least 1.25 times the
   rate with ECC on. (b) Load-induced latency, if the 16 channels are not the binding server: then
   channel-affine ownership (B2) and a second request class (B6) are worth up to about +14% and +12% [E].
   Turbo already gave +3.2% read and +3.4% write [R, S15-33].
5. **The single most informative next card run is `card.sh map`** (about 2.5 card minutes, no owner step). It
   finds the channel interleave by concentrating every core on one channel class, and measures what one
   channel can serve for reads and for writes. If 16 times that rate is within 15% of the plateau, only
   system settings can move the ceiling; if it is 1.5 times the plateau or more, software levers remain.

## 1. Budget from the request pool

Unit: one 64-byte line. `B = cores x n x 64 B / L`: `n` lines in flight per core, `L` their residence time.

### What a core can hold in flight

| Structure | Size | Evidence |
| --- | --- | --- |
| First-level data-cache misses outstanding | 8 per core | R: R08 slides 23, 28 (SE10P) |
| L2 read buffers | 32, one line each | V: R02 p.68 (book, no stepping) |
| L2 write-out and snoop-out buffer | 16 entries, at least 4 kept for snoops | V: R02 p.68 |
| All outstanding requests, read and write | about 38 per core; 128 more for the system agent | V: R01 pp.19-20 (early guide) |
| L2 hardware prefetcher | 16 streams, one per 4 KiB page, started by a demand miss, up to four requests once a direction is seen; strides to 2 lines; about 24 lines per core | V: R01 p.19, R02 p.72; R: R08 slide 28 |
| L2 port | one access every other clock, a read or a write | V: R01 p.22 |

What the card shows, as lines in flight per core (`n = rate x latency / 64`):

| Case | Rate per core | Latency used | n | Evidence |
| --- | ---: | ---: | ---: | --- |
| Read 8/64, 15 cores x 2 | 4.70 GB/s | 292 ns idle (307 ns from the fit below) | 21.4 (22.6) | R S15-29; E |
| Read 8/64, 59 cores x 2 | 3.17 GB/s | 477 ns | 23.7 | R S15-29 |
| One core, no software prefetch, 1 / 2 / 4 threads | 2.11 / 3.30 / 4.05 GB/s | 356.5 ticks | 9.5 / 14.9 / 18.3 | R S6-03 `memory.load_rt`; E |
| Near hint only (8 lines), 120 threads | 1.54 GB/s | 315 ns (fit) | 7.6 | R S11-09 case 7; E |
| Far hint only (128 lines), 120 threads | 2.48 GB/s | 360 ns (fit) | 13.9 | R S11-09 case 6; E |
| Random lines with in-thread hints, one worker | 35-42 ns per line | 292 ns | 7.0-8.3 | R S15-52 `gather-16m`, `hist-64m`; E |
| NGO write, one core alone, 1 or 4 threads | 6.3 GB/s | - | residence 162 ns if 16 entries drain, 122 ns if 12 | R C1 (S8-01); E |
| NGO write, 60 cores | 2.85-2.93 GB/s | - | residence 349-359 ns at 16 entries | R S11-06, S15-33; E |

Reading [E]: software-started requests alone reach about 8 per core, the documented first-level limit. A
sequential stream reaches 18 without software hints (four threads) and 21-24 with them (one or two siblings),
so the rest comes from the L2 side (hardware prefetcher or far hints), and the total stops well below the 32
read buffers and the 38 combined requests of the books. Nothing tried so far (distance, siblings, pages, schedules) moved it,
and the owner's summary of McCalpin gives the same 21 lines for one stream on one core [R, secondary]. What
no measurement here settles is **which request classes share which slots, and whether a full slot drops or
queues a hint**. That is probe B6.

### What sets the residence time

| Part | Value | Evidence |
| --- | ---: | --- |
| Line from another core's L2, near or far owner | 190-195 ns | R C11 (S8-10): ring distance did not show |
| Line from memory, idle | 292 ns (2 MiB pages) | R S15-29 |
| Memory side of an idle read (controller, DRAM, return) | about 100 ns | E: 292 - 192 |
| Same line under 30 x 2 and 59 x 2 streams | 339 ns, 477 ns | R S15-29 |
| Shape of the rise | `L = 292 + 32.6 B / (220.6 - B)` ns, or `L = 292 + 185 (B/187.6)^3.76` | E: two-point fits |
| Path of a read | core to the tag directory chosen by address, to the controller chosen by address, data back on the 64-byte data ring; a ring message that is not accepted keeps circulating | V: R02 pp.68-69, 73-74 |
| Controller | one read queue per channel with credits; 4 KiB interleave between devices, so software cannot choose memory next to a given core | V: R02 pp.72, 74 |
| ECC | two of every 64 lines of a 4 KiB DRAM block hold the check bits of the other 62 | R: McCalpin forum post via knc-memory-bandwidth.md [4]; the original returned HTTP 404 today, so it stays reported |
| Pins | 16 channels x 22 GB/s = 352 GB/s | V: R01 pp.13, 27; R12 p.9 |

Three inferences, each tested by a staged probe.

- **Queueing sits on both clocks** [E]. Turbo raised the core clock 7.7% and read 3.2%, write 3.4%: elasticity
  0.41-0.45 [R, S15-33]. With the local slope `d ln L / d ln B` of 1.5-2.7 from the fits, queueing only on the
  memory clock allows at most 0.17-0.25, and queueing only on the core clock gives at least 0.59-0.73
  (`clock_elasticity` in `analyze.py`). So roughly 30-60% of the load-induced latency is core-clocked (ring,
  directory, core interface) and the rest is memory-clocked. One ABA run and a two-point curve: weak.
- **The shared path behaves like a server near 220 GB/s for reads** [E]: the capacity of the queue-shaped fit.
- **Writes may sit at a server too** [E, hypothesis]: flat at 60, 120 and 240 threads (169.2, 167.7, 165.9
  [R, sweep 2]). Corrected: "378 GB/s offered against 171-176 delivered" proves nothing by itself (see the
  pre-run verdict, point 2), and C1 measured 204.5-226.1 GB/s at 60 x 4 [R].

A candidate cause that would fit a read and a write server is **ECC bursts in band** [E, not sourced, low
confidence against R09's 4-12%]: a 64-byte line is two
32-byte bursts on a 32-bit channel. If each read also fetches a burst of check bits, reads get 2/3 of the
pins, 235 GB/s; if each write also reads and rewrites one, writes get 1/2, 176 GB/s. The measured write
plateau is 171-176 and the fitted read capacity 221. If the controller keeps the last check-bit burst, the
cost is 3% instead. No local source says which; B1 measures the per-channel rate and B8 repeats it with ECC
off.

### Read against write

| | Read | NGO write |
| --- | --- | --- |
| Core pool | 21-24 lines, full | write-out buffer, 16 entries [V]; whether it binds is open (corrected) |
| One core alone | 4.7-4.8 GB/s [R S15-29; owner summary] | 6.3 GB/s [R C1] |
| Delivered, 60 cores | 188 [R] | 171-176 [R envelope sweeps]; 204.5-226.1 [R C1, 60 x 4, per-worker timing] |
| Half the cores deliver | 69% of the plateau [R S15-29] | predicted 88-99% [E], probe B4 |
| Limit | pool x rising latency | open: B4 decides (corrected) |
| Mixed | copy 166, triad 167, RMW 180 [R S11-06]: 2.6-2.8 G line transfers per second in every mix against 2.9 G for read [E] | |

What software can change: which lines a core asks for and in what order (channel, bank, direction mix), the
request class of each line, and how many fronts exist. What it cannot: buffer counts, the directory hash, the
controller's scheduler, ECC, refresh, the memory clock (S15-33, S15-41).

### The delivery model

`B x L(B) = cores x n x 64` with `n` fitted at 60 cores (`python tests/bench/s15-68/analyze.py model`):

| | n | 15 x 2 | 30 x 2 | 45 x 2 | 60 x 2 | n = 32 | n = 38 | n = 48 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Measured [R] | | 70.5 | 130.4 | 168.8 | 188.2 | | | |
| Queue shape [E] | 23.6 | 73.5 | 132.8 | 169.7 | fit | 200.3 | 204.8 | 209.1 |
| Power shape [E] | 23.5 | 75.7 | 132.1 | 165.8 | fit | 211.3 | 223.9 | 240.8 |

Largest error 4.3% (queue) and 7.4% (power), both at 15 cores. Latency needed at a target rate [E]:

| Target | n = 23.6 | n = 32 | n = 38 |
| ---: | ---: | ---: | ---: |
| 220 GB/s | 412 ns | 559 ns | 663 ns |
| 264 GB/s | 343 ns | 465 ns | 553 ns |
| 300 GB/s | 302 ns | 410 ns | 486 ns |

If only the server capacity moved (same queue constant) [E]: capacity 235 gives 197 GB/s, 300 gives 229, 352
gives 246; with n = 32 as well: 211, 256, 285.

## 2. knc-twin against the curve

knc-twin 0.4.0, profile `card-7120-measured`; `capabilities` read first. Inputs were converted by
`from_gcc_s.py` from `.work/_shared/S15-68/bwprobe.s` (GCC-KNC 16.2.0-5, whole functions, 4096 lines per
context, 4 KiB pages, cold from memory). Every result is `unvalidated_scenario_estimate`; no layout (prefix
decode and padding not modelled). A twin number is a prediction, never a measurement.

| Mechanism | Twin run | Twin result | Card | Reading |
| --- | --- | --- | --- | --- |
| Only the 8 first-level slots hold requests | `simulate` `read_both` (8/64), 1 and 2 contexts | status ok; 44.67 and 44.69 cycles per line, 1.77 GB/s per core; binding `outstanding_limit` | 4.43 and 4.70 GB/s per core at 15 cores [R] | rejected: the stream holds 21-24 lines, the twin 8. Error -60% |
| Hint class changes the pool | `read_none` / `read_near` / `read_far`, 1 and 2 contexts | 1.97 and 3.28 / 2.87 and 3.61 / 1.68 and 1.75 GB/s per core | loaded order is near 1.54 < far 2.48 < both 3.1 [R] | the twin ranks them the other way: unusable for hint recipes on streams |
| Flat ceiling above a per-core rate | `bounds --scale card`, 15/30/45/60 cores, twin core result | 106 GB/s at 60 cores (compute term binds) | 188.2 [R] | fails (-43%). With the measured 4.70 GB/s per core the same formula gives 141 and 188 at 30 and 45 cores against 130.4 and 168.8: +8% and +11% at the knee; the pool-and-queue model is within 2% there |
| Loaded latency grows with load | none | `not_implemented`: loaded-latency growth, ring and controller are outside core scale | 292 to 477 ns [R] | the twin cannot model it |
| One channel is a server | `simulate --scale unit`, 8 tiles, `single_channel` against the default map (`--scale ring` ended `budget_exhausted`) | status ok; direction only: likely slower on one channel, and controller queue wait is the stall cause that grows | none yet (B1) | the twin's channel interval is derived from the read plateau itself, so it cannot say whether channels bind |
| NGO write ceiling | `simulate`, store loop of `write_ngo` (whole function `unsupported`: one-operand `imul`) | status ok; 163 cycles per line per context, 0.49 GB/s; binding `nr_store` (157-cycle stall per `vmovnr*` store; that is S6-03's `store_stream`, which is `vmovnraps`, the ordered form) | 6.3 GB/s for one core alone, 2.9 at 60 cores [R] | the twin costs the weakly ordered store as the ordered one: 6 to 13 times too slow. It cannot model the write ceiling |

Assumptions the runs reported: hardware prefetcher 16 lines deep within a page (derived), prefetched fills do
not use first-level miss slots (assumed), one memory fill per 20 cycles per core (measured at four threads),
true LRU, no coherence traffic, every V-eligible instruction pairs. So the twin is used below only as stated in
each proposal, and no proposal rests on a twin number.

## 3. Proposals

Eight, none already tried. Gains are E and include zero. "Kill" is fixed now. Card minutes are occupancy caps.
By the owner's four directions: other requesters are closed on paper (table "Considered and not proposed");
more lines in flight is B6; shorter loaded latency is B2 (placement against controllers), B5 (bank locality)
and B3 (read/write separation), all resting on B1's map; the admin options are B7 and B8.

| | Proposal | Moves | Predicted | Kill rule | Card minutes (expected / cap) | Owner step | Becomes |
| --- | --- | --- | --- | --- | --- | --- | --- |
| B1 | Channel map by concentration; per-channel service rate for reads and writes | names the server behind 477 ns and the 220 GB/s capacity; direct gain 0 | read 12-22 GB/s per channel (central 14), write 9-22 (central 11); phase curve depth at least 1.8; period 16 blocks | curve depth under 1.5 for both 62- and 64-line runs: the comb cannot reach one channel, B2, B3 and B5 stop with it. Invalid if the closing block differs by over 3%; flagged (ratios stay internal) if the block reference is under 178.8 GB/s | 2.5 / 6 | none | instrument; usage rules |
| B2 | Channel-affine ownership: each core reads only blocks of one channel class | load-induced latency (185 ns): no momentary overload of a channel, fewer data-ring hops | 0 to +14% read, central +2% | best of `comb` and `grp*` under 1.05 x block, or samples overlap, at both 60 and 48 cores | 3.5 / 8 with B3, B4 | none | runtime: static ownership by physical block for order-free loops; allocator |
| B3 | Read/write channel segregation: sources on half the channel classes, destinations on the other half | mixed classes (copy 166, triad 167), not the read ceiling | 0 to +20% of mixed traffic, central +3% | `rwmix` at or above 0.95 x (`rhalf` + `whalf`): nothing to recover; else best of `rwseg`, `rwsegx` under 1.05 x `rwmix` or overlapping | in B2's phase | none | allocator and usage rule (coloured or combed layout); not the compiler |
| B4 | Write delivery curve and read latency under write load | says whether the write ceiling is a server; direct gain 0 | write at 30 cores 150-172 GB/s (88-99% of 60 cores); read latency under 59-core write load 300-480 ns | none (diagnostic); flagged if `wblock@60` is under 162.4 GB/s (0.95 x the third-sweep 170.97) | in B2's and the latency phase | none | decides P8, P9; machine-file rows |
| B5 | Fronts per channel and bank spacing | collapsed patterns (triad120 block 75 against 147-166 GB/s [R S15-30]); maybe the plateau | rate at 120 fronts on one channel 0.5-1.0 x that at 8; spread over spacings 1.0-3x | spread under 1.25 and the 120-front ratio above 0.8: bank placement is no lever for reads | in B1's phase | none | runtime and allocator offsets; usage rule |
| B6 | Request-pool anatomy, then a two-class stream | n: 23.6 to 32 gives 200-211 GB/s (+6 to +12%) | first-level class 8; L2 class 8-24; a mix 8-32 | no class mix holds 1.25 x the best single class: the pool is closed to software, stop | 1.5 / 4 | none | compiler: hint-class scheduling in the KNC prefetch pass, only on GO |
| B7 | Clock split of loaded latency: the latency phase with Turbo off / on / off | splits 292 ns and the 185 ns rise into core-clocked and memory-clocked parts; direct gain +3% already measured | core-clocked share 0.4-0.8 idle, 0.3-0.6 of the rise | latency change under 2% at every load: clock is no lever, close | 7.5 / 12 | **owner: Turbo on and off** (MicSmc, as S15-33) | orders B2 against B8 |
| B8 | ECC off, measured per channel: `card.sh map` with ECC on / off / on | the server itself | corrected: read and triad +4% to +12% (R09's six pairs); low-confidence scenario only: per-channel rate +50% read, +100% write and the read plateau +31% if a burst of check bits is fetched per line, which needs a per-channel read rate off/on of at least 1.25 to stand | read and write both under +5%: ECC is not the lever (P6's rule) | 7.5 / 12 plus restarts | **owner: ECC off and back, restarts** | owner's platform choice; never a compiler default |

Why each range [E]:

- B2: `balance_loss` in `analyze.py`. Threads of a block-owned stream sit on one channel for 62 lines, so the
  load of a channel is binomial (120 threads over 16). If a channel saturates at 5.1 threads' worth (16
  channels = 214 GB/s) momentary imbalance costs 4.4%; at the pin rate 12.6%. Ring distance: C11 saw no
  difference between a near and a far owner, so the rotation test (`grp0..14`) is expected flat.
- B3: recovering the mix penalty. Moonshot 1's endpoint model gives copy 177.8 against 166 measured (+7%);
  +20% needs each direction to run at its own best on its half of the channels.
- B6 and the server scenarios: the model table above.
- B8 (corrected): R09's six ECC pairs, +4.0% to +12.0% triad [R, pp.4-5, pre-production]; the two burst
  readings of section 1 are the low-confidence scenario.

Considered and not proposed:

| Idea | Why not |
| --- | --- |
| DMA engine as an extra requester (P11) | as a bandwidth source: 128 requests against about 1,400, at most +9% lines in flight, and its data ends in memory, not in a core [V R01 pp.19-20, 27-28; E]. Corrected: the card-side same-node path of `micscif_rma_copy` uses DMA in 3.6.1 [V R25b] (the CPU-copy override is host-only); 3.8.6 unverified. As a requester outside the core pools it could tell a server from a pool; that diagnostic is deferred. |
| Other cores as relays (one core fetches, another reads its L2) | a relayed line costs 192 ns and the fetch is still one memory request per line: supply is unchanged [E on R C11] |
| Uncacheable mappings | loads are serial per thread: at most 4 lines in flight per core [E; V R02 p.73 for the delivery] |
| The 61st core | +1.7% at best, against the card's services (S11-05 lever 12) |
| A second pass at prefetch distance, more siblings, 2 MiB pages, schedules of 256 KiB chunks | tried: S11-06, S15-11, S15-29, S15-30 |
| Hardware prefetcher register | reported only (`TUNE_PREFQ`, document 330991-001 missing, S15-41); no guessing |

## 4. Staged probes

One binary, `tests/bench/s15-68/bwprobe.c`, built with the installed GCC-KNC 16.2.0-5 (`-march=knc -O2`),
`knc_lint` clean, staged by `python tests/bench/s15-68/build.py` in `.work/_shared/S15-68/` (`bwprobe.mic`,
`card.sh`, `analyze.py`). It reads `/proc/self/pagemap` (S15-40 stage 0: readable) and writes no system
setting. Arrays use the existing `/mnt/huge` mount (2 GiB + 64 MiB) and fall back to small pages, which is
reported. The read kernel is 23 instructions per four lines (two hints, one load, one add per line); NGO write
is 12 per four lines. The driver is BusyBox-safe (builtins, `cat`, `echo`, `chmod`).

How it works. With the frame number of every page, a line's physical index gives its run
`(index - phase) / G` and its class `run mod M` (G = 62 lines with ECC on, M = 16). A case gives each worker a
list of runs; hints follow the worker's own sequence (64 and 8 lines ahead in that sequence), so comb and block
cases execute the same kernel. Each sample runs 0.4 s; the rate is lines completed over the earliest-start to
latest-finish envelope. Every reader's sum is checked against a closed form, writers store each line's own
pattern after a poison pass, and the whole array is verified after every write case and at the end. A scan
finds G and the phase: the phase that puts all of one class on one channel gives the lowest rate.

Case grammar `NAME[@THREADS][~NEAR,FAR][/CHASE]`: `block`, `wblock` (contiguous read, NGO write);
`conc<k>`, `wconc<k>` (all workers on classes 0..k-1), `conc2x` (classes 0 and 8); `comb`, `wcomb` (worker i on
class i mod 16); `grp<r>` (neighbouring cores share a class, rotated by r); `bank<d>` (one class, fronts d
blocks apart); `rhalf`, `whalf`, `rwmix` (even cores read the lower half, odd cores write the upper half);
`rset`, `wset`, `rwseg`, `rwsegx` (the same teams on disjoint class sets); `/all`, `/c<n>` add a dependent
chase on the reserved core over every line or over class n.

Model (model-first, deep tier), per 0.4 s sample of 60 cores x 2:

| Term | Formula | Value |
| --- | --- | --- |
| Pin transfer | 352 GB/s [V] | lower bound on time per byte; rate bound 352 |
| Pool x idle latency | 60 x 23.6 x 64 / 292 ns [E] | 310 GB/s offered |
| Pool x loaded latency | fit of section 1 | 188 GB/s (`block`, T_pred) |
| Issue | 23 instructions per 4 lines; 4.25 issue events per line in the twin run [E] | about 9 GB/s per thread: not binding |
| One channel | unknown: 12-22 GB/s [E] | `conc1@8`, the term B1 measures |

Card lines (lead; from the main checkout root; one exclusive job each):

```text
mkdir -p .work/_state/s15-68-card
python tools/card_run --benchmark --threads 240 --timeout 420 --file .work/_shared/S15-68/bwprobe.mic .work/_shared/S15-68/card.sh map > .work/_state/s15-68-card/map.out
python .work/_shared/S15-68/analyze.py map .work/_state/s15-68-card/map.out
python tools/card_run --benchmark --threads 240 --timeout 600 --file .work/_shared/S15-68/bwprobe.mic .work/_shared/S15-68/card.sh affine > .work/_state/s15-68-card/affine.out
python .work/_shared/S15-68/analyze.py affine .work/_state/s15-68-card/affine.out
python tools/card_run --benchmark --threads 240 --timeout 600 --file .work/_shared/S15-68/bwprobe.mic .work/_shared/S15-68/card.sh pool > .work/_state/s15-68-card/pool.out
python .work/_shared/S15-68/analyze.py pool .work/_state/s15-68-card/pool.out
python tools/card_run --benchmark --threads 240 --timeout 600 --file .work/_shared/S15-68/bwprobe.mic .work/_shared/S15-68/card.sh latency > .work/_state/s15-68-card/latency.out
python .work/_shared/S15-68/analyze.py latency .work/_state/s15-68-card/latency.out
```

`map` first; `affine` and `latency` are interpreted only if `map` finds the interleave (each phase rescans, so
the lines do not depend on each other). `pool` is independent. Expected about 10 card minutes for the four,
cap 20. B7 is the `latency` line three times around the owner's `MicSmc.exe --turbo enable mic0` and
`--turbo disable mic0` (S15-33's change, restore and restore check). B8 is the `map` line three times around the
owner's ECC change.

Decision rules (`analyze.py`; medians of five samples; a win needs 1.05 x and non-overlapping samples against
the block or mix reference at both ends of its phase):

| Phase | Reads | Rule |
| --- | --- | --- |
| every phase (corrected by review, before the results were read) | `PROBE`, `config`, `end`, `skip` rows | INVALID unless every region is on 2 MiB pages and every row validates; INCOMPLETE on a failed probe, a skip row, a missing case or `end` row, a reference without two distinct rows, or a phase whose own scan has depth under 1.5 |
| map | `mu` = larger of `conc1@8`, `conc1@16`; `ratio = servers x mu / block`, servers = the period the scan finds (8 or 16; 16 if the period is 32); INCOMPLETE without a period | killed if depth under 1.5. A channel-bound: ratio at most 1.15. B channel headroom: ratio at least 1.5. C between. Period from the 8- and 32-class points. Fronts hurt if `conc1@120 / conc1@8` is at most 0.8; bank structure if the `bank*` spread is at least 1.25. Writes get the same A/B/C from `wconc1` and `wblock@60` |
| affine | `comb`, `grp*` against `block` at 60 x 2 and 48 x 2; `rwseg*` against `rwmix`; `wblock@15..60` | GO for B2 or B3 only on a win; B3 is killed first if `rwmix` reaches 0.95 x (`rhalf` + `whalf`); write is server-bound if 30 cores deliver at least 0.9 of 60, queueing like reads at 0.75 or less |
| pool | per class: lines accepted of 96 hinted (after 8 us), and how long the last-hinted line takes | GO for a two-class stream only if a mix holds at least 1.25 x the best single class |
| latency | idle chase per class from cores 59 and 29; loaded; a victim class while another is saturated; under write load | channels are coupled if the far victim is at least 1.3 x its idle value; writes congest reads at 1.3 x idle |

What each outcome means for the verdict: map A sends the question to B8 and B5 and closes B2 for the read
ceiling (it can still gain the imbalance share, at most ratio - 1); map B opens B2, B6 and B7 and makes the
server explanation of section 1 wrong for reads; a killed map leaves P3's pairwise classifier as the only
route to the interleave.

Host test: `python tools/run.py --name S15-68-host --inputs tests/bench/s15-68 -- python tests/bench/s15-68/test_s15_68.py`
(11 tests: the model against S15-29, each rule on synthetic outputs, and every case list of `card.sh` run on
the host at the card's thread counts with fake page frames, checking ownership and results).

## 5. Card results (2026-11-20 07:33-07:39 EST)

Lead-run `card.sh map`, `affine`, `pool`, `latency`; raw output `.work/_state/s15-68-card/*.out`; analysis
`python tests/bench/s15-68/analyze.py PHASE FILE` at commit 8711aac9 (gates written before the results were
read). Turbo on (micras 1,333,333 kHz before and after each job), ECC on, every region on 2 MiB pages, page
frames readable, all cases valid, every `end` row valid. Medians of five 0.4 s samples, decimal GB/s; sample
ranges are within 0.5% unless given. All R.

### Rule outcomes

| Phase | Rule outcome | Numbers |
| --- | --- | --- |
| map | **INCOMPLETE on the period rule**, later settled by `fronts` (period 16) (the 32-class point is 0.837 of the 16-class point; the rule wants at least 0.85 for period 16 or at most 0.70 for 32). Scan depth 2.13 at run 62, phase 0; the 64-line control is flat (60.9-63.4) | conditional on 16 servers: read ratio 16 x 15.44 / 203.49 = 1.21, write 16 x 12.66 / 171.98 = 1.18: both **C intermediate** |
| affine | **GO channel-affine ownership** on this time-boxed rule (superseded: NO-GO on fixed work, section 7); **NO-GO read/write segregation** (not killed by the solo-sum rule: the mix is 64% of the solo sum); write curve **queues like reads** (0.736) | below |
| latency | valid; channels **not coupled** (1.003); **writes congest reads** (3.45) | below |
| pool | **NO-GO** two-class stream (best mix 15.7 against best single class 26.7 by the rule's metric) | the metric is limited by the probe, see below |

The period is 16 by three other measurements of the same session, outside the rule: classes c and c+8 have
equal idle latency in all 8 pairs from two cores (within 1.0 ns); classes 0 and 8 together deliver 31.0, twice
one class; the 8-class point is 2.20 times the 16-class point. The half class is slower than the whole class
(11.34 against 13.55), which the threshold did not foresee. `fronts` probe 1 tests the period directly.

### Map: one class is one channel, and a channel is a server

| Case | Threads | GB/s | Per class |
| --- | ---: | ---: | ---: |
| `block` (opening, closing) | 120 | 203.49, 202.95 | 12.7 |
| `block@60`, `@16`, `@8` | 60, 16, 8 | 197.72, 80.00, 42.03 | 5.25 per core at 8 |
| `conc1` at 2 / 4 / 8 / 16 / 32 / 60 / 120 threads | | 7.01 / 13.50 / 15.44 / 13.50 / 13.47 / 13.19 / 11.47 | one class |
| `conc2@16`, `conc2x@16` (classes 0+1, 0+8) | 16 | 30.06, 31.01 | 15.0, 15.5 |
| `conc4@32`, `conc8@60`, `conc8@120` | | 60.12, 128.19, 116.75 | 15.0, 16.0, 14.6 |
| `comb@60`, `comb` (all 16 classes) | 60, 120 | 200.22, 217.30 | 12.5, 13.6 |
| `bank` 1, 2, 4, 8, 16, 32, 64, 256, 1024 at 16 threads | 16 | 13.90, 14.60, 14.56, 14.50, 14.34, 14.16, 13.95, 13.58, 13.49 | spread 1.08 |
| `wblock@60`, `wcomb@60` | 60 | 171.98, 171.80 | 10.7 |
| `wconc1` at 4 / 8 / 16, `wconc2@16` | | 13.08 / 12.66 / 11.59, 25.33 | 12.7 at two classes |

Reading: k classes deliver k times one class up to 8 classes (15.0-16.0 each), so the classes are independent
servers. Adding threads to one class beyond 4 adds nothing (13.2-15.4), so the server is the channel, not the
cores. With all 16 busy each class gets 12.5-14.0, 81-91% of 15.44: block ownership leaves 18% of the
measured channel capacity unused, comb 12%, grp 10% [E on R]. Fronts: 120 fronts on one channel cost 26%
(0.74 of the 8-front rate, "fronts hurt" by the rule), but 4 to 60 fronts are flat, so this does not bind in
practice (7.5 fronts per channel at 120 threads); spacing between fronts is worth 8%, under the 1.25 rule: no
bank lever for reads. The fitted capacity of the pre-run queue model (220.6 GB/s) falls inside the measured
16 x 13.5 to 16 x 15.44 = 216-247.

### Affine, write curve, read/write teams

| Team | `block` | `comb` | `grp` best (rotations) | Gain of best |
| --- | ---: | ---: | --- | ---: |
| 60 cores x 2 | 202.83, 203.02 | 217.28 | 223.45 (222.20-223.45 over 8 rotations, amplitude 0.6%) | +10.1% |
| 48 cores x 2 | 184.11, 184.52 | 205.67 | 206.16 (205.84-206.16 over 4) | +12.0% |

Per-thread rates, GB/s (median of the per-sample minimum and maximum): 60 x 2 block 1.64-1.73, comb 1.65-1.97,
grp 1.48-2.14; 48 x 2 block 1.85-1.96, comb 1.98-2.27, grp 1.93-2.24. These are time-boxed sums: each thread
re-reads its own lines for 0.4 s, so a fast thread counts in full. With 60 cores grp has 12 classes of four
cores and 4 of three, comb has 8 classes of eight threads and 8 of seven; only 48 x 2 is balanced. Slowest
thread times thread count [E]: 60 x 2 block 197, comb 198, grp 177; 48 x 2 block 177, comb 190, grp 185.

`grp` puts both siblings of a core on one class and neighbouring cores on the same class; `comb` puts the two
siblings on different classes. The rotation of classes against core numbers changes nothing (0.6%): ring
distance is not a lever under load, although it shows at idle (below). At one thread per core the gain is
small (`comb@60` 200.2 against `block@60` 197.7): the lever needs two siblings per core.

| Case (60 threads) | GB/s | Read + write |
| --- | ---: | --- |
| `wblock` at 15 / 30 / 45 / 60 cores | 73.38 / 126.29 / 153.05 / 171.57 | per core 4.89 / 4.21 / 3.40 / 2.86 |
| `rhalf`, `whalf` (30 cores each, alone) | 134.66, 126.13 | solo sum 260.8 |
| `rwmix` (shared channels; opening, closing) | 165.79, 166.11 | 59.4 + 106.3 |
| `rset`, `wset` (8 classes each, alone) | 91.62, 86.25 | |
| `rwseg`, `rwsegx` (disjoint class sets) | 172.62, 173.36 | 87.3 + 85.4, 87.4 + 86.0 |

### Latency (dependent random-line chase, 2 MiB pages)

| Case | Stream GB/s | Chase ns | Against idle |
| --- | ---: | ---: | ---: |
| idle, all classes | | 280.1 | |
| idle by class from core 59 | | 255.9-290.6 (controller of classes 0/8 nearest, 2/10 farthest) | spread 34.7 ns |
| idle by class from core 29 | | 252.2-295.9 (1/9 nearest, 0/8 farthest) | spread 43.8 ns |
| 59 x 2 `block` (opening, closing) | 201.58, 202.01 | 455.4, 455.9 | 1.63 |
| 59 x 2 `comb` | 216.82 | 419.1 | 1.50 |
| 16 threads on class 0, chase on class 0 / 1 / 8 | 13.5 | 1394.4 / 289.5 / 256.6 | 5.44 / 1.002 / 1.003 |
| 59-core NGO write | 172.25 | 966.3 | 3.45 |

Lines in flight per core, rate x chase latency / 64 [E on R]: one core alone 24.0, loaded block 24.3, loaded
comb 24.1. The chase is a random-line class, not a stream line (review point 4), but the product is the same
at three loads, so a fixed 24 lines per core describes the stream at idle and at full load here.

### Pool (one core, 300 bursts per point)

| Class | What the burst shows | Lines in flight |
| --- | --- | --- |
| no hint, random lines | 287.6 ns per line | 1 |
| no hint, 64 sequential lines | 39.8 ns per line | 7.2 (hardware prefetcher alone) |
| `vprefetch0`, `vprefetchnta`, `vprefetche0` | the last line arrives after one latency for 8 hints, two for 9-16, twelve for 96 (3456 ns); none dropped | **8, further hints wait** |
| `vprefetch1`, `vprefetch2`, `vprefetche1` | no step up to 96 hints, none dropped; time grows by the issue time of a hint (15.1, 10.5, 11.1 ns) | at least 19, 27, 26; the probe issues too slowly to hold more |
| alternating `vprefetch1` / `vprefetch0` | a step every 16 hints | 8 + 8 at 16 hints: the two classes do not share slots |

One-core streams (512 MiB, 2 MiB pages): 8/64 hints 5.331 GB/s with one thread and 5.330 with two; far hint
only 2.918 and 4.968; near only 1.980 and 1.989; no hints 2.091 and 3.371; 8/32 5.057; 16/128 5.369; NGO
write 5.625 and 5.860.

Fang et al. (review point 6): the 8 first-level registers with waiting hints are confirmed on this production
7120P, shared by siblings. The 56-60 L2 registers are neither confirmed nor refuted: the single-thread burst
never holds more than 27. With two siblings bursting `vprefetch2`, 32 hints each arrive with under one line
missing and lines go missing from 40 each, which is compatible with about 60, weakly (the probe does not
synchronize the siblings). What is certain is that a stream does not use them: one core holds 24.0 lines with
8/64 and 24.1 with 16/128, alone on the card. So at full load both things bind: 24 lines per core and channels
at 81-91% of their own rate. If a far-hint class other than `vprefetch1` held more lines in a stream, the
channels would be the only limit, at up to 247 GB/s [E]; `fronts` probes 3 to 7 test that.

### Predictions against the run

| Prediction (section 3) | Measured | |
| --- | --- | --- |
| B1 read 12-22 GB/s per channel, central 14; write 9-22, central 11; depth at least 1.8; period 16 | 13.5-15.4; 11.6-13.1; 2.13; period rule undecided | held, except the period threshold |
| B2 0 to +14%, central +2% | +10.1% and +12.0% | inside the range, far above the central value |
| B3 0 to +20%, central +3% | +4.6% | held; NO-GO |
| B4 write at 30 cores 150-172 GB/s; read latency under write load 300-480 ns | 126.3; 966 ns | **both missed** |
| B5 120-front ratio 0.5-1.0; spacing spread 1.0-3 | 0.74; 1.08 | held; no lever |
| B6 first-level class 8; L2 class 8-24; a mix 8-32 | 8; at least 27; 16 at 16 hints | L2 class above the range |
| Section 1: ECC bursts would give 14.7 read and 11 write per channel | 13.5-15.4 and 11.6-13.1 | compatible, not decided; B8 decides |
| Section 1: writes at a server reached by half the cores | 73.6% at half | refuted |

### What the win would have become (withdrawn: section 7 result is NO-GO on fixed work)

> KNC runtime: channel-affine static ownership for bandwidth-bound loops (code, depth standard). S15-68
> measured on the 7120P, Turbo on, 2 MiB pages: read 223.4 GB/s with each core reading only the 62-line runs
> of one channel class against 203.0 with contiguous blocks (60 cores x 2, +10.1%; 48 x 2 +12.0%); no gain at
> one thread per core or for NGO writes. Do: an opt-in libgomp schedule for `schedule(runtime)` loops on
> `-march=knc` that deals chunks of 62 lines (3968 bytes of the stream) by physical run index modulo 16 to
> core groups, both siblings of a core on one class, using the frame numbers of the array's 2 MiB pages
> (`/proc/self/pagemap`; fall back to block ownership when frames or huge pages are unavailable or ECC is
> off, where the run is 64 lines and must be rescanned). Acceptance: every iteration exactly once; the membw
> read class reproduces at least +5% at 2 threads per core on the card; no loss at 1 thread per core, for
> writes, or on the OpenMP panel; never the held-out programs.

## 6. Follow-up probe `fronts`

Same binary rebuilt with one more option, `--far p1|p2|e1` (the far hint is `vprefetch1`, `vprefetch2` or
`vprefetche1`; the near hint stays `vprefetch0`); `knc_lint` clean; host test 16/16. The map is given
explicitly (run 62, phase 0, found by all four scans at depth 2.10-2.15), so no scan runs.

```text
python tools/card_run --benchmark --threads 240 --timeout 900 --file .work/_shared/S15-68/bwprobe.mic .work/_shared/S15-68/card.sh fronts > .work/_state/s15-68-card/fronts.out
python .work/_shared/S15-68/analyze.py fronts .work/_state/s15-68-card/fronts.out
```

Seven probes, 36 cases, expected 2.5 card minutes, cap 6; read-only, no owner step.

| Probe | Cases | Question | Rule fixed now | Prediction [E] |
| --- | --- | --- | --- | --- |
| 1 (60 x 2, 32 classes) | half of one 16-class (`conc1@16`), both halves (`conc2x@16`), halves of two 16-classes (`conc2@16`) | the period | 16 if both halves deliver at most 0.75 of the two-class case; 32 if at least 0.9 | 11.3, 13.5, 22.6: ratio 0.60, period 16 |
| 2 (one core, 2 siblings) | two fronts on two channels (`conc2`) against two fronts on one channel (`conc1`); one thread on one channel (`conc1@1`); adjacent runs (`bank1`, `bank8`) | does a channel serve two fronts worse than one, with the same 24 lines and the same core? | front effect if `conc1` is at most 0.85 x `conc2` without overlap; none at 0.95 or more | 0.65-1.0, central 0.8 (two cores on one channel got 3.5 GB/s each against 5.33 alone) |
| 3, 4 (one core, far hint `p2`, `e1`) | `block@1`, `block`, both at 8/64 and 8/128 | does another far-hint class hold more than 24 lines in a stream? | opens the pool if the best case is at least 1.15 x the `vprefetch1` value of probe 2 without overlap | ratio 0.9-2.0, central 1.0 |
| 5, 6, 7 (60 x 2, far hint `p1`, `p2`, `e1`) | `block`, `grp0`, `comb` | does it carry to the card? | GO if `grp0` or `comb` beats the same case of probe 5 by 1.05 without overlap | 0.95-1.12 |

What it decides. If a far-hint class opens the pool and carries to the card, the read ceiling moves toward
the channel sum (up to 247 GB/s [E]) by a compiler change in the KNC prefetch pass, and that becomes the next
ticket. If two fronts on one channel are slower than on two channels at the same pool, channel service
depends on how many fronts share a channel, and one front per channel shared by its cores (B9 below) is worth
building; if not, B9 is dead before any code. If neither, the software ceiling for reads stays at the
measured 223 GB/s and only ECC off (B8, owner) can raise the channel rate.

### Result (card, 2026-11-20 08:12-08:14 EST, Turbo on)

`analyze.py fronts`: valid, **"period 16; no front effect; far-hint class changes nothing on one core, NO-GO
on the card"**. All R.

| Probe | Measured | Rule | Prediction |
| --- | --- | --- | --- |
| 1 | half class 11.48, both halves 14.53, two classes 25.50: ratio 0.57 | period 16 | held (0.60) |
| 2 | one thread, contiguous 5.325; one thread on one class 3.567; two siblings contiguous 5.327; two fronts on two classes 4.798 and 4.795; on one class 4.900; adjacent runs 4.895; eight runs apart 4.916 | ratio 1.02: no front effect | upper end of 0.65-1.0; the central 0.8 missed |
| 3, 4 | best one-core case 5.332 (`vprefetch2`) and 5.326 (`vprefetche1`) against 5.327 | 1.001 and 1.000: the pool does not open | held (central 1.0) |
| 5, 6, 7 | block / grp0 / comb: 202.8 / 222.1 / 217.1; 203.4 / 222.5 / 217.4; 203.3 / 222.6 / 217.6 | gains 0.1% to 0.3%: NO-GO | held |

What it settles: the map verdict is complete (16 servers; ratios 1.21 read and 1.18 write, class C). The
3.5 GB/s per thread seen with two cores on one class is what one thread gets on one class alone (3.57): a
thread confined to one class is slower than a contiguous one (5.33), by a third alone and by 9% with its
sibling. So the comb costs a lone core and pays only when the channels bind; that is why it needs two
siblings per core. B9 is dead before any code, and B6 is closed: no instruction class and no distance holds
more than 24 lines per core in a stream.

B9, withdrawn: one front per channel, read by that channel's cores in turn. It needs the cores of a class
to stay within one run of each other, which a shared counter cannot do here (a line passed between cores costs
190-195 ns [R C11]), so the schedule would be paced by the time-stamp counter, whose agreement across cores
must be measured first. Kill before building: `fronts` probe 2 shows no front effect.

## 7. Review probe `fixed`

The lead's review of the channel-affine result asked for per-class and per-thread rates, a fixed-work pass and
a wrong-map control before any GO. The binary gains: `NAME!32` (each thread reads its owned lines 32 times and
stops; the rate is all lines over the time from the first start to the last finisher, as membw counts);
`qcomb`, `qgrp0` (the threads of a class take chunks of 64 runs of that class in turn from a shared counter,
so a fast thread does more of the class's work); `--shuffle-map` (the same runs, each given a fixed
pseudo-random class instead of its index modulo 16); and per case the median rate, class and core of every
thread. `knc_lint` clean; host test 17/17.

```text
python tools/card_run --benchmark --threads 240 --timeout 1200 --file .work/_shared/S15-68/bwprobe.mic .work/_shared/S15-68/card.sh fixed > .work/_state/s15-68-card/fixed.out
python .work/_shared/S15-68/analyze.py fixed .work/_state/s15-68-card/fixed.out
```

Six probes, 45 cases, expected 3.5 card minutes, cap 8; read-only, no owner step. Explicit map (run 62,
phase 0) except where stated.

| Probe | Team and map | Cases |
| --- | --- | --- |
| 1 | 60 x 2, true map | `block!32 grp0!32 comb!32 qcomb!32 qgrp0!32 block!32`, then time-boxed `block grp0 comb qcomb` |
| 2 | 48 x 2, true map | `block!32 grp0!32 comb!32 qcomb!32 block!32`, `block grp0 comb` |
| 3 | 56 x 2, true map (comb has exactly 7 threads per class) | `block!32 comb!32 qcomb!32 block!32`, `block comb` |
| 4, 5 | 60 x 2 and 48 x 2, shuffled map | `block!32 grp0!32 comb!32 block!32`, `block grp0 comb` |
| 6 | 60 x 2, phase 31 (every owned run lies half on one channel, half on the next) | the same seven |

Rule, fixed now (`analyze.py fixed`). A fixed-work win is the best of the non-block `!32` cases of a probe
at 1.05 times `block!32` or more, with samples that overlap neither the opening nor the closing `block!32`.
The control passes if, on the shuffled map, the best fixed-work case gains at most 3% and at most a third of
the true-map gain of the same team. **GO** only with a win at 48 x 2, a win at 60 x 2 or 56 x 2, and a passing
control. A win at 48 x 2 only, or near the full card only, is PARTIAL. A win with a failing control is NO-GO:
the gain would not come from the channels.

Predictions [E], before the run:

| Case | Predicted GB/s | Gain over `block!32` |
| --- | ---: | ---: |
| 60 x 2 `block!32` | 196-203 | |
| 60 x 2 `grp0!32`, `comb!32` | 188-213, 203-216 | -5% to +6%, +2% to +8% |
| 60 x 2 `qcomb!32`, `qgrp0!32` | 205-218, 200-212 | +3% to +9%, 0 to +6% |
| 48 x 2 `block!32`; `grp0!32`, `comb!32`, `qcomb!32` | 176-184; 184-203, 188-204, 190-206 | +3% to +12% |
| 56 x 2 `comb!32`, `qcomb!32` | | +4% to +11% |
| shuffled map, any case | | -10% to +2% |
| phase 31 | | -3% to +6% |

My expectation: a win at 48 x 2 and at 56 x 2 with queues, a doubtful one at 60 x 2, and a dead control.

### Result (card, 2026-11-20 11:20-11:22 EST, Turbo on)

`analyze.py fixed`: valid, 45 cases, control passes, **"NO-GO: no fixed-work case beats block by 5%"**. The
rule takes the best case of a probe by median; at 48 x 2 that is `qcomb!32`, whose first sample is low (171.3;
the first sample of every queue case is 168-171 GB/s because the claim log is allocated inside it), so it
fails the no-overlap test. `grp0!32` and `comb!32` at 48 x 2 do pass it. Either way there is no win at 60 x 2
or 56 x 2, so the rule gives no GO. All R; gain against `block!32` (fixed work) or `block` (time-boxed) of the
same probe.

| Probe | `block!32` (opening, closing) | Fixed work | Time-boxed |
| --- | --- | --- | --- |
| 60 x 2, true map | 198.99, 198.94 | grp0 180.87 (-9.1%), comb 191.82 (-3.6%), qcomb 199.26 (+0.1%), qgrp0 189.73 (-4.7%) | block 203.12; grp0 221.53 (+9.1%), comb 216.41 (+6.5%), qcomb 212.82 (+4.8%) |
| 48 x 2, true map | 179.94, 180.06 | grp0 192.61 (+7.0%), comb 192.32 (+6.9%), qcomb 193.46 (+7.5%) | block 184.48; grp0 202.05 (+9.5%), comb 202.75 (+9.9%) |
| 56 x 2, true map | 193.45, 193.46 | comb 190.95 (-1.3%), qcomb 192.23 (-0.6%) | block 197.39; comb 210.87 (+6.8%) |
| 60 x 2, shuffled map | 198.65, 198.84 | grp0 166.03 (-16.4%), comb 181.81 (-8.5%) | block 203.01; grp0 193.43 (-4.7%), comb 193.60 (-4.6%) |
| 48 x 2, shuffled map | 182.62, 179.58 | grp0 164.95 (-9.7%), comb 164.85 (-9.7%) | block 184.79; grp0 174.52 (-5.6%), comb 174.85 (-5.4%) |
| 60 x 2, phase 31 | 198.45, 199.04 | grp0 178.39 (-10.1%), comb 198.32 (-0.1%) | block 202.97; grp0 214.74 (+5.8%), comb 208.43 (+2.7%) |

Per-class and per-thread rates of the time-boxed cases (GB/s), and the fixed-work finish spread (last finisher
minus first, over the envelope):

| Case | Threads per class | Class rate, slowest-fastest | Thread rate | Finish spread on fixed work |
| --- | --- | --- | --- | ---: |
| 60 x 2 block | | | 1.64-1.72 | 3.8% |
| 60 x 2 grp0 | 6 or 8 | 11.78-15.71 | 1.50-2.11 | 28.5% |
| 60 x 2 comb | 7 or 8 | 12.61-14.66 | 1.66-1.96 | 20.8% (queues 13.0%) |
| 48 x 2 block | | | 1.86-1.96 | 4.5% |
| 48 x 2 grp0 | 6 | 12.28-13.06 | 2.02-2.19 | 8.8% |
| 48 x 2 comb | 6 | 12.41-12.90 | 1.99-2.21 | 9.4% (queues 4.4%) |
| 56 x 2 comb | 7 | 12.02-13.65 | 1.67-2.02 | 15.6% (queues 9.8%) |

Reading. The review was right: the time-boxed sum counts the fast classes in full, and a fixed-work loop
cannot. Every class holds the same number of lines, so the loop ends with the slowest class, and that class
runs at about the block rate per channel (12.0-12.6 against 12.4 for block at 60 x 2). At 48 x 2 each class
has three whole cores (in `comb` too: both siblings of a core fall on the same class there), the classes
differ by 4-6%, and the gain survives fixed work at +7.0%. At 56 x 2 `comb` has seven threads on every class
but the two siblings of a core serve the two channels of one controller and split the core's 24 lines
unevenly; the classes differ by 13% and the gain is gone. At 60 x 2 the classes have unequal threads and
queues inside a class only bring the result back to block. The controls confirm the mechanism and its sign: a
wrong map makes the comb a loss (its run structure costs a lone thread a third of its rate, section 6), the
true map makes it a gain, and the half-shifted map lies between.

Predictions against the run: 60 x 2 `block!32` held (199.0 in 196-203); 48 x 2 held (+6.9% to +7.5% in +3% to
+12%); the shuffled control held except `grp0!32` at 60 x 2 (-16.4%, below -10%); **missed**: 60 x 2
`grp0!32` (-9.1%, predicted -5% to +6%), `comb!32` (-3.6%, predicted +2% to +8%), `qcomb!32` (+0.1%, predicted
+3% to +9%), `qgrp0!32` (-4.7%, predicted 0 to +6%), 56 x 2 (-1.3% and -0.6%, predicted +4% to +11%), phase 31
`grp0!32` (-10.1%, predicted -3% to +6%). My expectation of a win at 56 x 2 with queues was wrong.

Not run: `comb` with four siblings per core (15 threads on every class). Seven threads on every class at
56 x 2 already failed because siblings split a core's lines unevenly, so I expect under 5% and do not ask for it.

## Sources

| Source | Used for | Status |
| --- | --- | --- |
| R01 SSDG 328207-001EN pp.13, 19, 22, 27-28 | pins, request counts, prefetcher, L2 port, DMA | V; early guide, not stepping-qualified |
| R02 Rahman 2013 pp.67-69, 72-74 | rings, bouncing messages, L2 buffers, prefetcher, 4 KiB interleave, per-channel read queue | V; descriptive, no production stepping |
| R08 McCalpin IXPUG 2014 slides 23, 28 | 8 first-level misses, about 24 prefetched lines, 277 ns | R; SE10P |
| R09 Raman 2013 pp.4-5 | six ECC on/off triad pairs, +4% to +12% | R; pre-production |
| R12 328205-016 p.9 | 5.5 GT/s | V; production |
| R25b MPSS 3.6.1 `micscif_rma_copy` | card-side same-node transfers use DMA; the CPU override is in the host-only branch | V in that snapshot; not the installed 3.8.6 |
| McCalpin forum post, 2015-08-24 | 62 data + 2 ECC lines per block | R, second-hand; original not retrievable today; not in the R-index |
| `.work/_shared/S15-68/owner-mccalpin-summary.md` | one stream 4.8 GB/s and about 21 lines; the 256-stream rule | R, secondary; not verified |
| R06 Fang et al., TACO 11(4) art. 55, section 5.2.2 (owner-supplied copy, `.work/_shared/S15-68/refs-fang2015/`) | 8 L1 and 56-60 L2 miss registers per core, shared by siblings | V read in the copy; pre-production sample, 153.6 GB/s card |
| Project: S6-03 table, C1, C11, S11-06, S11-09, S15-29, S15-30, S15-33, S15-40, S15-41, S15-52 | every card number of sections 1 to 4 | R |
| This ticket's card runs, `.work/_state/s15-68-card/{map,affine,pool,latency,fronts,fixed}.out` | every number of the verdict, section 5 and the results of sections 6 and 7 | R |
