# Critical-Path Acceleration (CPA): consultant moonshots, owner direction (2026-12-05 19:2x EST)

Owner: "I have asked consultant how to improve performance for code outside of hot loops and cause slowdown due to
amdahl's law ... Please ask the subagent to investigate and write prototype to fast validate any measures that bring
good amount of performance boost."

This is the lead's condensed record of the consultant memo. These are research directions, not measured gains.

**Naming.** The S16-253 scanner is enumerative FSM parallelization with dynamic path merging (ASPLOS 2021, "Scalable
FSM Parallelization via Path Fusion and Higher-Order Speculation", BoostFSM). Path fusion, a compile-time combined
state machine, is the next step. Keep "Virtual Big Core" (VBC): compiler-directed cooperative execution of sequential
programs. The new track is **CPA**: shorten the work that stays serial, rather than spread it across cores.

| # | Mechanism | Idea | Consultant's first gate |
|---|---|---|---|
| M1 | Scalar execution through IMCI (register residency) | Keep a scalar FP or integer chain resident in a vector register for a whole region, instead of using x87 or GPR; pack independent scalars into lanes (SLP / partial vectors). Price the region including transfers, not single instructions. KNC scalar `imul` is about 10 cycles and runs on FP hardware; VPU ops are about 4 cycles and pipelined. | 1.5x over the best legal scalar build on qualifying chains |
| M2 | Low-latency scalar libm | One dependent call at a time: Estrin instead of Horner, shorter range reduction. A separate library from the throughput vector libm. | 2x on selected functions (log: 84 ns or less against libm 168 ns) |
| M3 | KNC superoptimization | Offline search (STOKE/Souper/egg/Unison style) for faster equivalent straight-line sequences under a KNC cost model; twin screens, card decides; emits verified reusable rules. | 1.25x on selected straight-line kernels, equivalence verified |
| M4 | Software scheduling for the in-order pipe | Latency-aware schedule and joint allocation to remove stalls. | (part of M3) |
| M5 | Algebraic recurrence reconstruction (VBC v3) | `x = a*x + b[i]` as a chunk function F(x)=Ax+B; composition is associative, so a parallel tree is exact for modular integer arithmetic (Kogge-Stone 1973; PACT 2018 function reconstruction). Checksums, rolling hashes, RNGs, integer filters. FP generally not reassociable. | 4x on a substantial dependent recurrence, multi-core |
| M6 | Control flow and data reconstruction | SWAR/broadword, if-conversion, interpreter superinstructions (up to 4.55x in Java/Forth studies); Pison-style parallel JSON structural index (4.6x in its paper, different semantics); pool allocation, structure splitting, field reorder and pointer compression for pointer chasing. | screen only |
| Gate | Serial-heavy held-out panel | | 1.25x geomean |

**Consultant caveats (keep):**
- S16-56 lesson: masked or vector forms must win after packing, extraction, masking and spills.
- Changing x87 to FP64 vector arithmetic is not generally bit-equivalent. It must be legal under the selected precision and exception policy: ADR-0003 (GNU mode vs ISO `-std=c99`, which pins x87) and ADR-0021.
- An irreducible chain already at minimum hardware latency cannot be accelerated.
- The card is the final authority; the twin screens.

**Project facts the memo did not have:**
- S16-250 already passed an IMCI 8-lane double log at 13.1 ns/element and at most 0.993 ULP. That is throughput; one-call latency is unmeasured.
- S16-273's census: integer ALU is 25.8% of serial samples, x87 25.7%, integer memory 19.1%, libraries 15.3%, vector 8.1%. x87 latency stall is 7.9% of serial time.

## Round 2 (owner, 2026-12-05 20:4x EST): "eliminate scalar execution, not make it faster"

Owner: "please analyze it and do the same prototyping to screen useful ones." Consultant's reading of S16-273/276/278:
M1 and M2 deprioritized; M3 untested but not a priority. New direction, with claims as the consultant gave them:

| # | Mechanism | Idea |
|---|---|---|
| P1 | Packed-integer IMCI (SWAR in 32-bit lanes) | Four bytes per dword lane, 64 bytes per zmm, using only 32-bit add/and/or/xor; e.g. byte-equality `~(((x&0x7f7f7f7f)+0x7f7f7f7f)\|x\|0x7f7f7f7f)&0x80808080` (consultant checked 296,608 cases on the host; arithmetic only). Parabix-style bit streams as the reference. |
| P2 | SIMD-assisted serial execution | Classify a 64-byte block with IMCI into a "needs scalar" mask; process ordinary runs in bulk where provably equivalent; run state-changing bytes serially in order. Reference: VecRC (PACT 2022, 1.20x geomean over GCC on Skylake, consultant's figure). |
| P3 | Independent integer chains in one zmm | XXH32's four accumulators (B1) as lanes: vpmulld, add, rotate = shift+or. Useful work in parallel, unlike M1. |
| P4 | Early-exit loops and string/memory idioms | First-mismatch, find-byte, length, compare loops with IMCI compare masks (LLVM has a first-mismatch loop idiom). |
| Gate | Coverage first (Amdahl): 1.10x needs 18.2% at 2x regional / 12.1% at 4x; 1.25x needs 40% / 26.7%. Reject a mechanism that cannot reach that on several unrelated programs. Single core, unchanged source, exact results, before VBC/autopar. |

Lead notes: P4 overlaps S16-273's surviving L2 (`countm` word compare: N2-cpp 1.26x, N2-fortran 1.25x alone); S16-276 already priced a 64-bit SWAR token scan on B10 at about 1.15x (short tokens) and B5's block classification is S16-253's scan. KNC has no pmovmskb: a packed match becomes a per-dword k-mask (vpcmpd), then bsf inside the dword. Wide loads must stay inside the object or inside the page (an aligned 64-byte load never crosses a page). Taken as S16-279.

## Round 3 (owner, 2026-12-05 22:0x EST): "consultant pointing out more things. Please review and test accordingly"

The consultant has read our results. His view: KNC pays off when work is reorganized to fill IMCI lanes, to remove expensive scalar instructions, or to overlap independent memory accesses. It does not pay off when the goal is a faster single dependent operation. He separates P1/P2, which failed on coverage and were not disproved, from failed techniques. He wants one core, unchanged source and exact output to stay binding. His ranking and our disposition:

| # | Mechanism | Consultant's claim | Lead check | Ticket |
|---|---|---|---|---|
| 1 | Native IMCI multiword integer | 64-bit add = `vpaddsetcd` + `vpadcd`; truncated 64-bit multiply = `vpmulld`, `vpmulhud`, 2x `vpmadd231d`; rotate via shift + `vpmadd231d`; no redundant radix for add/rotate/xor mixes (threefry, SipHash). Batch hash calls from the calling loop. | Valid and new. Our H4 arm builds each add64 from 5 ops with `vpcmpud`/`vpblendmd`/`vpsubd`, synthesizes the high multiply (`s279_sqhi`), and GCC-KNC did not select carry instructions for the idiom. The multiply identity is right mod 2^64. The rotate's OR-as-add holds because the parts are disjoint. | S16-280 |
| 2 | Call-site specialization of short memory/string ops | Specialize by use (== 0, < 0, full value) and length class; reuse scans across calls (strlen then memcpy); no general page-safe overreads. glibc's strlen benchmark distribution has 70.6% of calls at 0-16 bytes. | Matches S16-279 R2 and B7 (first-byte exit must stay scalar). The no-overread rule is already ours. GCC already expands `memcmp(...) == 0` for small constant n; check the variable-n and ordered cases. | Folded into S16-279's R2 follow-up |
| 3 | Software-pipelined indirect prefetch | Ainsworth and Jones (TOCS 2019) report 2.7x average on a Xeon Phi 3120P, single thread. Staggered: prefetch `&a[i+2d]` and `*a[i+d]`, because the `a[i+d]` load itself can stall an in-order core. | Directly relevant: S16-272's pointee-only pass gave C1 1.013x serially against 1.077x by hand. | S16-281 |
| 4 | x87 schedule plus stack arrangement | Ceiling from the 7.9% stall time is 1.020x-1.086x. Small experiment only. Try moving integer work into x87 gaps first. | Arithmetic checks out. The ceiling is below the 1.10x gate, so first backlogged. Owner, 23:1x EST: take it out of the backlog, since it is what fallback code gets when every other trick fails, and find the best schedule from our own measurements, not the consultant's. The earlier output change under scheduler flags is legal x87 spill rounding under GNU mode, not a scheduling defect. | S16-283 |
| 5 | Composable non-linear recurrences | Max-plus F = max(x+A, B) composes to (A1+A2, max(B1+A2, B2)). Mask-xor F = (x&M)^C composes to (M1&M2, (C1&M2)^C2). Speculative block-entry prediction is low priority. | Both compositions check algebraically. Census first. | S16-282 |
| 6 | Independent preparation around ordered updates | Batch hashing, key preparation and candidate evaluation into lanes; commit table/encoder updates in the original order (outer-loop and whole-function vectorization, loop distribution). His preferred moonshot. | Different from P2. Close to S16-269's "parallel-producer pipeline" form. Census first. | S16-282 |
| Gate | Admission | S = 1/(1 - d f (1-1/r)) with realization d = 0.6 on modelled savings only: 1.10x needs f >= 30.3% at 2x, 20.2% at 4x. | Arithmetic checks out. Adopted for S16-280/281/282. | |

## Round 4 (owner, 2026-12-05 23:2x EST): one last moonshot

Owner: the consultant reasons without our hardware evidence, so this is the last round: "one last moonshot that can push the scale-up performance or unoptimized performance significantly increased ... please investigate."

**Bet: interprocedural loop fusion with array contraction.** When a stage writes a buffer that the next stage immediately rereads, pass each value directly, or keep only the rows or planes still needed. For three stages over 32-bit data this cuts logical traffic from 24 to 8 bytes per element with the same arithmetic. It applies to scalar, vectorized and already-parallel code (tile through several stages per worker). Claim: 1.5x on individual matched programs, not on the corpus. Host-only correctness checks: stb_image_write PNG filter selection scored in one pass (4,608 rows, ties included, all matched), and heat-3d two sweeps fused plane by plane with a one-plane delay (220 cases byte-identical, x87 and SSE). No KNC timing. Literature: Szustak et al. (3120A/7120P) +5-10% from fusion alone; Song et al. 1.40x average over 20 programs; Intel production compiler 1.12x geomean on SPECfp2000. He notes his own gate makes 1.5x need f >= 74% at a modelled 4x, and is unreachable at 2x.

Lead notes: N2-cpp spends 4.87 + 3.99 s in `stbiw__encode_png_line` / `stbi_write_png_to_mem` (S16-273), separate from the zlib loop; N2/N7 are one pattern. Unlike prefetch, this removes accesses rather than moving them. Census all 61 gate pairs, not S16-273's 48. Taken as S16-284 (census, two card prototypes, GCC probes; no compiler code).
