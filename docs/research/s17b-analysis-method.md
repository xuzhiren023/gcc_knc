# S17B missed-optimization analysis method (planning output, 2026-12-01)

Source: the S17B planning workflow (lead). It defines the pipeline and the P/V/L0/U buckets that S16-147 makes into buckets.json. Where this note and docs/sprints/SPRINT-17B.md disagree, the sprint file wins.

## Pipeline

PURPOSE: per hot loop on real non-scientific code, answer "did GCC-KNC vectorize it? parallelize it? if not, which pass refused it, for what reason, and how many measured seconds sit behind that reason". Rank root causes by (time share x strata breadth), N first and x64-written code next, and turn the top causes into fix tickets that can run in parallel. Everything is keyed on the existing dev corpus IDs (tools/devcorpus/programs.tsv). The new dozen is added as extra rows, not as a separate system.

STAGE 0 - Population (owner gate)
- Programs analysed:
  - existing corpus strata C (8), G (8), B (10) and H (11). Use the builds that work today (S16-126/129/131; H/G workloads come from S16-130).
  - N and S run as a control, because they are already staged.
  - 12 new non-scientific programs.
- Each new program gets a code-style stratum label (N/C/G/B/H) and a domain tag. It does not get a new stratum, so the ranking rule stays the same.
- Proposed domains:
  - compression: zstd, xz/liblzma
  - media codec: libwebp, x264 with asm off
  - crypto: mbedTLS
  - text and search: GNU grep, jq or gawk
  - KV store and database: LMDB
  - interpreter: Lua 5.4
  - game AI: Stockfish (x64 popcnt/pext tuned)
  - SAT/optimization: Kissat
  - graph/layout: Graphviz dot or igraph
  - XML: libxml2 xmllint
- Exclusions: held-out units (bzip2, FFTW, Q3, Q5, PB-adi, PB-durbin), anything already in the corpus or panel (SQLite, zlib, lz4, ...), and population V candidates (S16-93).
- No download until the owner approves name, source and size.
- Every program needs a deterministic workload of 2-60 s serial on the card and a byte-exact comparator.

STAGE 1 - Build arms (host only, compile-only except the timing arms; frozen copy of the compiler prefix, never a live engineer worktree)
- S (serial reference):
  - flags: the program's own optimization level (normally -O2) plus -march=knc -g -save-temps;
  - diagnostics: -fopt-info-vec-all=<tu>.vec and -fopt-info-loop-all=<tu>.loop.
  - S is the timing reference and the address map.
- L (legality arm, s15_83 "knc-census" style):
  - -ftree-parallelize-loops=2 with the lowest per-thread minimum and -fdump-tree-parloops2-details.
  - L shows what is legal without the cost model.
  - Until S16-121 lands, parloops refusal reasons come only from this dump, because opt-info-loop-missed does not report them.
- P (production arm): -ftree-parallelize-loops=60 at the current adaptive head (S16-140/141/143), linked with the PHINIX runtime report (S16-77). It tells "legal but declined at run time" and "forked" apart.
- O3 arm: the same as S at -O3 (reach column only).
- Unlock arms (compile only, reach only). Each removes or adds one upstream option: -fno-math-errno, -flto, -DNDEBUG, drop -fno-strict-aliasing or -fwrapv when the recipe sets them, and -ffast-math (category B, always reported separately). This measures how much is gated by an upstream option, which feeds the S16-121 messages.
- X (reference vectorizer):
  - host x86-64 GCC runs on S's preprocessed .i files of the hot TUs only, with -O3 -march=haswell -fopt-info-vec-all.
  - Result tags: "x64 vectorizes, KNC does not" (KNC cost table or IMCI pattern gap) or "nobody vectorizes" (middle-end gap).
- G (polyhedral legality oracle): Graphite arm in GCC slot 3 (the only isl build), legality only, on loops still refused after L.
- ICC, Polly and LLVM are not run. ICC is barred by ADR-0013, and LLVM would need an owner-approved download. Their capability enters through the capability-matrix row of each bucket.

STAGE 2 - Time attribution on the card (one card, batched)
- Reuse the S16-64 collector (tools/corpus/profile-sigprof.c + profile-batch.sh + s15_83 collect), generalized to devcorpus IDs.
- Per program:
  - S plain timing (3 launches) and S SIGPROF sample, packed one-core screening jobs via card_run --pack;
  - P plain timing, exclusive.
- Canary first, one ordered card_run list, top regions re-confirmed exclusively.
- Pull S16-97 step 1 forward from S19. Non-scientific code is call-heavy, so time inside callees must be charged back to the calling loop:
  - split unresolved PCs by DSO and symbol (libc str*/mem*, malloc, libm, I/O);
  - static single-caller join from objdump call graphs;
  - keep exclusive and inclusive (call-path) seconds side by side.
- Time in libc, malloc or I/O goes to its own bucket (L0) and is never dropped.

STAGE 3 - Loop ledger and join
- One row per source loop, keyed by (program, file, line, col).
- Columns:
  - inline context and template-instantiation count;
  - exclusive and inclusive seconds and share of serial time (from Stage 2, through vec_triage's region join);
  - vector status plus all reasons, from S;
  - parloops status plus all reasons, from L and P;
  - runtime fate from PHINIX (forked, guard-serial, priced-out, never reached);
  - X-vectorized?, G-legal?;
  - which unlock arm flips it;
  - the x64 SIMD path the build took (S16-117 per-program table / SIMDe tier vs scalar fallback);
  - nesting (outer or inner, sibling loops).
- Region bounds come from the loop structure in the dumps. vec_triage still refuses to guess them, which is correct.
- Two-pass compile keeps dump size bounded. Pass 1 is opt-info only for everything. Pass 2 writes -details dumps only for TUs that hold at least 1% of a program's time.

STAGE 4 - Classification into root-cause buckets
- A versioned taxonomy file, tools/devcorpus/buckets.json, maps dump-message regexes to: bucket, owning pass or source file, capability-matrix row (autopar-capability-audit + strata audit rows 1-66), ADR-0022 category, existing ticket, and whether a reference system ships it (ICC/SUIF/Polly/LLVM = off the shelf).
- Each loop gets one exclusive primary bucket (the earliest blocking pass in pipeline order) plus overlapping secondary labels (S16-97 rule). Exclusive seconds add up to 100%; overlapping labels never do.
- Parallelization buckets:
  - P1 call effects / modref / errno (rows 22-27, S16-111)
  - P2 integer reductions as written: conditional, signed, into memory, histogram (rows 12, 16-18; S16-112/123)
  - P3 privatization and last-value (rows 8-9, S16-113)
  - P4 dependence test gives up: MIV, coupled, sibling inner loops (rows 2, 58)
  - P5 loop header not analysable: unknown niter, no single exit, wrap assumptions (rows 45, 60)
  - P6 alias / strict-aliasing off (rows 4, 59)
  - P7 range checks, asserts, C++ at() (row 61)
  - P8 KNC x87 invariant refusal (row 63)
  - P9 outer-loop reach: interchange or unroll-and-jam order, -O2 unswitch, collapse (rows 30, 33)
  - P10 legal but priced out or inner-only (runtime model, S16-141)
  - P11 genuine recurrence: scan, LCG, CRC, pointer chase (rows 46-48)
  - P12 indirect writes (row 42)
  - P13 early exit / search (row 45, S16-110)
  - P14 exact FP reduction (rows 13-15; category B only under fast-math)
  - P15 already user-parallel or foreign threads (X3/X7, row 64)
- Vectorization buckets:
  - V1 control flow / if-conversion (S16-60)
  - V2 narrow integer types (S16-50)
  - V3 gather/scatter or non-unit stride
  - V4 alias / runtime-check limit
  - V5 KNC cost model says unprofitable while X vectorizes (S16-36/37)
  - V6 niter or multiple exits
  - V7 in-order FP reduction
  - V8 call with no vector variant (vmath)
  - V9 compress/expand (S16-51)
  - V10 alignment (S16-57)
  - V11 outlined parloops loop marked dont-vectorize (row 66)
  - V12 straight-line / SLP only
  - V13 x64 intrinsic path (ADR-0025 lane, not the autovectorizer)
- Other buckets: L0 not loop time (libc, malloc, I/O, kernel) and U unclassified.
- Quality bars:
  - U must hold under 10% of hot seconds before the ranking is accepted.
  - The top 30 hot loops are hand-labelled by the engineer and re-checked by an independent verifier, as in the strata audit, so the regexes are not trusted blind.
  - Top buckets are confirmed by a knock-out: the unlock arm or a one-line source variant shows that removing the blocker lets the loop through.

STAGE 5 - Headroom and ranking
- Model the top 20-30 regions (about 70% of hot seconds) with model-first / knc-twin:
  - lower bound for parallel (60 cores, bandwidth vs compute) and for 512-bit vector;
  - recoverable fraction r_i = 1 - T_bound/T_now, capped by Amdahl for the program.
- Per bucket b:
  - R_b,s = mean over programs in stratum s of (share_i x r_i), summed over loops in b;
  - breadth B_b = number of strata with at least one program where b holds at least 5% of serial seconds (N counts 2);
  - X_b = number of x64-written programs where b holds at least 5%.
- Rank by (B_b, X_b, sum of R_b,s with weight 2 for N), with the off-the-shelf flag and size as tie-breakers.
- Generality gate pre-check (ADR-0020): at least 3 programs, or a stated share of at least 5%.
- ADR-0024 entry-gate data is written per bucket, so a fix ticket opens with its evidence attached.
- P11, P12 and L0 are reported as "research-class / not compiler loop work" with their seconds. They are a result, not a failure.

STAGE 6 - Fix loop (aggressive: fix tickets start before the analysis finishes)
- Buckets that the strata audit already ranked and that are off the shelf (P1, P2, P3, P8, P4) start now, in parallel with Stages 0-5. Stage 5 then reorders, adds or stops tickets.
- Every fix ticket's acceptance:
  - red-then-green T1 tests on probes taken from the ledger's real loops, rewritten as kernels;
  - ledger reach delta on the full corpus: loops newly vectorized or parallelized, hot-weighted seconds now covered, per stratum, no loop lost;
  - exact serial vs par output on every affected program on the card;
  - end-to-end time on the programs where the bucket holds at least 5%;
  - adaptive mode shows no small-input loss above 5%;
  - x86 identity;
  - held-out measured once at sprint end.
- A cumulative reach and seconds-covered dashboard is rerun after each merge with the same ledger harness.

SCHEDULING
- 4 GCC slots, split by file to avoid tree-parloops.cc merge conflicts:
  - slot gcc: parloops reductions and privatization (tree-parloops.cc), serialized among themselves;
  - gcc-2: tree-data-ref, modref and dependence tests;
  - gcc-3: vectorizer, if-conversion, imci.md and the cost table;
  - gcc-4: niter, loop versioning and header hoisting.
- Analysis tickets need no GCC slot: they use a frozen installed prefix.
- The card runs in this priority order:
  1. the Milestone B gate rerun and Milestone C jobs (owner: Milestone C first);
  2. the Stage 2 attribution batch;
  3. fix-ticket validations.
- All card work is batched; jobs with a clearly bad result are stopped early.

## Tools reused and extended

Existing tools to reuse, and the change each one needs:
- tools/devcorpus/reach.py (S16-126 reach harness, baseline vs candidate prefix, parallelized loops per program and stratum). Today it parses only "optimized: parallelizing" lines.
  - Add: arms from a config file (S, L, P, O3, unlock arms), -g and -save-temps, -fopt-info-vec-all and -fopt-info-loop-all per TU, collection of parloops2-details dumps, and a JSON loop ledger with vector and parallel status plus reasons per loop.
  - Keep the same-prefix 0/0 control.
- tools/devcorpus/build.sh and programs.tsv:
  - add recipes for the 12 new programs;
  - add a domain or tag column so a new program carries a code-style stratum without changing the six-strata key.
- tools/devcorpus/stage_ns.py, stage_cb.py, compare.sh (S16-129/131 card workloads and exact comparators):
  - new stage_x.py for the new dozen;
  - a sampling mode (LD_PRELOAD profile-sigprof) for every corpus program.
- tools/corpus/profile-sigprof.c, profile-batch.sh, tools/s15_83.py collect (the S16-64 census collector):
  - generalize the program list from s15_77's recipes to devcorpus IDs;
  - pull S16-97 step 1 forward: unresolved-PC split by DSO and symbol, static single-caller join, exclusive vs inclusive seconds.
- tools/vec_triage.py (S12-19, joins vectorizer reasons to sampled source regions):
  - replace the hard-coded DEVELOPMENT tuple with devcorpus IDs;
  - feed parloops reasons through the same join;
  - move reason_for() onto the shared buckets.json taxonomy.
- New, small, beside reach.py: tools/devcorpus/buckets.json (taxonomy: regex -> bucket -> pass or file -> capability-matrix row -> ADR-0022 category -> existing ticket -> off-the-shelf flag), classify.py and rank.py.
- PHINIX runtime region report (S16-77 GOMP_KNC_1.0) in arm P separates "legal but priced out" from "forked". S16-132's overlap-count bug must be fixed or its rows flagged.
- S16-121 diagnostics:
  - until S16-121 lands, the pipeline parses dumps;
  - S16-121 then emits refusal reasons that use the same buckets.json wording, so there is one source of truth;
  - the unlock-arm results supply its "which upstream option unlocks this" table.
- S16-117 x64 intrinsic usage ranking: its per-program SIMD-path table (SIMDe tier vs scalar fallback) labels V13 loops.
- knc-twin and the model-first skill: per-region lower bounds and predicted gain for the top 20-30 regions, which give the recoverable fraction r_i. They are also required before any fix ticket picks a transformation.
- tools/gcc_build.py ISL_SLOTS (slot 3) for the Graphite legality-oracle arm.
- Host x86-64 GCC (upstream, already used in the strata audit) for the reference vectorizer arm on -save-temps .i files.
- card_run --benchmark --pack (validated by S16-74), canary-first batching, harness/waits.py for every card wait.
- autopar-capability-audit-2026-12-01.md rows 1-57 and autopar-audit-strata-2026-12-01.md rows 58-66 plus the X1-X13 table: the bucket-to-mechanism mapping and the off-the-shelf (ICC/SUIF/Polly/LLVM) column.

## Outputs

Deliverables:
1. docs/research/nonsci-corpus-candidates-<date>.md: 12 programs plus about 3 alternates. For each: name, URL, license, archive size, x64 character, workload, comparator, code-style stratum. Owner approval is needed before any download.
2. tools/devcorpus/ extensions: ledger-producing reach.py, buckets.json, classify.py, rank.py, stage_x.py, and new build.sh recipes. Each has a red-then-green test (the classifier on frozen message fixtures; the ledger same-prefix control).
3. .work/_shared/<ticket>/ledger/<program>.json: per-loop rows, as listed in pipeline Stage 3. Also a whole-corpus TSV.
4. docs/research/missed-opt-census-<date>.md:
   - per-stratum and per-program tables of the exclusive seconds share by primary bucket, with overlapping labels shown separately;
   - the U and L0 shares stated;
   - a bucket ranking table: breadth, x64 count, recoverable seconds by stratum, owning pass, matrix row, off-the-shelf flag, existing or new ticket;
   - per-bucket entry-gate evidence (ADR-0024 decision 3) and the generality pre-check (ADR-0020);
   - an "x64 vectorizes, KNC does not" list (backend gaps);
   - an "upstream option would unlock" list, handed to S16-121;
   - a list of research-class seconds (recurrences, indirect writes, pointer chasing) with the reasons.
5. An independent verifier's note on the hand-labelled top 30 loops and the knock-out confirmations.
6. A cumulative reach dashboard, rerun after every fix merge: loops newly vectorized or parallelized and hot seconds covered per stratum, against the Stage 2 baseline.
7. A card-time ledger. Estimate: about 50-60 programs x (S plain, S sample, P plain), plus exclusive confirmation runs. Target under about 4-5 card hours, canary first.

Risks to state up front:
- Non-scientific time is dominated by callees and libc, and loop-shaped time may be small. The inclusive join and the L0 bucket keep that visible.
- Many hot loops are uncounted while-loops with true dependences (parsers, pointer chasing). Expect a large P5/P11 share and report it honestly.
- C++ header loops repeat across template instantiations. Aggregate by file:line with an instantiation count.
- Dump size for large programs is handled by the two-pass compile.
- Packed sampling is for screening only. Shares above 5% are confirmed in exclusive runs.

## Ticket breakdown (as planned)

- WAVE 0 (now, in parallel; no card, no GCC slot)
- A0 [research, light; owner gate] Non-scientific candidate list. Facts are from public project, license and release pages only. 12 programs + 3 alternates across compression, media codec, crypto, text and search, KV store, interpreter, game AI, SAT, graph/layout and XML. For each: name, source URL, license, size, x64 features, workload, byte-exact comparator, code-style stratum. Exclude held-out units, existing corpus and panel programs, and population V candidates. Output: docs/research/nonsci-corpus-candidates-<date>.md, sent to the owner inbox via pm.py escalate for download approval.
- A1 [research/tooling, standard] Root-cause taxonomy and classifier. buckets.json covers buckets P1-P15, V1-V13, L0 and U. Each maps a regex to: owning pass or file, capability-matrix row (1-66), ADR-0022 category, existing ticket, off-the-shelf flag. classify.py assigns one exclusive primary bucket plus overlapping secondary labels. Build it from the opt-info and parloops2-details output of the 46 already-built corpus programs, and test it on frozen message fixtures. Done when: unclassified is under 10% of loops; the top 30 loops are hand-labelled and checked by an independent verifier. Host only.
- A2 [tooling, standard] Loop-ledger harness. Extend tools/devcorpus/reach.py with:
- arm configs (S, L with par=2 and lowest min-per-thread plus parloops2-details, P par60, O3, unlock arms -fno-math-errno, -flto, -DNDEBUG, aliasing/wrap removal, -ffast-math as category B);
- -g, -save-temps, per-TU -fopt-info-vec-all and -fopt-info-loop-all;
- a two-pass dump mode (details dumps only for hot TUs);
- per-loop JSON ledger plus TSV output.
Keep the same-prefix 0/0 control. Use a frozen installed prefix. Red-then-green test on two corpus programs.
- WAVE 1 (card and downloads; starts when A0 is approved and the gate-rerun card window allows)
- A3 [research, deep; card] Time attribution on the corpus.
- Generalize the S16-64 collector (profile-sigprof, profile-batch, s15_83 collect) to devcorpus IDs.
- Pull S16-97 step 1 into this ticket: unresolved-PC split by DSO and symbol, static single-caller join, exclusive and inclusive seconds.
- Stage S plain, S sample (packed screening) and P plain (exclusive) for C, G, B and H (H/G after S16-130), with N and S as a control. Canary first, one ordered card_run list.
- Confirm regions above 5% in exclusive runs.
Output: per-region seconds for every built program, plus the card-time ledger.
- A4a / A4b [build, standard; two engineers, 6 programs each] Onboard the approved new dozen. The lead downloads the archives with SHA256SUMS. Each engineer adds build.sh recipes (unedited where possible, switches recorded, x64 SIMD path recorded), stage_x.py workloads and comparators, and k1om lint. Done when serial vs par60 output is exact on the card. Same rules as S16-129/131: third-party code is untrusted, never run its scripts.
- A5 [research, standard; slot 3 read-only for Graphite] Reference and unlock arms.
- Host x86-64 GCC -O3 -march=haswell -fopt-info-vec-all on the S arm's preprocessed .i files of hot TUs. Tags: 'x64 vectorizes, KNC does not' or 'nobody does'.
- Graphite legality on loops L still refuses.
- Unlock-arm flips per loop.
Results go into the ledger as columns. Compile only.
- WAVE 2 (ranking; first cut on the existing corpus as soon as A1+A2+A3 land, second cut adds the new dozen)
- A6 [research, deep] Join, model and rank.
- Join ledger + A3 seconds + A5 columns + the PHINIX runtime report + the S16-117 SIMD-path table.
- Model the top 20-30 regions with model-first/knc-twin to get the recoverable fraction.
- Rank buckets by strata breadth (N x2), then x64-written count, then recoverable seconds share.
- Add per-bucket entry-gate and generality-gate evidence, and fix-ticket proposals that map to existing tickets.
- An independent verifier checks the knock-outs.
Output: docs/research/missed-opt-census-<date>.md. The lead then reorders the Wave 3 queue.
- WAVE 3 (fix tickets: the off-the-shelf ones start immediately in parallel with Waves 0-2; A6 reorders, adds or stops them. Each ticket reports ledger reach delta plus exact card outputs and end-to-end time on the programs where its bucket holds at least 5%, and shows no small-input loss)
- F-P2 [gcc slot gcc, standard] Integer reductions as written, category A at default flags: conditional, signed-in-unsigned, into memory behind an alias guard. S16-123 covers the histogram part. Off the shelf: ICC, SUIF. Serialized with F-P3, since both are in tree-parloops.cc.
- F-P1 [gcc-2, deep] Call effects: modref and pure summaries, errno-only libm calls, read-only string functions, the -flto arm. This is S16-111, re-scoped with ledger reach. Off the shelf: ICC -ipo, SUIF.
- F-P3 [gcc, deep; after F-P2] Array and global scratch privatization with last-value copy-out. This is S16-113. Off the shelf: SUIF, ICC.
- F-P8 [gcc-4, light] KNC x87 excess-precision invariant used inside the loop (row 63). Small, KNC only, high reach on N and G.
- F-P4 [gcc-2, standard; after F-P1] Nest shape: sibling inner loops in the nest builder (row 58), per-subscript self-distance, and a bounds-aware or Banerjee test where GCD gives up (row 2). Off the shelf: ICC, SUIF, Polly.
- F-P5/P6/P7 [gcc-4, deep; design first, opens only if A6 ranks it in the top 5] Loop-header versioning: hoist bound and base loads under an overlap check (row 59), niter and no-wrap assumption versioning (row 60), then range-check versioning (row 61). Off the shelf: LLVM, Polly.
- F-P9 [gcc, standard; experiments first] Outer-loop reach: parloops before unroll-and-jam and interchange, unswitching at -O2 in the acceleration mode, outer gate by total work coordinated with S16-141. Collapse (row 33) only if a gap remains. Off the shelf: ICC, Polly.
- F-V11 [gcc-3, standard] Outlined parloops reduction loops stay vectorizable (row 66). Today the parallel x87-scalar workers lose up to 8-16 lanes.
- F-V1 / F-V2 / F-V9 / F-V10 [gcc-3, deep, one at a time in A6 order] Vectorizer buckets: masked if-conversion (S16-60), narrow-integer IMCI converting loads (S16-50), compress/expand (S16-51), alignment versioning (S16-57). Each opens only with A6 evidence of at least 5% share in 2 or more strata.
- F-V5 [gcc-3, standard] KNC vectorizer cost and pattern gaps: loops that x86 GCC vectorizes and KNC refuses on cost or a missing pattern. Uses the S16-37 pattern-index approach and the S16-36 cost table, ranked by A5 and A6.
- F-P15 [gcc-4/runtime, standard] Foreign-thread core budget for autopar inside pthread or std::thread pools (row 64): card measurement first (X64/x24b), then a budget on the existing libgomp thread counter. Opens if A6 shows user-threaded programs in the hot set.
- F-P10 [runtime, routed to S16-141/S16-143 owners] Loops that are legal but priced out or inner-only in the new programs become pricing cases for the adaptive model. No separate mechanism ticket.
- F-P13 [conditional] Unpark S16-110 (exact first-hit search) only if A6 shows early-exit loops holding at least 5% in 2 or more strata.
- Research-class buckets (P11 recurrences, P12 indirect writes, L0 library time): reported by A6 with seconds. They go to the research pool or S19/S21 gates, not this sprint, unless A6 shows them dominating N or B.
- CLOSE [lead] Sprint exit: rerun the ledger and dashboard on the final head; integrated card timing on all corpus programs; held-out measured once; exit assessment of reach, seconds covered and end-to-end gains per stratum, with misses stated.
