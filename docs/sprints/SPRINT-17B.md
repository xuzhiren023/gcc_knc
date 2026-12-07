# Sprint 17B: non-scientific missed-optimization sweep and off-the-shelf autopar catch-up

**In plain words:** find out where GCC-KNC leaves everyday programs serial and scalar, and fix the biggest causes.
Twelve new non-scientific programs join the development corpus for this. At the same time we build the automatic
parallelization techniques that other compilers (ICC, SUIF, Polly, LLVM) already ship and our parallelizer lacks.
We work aggressively: more lanes, early merges of compile-time work, overnight card batches. The correctness rules
do not change.

**Source:** owner, 2026-12-01 22:10 EST, after the Milestone B gate failed: "First I want milestone C to implement all
the successful auto par from Milestone B. Then instead of going to s18 to optimize llm, I want you to add a sprint
where we use another dozen program in non-scientific computation category to analyze no-vextorize and no-parallel
area and implement fix again. Also we need to implement existing off the shelf auto par skills from other compiler
and icc from our research back log. Since original milestone B fail, we have tonget aggressive."

Inputs:
- the off-the-shelf inventory (48 mechanisms, priorities 1-48) from the capability audit (rows 1-57) and the strata
  audit (rows 58-66);
- S16-128, the literature gap matrix (pulled into Wave 0);
- the program candidate list (12 picks, 2 spares);
- the missed-optimization analysis method (stages 0-6).

**Precedence:** ADR-0003, ADR-0013, ADR-0017, ADR-0020 (with the mechanism-class amendment), ADR-0021, ADR-0022,
ADR-0023 and ADR-0024 win over anything here that disagrees, and so do the owner's gates.

**Status:** prepared 2026-12-01 22:38 EST. Milestone C (S17) runs first; its changes are in SPRINT-17.md, "Milestone C
after the B fail". No timebox. Checkpoints are ordered gates.

## Owner decisions this plan needs (sent with `pm.py escalate`)

1. **Reading of ask 1** (one line, before the S17 exit text is final): "Milestone C = every mechanism that worked in B
   (S16-72, S16-73/101, S16-107/108, S16-112, S16-118) fires by default under -mphinix with adaptive admission, with a
   fix for any that does not, plus S14-52 and S16-123; the other C mechanisms move to S17B. Correct?"
2. **Downloads** (S16-146): the full list with name, URL, version, license and size, plus the sub-decisions on that
   ticket (libdeflate version, nDPI LGPL-3.0, Tesseract model file, MicroPython class, Jolt guard edit, whether Jolt
   and hnswlib count as non-scientific).
3. **A fifth GCC slot (gcc-5)**, or a second engineer per slot for design and red phases only. Host figures
   (2026-12-01 22:4x EST): 103.9 GB RAM, 62.1 GB free; 48 logical CPUs; 89 GB free on C:; one private GCC build tree
   is about 2.4 GB (S16-118's). The lead recommends gcc-5 with every GCC build capped at -j 6.
   A yes needs a lead tooling ticket, not only a policy edit. The four slots are hard-coded in:
   - tools/pm.py `gcc_slot` (line 118): the lane-to-slot map gains `"gcc5": "5"`;
   - tools/dispatch.py line ~142 (session_env: the slot comment and KNC_GCC_SLOT, set through pm.gcc_slot) and
     line ~262 (the lane tuple whose reviews wait for the interactive lead gains gcc5);
   - tools/storage.py GCC_SLOTS (lines ~98-107): gcc-5 and gcc-build-5, and the "must be 1, 2, 3 or 4" check;
   - tools/dispatch-all.sh: the lane loop gains gcc5;
   - tests/tools/test_harness.py (line ~746 expects slot 5 to be refused; lines ~759-765 list the lanes);
   - harness/policy.json: no slot entry today; only the -j 6 build cap if it is recorded there.
4. **M6a acceptance** on S16-145's record, and **where s17b belongs** in work/milestones.json (M6a, or a new M6b
   "Broad automatic reach" defined by this file). The lead does not edit milestones.json before the answer.
5. If the S16-69 rerun fails again: whether -mphinix takes **big-loop-only admission** (SPRINT-17 addendum, C2).
6. S16-167: whether the **gather cost row** may change on a matched card A/B.
7. S16-155, only if its exact route fails: an **ADR-0003 point 6 / ADR-0020 decision 8** exception, opt-in until the
   owner turns it on.

## Goal

1. Rank why loops in real code are not vectorized or not parallelized. Order: strata breadth first (N counts 2), then
   the x64-written count, then recoverable seconds. This is the order of S16-153 and S16-182 and the owner's rule
   (rank by six-strata coverage and x64-written code, not by census seconds alone).
2. Implement every off-the-shelf mechanism that ranks high, with ADR-0003 numerics, upstream option semantics, exact
   output, no small-input loss, and the ADR-0020 generality gate.

## Entry

Work starts in stages, not all at once:
- **Now (Wave 0):** analysis and tooling (S16-147, S16-148 S and L arms, S16-128, S16-146 escalation). No GCC slot.
- **After S16-140 and S16-141 merge:** compile-time mechanisms may merge (aggressive rule below).
- **After S16-143 merges:** any adaptive-arm (arm F) card timing of a mechanism.
- **After C0 (S16-68, S16-140, S16-141, S16-143, S16-144) and S16-132 merge:** the lead installs the frozen
  "S17B entry" prefix (`.work/_shared/gcc-knc-16.2.0-s17b-entry`). The census P arm, PHINIX fates and all "entry"
  comparisons use it.
- **After the owner approves S16-146 and S16-119 merges:** onboarding of the dozen.

## Scorecard

Rows 1-4 are mandatory. Rows 5-11 are aggressive indicators, judged at exit, never used to tune on held-out units or
population V.

**The arm.** "-mphinix+F" means -mphinix plus the S16-69 arm F settings (adaptive autopar, `tools/s17-scorecard.json`),
named explicitly whether or not autopar has joined -mphinix by then.

| # | Measure | Target |
|---|---|---|
| 1 | Wrong code in any promoted mechanism | zero open |
| 2 | Small-input loss, -mphinix+F against serial C, same session, on the corpus, the dozen and the panel | no program above 5% |
| 3 | Large-input regression, -mphinix+F final against -mphinix+F on the entry prefix, same session | no program more than 5% slower |
| 4 | x86 identity on every batch (every 2-3 merges) | 1962/1962 or explained |
| 5 | Census quality | unclassified (U) under 10% of hot seconds; top 30 hot loops hand-labelled and independently verified |
| 6 | New programs onboarded | at least 10 of 12 build and run exactly, serial against par60, on the card; at least 8 unedited |
| 7 | Coverage: A3 seconds of hot loops (each at least 1% of its program, measured at entry) that are forked (PHINIX runtime fate under -mphinix+F) or vectorized, final head against entry | +20 percentage points pooled over all strata, and +20 in N. Each loop counts once (forked first, then vectorized). Loops labelled "scalar fallback of hand-SIMD" (HSF) are reported in their own column and not pooled |
| 8 | End to end, -mphinix+F final against entry, same session, on the program set frozen at checkpoint 2 | geomean at least 1.15x; at least 15 programs at 1.05x or better across at least 4 strata, at least 4 of them in N |
| 9 | The dozen | reach (a loop newly forked or vectorized) on at least 6 of 12; at least 4 of 12 at 1.05x or better end to end (row 8 arm) |
| 10 | Frozen population B, adaptive against serial | 1.5x indicator (ADR-0020 decision 4), unfiltered population beside it |
| 11 | Top-10 buckets from S16-182 (the final ranking) | each has a merged fix, a fix ticket in progress, or a written disposition with seconds |

**Row 8 program set.** At checkpoint 2, before the lead reorders the queues, S16-182 writes the list and the lead
freezes and commits it: every N, C, G and B program, dozen included, where the census **at the entry prefix** puts at
least 5% of its seconds in any of the top-10 buckets. The list uses entry-head data only, so merges made before
checkpoint 2 cannot bias it.

Beside every geomean, report:
- the program counts at 1.05x or better, at 1.5x or better, and more than 5% slower;
- category B (fast-math) results in their own table, never pooled with category A;
- HSF loops and the S16-127 SIMDe-tier arm beside them.

## User stories

| Story | Priority | Tickets |
|---|---|---|
| US1 Non-scientific sweep: 12 new programs, a two-sided census (no-parallel and no-vectorize reasons) with time shares, ranked root causes, reach-scan rows for every untaken off-the-shelf mechanism | mandatory | S16-146 to S16-153, S16-182, S16-175, S16-128, plus S16-130 and S16-117 |
| US2 Lanes that do not collide | mandatory, first S17B GCC work; merges after C0, S16-133, S16-123 and S14-52 | S16-174 |
| US3 Off-the-shelf autopar, cheap and high reach | mandatory | S16-154, S16-155, S16-156, S16-157, S15-23 |
| US4 Off-the-shelf autopar, enabling class | high, ordered by S16-153 | S16-111, S16-113, S16-158, S16-159, S16-160, S16-177, S16-161, S16-163, S16-162, S16-14; conditional S16-178, S16-164, S16-172, S16-110, S16-181 |
| US5 Vectorizer gaps on everyday code | S16-176 and S16-166 first once the ADR-0024 gate opens; the rest gated on S16-153 (ADR-0024) | S16-176, S16-166, S16-165, S16-167; conditional S16-179; gated S16-50, S16-60, S16-51, S16-57 |
| US6 Category B under upstream fast-math options | after S16-154 | S16-124, S16-125, S16-171 |
| US7 Small x64 habits and admission | fill-in | S16-169, S16-170; conditional S16-168, S16-180 |
| US8 Users can see why | high | S16-121 (after S16-147) |
| US9 Trustworthy validation | mandatory | every ticket, S16-173 |

## Rules for every mechanism ticket

- **Class.** Declare the ADR-0020 class (direct, enabling, foundational, research) and the ADR-0022 category.
- **Generality gate (ADR-0020, owner 2026-11-28).** Before approval:
  - reach: it fires on at least 3 programs beyond its motivating one (census, M4, par60, generality set, dev corpus,
    dozen), or covers a stated share of corpus time;
  - held-out: the lead measures it once on the sealed held-out units (bzip2, Q3, Q5, PB-adi, PB-durbin; FFTW only if
    staged). Engineers never see, build or name-check held-out results. The lead may batch two or three mechanisms in
    one card job, each as its own arm, and runs it before each one's approval;
  - a mechanism that helps only its motivating program is a documented special case, not progress.
- **Reach before merge.** tools/devcorpus/reach.py on the whole corpus, the dozen included once onboarded.
- **Numerics.** Exact output against serial at 1, 2, 15, 60 and 240 workers, plus one count that moves elements
  between vector body and tail (the S16-95 case: 15 workers on the MG-like shape). Category B only behind upstream
  options.
- **Aggressive merge rule.** A compile-time mechanism may merge once S16-140 and S16-141 have merged, if its
  validation is paired on one head: T1 red-then-green, assembly checks, reach, exact card outputs, and no small-input
  loss in arm C. Its adaptive-arm (arm F) timing waits for S16-143 and then runs in the next validation batch. This
  covers S14-52, S16-123, S16-155, S16-156, S16-157 and the assembly and reach part of S16-154.
- **tree-parloops.cc rule, until S16-174 merges:**
  - besides the C0 tickets, exactly two named branches hold the cap: S16-133 and S16-123 (Milestone C). No other
    branch with tree-parloops.cc edits enters doing, submit or review until one of them merges. Design and red phases
    on a frozen prefix do not count;
  - S16-155 waits for a cap slot (freed when S16-133 or S16-123 merges) and merges after S16-174;
  - S16-174 is the refactor. It changes no behaviour, so it runs alongside the cap and does not count against it, but
    it rebases last: it merges only after C0, S16-133, S16-123 and S14-52;
  - S16-111, S16-113, S16-159, S16-160 and S16-14 depend on S16-174 (deps field); S16-155 is ordered behind it;
  - merge order: C0 (S16-68, S16-140, S16-141, S16-143, S16-144), then S16-133, S16-123, S14-52, then S16-174, then
    the S17B mechanisms in queue order. Among S17B mechanisms, nobody waits for an earlier ticket that is not yet
    submitted;
  - every such branch rebases on knc before submit. The lead refuses a submit that does not merge cleanly;
  - S16-174 never delays a Milestone C ticket: if one is in review, S16-174 waits and redoes its move.
- **Entry gate for vectorizer tickets (ADR-0024):** S16-153 evidence of at least 5% end to end on an important program,
  or a broad smaller gain.
- **Clean room (ADR-0013).** Mechanisms from ICC or other compilers are built from the capability-audit rows and public
  literature only. No vendor text or code goes to engineers.
- **Size.** Standard tickets up to 500 lines, deep up to 800. Tickets are split now, not "if past 500".
  `new_test_files` is set where acceptance needs negative fixtures at several worker counts. Over-testing is a review
  finding.

## The new dozen (owner approval pending: S16-146)

| Program | Domain | Code style | Hand-SIMD on x64 | Why |
|---|---|---|---|---|
| xxHash 0.8.4 | hashing | B, x64 | yes | XXH3 scalar path, 64-bit multiply-accumulate on IMCI, many short keys |
| hnswlib 0.9.0 | vector search | C, x64 | yes | scalar L2 and inner-product reductions (category A against B), independent query loop |
| CRoaring 5.5.5 | compressed bitmaps | B/C, x64 | yes | 1024-word bitset and popcount loops, x64 dispatch survival |
| libdeflate 1.26 (or 1.27) | compression | B, x64 | yes | generic CRC32, Adler-32 and matchfinder loops |
| libwebp 1.6.0 | image codec | B/N, x64 | yes | 4x4 and 16x16 integer DSP, saturating 8-bit arithmetic |
| Kvazaar 2.3.2 | HEVC encoder | B, x64 | yes | generic SAD/SATD/transform kernels, WPP/OWF threads as reference |
| zsv 1.4.4 | CSV parsing | B, x64 | yes | byte state machine, block classification with carried state |
| MicroPython 1.29.0 | interpreter | B | no | negative control: dispatch, GC sweep, mpz limbs |
| nDPI 6.0 | packet inspection | B | partly | branchy byte loops, histograms and entropy |
| Jolt Physics 5.7.0 | game physics | C, x64 | yes | 4-wide AoS math on the scalar path, job system as reference |
| Tesseract 5.5.5 + Leptonica 1.87.0 | OCR | C/N, x64 | yes | int8 GEMV fallback, 2-D image loops |
| DuckDB 2.0.1 | analytical SQL | C, x64 | little | portable 2048-row vector-at-a-time loops |

- **Spares:** libxml2 2.15.4 and Brotli 1.2.1. If the owner says Jolt (physics) or hnswlib (FP distance kernels)
  count as scientific-style code, the spares replace them.
- **Hand-SIMD programs.** Most of the dozen have hand-written x64 SIMD. With dispatch off, k1om runs the scalar
  fallback, which x64 users do not run, and S20B (ADR-0025) or the S16-127 SIMDe tier may later supersede a vectorizer
  fix there. So:
  - S16-147 labels such loops "scalar fallback of hand-SIMD" (HSF);
  - S16-153 ranks HSF loops below native scalar code of the same seconds;
  - S16-150 and S16-151 build an extra SIMDe-tier arm where the program's SIMD path compiles through S16-127, and
    S16-182 reports it beside the HSF rows.
- **Excluded, and why:** none of the 12 overlaps the held-out units, the 60-program corpus or its alternates, the
  S15-90 panel or SPEC CPU 2026 (Stockfish, zstd, xz, CPython and graph500 are in SPEC CPU 2026; LMDB, grep and Lua
  are corpus alternates). The analysis method's draft domain list is superseded.
- **Population V:** the dozen is recorded before S16-93 freezes, and V must exclude it.

## Analysis pipeline (US1, short form)

- **Prefixes.** Every arm compiles from a frozen installed prefix, never a live slot.
  - Now: the "S17B pre-entry" prefix, installed once by the lead from the current knc main head (commit recorded in
    the ledger header). S and L arms only.
  - After C0 and S16-132: the S17B entry prefix. P arm and PHINIX fates run only here. S and L are recompiled here as
    a compile-only diff; changed rows are flagged.
  - Graphite legality: the frozen ISL-enabled prefix `.work/_shared/gcc-knc-16.2.0-5` (knc 975d3a900ea, isl, S15-58).
- **Build arms (host):**
  - S: serial reference with -fopt-info-vec-all and -fopt-info-loop-all;
  - L: legality, par=2 at the lowest minimum, parloops2-details;
  - P: par60 under -mphinix+F with the PHINIX report (entry prefix only);
  - O3;
  - unlock arms: -fno-math-errno, -flto, -DNDEBUG, aliasing and wrap removal; -ffast-math as category B, apart;
  - X: host x86-64 GCC on the .i files of hot TUs;
  - G: Graphite legality on the -5 prefix.
- **Card:** S timing and SIGPROF samples, packed for screening; P timing exclusive. Callee time is charged back to the
  calling loop (S16-97 step 1, pulled forward from S19). Library, malloc and I/O time goes to bucket L0 and is never
  dropped.
- **Ledger:** one row per source loop, with seconds, vector and parallel status and reasons, runtime fate, X and G
  columns, unlock flips, SIMD path, HSF label and nesting.
- **Buckets:** P1-P15 for parallelization, V1-V13 for vectorization, plus L0 and U. Each loop gets one exclusive
  primary bucket plus overlapping labels. Knock-out runs confirm the top buckets.
- **Reach-scan rows (S16-175):** a compile-only count plus seconds for every off-the-shelf mechanism that has no
  active ticket (table below). A row that passes the generality gate opens its conditional ticket.
- **Rank** by strata breadth (N counts 2), then the x64-written count, then recoverable seconds from model-first and
  knc-twin bounds. P11 (genuine recurrences), P12 (indirect writes) and L0 are reported with their seconds as
  research class.

## Off-the-shelf coverage: every inventory item

Nothing is dropped silently. "Reach row" means a row in S16-175; the named ticket opens only if the row passes the
generality gate (at least 3 programs beyond the motivating one, or at least 5% of seconds in 2 strata).

| Inv. # | Mechanism | Where it is |
|---|---|---|
| 1 | Adaptive no-loss execution | S16-68, S16-140, S16-141, S16-143, S16-144 (S17, C0) |
| 2 | Vectorized reduction workers (row 66) | S16-154 |
| 3 | x87 excess-precision invariant (row 63) | S16-155 |
| 4 | x64 build line | S16-119 (S17) |
| 5 | Volatile reductions | S16-133 (S17) |
| 6 | -O2 unswitch | S14-52 (S17) |
| 7 | Guard and parameter fixes | S16-156 |
| 8 | Integer histograms | S16-123 (S17) |
| 9 | Narrow dependence forms | S16-157 |
| 10 | Sibling inner loops (row 58) | S16-158 |
| 11 | Outer-loop reach; collapse (row 33) | S16-159; S16-178 (conditional) |
| 12 | Call effects | S16-111 |
| 13 | Privatization with last-value copy-out (rows 8, 9) | S16-113; reach row R10 checks that explicit lastprivate cases are covered |
| 14 | Region merging | S15-23 (reach row R16 first) |
| 15 | Versioned bound and base hoisting (row 59) | S16-160 |
| 16 | Versioning on niter and no-wrap (row 60) | S16-177 |
| 17 | Range-check hoisting (row 61) | S16-161 |
| 18 | Fast-math FP reductions (category B) | S16-124 |
| 19 | Row-pointer inspector | S16-163 |
| 20 | Extrema and arg-extrema | S16-162 (parloops), S16-176 (vectorizer) |
| 21 | Refusal diagnostics | S16-121 |
| 22 | Bounds-aware dependence test | S16-164 (conditional) |
| 23 | Loop distribution | S16-172 (conditional) |
| 24 | safelen below the KNC vector length | S16-165 |
| 25 | Gather/scatter cost | S16-167 |
| 26 | Narrow-integer vectorization | S16-50 (S20; opens in S17B only on S16-153 evidence) |
| 27 | Early exit, first-hit search (row 45) | S16-110 via reach row R1 |
| - | Early-break vectorization blocked by the -O2 cheap cost model (S15-09) | S16-179 via reach row R2 |
| 28 | Foreign thread-pool core budget | S16-168 (conditional) |
| 29 | x64 prefetch habits | S16-169 |
| 30 | std::complex | S16-170 |
| 31 | Guarded devirtualization | reach row R13; a ticket after S16-177 if it passes |
| 32 | FP induction (category B) | S16-171 |
| 33 | Compress/expand | S16-51 (S20; gated on S16-153) |
| 34 | Masked control flow | S16-60 (S20; gated) |
| 35 | Alignment and AoS | S16-57 (S20; gated) |
| 36 | FP histograms and EP (category B) | S16-125 |
| 37 | Integer recurrences, CRC/Adler/hash block summaries (row 48) | S15-109 and S15-24 via reach row R3 |
| - | Word-mask byte skipping | S15-102 via reach row R4 |
| 38 | SUIF region facts, array-section summaries | S16-98 (S19, rescoped to what S16-111 leaves out) |
| 39 | Map plus ordered fold | S16-14 (S17B; crash replay first), the outer-batch follow-up S16-181 (draft), and reach row R15 |
| 40 | Indirect-write inspector, bounded speculation (row 42) | S15-111 via reach row R5 |
| 41 | Scan, prefix, compaction (row 46) | reach row R6; research unless it passes |
| 42 | In-order FP fold-left reductions | reach row R14; measure only |
| 43 | Index-set splitting (row 31), loop fusion (row 29) | reach rows R8 and R7 |
| 44 | Profile-guided autopar admission (row 52) | S16-180 via reach row R11; the rest of profile-guided tuning stays in S19 (S16-94) |
| 45 | Matrix-multiply idiom | **deferred**: S16-20; category B when it regroups; reach row R17 reports seconds only |
| 46 | Index-array property analysis (row 5, Cetus) | reach row R9; research unless it passes |
| 47 | Polyhedral scheduling | **deferred**: measured no-go (S15-15, S15-83: never faster, NPB-MG wrong) |
| 48 | Speculation and pipeline parallelism | **deferred**: KNC inter-core cost, and results must be exact by default |
| - | ICC-style streaming stores | S16-13 (closed) via reach row R12; reopened only if it passes |

## Slots, lanes and queues

**Slot names.** The four GCC slots are gcc, gcc-2, gcc-3 and gcc-4 (gcc-5 if the owner approves one). A ticket's
`lane` field keeps the tools' spelling (gcc2, gcc3, gcc4), which dispatch.py and pm.py map to those slots. Tickets
for slot gcc use lane `autopar-rt` (S16-143's lane, which pm.py maps to slot 1): lane `gcc` would collide with unlaned
backlog tickets in pm.py next_action, so they queue behind S16-143 instead.

**Branch names.** New S17B tickets use branch `s17b/<ID>`. Tickets moved from S17 keep `s17/<ID>`. Tickets pulled
from the backlog or S19 had no branch field and get an explicit `s17/<ID>`, as does every moved ticket that lacked one.

Each queued ticket's engineer may write the design and run the red phase against a frozen prefix while waiting.
Analysis tickets use no slot. Deep tickets get deep engineers (Codex, high or xhigh).

| Slot | Area | Queue (S17 items first) |
|---|---|---|
| gcc | reductions, runtime, region merging, ordered fold, nests | S16-68 merge, S16-143, S16-123 (S17) -> S15-23 -> S16-162 -> S16-14 (after S16-111) -> S16-159 -> S16-163 |
| gcc-2 | dependence, guards, refactor, diagnostics | S16-119, S16-133 (S17) -> S16-174 -> S16-156 -> S16-157 -> S16-158 -> S16-121 -> S16-164 (conditional) |
| gcc-3 | vectorizer, imci.md, cost table, reporting | S16-140, S16-144, S16-132 (S17) -> S16-154 -> S16-176 -> S16-124 -> S16-125 -> S16-166 -> S16-165 -> S16-167 -> gated S16-50, S16-60, S16-51, S16-57 |
| gcc-4 | unswitch, invariants, call effects, privatization, versioning | S16-141, S14-52 (S17) -> S16-155 -> S16-111 -> S16-113 -> S16-160 -> S16-177 -> S16-161 -> S16-178 (cond.) -> S16-172 (cond.) |
| gcc-5 (if approved) | fill-ins and conditionals | S16-169, S16-170, S16-171, then conditionals that open |
| no slot | analysis, onboarding, card | S16-146, S16-147, S16-148, S16-128 now; S16-150, S16-151 after approval; S16-149 (card, batch 1); S16-152; S16-175; S16-153 (first cut); S16-182 (second cut, batch 2); S16-145 (S17); S16-173 last |

- **gcc-3 order:** if S16-176 stays closed (ADR-0024 gate), S16-124 follows S16-154 directly.
- **Fill-ins** without gcc-5: S16-169, S16-170 and S16-171 go to whichever slot frees first between deep tickets.
- **Conditional tickets** (state draft) open only on their reach row or S16-153 data: S16-110, S16-164, S16-168,
  S16-172, S16-178, S16-179, S16-180, and the backlog tickets S15-109, S15-24, S15-102, S15-111, S16-13.
- **Gated tickets** (state draft until the lead opens them): S16-160 (S16-153 ranks P5 or P6); S16-165, S16-166,
  S16-167, S16-176 and S16-169 (ADR-0024 entry gate on S16-153 evidence); S16-181 (after S16-14, S16-111 and
  S16-113); S16-173 (exit, when every mechanism is merged or dispositioned).

## Waves

- **Wave 0 (now):** S16-146 (escalation), S16-147, S16-148 (S and L arms), S16-128. Lead:
  docs/research/nonsci-corpus-candidates-2026-12-01.md. S16-14's crash replay on its existing branch build (one card
  job).
- **Wave 1 (approval and card hours):** S16-150, S16-151, S16-149 batch 1, S16-152, S16-130, S16-117.
- **Wave 2:** S16-175 on the existing corpus as soon as S16-148, S16-149 (batch 1) and S16-128 land; S16-153 (first
  cut) as soon as S16-147, S16-148, S16-149 (batch 1), S16-152, S16-117 and S16-175 land. S16-182 is the second cut
  with the dozen (S16-149's collector as batch 2). S16-110 gets its real reach scan here (row R1).
- **Wave 3:** fix tickets. They depend on S16-153 (first cut) only, never on S16-182. The ranked ones start as their
  slot frees: S16-174 first, then S16-155, S16-154, S16-156, S16-157, S15-23. S16-153 reorders, adds or stops the
  rest; S16-182 may reorder again at checkpoint 2. A ticket that the census shows under 5% everywhere and on fewer
  than 3 programs is stopped with a disposition note.
- **Merges** chain per the approve rule, with an x86 batch every 2-3 GCC merges (16-process portability.py) and one
  card validation batch per x86 batch.

## Card plan

**Priority:**
1. Milestone C: S16-69 round 2 pre-gate and gate, then S16-145.
2. S16-149 attribution.
3. Mechanism validations and held-out runs.
4. S16-173.

The card is shared with knc-boinc and PhiWeather through the ledger. Every speedup is paired within one card session,
never against archived times (11% drift has been seen). Stop a job once its result is clearly wrong; hold failing
siblings. Every card wait goes into harness/waits.py with a deadline.

**Card hours per checkpoint (estimates).** "Packed" means one-core screening jobs run side by side under
`card_run --pack`; "exclusive" means whole-card or timing jobs run alone.

| Checkpoint | Work | Exclusive h | Packed h |
|---|---|---|---|
| Milestone C, C1 | pre-gate: 25 small and about 16 large rows, arms C, F and the S16-69 F binaries, 3 launches ABBA | 2.5-3.5 | 0 |
| Milestone C, C2 | S16-69 full gate rerun, overnight, HPCG-large last; the big-loop arm only if needed | 11-12 (+3-4) | 0 |
| Milestone C, second round (at most one) | pre-gate and gate again | 14-16 | 0 |
| Milestone C, C3 | S16-145: population B, panel small and large, fix-forward checks, held-out once | 4-5 | 0 |
| S17B checkpoint 1 | S16-14 replay 0.5; S16-149 batch 1 (46 programs): S timing and samples, P arm on the entry prefix, re-confirm regions above 5%; knock-outs | 4-6 | 2-3 |
| S17B checkpoint 2 | onboarding exact checks (12 programs); S16-182 (S16-149 collector, batch 2) | 2-3 | 3-4.5 |
| S17B checkpoint 3 | about 20 mechanism validations at 1-2 h each, 2-3 per x86 batch; held-out per mechanism (about 0.5 h each); one integrated corpus timing | 30-50 | 5-10 |
| Exit | S16-173: corpus, dozen, population B, panel, final against entry | 7-9 | 0 |
| **Total** | | **about 61-93** (75-109 with a second gate round) | **10-18** |

**Nights:** one ordered card_run list per night, canary first, packed screening first and exclusive timing jobs at the
end. **Days:** exclusive gate and timing runs.

## Host plan

- **GCC builds:** at most one per slot, `make -j 8` (with gcc-5: five builds at `-j 6`).
- **x86 batch:** 16 worker processes, beside at most three GCC builds.
- **Onboarding builds** (S16-150, S16-151): `-j 4`, never while an x86 batch runs and never while four GCC builds
  run. Low-risk programs first. **DuckDB last**, alone with at most two GCC builds; check free RAM before it starts.
- **Every build** (GCC, x86, onboarding) goes into harness/waits.py with a deadline. One `waits.py watch` runs.
- **Disk:** 89 GB free on C: on 2026-12-01. Downloads are about 0.25 GB (S16-146). Dozen builds are an estimated
  10-20 GB, DuckDB the largest. Private GCC build trees of merged tickets (about 2.4 GB each) are candidates to free
  space; the lead asks the owner before deleting any.

## Checkpoints

1. **Census first cut:** S16-147, S16-148, S16-149 (batch 1) and S16-175 done on the 46 built programs; S16-153 (first
   cut) out; the lead reorders the Wave 3 queues and opens or closes conditional tickets from the reach rows.
2. **Dozen onboarded and second cut:** at least 10 of 12 run exactly; S16-182 (second cut) done; top-10 bucket table
   fixed; the row 8 program set frozen and committed **before** the queue reorder; gated vectorizer tickets opened or
   closed.
3. **Mid-sprint integration:** reach and seconds dashboard rerun after each merge; one integrated card timing of the
   corpus at the current head; stalled tickets classified A-F (S17 charter roadblock classes).
4. **Exit:** S16-173.

## Exit

S17B ends when the census is accepted (row 5), every top-10 bucket has a merged fix or a written disposition, the
integrated compiler has a full assessment, and the remaining opportunities are ranked.

Exit assessment:
- (A) census, with research-class seconds;
- (B) mechanisms merged, with reach and seconds per stratum and the generality-gate record of each;
- (C) end-to-end results against rows 2, 3 and 7-10;
- (D) correctness and the small-input check;
- (E) every off-the-shelf row not taken, with its reach-row numbers and reason (the coverage table above);
- (F) research candidates for S19 and S21.

A miss stays explicit. The exit record goes to the owner with `pm.py escalate`; the lead proposes, the owner accepts.

## Risks

- **Little loop time in non-scientific code.** Time may sit in callees, libc, malloc and parsers. The inclusive join and
  the L0 bucket keep this visible. A large P5/P11 share is a valid result, and rows 7-9 may then be missed honestly.
- **Slot contention.** About 30 GCC tickets on 4 slots. Mitigations: design-ahead and red on frozen prefixes, S16-174
  so lanes stop colliding, early merges of compile-time work, stopping low-ranked tickets early, and the gcc-5 ask.
- **tree-parloops.cc conflicts before S16-174.** The two-branch cap, the merge order and rebase-before-submit apply.
- **Card hours.** About 61-93 exclusive hours on a shared card. Milestone C comes first; a second gate failure delays S17B
  timing, not its analysis or compile-time merges.
- **Build risk.** DuckDB is very large; Jolt needs a one-line guard edit; Tesseract needs a second package and a model
  file; several dispatch-off switches are unverified. Low-risk programs go first; DuckDB last.
- **Hand-SIMD skew.** HSF loops may rank high on seconds that x64 users never spend. HSF is ranked below native code and
  the SIMDe arm is reported beside it.
- **Determinism.** Kvazaar and libwebp -mt output across thread counts is unverified; comparators run against our own
  serial build.
- **New wrong code.** Versioning (S16-160, S16-177, S16-161), guards (S16-156, S16-163), extrema (S16-162, S16-176) and
  S16-155's precision handling. Each needs exact output at the worker counts above, negative cases, and review on ABI,
  FP semantics and legality.
- **Vectorizer work is single-core work under ADR-0024.** It opens only with S16-153's entry-gate evidence; the owner's
  request does not bypass the 5% gate.
- **Over-testing.** Watch test counts; red-then-green on ledger-derived kernels only.

## What moves

- **No renumbering.** S17B is inserted between S17 and S18, like S20B.
  - S18 (LLM edition, ADR-0018; tickets keep S17-nn ids, sprint field s18) starts after S17B's exit.
  - **Changed (owner, 2026-12-04):** S19 starts after S17B's exit, and S18 follows S19. Sprint ids are kept.
  - S19, S20, S20B and the release each move one sprint later in time.
- **From S17 to S17B** (sprint field s17b; ids unchanged; branches stay `s17/<ID>`, see Branch names): S16-111,
  S16-113, S16-124, S16-125, S16-14, S16-110, S16-121, S16-117, S16-130, the x64simd tickets S16-115, S16-116,
  S16-134, S16-135, S16-137 and S16-142, and S15-119 (gcc-3 fill-in). S14-52 and S16-123 stay in S17 (see the
  SPRINT-17 addendum).
- **Duplicates:** S16-10 is closed (sprint closed) as a duplicate of S16-123. S16-98 is rescoped to what S16-111
  leaves out. S16-124 no longer claims audit row 66; it depends on S16-154.
- **From backlog:** S15-23 (active). S15-109, S15-24, S15-102, S15-111 and S16-13 become conditional on their reach rows.
- **From S19:**
  - S16-97 step 1 moves into S16-149 (S16-97 keeps step 2 onward).
  - S16-128 moves to S17B Wave 0.
  - 19-A's "small development addition from strata B, C, G and N" is met by the dozen.
  - S16-98 (19-B) stays in S19, rescoped to what S16-111 leaves out.
  - US3a: histograms are S16-123 (S17), EP ordered fold is S16-14 (S17B), extrema are S16-162/S16-176 (S17B).
- **From S20 (20-C):** S16-50, S16-51, S16-57 and S16-60 open in S17B only on S16-153 evidence; otherwise they stay.
- **work/milestones.json:** unchanged until the owner answers decision 4.
- **Memory note:** the lead updates the sprint-plan memory (S17 B/C; S17B sweep and catch-up; S18 LLM; S19; S20;
  S20B; release).

## IMCI intrinsics track (owner, 2026-12-02 23:3x EST)

The owner asked that GCC-KNC compile existing IMCI intrinsics code (`_mm512_*`: FFTW KCVI, ISPC-style code, hand-tuned kernels). This is backlog E6-05 under ADR-0013, run in parallel with the census on slots otherwise idle:
- **S16-194** inventory: facts only, no slot; starts now.
- **S16-195** `imciintrin.h`, direct intrinsics and `__MIC__`: slot gcc after S16-194.
- **S16-196** non-direct intrinsics: slot gcc-3 after S16-195.
- **S16-197** acceptance: FFTW `--enable-kcvi` and the ISPC tests on the card.

The inventory and implementation engineers are separate sessions (ADR-0013 point 2). Done means FFTW `--enable-kcvi` passes its test suite on the card.

**Update 2026-12-03 00:2x EST:** S16-195's engineer estimates the full set at 3,800-6,500 lines, so it is split by family. S16-195 is the framework (headers, types, `__MIC__`, registration, int32 add/sub/mullo/and/or/xor), with one header file and one registration file per family. Eleven family tickets follow: S16-198 FP arithmetic and contraction; S16-199 masks; S16-200 permutes; S16-201 integer compares; S16-202 FP compares; S16-203 shifts, min/max and carry; S16-204 rounding and reciprocal; S16-205 conversions; S16-206 loads and stores; S16-196 partial loads and pack stores; S16-207 gather, scatter and prefetch. They run in parallel on slots gcc, gcc-3 and gcc-5 (gcc-4 after S16-190), then S16-197 is acceptance.

**Update 2026-12-03 02:5x EST (S16-195 review).** Before merge, S16-195 adds a shared `imci-common.h` holding every inventory constant and the internal helper types, so family headers never declare the same enumerator twice. It also fixes the verbatim checker, which missed manual text with fi/fl ligatures, and wires its card test into `check.py t2`. `__MIC__` moves to S16-197, so `#ifdef __MIC__` fallbacks keep compiling until the full set exists. New ticket **S16-211** (deep, ABI): by-value aggregates holding one `__m512` pass in `zmm` (ADR-0014 amendment 3). It runs in parallel with the families and gates S16-197.

**Update 2026-12-03 11:0x EST (owner decision): IMCI intrinsics go to the backlog.** Almost no active code uses them: zero IMCI calls in the 60-program development corpus, and the known users are ISPC 1.8.2 (2015) and FFTW `--enable-kcvi`. Kept in S17B: the merged framework (S16-195) and the three families already passing on the card (S16-198 FP arithmetic, S16-199 masks, S16-206 loads and stores), finished after their review fixes. Moved to `backlog`: S16-196, S16-200 to S16-205, S16-207, S16-197 (FFTW/ISPC acceptance), S16-211 (by-value vector aggregates ABI) and S16-216 (inventory addendum). S17B now focuses on autopar, the corpus census path (S16-214/215, then S16-149 and S16-153) and the S16-213 exactness defect.

**Update 2026-12-03 11:4x EST (owner): memory-roof evidence.** S16-217 measures compiled-code bandwidth by access type (streams, normal/NR/NGO stores, indexed gathers with and without indexed prefetch, 60x1/2/4) against R = 186 GB/s. It adds store-bound and gather-bound columns to the S16-153 census and decides S16-218 and S16-219 (sprint 19).

**Update 2026-12-03 11:5x EST (owner: "add point 1-3 as user stories so they will be fixed").** From the S16-217 prototype disassembly: S16-220 vectorizes indexed loads with IMCI gathers (none today, even in OpenMP loops); S16-221 makes indexed prefetch reach OpenMP and autopar loops and unsigned indices; S16-222 emits aligned stores instead of unaligned pack-store pairs plus a scatter. Each has red tests from the disassembly and card proof against the hand IMCI reference. They take GCC slots as the IMCI families free them; S16-221 gates S16-218.
