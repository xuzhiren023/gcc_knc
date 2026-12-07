# GCC-KNC independent architecture and optimization gap audit

Date: 2026-11-27. Reviewer: independent outside audit (read-only). Scope was cut short by the owner
mid-audit: focus on the compiler itself (GCC fork source, machine description, passes, generated code,
general-purpose benchmark evidence); LLM/inference and runtime-only topics are shortened; unfinished
checks are listed in section 10.

## 0. What was examined, and how to read the claims

- GCC fork `.work/_shared/gcc`, branch `knc` at `7fabe5e308c`, against the GCC 16.2.0 release commit
  `78d4ac73dd3` (there is no `releases/gcc-16.2.0` tag in this clone): 119 files, +21,408 / -344 lines.
  Largest KNC pieces: `gcc/config/i386/i386-knc.cc` (3,323 lines), `imci.md` (2,638), `knc.md` (102),
  `tree-ssa-loop-prefetch.cc` (+1,505), `gimple-loop-colwalk.cc` (506), `tree-parloops.cc` (+478),
  `sse.md` (478 changed), libgomp `config/linux/knc/`.
- Installed compiler `.work/_shared/gcc-knc-16.2.0` (cc1 dated 2026-11-23 23:18, so it is about two
  merges behind the head: it lacks S15-122 and the S15-117 column-walk pass). Eight C probes were
  compiled with `-S` only; nothing was run, the card was not touched, no held-out program was compiled
  or opened, and nothing outside `.work/_shared/fable-audit/` was written.
- Project notes read directly: `CURRENT_STATE.md` (part), `STATUS.md` (board), `docs/research/knc-machine.yaml`,
  `s14-06-branch-cost-model.md`, `s9-20-sched.md`, `s15-26-schedulers.md`, `s14-44-lane0-scalar.md`,
  `s12-06-scalar-fp.md`, `s15-57-breadth.md`, `s15-63-whole-programs.md`, `knc-costs.md` (tune flags),
  `codex-ideas-status-2026-11-23.md` (idea list), `external-review-2026-11-27-round5.md` (head).
- Three helper agents did the web research; their notes are in `fable-audit/research/web-*.md`, each fact
  tagged by whether the source was opened.

Claim labels used below:

- **VERIFIED**: I ran the command or read the cited source line or assembly in this audit.
- **VERIFIED-NOTE**: stated in the cited project note or helper web note, which I read; not reproduced.
- **HYPOTHESIS**: my inference or estimate. No timing in this audit is a measurement; every cycle figure
  I derive is a static count combined with the project's own measured rows.

---

## A. Executive assessment

### Strongest capabilities

1. **A real IMCI backend with card-qualified numerics.** Correctly rounded V8DF divide and sqrt, a vector
   math library within about 1 ULP, masked tails that never touch an unmapped page, 2,400 random
   differential runs without a mismatch (VERIFIED-NOTE: `CURRENT_STATE.md` rows S10-09, S10-02, S8-02,
   S15-61). This is the part of the project closest to M4.
2. **Measurement discipline.** Most tuning constants in `i386-knc.cc` carry a source tag (CH measured,
   E estimate, M card A/B) and the no-go decisions are written down with their evidence. I could audit the
   cost table in an hour because of this (VERIFIED: `i386-knc.cc` lines 140-250 at `knc`).
3. **Streaming-loop memory work.** Two-level software prefetch, run-time trip guards, 2 MiB pages and the
   bandwidth studies are extensive. I did not audit them in depth and add nothing on the bandwidth-bound side.
4. **Honest general-purpose accounting.** The project already reports that its 1.351x median over GCC 5.1.1
   on 315 breadth programs falls to 1.088x with one vote per suite, and that ordinary whole programs sit at
   0.993x (-O2) to 1.059x (VERIFIED-NOTE: `s15-57-breadth.md`, `s15-63-whole-programs.md`).

### Largest architectural weaknesses

1. **Cache-resident vector loops spend 1.5-2.5x more issue slots than the instruction set requires.**
   On KNC a vector instruction can only use the U pipe, one per core cycle, and one context issues every
   other cycle, so the count of U-only instructions per iteration is the run-time bound whenever data is in
   L1/L2. The compiler emits `vloadunpack` pairs for every pointer of unknown alignment (alignment peeling is
   switched off), does not fold loads into compares, max, integer multiply-add or conversions, builds
   conditional integer updates from a blend plus an arithmetic op, and tests masks through a general register
   (VERIFIED: probes p2, p6; section D). This, not instruction order, is the dominant compiler-side loss.
2. **The scalar floating-point path is x87 inside a zmm-lane-0 ABI.** Every double argument and result
   crosses memory twice. A two-operation local function compiles to 8 instructions and its call site to 10
   more, with four store-to-load bridges in series (about 12 ticks each if the project's measured store/load row applies to this bridge, which the machine file does not claim) and two
   dead x87 stores per call (VERIFIED: probe p5). The decision not to pursue scalar FP in lane 0 was closed
   on a model, with no build and no card run (VERIFIED: `s14-44-lane0-scalar.md` lines 3-8).
3. **Scalar integer code is tuned by inheritance.** `-mtune=knc` is `PROCESSOR_GENERIC` with two flags
   changed; more than twenty tune flags are recorded as unchanged with no KNC measurement; the integer cost table
   mixes units, so division by a constant becomes a 15-instruction dependent shift-add chain to avoid one
   `imul` (VERIFIED: `knc-costs.md` lines 383-410, probe p4).
4. **Capabilities are narrower than their flags suggest.** `-mknc-indirect-prefetch` is on at -O2 but did
   not fire on any of the five indirect or hashed loops I tried; the post-reload scheduler runs with a model that,
   at the default density, rounds every latency of four cycles or less to one slot; PGO works on the card but
   is in none of the scored arms I read (serial -O2, -O3, -mphinix), and the training variants S15-47 and
   S15-48 are not started; `-freorder-blocks-and-partition` is on but, without a profile, can only act on
   statically cold blocks (general GCC behaviour, not measured here).
5. **No hardware-counter attribution.** The misprediction penalty is `null` in the machine file, the pairing
   table is declared incomplete in `knc.md`, and the PMU lane (idea I108) is not ticketed. Every bottleneck
   claim rests on TSC timing plus a model (VERIFIED: `knc-machine.yaml` lines 654-665; `knc.md` header).

### Most important unexplored or under-ranked opportunities

Ranked in section F. In one line each: bundle-minimal vector code (alignment peel plus folding);
a cheaper scalar-FP call path and a real lane-0 experiment; prefetch for general indirect and hashed
accesses; narrow-integer and compress/expand vectorization through IMCI conversions and `vpackstore`;
an in-order-specific scalar integer model with counters behind it.

### Where the outside research summary does not fit KNC

- **Scheduling as "software out-of-order" is a weak lever here.** The project measured it: scheduling off
  changes the M2 kernels by under 1% at four threads per core (VERIFIED-NOTE: STATUS S9-20), and SMS,
  selective, superblock and pre-RA pressure scheduling gave nothing on NPB-CG and HPCG at one thread
  (VERIFIED-NOTE: `s15-26-schedulers.md`). First principles agree: one context gets one bundle per two
  cycles, so a 4-cycle latency is only two issue slots deep. I would not reopen this.
- **Branch elimination in scalar code is bounded low.** A random branch costs 5.6 ticks per site at one
  thread and only 1.65 core cycles at four, because siblings use the refill time (VERIFIED-NOTE:
  `s14-06-branch-cost-model.md` section 1). Without CMOV a general select costs three or more extra
  instructions, about the same. The exceptions are forms that vectorize into masks.
- **The four hardware contexts are the reorder window.** A stalled or latency-bound context costs the core
  nothing if a sibling has work. The software analogue of out-of-order execution on KNC is therefore
  supplying a second independent instruction stream on the same core, not reordering one stream.

---

## B. Optimization gap matrix

Maturity: M0 absent, M1 inherited, M2 partial, M3 KNC-specific but effectiveness not shown, M4 shown on
representative workloads, M5 near a justified bound. Table B1 gives mechanism and evidence; B2 gives the
remaining fields for the same row.

### B1. Mechanism, hardware principle, implementation, maturity, evidence

| ID | Mechanism | Hardware principle | What GCC-KNC has | M | Evidence |
|---|---|---|---|---|---|
| G1 | Masked alignment peel, aligned folded operands in the body | No unaligned vector move; a `vloadunpack` pair is 2 U slots (4.09 ticks) and 12.1 ticks dependent latency | Static alignment only (64-byte data alignment, S8-14). Peel disabled (`vect-max-peeling-for-alignment=0`, S8-22); alignment versioning at -O3 only; S15-54 not started | M2 | VERIFIED: `evidence/params-O2.txt`; `i386-knc.cc` `ix86_knc_vectorizer_params`; probe p2 `ddot` (4 loadunpack per FMA) vs p6 `ddot_al`; `knc-characterization.md` lines 151,157 |
| G2 | Operand folding and compound IMCI forms | Each unfused vector instruction is a U slot; mask ops and JKZ/JKNZ can take the V pipe (VERIFIED-NOTE: Rahman Table 3-1 via web note line 104) | FP add/sub/mul/FMA fold memory and broadcasts (S8-06). Compare, max, `vpmadd231d`, conversions not folded; integer conditional ops via `vpblendmd`+op; mask tests via `kmov`+`testw`+`je`; 0 `define_peephole2` in `imci.md` | M2 | VERIFIED: probe p6 (`count_al`, `relu_al`, `dot8_al`, `f2d`, `cadd_al`); `evidence/imci.md.snapshot` counts |
| G3 | Lean prefetch emission | A prefetch pairs but still needs a slot: bundles >= (U+S)/2 | Two-level prefetch with trip guard. Emits L1 and L2 hints for the same address in some loops, one pair per iteration in 2x-unrolled scalar loops (4 pairs per line), plain (not exclusive) hints for stores | M3 | VERIFIED: probe p6 `f2d`, p2 `dsum`, p6 `triad_al` |
| G4 | Scalar FP path and FP call boundary | No register move between x87/GPR and zmm; one measured store/load pair is 12.1 ticks (an estimate for this bridge); x87 compare chain 7.1-13.1 ticks; no FCOMI | `-mfpmath=387`; arguments and results in zmm lane 0, bridged through the stack; dead `fstl` stores; lane-0 scalar closed on a model | M1 | VERIFIED: probe p5 (`sq1`, `call_chain`, `fsel`, `fmax2`), p4 (`fmix`, `f2i`, `cmp3`); `s14-44-lane0-scalar.md` |
| G5 | Integer cost units, constant division, tune flags | Dependent scalar op 2.08 ticks at one thread; `imul` about 9.07 ticks | `mult` cost 10 against `add` 1; divide by 7 is 15 instructions, modulo 10 is 17; generic tune flags unmeasured | M2 | VERIFIED: `i386-knc.cc` `knc_processor_costs`; probe p4; `knc-costs.md` 383-410 |
| G6 | Scalar if-conversion without CMOV | Random branch 5.6 ticks/site at 1 thread | Constant selects, `adc`/`sbb` increments, unsigned saturating subtract convert; general select, min, max stay branches | M1 | VERIFIED: probes p1, p5 |
| G7 | PGO, code layout, instruction footprint | 32 KiB L1I, 4 KiB-only instruction TLB, no decoded cache | PGO works (S11-17) but unused in scored arms; no sample profile (no perf on the card); `-falign-functions=64`; -O2 uses -O3 inline limits; `-funroll-loops` at -O2 | M2 / M1 | VERIFIED: `evidence/opt-O2.txt`, `target-O2.txt`; VERIFIED-NOTE: `knc-optimization-gaps.md:67`, `codex-ideas-status` I18/I19 |
| G8 | Instruction scheduling (post-RA DFA, pre-RA, SMS, superblock) | One bundle per two cycles per context | `knc.md` 3-unit automaton; `ix86_adjust_cost` divides latency by max(2, threads per core); sched1 off; SMS cannot run (no doloop pattern; patch unmerged) | M3 | VERIFIED: `knc.md`; `x86-tune-sched.cc` diff; `evidence/opt-O2.txt`; VERIFIED-NOTE: S9-20, S15-26 |
| G9 | Reduction chains | 4-cycle vector latency over a 2-cycle issue interval needs 2 chains | 1 accumulator at the default density 4, 2 below it; scalar reassociation width 1 | M3 | VERIFIED: probe p2 `ddot` at `--param=knc-threads-per-core=1` uses zmm0 and zmm1 |
| G10 | Prefetch for indirect and hashed accesses | Memory load 357 ticks idle; prefetch does not block the context | CSR-nest forms with sampled span (S12-30, 1.10-1.11x on CG-A). Lone indirect loops and hash probes: nothing issued | M3 CSR, M0 general | VERIFIED: probes p3, p7 and `p7_ind.O2.aprefetch`; `i386-knc.cc` 1652-1700 |
| G11 | Interleaving independent lookups or traversals | A demand miss blocks only its context; prefetch plus switch overlaps misses | None in the compiler (S16-22 drafted as a library item) | M0 | VERIFIED: probe p3 (`multi_walk`, `tree_find`); STATUS S16-22 |
| G12 | Narrow-integer (8/16-bit) vectorization | IMCI has 32-bit lanes only but converts on load and store | Aligned narrow loads at -O3; nothing at -O2; no saturating, abs, average or widening-multiply vector optabs | M2 | VERIFIED: probe p6 `dot8_al`, p7 `slide` (not vectorized at -O3); VERIFIED-NOTE: `CURRENT_STATE.md` S15-67 |
| G13 | Compress and expand idioms | Masked `vpackstore` appends selected lanes; `vloadunpack` expands | None; the loop vectorizer rejects the idiom | M0 | VERIFIED: probe p8 ("unsupported use in stmt"); no compress internal function or optab in `internal-fn.def`, `optabs.def` or `tree-vect-loop.cc` |
| G14 | Loop specialization at -O2 (unswitch, IPA-CP clones) | A hoisted test can turn an x87 loop into IMCI | -O3 only; S14-52 is a draft | M1 | VERIFIED: `evidence/opt-O2-vs-O3.diff`; STATUS S14-52 |
| G15 | Loop-nest transforms | Locality | Column-walk pass at -O3 (S15-117); Graphite measured no-go; interchange and unroll-and-jam -O3 only | M3 | VERIFIED: `i386-knc.cc` 1325-1327, `passes.def`; VERIFIED-NOTE: S15-92, S15-97, S15-15 |
| G16 | Automatic parallelization; same-core sibling teams | One context can use at most half the core | Parloops with run-time overlap guard and indirect reads (S15-93, S15-96). No same-core pair team | M3 / M0 | VERIFIED-NOTE: STATUS S15-93, S15-96, ideas I66, I71 |
| G17 | Gather/scatter vectorization | One line per gather step: 15.1 ticks for one line, 183.6 for sixteen | Vectorizer declines scattered gathers | M3 (hardware-limited) | VERIFIED: probe p7; `knc-machine.yaml` 545-560 |
| G18 | Vector math, divide, sqrt | No vector divide or sqrt instruction | Library plus correctly rounded expanders, card-qualified | M4 | VERIFIED-NOTE: `CURRENT_STATE.md` S10-02, S10-09 |
| G19 | Counter-based attribution | PMU has mispredict, V-pipe, microcode and front-end stall events | Not used; I108 not ticketed | M0 | VERIFIED: `knc-machine.yaml` 654-665; `codex-ideas-status` line 246; web note lines 107-132 |

### B2. Constraint, workloads, headroom, difficulty, risk, layer, validation

Workload classes: H tuned HPC, S scientific C/Fortran, N naive, C abstraction-heavy C++, G generated,
B branch/call/indirection-heavy.

| ID | Constraint addressed | Workloads | Remaining headroom | Difficulty | Correctness risk | Layer | Required validation |
|---|---|---|---|---|---|---|---|
| G1 | U-slot capacity | H S N | 1.3-2.5x on cache-resident loops by static count (HYPOTHESIS); 1.32-1.45x measured for ICC at trip count 31 (VERIFIED-NOTE: Tian et al., web note line 385); zero when bandwidth-bound | Medium-high | Page safety of the aligned-down masked access; masked-off lanes set FP flags on KNC | Vectorizer + backend | Card A/B at L1, L2 and memory sizes on TSVC-2 and PolyBench; guard-page sweep as in S8-02 |
| G2 | U-slot and bundle count | H S N | 1.3-2x on the affected idioms (static) | Low-medium each | Low; FP exception behaviour of masked forms | Backend (`imci.md`, combine, peephole2) | T1 assembly scans; card micro A/B per pattern |
| G3 | Bundle count | S N | `dsum` 5 to about 3 cycles per element at 1 thread (static) | Low-medium | None | `tree-ssa-loop-prefetch.cc` | A/B at resident and streaming sizes, 1 and 4 threads |
| G4 | Dependency latency, issue slots | C N B with scalar FP | Call path 2x or more by latency sum; whole-program unknown | Dead stores low; local convention medium; lane 0 high | ABI (local functions only); x87 extended versus double results | Backend + IPA | Ray tracers Q1/Q2, n-body, Bullet, spectral-norm with exact outputs |
| G5 | Dependency latency, issue slots | B G C | About 1.4x on constant divide/modulo sequences at 1 thread (HYPOTHESIS); flags unknown | Low | None (exact) | Backend cost table | Card microbench at 1, 2, 4 threads; `-mtune-ctrl` sweep |
| G6 | Branch refill | B | At most 5.6 ticks per unpredictable site; near break-even for general select | Medium | None | `ifcvt.cc`, i386 expanders | Sort, search and heap kernels with miss counts |
| G7 | Front end, instruction TLB | B C G, large programs | Unknown; needs counters | Low (experiments) to medium | None | Driver defaults, linker ordering | Counter runs; alignment 16 vs 64 on SQLite, Bullet, tramp3d, clox |
| G8 | Latency | all | Small by measurement | n/a | n/a | n/a | Only if counters show front-end idle with ready work |
| G9 | Recurrence | H S N | Up to 2x on one-instruction reductions at density 1-2 | Low (S16-38) | FP contract unchanged | Cost table | Sum, max, norm kernels at 1 and 2 threads |
| G10 | Memory latency, outstanding requests | B S (sparse, graph, hash) | 2.7x average reported on a KNC 3120P (VERIFIED-NOTE: Ainsworth and Jones, web note lines 121-131); loop bound section D | Medium | Look-ahead index load must be clamped; extra traffic | Prefetch pass | IS, hash join, random access, BFS at 1/2/4 threads per core, 4 KiB and 2 MiB pages |
| G11 | Memory-level parallelism | B | 1.65-2.18x reported on an in-order Itanium 2 (VERIFIED-NOTE: web note) | High in a compiler | Iteration independence, side-effect order | Compiler pass or library | Tree and hash lookups over batches |
| G12 | U-slot, scalar issue | B N (compression, text, image) | 5-10x per loop (static); zlib at most 1.19x by Amdahl from 17.4% of samples | Medium | Line-touch rules for converting loads; wrap semantics | Vectorizer + backend modes | zlib, SQLite, image kernels; guard pages |
| G13 | Branch refill, scalar issue | B N S | 5-10x per filter loop (HYPOTHESIS; masked packstore cost unmeasured) | High | `vpackstore` halves touch their whole line (S3-03): needs empty-mask and high-half guards | Vectorizer or idiom pass + backend | Card micro for masked packstore; guard-page test; filter and partition kernels |
| G14 | Vector coverage | S N | Case by case; large when it unlocks IMCI | Low to try | Code size | Option defaults | Corpus A/B with text-size report |
| G15 | Cache | H S N | Done for the column-walk shape | n/a | Order-preserving by design | Pass | Transfer tests beyond PolyBench |
| G16 | Core issue capacity | N S B | At most 2x for an issue-bound serial region | Medium-high | Data races, exact reductions | Parloops + libgomp | Handoff-cost probe (I110), then pair teams on S15-83's loops |
| G17 | Hardware | sparse | None from the compiler | n/a | n/a | n/a | n/a |
| G18 | n/a | H S | Near done | n/a | n/a | n/a | n/a |
| G19 | Attribution | all | Enables ranking of G5-G8 | Low-medium | Card stability on first counter opens | Tools | Step plan already written under I108 |

---

## C. Underdeveloped optimization areas

### C1. Genuinely missing

1. **Masked alignment peel** (G1). Known as S15-54, not started. Every pointer-based vector loop pays
   two extra U slots per stream.
2. **Compress/expand vectorization** (G13). Not in any ticket or prior review that I found
   (VERIFIED: grep of `docs/research`, `work/tickets`, `docs/BACKLOG.md`; "compaction" appears only for
   the NPB-EP experiment). KNC has the operation natively; GCC has no internal function for it.
3. **Prefetch for general indirect and hashed accesses** (G10). The four loops
   `s += x[idx[i]]` (double and integer), `y[i] = x[idx[i]]`, `cnt[key[i]]++` and a hash probe got no
   indirect hint at -O2 or -O3 (VERIFIED: probes p3, p7; the aprefetch dump mentions no indirect candidate).
4. **Integer conditional vector operations and mask branches in selection** (G2). `c += a[i] < t`
   becomes compare, `vpblendmd`, `vpsubd`; a merge-masked add is one instruction. A mask-empty test becomes
   `kmov`, `testw` (with a 0x66 prefix, which the project's own tuning treats as two decode cycles), `je`;
   `jkzd` exists in `imci.md` and is one V-pipe instruction.
5. **A local calling convention for scalar FP, or scalar FP in lane 0** (G4).
6. **Branch-free min/max without CMOV** (G6). Small bound; listed for completeness.
7. **A late peephole layer.** `imci.md` has no `define_peephole2`; every fold depends on combine seeing
   the right pair.
8. **Counter-based attribution** (G19).
9. **Same-core pair teams** (G16). Identified by earlier reviews (I66, I71, S16-19), not built.

### C2. Present but ineffective, under-specialized or weakly validated

1. **Integer cost table** (G5). `imul` is priced at 10 units and a dependent add at 1. The measured
   per-thread costs are about 9.07 and 2.08 ticks at one thread, a ratio of 4.4, so the expander prefers
   10-step dependent chains that take about 21 ticks over a 9-tick multiply (HYPOTHESIS on time; VERIFIED
   on the emitted code and on both measured rows).
2. **Inherited tune flags** (G5). `read_modify`, `read_modify_write`, `use_incdec`, push/pop forms,
   `partial_reg_dependency` and others are recorded as unmeasured. `-mtune-ctrl` allows an A/B of each
   without rebuilding the compiler, and packed card mode runs thirty serial jobs at once.
3. **Indirect prefetch** (G10). Effective for CSR nests, inactive elsewhere, lone-loop threshold "unmeasured"
   in its own comment.
4. **Prefetch emission** (G3). Redundant hints cost bundles in resident loops.
5. **Post-reload scheduler model** (G8). At the default density every dependence of four core cycles or less
   becomes one slot, so only divide, gather, unpack pairs and memory-operand vectors keep a latency above
   one. Also, `knc.md` reserves `knc-u+knc-fp` for x87, which lets the automaton pair a scalar with an x87
   instruction, while the S12-31 comment in `i386-knc.cc` records the card result that an x87 instruction
   issues alone. One of the two is wrong (VERIFIED as a source inconsistency; which is right is not verified).
6. **Narrow-integer vectorization** (G12). Works only on aligned operands at -O3.
7. **PGO** (G7). Proven to work, used nowhere.
8. **Defaults chosen on kernels.** 64-byte function alignment came from A/A pairs on M2 kernels; the -O2
   inline limits came from one C++ program. Neither was checked against instruction-TLB reach on a large
   program.
9. **No-go closures resting on models or two programs.** S14-44 (lane-0 scalar: no build, no card run),
   S15-04 (x87 allocation), S15-26 (schedulers: two memory-bound programs, one thread). The scheduler
   closure is still reasonable; the scalar-FP closure is not, given section D region R4.

---

## F. Prioritized engineering roadmap

Ranking weighs expected gain, workload coverage, cost, risk and my confidence. Items already on the
board keep their ticket ids.

### F1. Existing implementations requiring correction

| # | Item | Why now | Confidence |
|---|---|---|---|
| 1 | Dead x87 stores at FP call sites. Reproducer: `evidence/probes/p5_scalar.c`, function `call_chain`; offsets 40-80(%rsp) are written by `fstl` and never read | Two wasted U-pipe stores per call in all scalar FP code | High |
| 2 | Integer cost units: express `add`, `lea`, shift and `imul` in the same per-thread unit; re-derive constant multiply, divide and modulo expansion | Wrong by a factor of about 2.3 at one thread | Medium until timed |
| 3 | Reconcile `knc.md` x87 reservation with the "x87 issues alone" rule | Any bundle-count model inherits the error | High that they disagree |
| 4 | Prefetch pass: never emit L1 and L2 hints for one address; in scalar loops hint once per line | Removes bundles in resident loops | High |
| 5 | Mask-empty guard: use `jkzd` or `kortest` instead of `kmov`+`testw`+`je` | One instruction instead of three, and no prefixed test | High |
| 6 | Relabel S14-44 and S15-04 from no-go to "not built, not measured" | Prevents the closure being cited as evidence | High |

### F2. Low-hanging opportunities

1. Fold loads into `vpcmp`, `vgmax`/`vgmin`, `vpmadd231d` (including `{sint8}` operands) and
   `vcvtps2pd`; choose the operand to fold (extends idea I07).
2. Integer `cond_add`/`cond_sub` through merge-masked `vpaddd`/`vpsubd`.
3. `-mtune-ctrl` sweep of the unmeasured flags on the ordinary-program set in packed card mode.
4. `-falign-functions` 16 against 64, and the -O2 inline limits, on SQLite, Bullet, tramp3d and clox with
   text size reported.
5. Issue-aware unroll for x87 loops (extends I08): unroll to one line per trip so that prefetch and loop
   control amortize; section D region R3.
6. Try `-funswitch-loops` and `-fipa-cp-clone` at -O2 under a size cap; S14-52 is a concrete case.
7. LTO in `-mphinix` builds (S15-45): it removes most FP call bridges by inlining.

### F3. Missing foundational compiler capabilities

1. **Masked alignment peel (S15-54).** Highest-value single item for vector loops in cache.
2. **General indirect prefetch**: any load whose address is a pure function of a value loaded at an
   induction-variable index, with a clamped look-ahead; single-exit loops without calls.
3. **Narrow-integer modes through IMCI conversions**, including unaligned converting loads and the
   saturating, absolute-difference, average and widening-multiply optabs.
4. **Compress/expand** through masked `vpackstore` and `vloadunpack`, with the line-touch guards.
5. **Scalar FP call path**: a local-function convention (result in `st(0)`, arguments in memory) for
   functions the compiler can prove local; then a bounded lane-0 experiment (section E2).
6. **Counter lane (I108) and a bundle-count scorecard (I106)**, so that later ranking is measured.

### F4. Runtime-assisted opportunities (shortened by scope)

1. Same-core pair team for issue-bound serial loops (I66, S16-19), after the handoff-cost probe (I110).
2. Helper-thread prefetch phase 2 (S15-52) only where G10 cannot express the address stream.
3. Batch lookups with group prefetch as a library first (S16-22).

### F5. Long-term and moonshot work

Section E: lane-0 scalar FP, compiler-generated group prefetch, mask-register control-flow elimination,
bundle-exact selection search.

### Dependencies and independent workstreams

| Stream | Items | Depends on | Can start now |
|---|---|---|---|
| W1 Backend selection | F1.1-F1.3, F1.5, F2.1, F2.2 | Card cost table S16-36 for final costs only | Yes |
| W2 Vectorizer | F3.1, F3.3, F3.4 | S16-36 for masked packstore and converting-load costs; F3.1 before S15-56 | Yes (F3.1) |
| W3 Prefetch pass | F1.4, F2.5, F3.2 | None | Yes |
| W4 Scalar FP and ABI | F1.1, F3.5, E2 | LTO default (F2.7) decides how much F3.5 matters | Yes |
| W5 Measurement | F3.6, F2.3, F2.4 | Card reboot window for first counter opens | Flag and alignment sweeps now |
| W6 Runtime | F4 | I110 probe | After W5's probe |

W1-W4 touch different files (`imci.md`/`i386-knc.cc`; `tree-vect-*`; `tree-ssa-loop-prefetch.cc`;
`i386.cc` ABI code), so four agents can work without overlap. All share card time.

---

## D. Mathematical performance assessment

### Model

For one context, let U be the instructions per iteration that can only use the U pipe (vector
non-store, x87) and S the pairable ones (scalar integer, mask, vector store, pack-store, prefetch).
Bundles per iteration satisfy `B >= max(U, ceil((U+S)/2))`; pairing rules can only raise B (no pair above
8 bytes, with displacement plus immediate, or when the second reads the first's result; VERIFIED-NOTE:
Rahman ch. 4 p. 56 via web note line 103 for the length and displacement rules; the independence rule is
from the S12-31 comment in `i386-knc.cc`). One context issues a bundle every two cycles, so
`T_1thread >= 2B` cycles, and with two or more busy contexts the core needs `T_core >= B` cycles per
iteration of each. A loop-carried chain adds `T >= RecMII`. Memory adds `T >= latency / lines in flight`.
These are lower bounds, not schedules. All counts come from the probe assembly; no region was timed.

| Region (probe) | Current code | Bound for the same computation | Dominant constraint | Headroom | Scheduling helps? | Algorithm change needed? |
|---|---|---|---|---|---|---|
| R1 fast-math dot product, unknown alignment (`p2` `ddot`, -O3 -ffast-math) | Per 8 doubles: U = 5 (4 `vloadunpack`, 1 FMA), 4 prefetches, 1 accumulator. B >= 6, T >= 12 cycles | Aligned: U = 2, RecMII 4. T >= 4 cycles resident; about 7 with prefetches kept | U slots, then prefetch slots | 1.7-3x in cache; none when bandwidth-bound | No | No |
| R2 conditional count (`p1` `count_lt`, `p6` `count_al`) | Aligned: U = 4; unaligned: U = 5 | U = 2 (folded compare, masked add) | U slots | 2-2.5x in cache | No | No |
| R3 strict x87 sum (`p2` `dsum`, -O2) | Per 2 elements: 2 `faddl`, 2 prefetches, add, compare, jump: about 5 bundles, 10 cycles; 5 cycles per element (assuming an x87 instruction issues alone, per the S12-31 comment) | RecMII = x87 add 3.02 ticks per element | Issue slots above the recurrence | Up to 1.65x | No; unroll and prefetch policy | Beyond 3.02: only reassociation, not allowed under strict FP |
| R4 non-inlined scalar FP call (`p5` `sq1`, `call_chain`) | 18 instructions around 2 operations; 4 store-to-load bridges in series (about 48 ticks if each costs the measured 12.1) plus the accumulator through memory | Local convention: 1 bridge, about 25-30 ticks. Lane 0: about 12-15 ticks | Bridge latency | 2x to 4x on the call path; program level unknown | No | No (ABI or inlining) |
| R5 divide by 7 (`p4` `div7`) | 15 instructions, about 10 dependent steps before the fix-up: about 31 ticks at 1 thread | `imul` form: about 21 ticks | Dependency chain | About 1.4x at 1 thread; near parity at 4 if the multiplier is shared | No | No |
| R6 hash probe (`p3` `hash_probe`) | About 40 ticks of compute, then a dependent random load: 357 ticks when the table exceeds L2 | max(compute, 357 / lines in flight); with 8 or more lines in flight, about 45 ticks | Memory latency | Up to about 8x on that loop; TLB and bandwidth will cut it | No | Look-ahead prefetch (G10) |
| R7 data-dependent select, binary search (`p1` `bsearch_bl`) | Compare and branch per level; loss at most 5.6 ticks per level at 1 thread | Branch-free form adds 2 or more instructions | Branch refill | At most about 1.2x | No | Yes: a 16-way node compare with `vpcmpd` and a mask cuts levels by 4 |

Measurements needed to turn these into numbers: (1) ticks per iteration for R1-R3 at L1, L2 and memory
sizes at 1, 2 and 4 threads per core; (2) R4 with a hand-edited local-convention variant; (3) R5 both
forms at 1, 2, 4 threads; (4) masked `vpackstore` and converting `vloadunpack` latency and throughput
(extends S16-36); (5) branch miss counts from the PMU so that G07's 5.6 ticks becomes a penalty per miss.

---

## E. Breakthrough opportunities

**E1. Treat sibling contexts as the reorder window.**
Justification: one context cannot issue in consecutive cycles, so serial code uses at most half its core
(VERIFIED: `knc-machine.yaml` `thread_issue_interval`; VERIFIED-NOTE: SSDG via web note). Siblings share
L1 and L2, so handing work to a sibling moves no cache lines. Mechanism: parloops outlines a region for a
two-context team bound to one core, chosen when the region is issue-bound and too small for a cross-core
team. Why existing techniques fall short: scheduling cannot create issue slots. Advantage: up to 2x on
issue-bound serial regions. Fails when the region is bound by a recurrence, by memory, or is shorter than
the handoff. Experiment: measure same-core handoff cost (I110); predict the break-even trip count; test on
three loops from S15-83; reject if the measured break-even is more than twice the prediction.
Earlier reviews listed this (I66, I71); I rank it above any further scheduling work.

**E2. IMCI as the scalar FP unit for compare, select, convert and local calls.**
Justification: x87 compare costs 7-13 ticks per site and ends in a branch; a lane-0 `vcmppd` to a mask
followed by `jkzd` or a blend is one or two instructions; FP values would stay in zmm across local calls.
Constraints: no zero-masking and masked-off lanes set flags, so lanes must be kept benign; results change
from x87 extended to true double. Mechanism: an opt-in mode that keeps DFmode in zmm lane 0 for selected
operations. Why not existing: `-mfpmath` has no IMCI choice; S14-44 modeled one tree build and never built
anything. Fails if most FP code is inlined arithmetic chains where x87's 3-tick add beats the 4-cycle
vector add. Experiment: hand-edit the assembly of `fsel`, `fmax2`, `sq1` and one ray-tracer intersection
routine, time both on the card; go if two of four gain 1.5x.

**E3. Mask registers as a control-flow eliminator: compress, expand and multi-way compare.**
Justification: masked `vpackstore` is a 16-lane filter; `vpcmpd` plus count-trailing-zeros is a 16-way
branch. Mechanism: recognize `if (p(a[i])) out[j++] = a[i]` and index-list builds; emit compare,
guarded pack-store pair, `popcnt` of the mask. Why not existing: GCC's loop vectorizer has no compress
form on any target. Fails if masked pack-store is slow or the two line-touch guards mispredict often.
Experiment: card microbenchmark of the hand-written sequence against the scalar loop at 10%, 50% and 90%
selectivity, with a guard page after the output.

**E4. Compiler-generated group prefetch for independent lookups.**
Justification: prefetch does not block; G lookups staged together overlap G misses in one context.
Mechanism: split a loop of independent lookups into stages over a small state array, each stage ending in
a prefetch of the next address. Why not existing: the vectorizer needs gathers, which are slow on KNC.
Fails when lookups are short or resident, or iterations are not independent. Experiment: hand-stage the
hash probe and a tree search for G = 4, 8, 16; go if the best G gives 1.5x at one thread per core.

**E5. Bundle-exact selection search on hot loop bodies.**
Justification: the pairing rules are static, so the bundle count of a loop body is computable; the
project's reorder search (I03) was a no-go, but it searched orders, not equivalent selections (which
operand to fold, masked op against blend, pointer bump against indexed address). Mechanism: a late pass
that enumerates local alternatives and keeps the lowest bundle count. Fails if combine-level folding
(F2.1) already reaches the minimum. Experiment: compute bundle counts by hand for the nine probe loops in
p6, apply F2.1, and see whether any residual gap remains.

---

## 6. Workload coverage (brief)

| Class | Evidence the project has | Blind spots |
|---|---|---|
| H tuned HPC | HPCG, NPB, PolyBench, reference BLAS | Few cache-blocked kernels over unaligned heap data, where G1 matters |
| S scientific | WRF (1.21x slower per step than the other project's production build), MilkyWay, Rodinia | The WRF gap attribution (S14-30) shows as closed with the owner's refocus note; I did not read the ticket body |
| N naive | TSVC-2, Benchmarks Game, LLVM SingleSource | Carries most of the 1.351x median |
| C C++ | tramp3d-v4, Bullet, two ray tracers | No container-heavy code (maps, strings); FP call boundaries untested |
| G generated | re2c output | No generated arithmetic (the only such code is held out) |
| B branchy | clox, SQLite, zlib, Olden/ptrdist, BOTS, Embench | No hash join, graph traversal, sort, JSON or regex workload, no large-text program measured for instruction-TLB effects |

No probe in the corpus exercises compress idioms, general indirect prefetch, constant division chains or
non-inlined FP calls, so none of G4, G5, G10, G13 can show up in today's scores.

## 7. The outside research summary, tested

| Hypothesis in the summary | Finding |
|---|---|
| Two productive contexts are needed for full issue throughput | VERIFIED-NOTE (machine file, SSDG). The compiler models it; nothing creates the second stream for serial code |
| Compiler scheduling can rebuild out-of-order benefits | Not supported on KNC: measured near zero twice by the project |
| Software pipelining needs ResMII/RecMII analysis | Done by the project (S14-26); GCC's SMS cannot run on x86 without a doloop pattern (VERIFIED-NOTE: S15-26; web note) |
| Required chains >= ceil(latency x issue rate) | Implemented: 1 chain at density 4, 2 below (VERIFIED in probe) |
| Eliminate branches rather than predict them | Bounded at 5.6 ticks per site; vector masks are the useful form |
| Prefetch distance = latency / cycles per iteration | Implemented for streams; not for indirect accesses outside CSR nests |
| Integer multiply-add and table lookups for inference | Out of scope after the owner's instruction; see `research/web-mlp-and-inference.md` (not audited) |

## 8. Passes that exist but rarely or never act (VERIFIED from `evidence/opt-O2.txt` unless noted)

`-fmodulo-sched` (off, and cannot run), `-fschedule-insns` (off), `-fsched-pressure` (off),
`-fsched2-use-superblocks` (off), `-ftracer` (off), `-fsplit-paths`, `-funswitch-loops`, `-fipa-cp-clone`,
`-fpeel-loops`, `-fpredictive-commoning`, `-floop-interchange`, `-floop-unroll-and-jam` (all -O3 only),
`-fvariable-expansion-in-unroller` (off), `-frename-registers` and `-fweb` (off although `-funroll-loops`
is on), `-freorder-blocks-and-partition` (on; without a profile only statically cold blocks), `-mknc-indirect-prefetch` (on, CSR nests
only), alignment peeling (param 0), the column-walk pass (-O3 only, not in the installed compiler).

## 9. Evidence index

All under `C:\Users\user\Documents\gcc_knc\.work\_shared\fable-audit\evidence\`:

- `opt-O2.txt`, `opt-O3.txt`, `opt-O2-key.txt`, `opt-O2-vs-O3.diff`, `target-O2.txt`, `params-O2.txt`:
  `-Q --help=` output of the installed compiler at `-march=knc`.
- `i386-knc.cc.snapshot`, `imci.md.snapshot`: the two files as of `knc` `7fabe5e308c`.
- `probes\p1_select.c` (selects, search, switch), `p2_reduce.c` (reductions), `p3_mem.c` (lists, indirect,
  hash, triad), `p4_misc.c` (multiply, divide, conversions, memcpy), `p5_scalar.c` (FP calls, if-conversion
  forms, bit counts), `p6_vec.c` (aligned vector idioms), `p7_ind.c` (indirect loops, 16-bit saturating
  subtract, search), `p8_compress.c` (filter idioms); each with `.O2.s`, `.O3fast.s` and, for p1-p6,
  density-1 variants; `p7_ind.O2.aprefetch`, `*.vec` vectorizer reports, `p5.reload`.
- Commands: `k1om-mpss-linux-gcc -O2 -march=knc -S`, `-O3 -march=knc -ffast-math -S`, each also with
  `--param=knc-threads-per-core=1`; the Cygwin runtime directory must be on PATH.
- Web notes (helper agents): `..\research\web-knc-hardware-icc.md`, `web-compiler-techniques.md`,
  `web-mlp-and-inference.md`.

## 10. Not verified or not finished

- No probe was timed. Every cycle figure in sections B and D is a static count combined with the
  project's measured rows.
- Why the lone-loop indirect prefetch did not fire was not traced; only its absence is established.
- The root cause of the dead x87 stores (LRA secondary memory or the bridge expander) was not traced.
- The claim that constant-division chains are slower than `imul` is not measured, and depends on whether
  the multiplier is shared between siblings.
- Probes ran on the installed compiler, about two merges behind `knc`; they were not repeated on the head.
- Only C was probed. No C++ or Fortran input, no PGO build and no LTO build was made by me.
- Not reviewed: the column-walk and parloops source, libgomp, `knc-driver.cc`, the S15-90 panel data, the
  LLM reports, the knc-twin simulator, the streaming-store policy.
- Web facts come from the helper notes; I did not reopen the sources. Items the helpers could not confirm
  are listed at the end of each note (for example the instruction-TLB size and any published misprediction
  penalty).
- That ICC vectorized compress idioms for KNC is my recollection, not a checked source.
- The x87 evaluation-method macro was not printed; only `-mfpmath=387` was confirmed.
