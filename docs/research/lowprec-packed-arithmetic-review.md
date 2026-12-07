# Review: software-defined low-precision matrix acceleration on KNC

> **Scope.** This is for the owner's later LLM edition (target: llama.cpp on KNC). It is not Sprint 15 work and makes no tickets.
> Reviewed: `.work/_shared/lowprec-review/HANDOFF.md`, four investigations (8A ISA, 8B encodings, 8C cycle model, external evidence and 8D) and a skeptic pass. Where the skeptic overruled an investigator, this review follows the skeptic and says so.
> Labels: **[M]** measured on this card (file cited), **[S]** cited spec or source, or mathematics checked on the host, **[E]** estimate, **[U]** unknown. Intel manual references are to 327364-001, by page only.

## 1. Verdict

1. **Packed arithmetic will not speed up batch-1 decode.** It does not reduce bytes. In a fair layout it only ties the native integer kernel (0.95-1.05x) [E].
2. **The decode levers are elsewhere:** cutting scalar and control overhead, and a row-interleaved weight repack. Expected 1.2-1.4x over a row-major int32 kernel. Nothing has been measured [E].
3. **One packed encoding is valid and worth testing: the centered reversed pair-dot.** It does 32 exact MACs per `vpmadd231d`, which covers one 32-weight block [S, exhaustive]. It can only pay in prefill or batched work, at about 1.6x at best [E].
4. **One unmeasured fact decides the integer route: does `vpmadd231d`/`vpmulld` sustain 1 per cycle per core?** If it runs at half rate, FP32 or fp16 with up-conversion wins, and packing only reaches parity [U]. The test is about 20 minutes of `knc-char`.
5. **Blackwell parity is plausible only for compute-bound GEMM and prefill**, reading the cap as 1 T MAC/s. Decode stays 3-14x behind because of bandwidth [E from M].

## 2. What holds and what does not (handoff section 10)

| Handoff claim | Handoff status | Reviewed status | Evidence |
|---|---|---|---|
| KNC can run LLM matrix work efficiently with IMCI | established in principle | **Possible in principle, not shown.** Best decode-type kernel: 70 Gw/s, 38% of read. PR #6440 used about 3% of read. GCC-KNC has no SGEMM. | [M] knc-memory-bandwidth.md S11-09; [E] PR #6440 arithmetic; [M] matrix-layer-review.md |
| Integer vector arithmetic exists | confirmed | **Confirmed, with limits.** It shares the single U-pipe vector slot with FP. Lanes are 32-bit only. Core throughput of int multiply is unknown. | [S] p.490, p.515; R02 pp.31-34; [M] knc-characterization.md point 2; [U] |
| FP holds small-integer products exactly | confirmed | **Confirmed.** FP32 sums stay exact up to 2^24 in magnitude: 16,384 S4xS8 terms, 1,024 S8xS8 terms. The FP32 arithmetic memory operand has no `{sint8}`. | [S] 8B encode_analysis.py s.5; Table 2.4 p.30 |
| Several Q4 per wider multiply (restricted) | possible | **Confirmed, narrowly.** At most 2 useful MACs per int32 lane for Q4xQ8, at any depth. 3-4 per lane only for Q4xQ4 at K≤8. | [S] 8B search_linear.out |
| Two unsigned Q4 products from one INT32 multiply | verified | **Correct but the wrong target.** With its 8-bit masks it cannot accumulate even 2 steps. Best spacing gives K=4. Extraction takes about 3 ops. | [S] 8B section 1 (65,536 inputs, 0 failures; K=1) |
| 8 Q4 stored per 32 bits | confirmed | **Confirmed as storage only.** There is no 4-bit up-conversion. Unpacking costs 2 issues per 32 nibbles. | [S] p.29, Tables 2.4-2.5 pp.30-31 |
| One FP32 instruction multiplying 8 arbitrary Q4 pairs | not supported | **Impossible**, in any 32-bit result with any extraction, by counting (90^8 > 2^32). Dense 64-bit packing also collides. | [S] 8B section 6 |
| New assembly abstractions feasible | feasible | **Feasible as macros, intrinsics or microkernels.** They add no issue slots. Compiler patterns for `vpmulhud` and for folded `{uint8}` integer operands are unknown. | [S] ISA; [U] |
| Software cannot create physical Tensor Cores | impossible | **Agreed.** | [S] R02 p.31 |
| Packed arithmetic accelerates LLM inference | unproven | **Decode: no gain expected** (ties the layout-matched native kernel). **Prefill: up to about 1.6x fewer issues**, only if `vpmadd231d` is full rate. | [E]; [U] |
| Approaching a capped Blackwell on suitable matrix work | plausible under strict conditions | **Holds only for compute-bound FP32/fp16 GEMM and prefill**, under the 1 T MAC/s reading. Fails for GEMV and decode. Nothing measured. | [E from M]; section 6 |
| Equal FP32 peak means equal tokens/s | false | **Agreed.** Uncapped bandwidth is about 43x apart. | [S] B200 about 8 TB/s; [M] 185 GB/s read |
| (Implicit) packing uses otherwise idle hardware | (premise) | **False as stated.** There is no second vector port and no separate integer SIMD unit. Packing only uses unused bits inside the 32-bit multiplier. | [M] knc-characterization.md points 1-2; [S] R02 pp.31-34 |
| (Section 3) 352 GB/s | stated | **Measured read is 183.5-189 GB/s**, about 53% of the stated figure. | [M] knc-memory-bandwidth.md |

## 3. ISA facts that decide it

- **One vector issue per core-cycle, from the U-pipe only.** A single thread issues every other cycle, so at least 2 threads per core are needed. [M] knc-characterization.md point 1: 2.08 ticks at 1 thread, 1.05 per core at 4 threads.
- **Integer and FP32 arithmetic share one pipeline and one slot.** Two vector ops do not pair (4.09 ticks against 2.08 with a scalar op) [M]. The V-pipe runs no vector arithmetic [S R02 p.34]. Scalar `imul` takes about 9 ticks per op even with 8 chains [M s12-21-phase1.md].
- **`vpmadd231d` (p.490):** 16 int32 multiply-adds, keeping the low 32 bits. One operand can be a memory operand with `{uint8}`, `{sint8}`, `{uint16}`, `{sint16}`, `{1to16}` or `{4to16}` [S Table 2.5 p.31]. A folded memory operand cannot convert and broadcast at once [S p.29].
- **The FP32 arithmetic memory operand has no `{sint8}`** [S Table 2.4 p.30]. Plain loads do have it [S Table 2.9 p.33].
- **Missing features:** no 4-bit conversion, no byte or word lanes, no byte shuffle, no dot-product instruction, no horizontal add, no 64-bit integer multiply [S pp.29-33, Appendix D p.693].
- **High half of a multiply:** `vpmulhd` (p.509) or `vpmulhud` (p.512) gives it. A full 32x32→64 product therefore costs 2 issues.
- **`vpermd`:** the index must be in a register, and only its low 4 bits are used [S p.480]. It takes no conversion or broadcast [S Table 4.2 p.61]. Latency 6.04 [M].
- **`vpmadd233d`:** accepts a full-vector or `{4to16}` operand, not `{1to16}`, and no conversion [S pp.493-494]. *The skeptic corrects 8A's "broadcast only" here.*
- **Alignment:** a narrow memory operand must be aligned to the bytes it reads, or it faults [S p.29, p.32].
  - Q4_K `qs` is 16-byte aligned (144-byte stride).
  - Q4_0, Q8_0 and Q8_K `qs` are not aligned [E: ggml sizes recalled, not checked locally].
- **Measured on the card** (lat / rt at 1 thread / rt per core at 4 threads, in ticks):

  | Instruction | lat | rt, 1 thread | rt per core, 4 threads |
  |---|---|---|---|
  | vpaddd, vpxord, vfmadd | about 4.0 | 2.07-2.08 | 1.05 |
  | vpermd | 6.04 | 2.08 | 1.05 |
  | vpmulld | 4.01 | 2.07 | **not measured** |
  | vpmadd231d | 4.02 | 2.07 | **not measured** |
  | vpmulld + vpaddd pair | – | 5.06 (unexplained; about 4.16 expected) | – |

  Sources: [M] knc-characterization.md; S8-07 note.
- **The 1-thread rate of 2.07 cannot reveal a half-rate unit.** x87 `mul` shows the same 2.08 at 1 thread but 4.02 at 2 threads [M]. *The skeptic overrules 8C, which labelled the 1/cycle/core `vpmadd231d` rate [M]; it is [U].*
- **The "convert_up" row measures `vmovaps {float16}`, not integer arithmetic with a `{uint8}` operand.** Its "latency 12" is a store-then-load round trip [M kernels.py lines 81-93]. So the cost of folded narrow operands in `vpandd`, `vpsrld` and `vpmadd231d` is [U]. *The skeptic overrules 8C's [M] label here.*

## 4. Encodings

### Encodings that work

| # | Encoding | Exact condition | Useful MACs per instruction | Evidence |
|---|---|---|---|---|
| E1 | **Centered reversed pair-dot, Q4 weights x Q8 activations.** Weights A = a0 + 2^16·a1; activations B = b1 + 2^16·b0, packed once per token. | Signed Q4 x S8: **K ≤ 16 accumulations**, exactly one 32-weight block. Tight: at K=17 there are 69,102 values in a 2^16 window. Raw nibbles are centered for free through the initial value (−8(1+2^16)·ΣB mod 2^32), which is lane-uniform under `{1to16}`. Extraction: asymmetric bias, then `vpsrad 16` and subtract. | 32 per `vpmadd231d`. About 26-28 per op in GEMM after overheads; about 10 per op in GEMV. | [S] 8B exhaustive.c: 2,130,837,121 cases, 0 wrong |
| E2 | **Two weight rows per lane times one broadcast activation** | Centered S4 x S8: **K ≤ 32**. Top field: `vpsrad` plus `vpsubd`. Low field: `vpandd` plus `vpsubd`. | 32 per `vpmadd231d` | [S] 8B: 4,261,608,961 cases, 0 wrong |
| E3 | **Two tokens per int32 activation**, one shared weight (prefill) | Raw w in 0..15: K ≤ 17. Centered: K ≤ 32. The scale cannot be folded into the weight (w·sc ≤ 945 does not fit a 16-bit field). | 32 per `vpmadd231d`; about 0.6 ops per 16 MACs | [S] 8C check_encodings.py; *the skeptic corrects 8C's K=17 to 32* |
| E4 | **Q4 x Q4 pair-dot** (only if activations are 4-bit, which llama.cpp's are not) | U4: K ≤ 145. S4: K ≤ 273. 3 fields: K ≤ 8. 4 fields: K ≤ 2. | 32 (48-64 at very small K) | [S] 8B |
| N1 | **Native baseline: `vpmadd231d` with a folded `{uint8}`/`{sint8}` operand** | Exact while the int32 sum stays in range (about 2.1e6 S4xS8 terms) | 16 | [S] p.490 |
| N2 | **Native baseline: `vfmadd231ps` with a `{float16}`/`{uint8}`/`{sint16}` operand** | Exact while the sum stays ≤ 2^24 | 16 | [S] Table 2.4 |

**Conditions every packed encoding needs** [S]+[E]:

- **Build the packed weight from bytes in 2 ops:** `vpmulld [b]{uint8}, 4097`, then `vpandd 0x000F000F`. This pairs the two nibbles of one byte.
  - Q4_0 is fine: byte j holds weights j and j+16 of the same block.
  - **Native Q4_K is not.** Byte l holds weight l (sub-block 2i) and weight l+32 (sub-block 2i+1), which have different scales. The dot field then mixes two scales and cannot be recovered. A repack must put same-sub-block pairs in each byte. *The skeptic overrules 8C, which applied (c), (d) and T′ to native Q4_K.*
- **Extraction must use the asymmetric bias.** The symmetric form `(P+2^15)>>16` fails at K=16 when an activation can be −128 [S critic_check.py]. Alternatively, keep activations in [−127, 127], as Q8_0 already does.
- **Apply sub-block scales after extraction.** Scaling the packed accumulator also scales the garbage field.

### Encodings that do not work

- **The handoff's 9/18-bit construction (section 4C).** It cannot accumulate. One `vpmulld` gives 32 products but needs about 3 extraction ops and 2 adds: about 5 MACs per op against 16 native [E].
- **Independent Q4 x Q8 pairs in 32 bits:** K=0 at every offset [S search].
- **3 or 4 independent products per lane:**
  - 32-bit result: K=0 [S search].
  - 64-bit result (`vpmulld` + `vpmulhud`): only 3 unsigned products work, at K ≤ 2, for 2 multiplies plus extraction. That is below native [S].
- **8 per lane:** impossible [S, counting].
- **Packing into FP32.** There is no modular wrap, so the garbage term is the most significant. S4xS4 reaches K ≤ 7 and Q4xQ8 nothing [S]. FP64 pairs only match native [E].
- **SAMD-style SWAR in GPRs:** at most 128 bits per cycle against 512 for the VPU, and lane-wise multiply costs O(b) [S arXiv 1809.10572; E].
- **Q5 and Q6:** they need 2 or 4 extractions per block; S8xS8 allows K=1 [S].
- **A VPERMD 16-entry codebook (IQ4_NL style):** about 6 ops per 32 weights. Affordable, but no gain [E].

## 5. Cycle model

**Unit:** vector issues per 32 weights on one core, at batch 1. Ideal issue is 1 per cycle per core. The baseline is (a): the row-major widened-INT32 kernel. **Every figure below is a model; none was run on the card.**

**Decode, Q4_K x Q8_K on 60 cores** (memory roof 185 GB/s ÷ 0.5625 B/w ≈ **329 Gw/s**; 0.226 c/w per core) [M]+[E]:

| Candidate | Ops per 32 w | Ideal c/w | Ideal Gw/s (capped by roof) | Fit-based Gw/s ⚠ | vs (a) |
|---|---|---|---|---|---|
| (a) row-major `vpmadd231d` + folded unpack | 5.5-7.5 | 0.17-0.23 | 303-329 | 161-210 | 1.0 |
| (b) row-major FP32 FMA + convert | 6.5-8.5 | 0.20-0.27 | 268-329 | 150-191 | 0.8-1.0 |
| (c)/(d) row-major packed | 6.5-9 | 0.20-0.28 | 254-329 | — | ≤ 1.0; **wrong on native Q4_K** |
| **(a-T′) row-interleaved native** (16 lanes = 16 rows, `{1to16}` activation, nibble cancellation a′ = a(k+1) − 16·a(k)) | 3.45-3.7 | 0.11 | 329 (roof) | 222-262 | **1.07-1.6, likely 1.2-1.4** |
| (b-T) row-interleaved FP32 | 4.4-4.7 | 0.14 | 329 | — | about 1.15-1.3 |
| (c-T)/(d-T) row-interleaved packed | 3.5-3.8 | 0.11-0.12 | 329 | 222-262 | **0.95-1.05 vs (a-T′)** |
| (e) VPERMD lookup | 6-7 | 0.19-0.22 | 329 | 167-188 | ≤ 1.0 |

The model rests on three readings of the evidence:

- ⚠ **The fit-based column uses 8C's 3-point fit:** cycles per line ≈ 14.4 + 1.1 × instructions per line, from S11-09.
  - *The skeptic overrules 8C's confidence.* The fit mixes 120 and 240 threads and two shapes, has no PMU data, and is extrapolated 2-5x beyond its points.
  - Treat that column as a direction only.
  - With today's control overhead (34 scalar instructions per line), every scheme falls to 110-135 Gw/s [E].
- **Why decode is not memory-bound today.** The measured int8 GEMV runs at 1.06 c/w, against an issue floor of 0.40 and a memory floor of 0.40 c/w [M].
  - It issues 135 scalar against 56 vector instructions per 256 weights.
  - Its "int8" path is actually FP32 FMA with `{sint8}` load conversion.
  - The cause is core-side: stalls, control code or delivery. It is not yet isolated [U].
- **If `vpmadd231d` is half rate** [U], each integer MAC costs 2 issue slots [E]:
  - (a-T′) rises to about 5.5 ops per 32 weights; (c-T) to about 4.5-4.8.
  - (b-T) at 4.4-4.7 then ties or wins.

**Prefill (GEMM; weights unpacked once per tile)** [E]:

| Candidate | Ops per 16 MACs | Ideal ceiling (60 cores) | Expected | vs fp16-tile baseline |
|---|---|---|---|---|
| fp16 tile + `vfmadd231ps {float16}` *(baseline added by the skeptic)* | about 1.0 | 1.143 T MAC/s measured FMA rate [M C12] | 0.7-1.0 T MAC/s | 1.0 |
| (a) int32 tile, scale folded | 1.01-1.04 | 1.15-1.19 T | 0.7-1.0 T | about 1.0 |
| E1 pair-dot tile | about 0.6 | about 1.6-1.7 T *(the skeptic overrules 8D's 2.4 T)* | 1.1-1.4 T if full rate | **1.2-1.5 if full rate; 0.8-1.0 if half rate** |
| E3 two tokens per activation | about 0.6 | about 1.7 T | similar to E1 | similar |

- Packed accumulators double register use, and the efficiency of packed tiles is [U].
- Batched decode at B ≥ 3-4 becomes arithmetic-bound in (a-T). Packing tokens there brings it back toward the read roof [E].

## 6. Blackwell comparison

**Counting convention:**

- A useful op is one multiply or one add of the reference product: 2·M·N·K ops [S NVIDIA "Math And Memory Bounds"].
- Each figure is tagged weight x activation → accumulator, for example Q4_K x Q8_K → int32 with fp32 scales.
- Unpack, dequantize, scales, zero points, packing, padding and recompute do not count.
- **So "2 T ops/s" means 1 T MAC/s.** If the handoff meant 2 T MAC/s, KNC cannot reach it at any precision: its theoretical ceiling is 1.19 T MAC/s on 60 cores [E], and 1.143 T was measured [M].
- **Only compute is capped.** B200 bandwidth (about 8 TB/s) stays about 43x KNC's measured read [S nvidia.com DGX B200]+[M].

| Phase | Capped Blackwell | KNC best case | KNC measured | Verdict |
|---|---|---|---|---|
| FP32 GEMM | 1 T MAC/s | 1.19 T; needs ≥84% of peak | none (no SGEMM) | **Plausible.** KNC DGEMM reached about 83-90% in the literature [S Heinecke IPDPS 2013] |
| Quantized GEMM | 1 T MAC/s | 0.8-1.0x natively; up to about 1.6 T with E1 if full rate | none | **Parity possible; above it only if X1 and X4 pass** |
| Quantized GEMV | 1 T MAC/s | 0.33 T (Q4_K) / 0.17 T (Q8) at the read roof | 0.07 T [M] | **No: 3-14x behind** |
| Prefill, 7B | about 138 tok/s | about 115-164 tok/s if non-GEMM ops are vectorized | none | **Closest case; unproven** |
| Decode, batch 1, 7B | about 138 tok/s (compute-capped) | **42-46 tok/s** at the read roof (*skeptic reconciliation of 42 vs 47-51*) | 9.7 tok/s GEMV-only [E from M]; 1.2 tok/s end-to-end in PR #6440 | **No. The gap is bandwidth** |
| Batched decode, aggregate | about 138 tok/s | approaches the cap at B ≥ 4 | none | **Aggregate only.** KV reads do not batch; 16 GB limits batch x context |

## 7. Overlooked alternatives

1. **Cut control overhead before any encoding** [E from M]. S11-09 spends 135 scalar instructions per 256 weights against 56 vector. A scalar op is free only when it pairs with a vector op.
2. **Row-interleaved repack (a-T′)** [E].
   - It removes the x87 horizontal reductions.
   - It keeps each row's sum in k order, so the FP path needs no reassociation.
   - It gives one stream per 16-row tile, which simplifies prefetch.
   - llama.cpp's CPU repack formats are a precedent [S].
3. **Lane-aligned Q4_K metadata in the repack.** Store scales and mins as bytes, so applying a scale is one `{uint8}` multiply-add with no scalar 6-bit unpack. Cost: about +2.8% bytes [E].
4. **fp16 tile with `vfmadd231ps {float16}` as the prefill baseline.** Same issue count as SGEMM, half the L2 footprint. Packed integer must beat this, not native int32 [S]+[M].
5. **Fewer bytes per weight is the only way to raise the decode roof once a kernel reaches it.** Lower-bpw formats and batching or speculative decoding raise ops per byte. Encodings do not [E].
6. **Amdahl first.** Non-GEMM ops in x87 code, activation quantization and threadpool sync at 244 threads may dominate llama.cpp on KNC. PR #6440's 1.2 tok/s used about 3% of read bandwidth [E].
7. **Bandwidth work already planned (S15-29 delivery curve)** decides whether a kernel at 60-80% of the roof can reach it at all [S s15-29-delivery-curve.md].

## 8. Ranked experiments before any GCC backend work

Experiment 0 costs no card time and is done: the host correctness proofs are in `.work/_shared/lowprec-review/{encode,8c-cycle-model,critic}/`. Card times are [E].

| Rank | Experiment | What it measures | Go / kill rule | Card time | Builds on |
|---|---|---|---|---|---|
| **X1** | Run the existing `vpmulld` and `vpmadd231d` rows at 2 and 4 threads. Add `vpmulhud`, `vpsrld`, `vpsrad` and `vpandd` in register form and with `{uint8}`/`{sint8}`/`{1to16}` memory operands. Add an interleaved `vfmadd231ps` + `vpmadd231d` stream. | Core issue rate of integer multiply; cost of folded narrow operands; whether integer and FP share the slot | **Go integer** if `vpmadd231d` is ≤ 1.15 ticks per core at 4 threads. **Kill integer packing** if it is ≥ 1.8 (half rate): switch to FP32/fp16 with up-conversion. If folded forms cost > 1.3x the register form, redo all op counts. | about 15-20 min, 1 core | `tests/bench/knc-char/kernels.py` (lines 34-35), `driver.c`; feed the rows into knc-twin |
| **X2** | Single-core, L1-resident microkernels: (a), (a-T′), (b-T) and (c-T), at 2 and 4 threads. Use the centered asymmetric bias and a correct same-sub-block repack. Check bit-exact results against a scalar reference on full-range data, including −128. | c/w in L1; correctness | **Kill the layout** if (a-T′) costs > 0.2 c/w. **Go** if (a-T′) is ≥ 1.2x over (a). **Keep packing for decode** only if (c-T) is ≥ 1.15x over (a-T′) (not expected). | about 30 min | knc-char harness; pre-rank schedules with knc-twin `schedule`/`bounds` before the card |
| **X3** | Q4 variant of the S11-09 GEMV on 60 cores, streaming: X2's winner, lane-aligned metadata, read control alongside | Gw/s against the 329 roof | **Go** at ≥ 165 Gw/s (≥ 50% of the roof). **Kill** at ≤ 105 Gw/s (worse bytes/s than today's int8 kernel): fix control code first. | about 30-60 min | `tests/bench/membw` (`--workload gemv`, add a q4 format) |
| **X4** *(only if X1 says go)* | Prefill tile, 16 rows x T tokens: fp16-tile FMA vs E1 pair-dot vs E3 two-token, L1/L2-resident, then 60 cores | MACs per cycle per core; register pressure | **Go** if packed is ≥ 1.3x the fp16 tile at 4 threads. **Kill** if < 1.15x. Blackwell parity also needs the fp16 tile at ≥ 84% of peak. | about 60 min | knc-char `c12.c` (FMA rate); knc-twin `schedule` |
| **X5** | Operator profile of llama.cpp (PR #6440 branch) decode on the card | Dot-product share of decode time (Amdahl ceiling) | If the dot is ≥ 60% of time, kernel work pays. If < 40%, port non-GEMM ops first. | 1-2 h plus a llama.cpp build with gcc-knc | none yet; timers (no PMU path) |

GCC patterns (intrinsics, md patterns for `vpmulhud` and folded `{uint8}` integer operands) come only after X2 or X4 shows a repeatable gain.

## 9. Open unknowns

- **Core throughput of `vpmulld`, `vpmadd231d` and `vpmulhud` at 2 and 4 threads** [U]. This decides the integer route. The SP-lane multiplier width is not in the manual [U].
- **Throughput of folded `{uint8}`/`{sint8}`/`{1to16}` operands in integer arithmetic**, and the L1 read rate per op (0.57-0.95 reads per op) [U].
- **Isolated latency of a converting load** [U]. The only measured latency row is a store-then-load round trip.
- **The `vpmulld`+`vpaddd` pair throughput of 5.06 against about 4.16 expected** [U].
- **What binds today's GEMV:** in-order load stalls, instruction count, or delivery. There is no PMU data [U]; S15-29 may narrow it.
- **Whether Q8_K produces −128** [U, recalled]. ggml block sizes and layouts were recalled, not checked against a local copy [E].
- **Register pressure and efficiency of packed prefill tiles** [U].
- **GCC-KNC support for `vpmulhud` and folded narrow integer operands** [U].
- **PR #6440's baseline conditions and where its time goes** [U]. Its test uses `rand() && 0xFF` and has no Q5_K reference, so its correctness on real data is unverified [S]. PR #30470 appears to come from the owner's own account, so it is not independent evidence [S].
