# Repeated inputs in the development corpus

## Model

One invocation of a particular call or inner search is the unit of work.
Use the 32-invocation byte-equality history and measured host costs defined in
[S16-185](s16-185-repeat-inputs.md). The compared runs' workload dimensions must
match before comparing seconds. S16-149 is still pending. Region shares,
native bounds, native times, utilization ratios and whole-program gains are
unknown. This screen changes no compiler heuristic.

| Term | Prediction before the host runs | Evidence that would change the decision |
|---|---|---|
| Whole-call elimination | Zero seconds for unreachable calls, frees, or required writes with no reusable computation | An executed edge with an expensive invariant read set and identical effects |
| Last-32 reuse | At most the compute seconds on hits, less lookup on every invocation and exact replay on hits | A directly timed, exact candidate beating its ordinary path by over 20% |
| Incremental work | A changing outer index alone does not establish changing bytes. A repeated subrange alone does not establish that the remainder can be updated cheaply | A measured unchanged subset, a legal update and positive net seconds |

For Sedov, ordinary triangle mesh refinement, numerical image inference and
TSV tree training, predict the optional physics, mesh construction, Unicode
and JSON-object paths will be cold. Distinguish cold paths from cheap calls
and from ineligible calls whose effects still have to execute. BLIS ships
as an archive in this corpus, so record the workload used for its host probe.

The G2 Rosenbrock solver calls the same generated rate update from its
function and Jacobian evaluations (corpus_Integrator.c, lines 1310 and
1332). With constant temperature and concentration scale, predict that
reusing the unchanged rate slots and re-evaluating the sunlight-dependent
slots will beat rebuilding the 211-slot table. Price the ordinary update,
whole-key reuse and this partial update on the same sequence. Require
bitwise equality after each update. Measure the dirty input at both edges.
The predicted native seconds remain unknown. A mismatch in flags or errno
would restrict any follow-up to code where those effects are unobservable.

B10 calls the HTTP request parser on every growing prefix. Predict that the
parser's existing previous-length argument can save scanning on the staged
append-only, valid stream. Compare consumed lengths at every call and every
returned slice on complete requests. Early errors and partial outputs would
need independent proof for a general transformation.

In MFEM triangle refinement, neighboring elements can revisit a shared edge.
Price mesh.cpp:10263 using the two **ordered** vertex coordinate pairs and
both output coordinates. Predict low recovery from a 32-entry ring because
two adds and scaling are cheap and adjacent faces may reverse the endpoints.
Keep the two example meshes separate.

## Caller ledger

[All 68 source edges](s16-186-callers.tsv) have individual dispositions. Calls include the compulsory first miss. Previous and last32 count exact input repeats on a live value trace. Static zeros follow from the executable, preprocessing or workload selection. A run with no calls also has zero hits. The ledger labels the evidence for each. H1's recursive release needs different accounting because the lifetime of the object being released is observable. G has no inherited caller nomination.

Phantom's counters ran in both Sedov setup and evolution. MFEM ex1 and ex2 used the staged square-disc and beam-tri meshes. dlib emitted 256 labels. LightGBM trained 16 trees and predicted 8,192 rows. RAMSES consumed free-list head 1 at refine_utils:83 and heads 2 through 9 at :95. One differing mandatory field suffices to rule out whole-input equality. The 32 N6/N12/N13/C3/B2/B4/B6 exclusions and the four priced Opus edges retain the S16-185 evidence.

H1's serial generic BLIS proxy ran three 512×512×512 double GEMMs. At bli_thrinfo.c:124 it recorded 21 recursive frees, zero adjacent pointer repeats and 14 last-32 address hits. Recycled addresses still refer to separate allocations that must each be released. At :283 the debug printer recorded zero calls.

## Nested loops and searches

The scan starts from every eligible optimized diagnostic filename in the 60 archived build logs. It drops the short-trip requirement. Each row in `.scratch/nested-search.tsv` gives the file, loop extent, nearest enclosing loop, recognized induction variables, first uses, conditions, exits and named search calls. Multiple loops can share a source line. Search counts include early-exit candidates and overlap the nest counts. A lack of outer-index text cannot establish invariance through pointers, globals, callees or macros. Unresolved diagnostic names, unsupported syntax and build failures limit coverage.

| Stratum | Resolved files + source-only files | Unresolved names | Nested loops | Inherited sites | Search leads |
|---|---:|---:|---:|---:|---:|
| N | 644 | 7 | 2,937 | 50 | 826 |
| S | 741 | 7 | 8,387 | 182 | 914 |
| H | 335 + 1 | 0 | 1,157 | 2 | 391 |
| C | 699 | 128 | 1,937 | 17 | 746 |
| G | 1,119 + 1 | 10 | 6,336 | 15 | 997 |
| B | 107 + 5 | 0 | 750 | 2 | 1,201 |

MFEM contributes 5,056 nests across 227 files, including all 147 inherited coordinates, and 421 search leads. For example, mesh.cpp:10259 selects the endpoints of each triangle edge before averaging at :10263. The quadrilateral alternative at :10283 has a different edge table. The six ncnurbs.cpp seeds require patch topology absent from these meshes. In batchitrans.cpp:525,529 the short loops initialize output arrays each inverse iteration. In tensor.hpp:1013 the outer index selects a different row of the matrix. These source facts distinguish required writes and varying addresses from computations worth tracing.

Beyond the seed in N6, pamscale.c:1427 reads a source pixel at the horizontal tap and vertical scanline slot. Repeated filter weights alone cannot eliminate that accumulation. H8 pitch.c:381 shifts its second sample window with the outer lag and is on the fixed-point branch. C6 bin.h:101,107 compare two bin-mapper tables up to the first mismatch. A valid key would need both table contents. G2 corpus_Integrator.c:579 nests solver stages under a changing step size and reaches both rate updates. B10 picohttpparser.c:205,425 scans for a complete header before parsing when the prior prefix length is supplied.

## Recoverable host seconds per workload

Within each stratum, the best directly priced policies appear first. Zero means no net saving demonstrated for the measured policy. Unpriced lexical leads have unknown seconds. S16-149 has no region seconds for these runs. Host seconds from different workloads and overlapping alternatives cannot be summed.

| Stratum | Ranked sites or alternatives | Seconds per host workload |
|---|---|---|
| N | N6 Lanczos 64-slot cache, then N10 ordered dots at 239 and 265 | 0.00136–0.00138 for N6 and 0 for both dots |
| S | S6 edge average at 10263 on each mesh, S10 limiter at 363, both grid allocations and cold caller edges | 0 for the tested policies |
| H | H8 pulse reductions at 113,115,117,119 and H1 cleanup/debug | All 0 |
| C | C8 serializer at 405 and C3, C5 and C6 nominated edges | All 0 |
| G | G2 rate table at 1310 and 1332 combined (partial update, then whole last-key reuse), followed by G2 WAXPY at 627,632 | 0.01331–0.02537 partial, 0.00565–0.01472 whole and 0 for WAXPY |
| B | B10 previous-length search and B2 live parent reduction at 335 | 0.0000061–0.0000480 for B10, unresolved at the 20% gate. B2 gave 0 |

G2's final GCC-KNC optimized dump retains both Update_RCONST calls at depth zero in their respective wrappers. The outer solver supplies the repetition. Host counters found 5,466 calls at :1310 (2,393 previous, 2,444 last32) and 698 at :1332 (165 previous, 185 last32). Across the interleaved stream 2,574/6,164 repeated the immediately preceding whole key. Temperature and concentration scale stayed bit-identical on all 6,163 transitions. Of the 210 assigned slots, only 30 depend on sunlight. Slot 149 is initialized separately. The full table remained untouched between updates. Those are observations on this input.

Four alternating host replay pairs took 0.01347–0.02554 s ordinary, 0.00782–0.01272 s whole and 0.000160–0.000171 s partial. Each replay started from the observed incoming table and compared all 211 slots after every update in its correctness pass. With initially clear flags, masked exceptions and errno zero, final flags or errno differed on 2,574 whole and 2,621 partial updates. The effect check measures neither trapping modes nor all rounding modes. Concurrent host builds contributed timing uncertainty. No KNC time or machine utilization was measured.

For the separate 32-entry rings, gross hit compute minus lookup and stores was 0.00662 s at :1310 and −0.000114 s at :1332, before output replay. The direct last-key and partial-update trials above retain the destination and share state across both edges.

S6 ex1 made 39,270 edge averages and ex2 made 4,080. Neither had a single ordered 32-byte input-key hit within 32 invocations. Baseline work at the site was 0.001874 s and 0.000280 s respectively. Unordered geometric edge identity would require a separate proof of FP equivalence.

B10 consumed 512 complete requests over 2,048 parser invocations, including 1,536 extensions of the same prefix. All statuses and complete-request slices matched. Across four alternating pairs (128 fixture replays per timed arm), one pair saved only 5.5%. The candidate uses the parser's existing API. Valid-input equivalence cannot justify delaying errors or suppressing partial output writes on other inputs.

## Decisions and implementation drafts

1. **Compile-time hoisting/CSE — no-go.** No newly priced edge has both an unconditional invariant read set and unobservable effects in the existing compilation. S16-185's LTO and IPA pure/const controls found no new qualifying call. Repeated values at run time do not prove invariance.
2. **Run-time reuse — conditional go to prototype.** Draft a last-value specialization for costly computations with a small, proven read set. Use N6 weights and the G2 rate update as separate development cases. Compare lengths and bytes, callee binding, live outputs and destination lifetime. Elide stores only with proof the destination still holds the result. Keep history local to one invocation or thread. Reject volatile/atomic, escaping shared state, allocation, I/O and unknown effects. Preserve signed zeros, NaN payloads, rounding, exception flags, traps and errno or fall back before evaluation. Acceptance requires differential strict-mode tests and positive net target seconds on eligible paths. Ordinary strict G2 currently fails the effects gate.
3. **Incremental recomputation — conditional go to prototype.** Draft dependence partitioning for straight-line multi-output updates with independent input groups. G2 supplies 180 assigned outputs independent of sunlight and 30 solar expressions. Track source and destination clobbers, including aliases, calls and cross-thread observers. Recompute in original order on a changed group. Preserve each store and every FP/errno effect unless proved unobservable. Exclude volatile/atomic accesses and side-effectful callees. Fall back on invalidation or unproved FP behavior. Require matching outputs and effects under changing inputs and alias writes, then price both the guard and the update on target. B10's prior-length shortcut stays workload-specific.

## Reproduction

The complete per-loop output is staged at `.work/_shared/S16-186/nested-search.tsv`. From the worktree, run the bundled Cygwin Python through `tools/run.py` with `tools/devcorpus/repeat_nests.py` or `tools/devcorpus/repeat_callers.py PROGRAM` (S3, S6, S6-edges after S6, S10, H1, C5, C6). Both accept `--seed`. To regenerate the seed, redirect S16-184's `small_loops.py --shared ../_shared` to a local TSV and give the scanner its directory with `--parser-dir`.

Run `tools/devcorpus/repeat_rates.py` for G2. For B10 compile `tools/devcorpus/repeat_search.c` and the staged picohttpparser.c with host GCC, `-O2` and the parser's include directory, then pass `../_shared/S16-131/card/B10/requests.http` to the executable. Logs are under `.work/_shared/S16-186/run-state/logs/s16_186_*`. The final scanner log is `s16_186_nested_evidence-20261202-013120.log`. The C6 host link required its bundled nanoarrow archive members, MFEM needed its Cygwin infinity constant at two unrelated sites, and BLIS configure needed the explicit Cygwin Python path.
