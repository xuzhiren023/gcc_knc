# ADR-0023: GCC compatibility and zero additional learning

Status: accepted (owner policy, 2026-11-28). Reviewed against the GCC 16 source on `knc` 3a1c541f8d7 before commit.
Related: ADR-0003 (FP contract), ADR-0006 (portable shared i386 code), ADR-0014 (vector math), ADR-0020
(Milestone B gate), ADR-0021 (`-mphinix`), ADR-0022 (numerical categories).

## Policy (owner, in substance)

- GCC-KNC preserves established upstream GCC option semantics wherever they apply.
- Existing GCC options are sufficient to authorize the corresponding KNC-specific mechanisms. This covers floating-point
  reassociation, parallel reductions, reciprocal transformations, contraction, vectorization and automatic
  parallelization. Users never need to learn proprietary KNC flags to get an optimization that a standard GCC option
  already authorizes.
- PHINIX (`-mphinix`) is primarily a hardware-acceleration and execution-selection profile. It respects the numerical
  and programming semantics the developer selected, including explicit optimization overrides.
- A new KNC-specific option is introduced only when existing GCC options cannot express the required behaviour.
- Experimental parameters stay available for development, diagnostics and ablation. Ordinary users never need them to
  get validated production optimizations.
- Transformations that replace numerical algorithms, or that go beyond what existing GCC options mean, need separate
  explicit authorization.
- Familiar GCC diagnostics stay, including `-fopt-info`. PHINIX summaries supplement them.
- The goal: a GCC developer moves source, build configuration and optimization knowledge to GCC-KNC with minimal
  change.

## Decision

1. **Authorization comes from the upstream option, with upstream's meaning.** The table states what upstream GCC 16
   does and where GCC-KNC differs today. Every difference is either a named exception (point 2) or a gap for S16-81.

   | Mechanism | Upstream authorization and meaning | GCC-KNC today |
   |---|---|---|
   | Vectorization, masked tails, KNC vector lowering | `-O2`/`-O3`, `-ftree-vectorize` and its `-fno-` forms, `-fvect-cost-model` | As upstream. |
   | Automatic parallelization | `-ftree-parallelize-loops=N`: a fixed N (`num_threads(N)`). Bare `-ftree-parallelize-loops`: the worker count is chosen at run time, by `OMP_NUM_THREADS` or the runtime's processor count. | Bare form: S15-88's adaptive worker choice belongs here, and an explicit `OMP_NUM_THREADS` wins. `-mphinix` would add the bare form once the owner admits autopar (ADR-0021 point 4). |
   | Run-time serial fallback (guards) | Upstream parloops' iteration guard (`--param parloops-min-per-thread`). | Plus the S15-93 alias-range guard (generic, all targets; `--param parloops-max-alias-checks`) and S16-12's KNC `omp_in_parallel` test. All are category A (ADR-0022) under the same authorization. S16-68's work guard refines the iteration guard. |
   | FP reductions in parallel loops | Float `+`, `*`, `-` reductions need `flag_associative_math` after toplev's reset: `-fassociative-math` with `-fno-signed-zeros -fno-trapping-math`, or `-funsafe-math-optimizations`, `-ffast-math`, `-Ofast`. FP min/max and integer reductions need no FP flag. | As upstream. KNC also refuses loops that would round x87 excess precision differently; this is category A safety, not a new authorization. A deterministic fixed tree (ADR-0022 category B) is an implementation choice under the same authorization. |
   | Reciprocal and rsqrt forms | Vector SF estimates plus Newton need `-funsafe-math-optimizations`, `-ffinite-math-only` and `-fno-trapping-math` together (that is, `-ffast-math`) when optimizing for speed. The default `recip_mask` enables the vector forms; `-mrecip`/`-mrecip=` adds or removes forms, and `-mno-recip` turns them off. `-freciprocal-math` alone allows only the middle-end `a/b` to `a*(1/b)` fold. Upstream has no DF estimate. | Not built. KNC div/sqrt are always correctly rounded (a missed optimization, not a violation). S15-53 must follow the upstream conjunction and `recip_mask`. A V8DF estimate goes beyond upstream and needs a point 5 justification. |
   | FMA contraction | `-ffp-contract=` | As upstream. |
   | Prefetching | `-fprefetch-loop-arrays` and its `-fno-` form. Upstream x86 enables it at `-O3`/profile-use for tunings that benefit. | `-march=knc` enables it at `-O2` (a target default, like an upstream `-mtune` choice). Distances come from the card tuning (`-mknc-card=`, `--param=knc-prefetch-*`), not from `--param prefetch-latency` (point 2). |
   | Vector math library calls | Upstream uses `-mveclibabi=` libraries only under `-funsafe-math-optimizations`, and libmvec only under fast-math. | **Named exception** (point 2): `-mveclibabi=knc` is the KNC default and binds under `-fno-math-errno` alone (Fortran's default). |
   | Algorithm replacement (ADR-0022 category C) | Nothing in GCC authorizes it. | Separate, explicit, application-specific authorization (ADR-0022). |

2. **Named exceptions, each with its justification:**
   - **Vector math without unsafe-math (ADR-0014).** Upstream gates SVML and ACML on unsafe math because they lose
     accuracy and IEEE behaviour. `libknc_vmath` keeps scalar-libm-class accuracy (within 1 ULP, round to nearest)
     and IEEE special values. Two functions are above 1 ULP: double `erf` (1.05) and `erfc` (1.75). S16-81 decides
     whether those two bind only under `-funsafe-math-optimizations`.
   - **Prefetch on at `-O2` under `-march=knc`, with distances from the card tuning.** This is a target default,
     measured in M2/M4. The distances follow the card model, which upstream's `--param prefetch-latency` cannot
     express.
   - **The `-O2` vectorizer cost model is `cheap` under `-march=knc`, not upstream's `very-cheap`** (S8-09:
     alias versioning and masked epilogues at `-O2`; `i386-knc.cc`). A target default recorded by S16-81's audit
     (2026-11-29). An explicit `-fvect-cost-model=` always wins; S16-81's matrix checks it.
   - **`-mphinix` adds `-fprefetch-loop-arrays` at any `-O` level** (its documented bundle), so `-mphinix -O1`
     prefetches where `-O1 -march=knc` does not. Explicit `-fno-prefetch-loop-arrays` still wins. Pinned by S16-81.
   - **`-mphinix` no longer turns on `-fopenmp`** (owner decision, 2026-11-28: "Remove fooenmo"). This reverses
     S15-87 (2026-11-21). OpenMP pragmas and C++17 parallel algorithms run only when the developer asks for
     `-fopenmp`. Compiler autopar links libgomp itself. Implemented by S16-82.

3. **KNC options, classified** (inventory at `knc` 3a1c541f8d7; S16-81 completes it):
   - **Production identity and driver options:**
     - `-march=knc`, `-mtune=knc`;
     - `-mphinix`, `-mphinix-banner`/`-mno-phinix-banner`, `-mprogress`;
     - `-mknc-card=` (auto-detected under `-mphinix`);
     - `-mknc-huge-alloc`;
     - `-mveclibabi=knc` (a new value of an upstream option);
     - the warning `-Wknc-unsafe-cbrtl`.
   - **Documented tuning parameters** (optional hints with no upstream equivalent, like upstream's
     `--param l1-cache-size`): `--param=knc-threads-per-core`, `knc-prefetch-l1-distance`, `knc-prefetch-l2-distance`.
     `-mknc-card=` sets them. Users may give them; nothing requires it.
   - **GCC-KNC additions to generic option files:**
     - `-floop-column-walk` (on at `-O3` under KNC; a production default needing a point 5 justification, recorded by
       S16-81);
     - the new generic `--param`s: `parloops-max-alias-checks`, `prefetch-unknown-trip-unroll`,
       `vect-masked-epilogue-min-niters`, `tablejump-index-reg`, `ldist-keep-vector-loops`, `cunrolli-grow-size`,
       `colwalk-min-stride`, `colwalk-tile-bytes`, `colwalk-tile-rows`.

     S16-81 classifies each.
   - **Experimental, development and ablation only:**
     - `-mknc-indexed-prefetch`, `-mknc-per-thread-integer-costs`;
     - `--param=knc-mask-gpr-move-cost`, `knc-short-loop-cost`, `knc-small-nest-slp`, `knc-indirect-prefetch-min-trips`,
       `knc-indirect-prefetch-min-span-kib`;
     - S15-88's development switch for the S16-69 gate.
   - **On by default under the upstream authorization:** `-mknc-indirect-prefetch` (at `-O2` and above, not `-Os`,
     only with `-fprefetch-loop-arrays`).

   When a mechanism behind an experimental switch passes its gate, it becomes the default under its upstream
   authorization: indexed prefetch under `-fprefetch-loop-arrays`, autopar under `-ftree-parallelize-loops`.

4. **Explicit overrides win.** Every part of `-mphinix` yields to an explicit user setting of the same upstream
   option, given before or after it, as S8-16 already does. That includes `-O` levels, `-fno-tree-vectorize`,
   `-fno-prefetch-loop-arrays`, `-ftree-parallelize-loops[=N]`, `-fno-openmp`, `OMP_NUM_THREADS` and the FP options.

5. **A new KNC option needs a written justification** in its ticket. It must name the upstream options considered and
   why they cannot express the behaviour. The lead reviews this.

6. **Diagnostics.**
   - KNC transformations report through GCC's optimization records: `dump_printf_loc` with `MSG_OPTIMIZED_LOCATIONS`
     or `MSG_MISSED_OPTIMIZATION`, from a pass that has an optgroup.
   - Prefetch and autopar records go in `-fopt-info-loop`; masked tails, vector math and SLP in `-fopt-info-vec`.
   - Today the prefetch pass emits no records, so adding them is a follow-up.
   - Lowering done at RTL expansion (KNC div/sqrt sequences) has no optgroup. It is listed as not reportable unless a
     later ticket adds a record at the GIMPLE decision point.
   - The PHINIX compile summary (S16-76) counts at the same sites that emit the records.

## Consequences

- **ADR-0020 Milestone B:** the "experimental KNC flag" is a development control for the gate. Production autopar is
  bare `-ftree-parallelize-loops` (run-time worker choice), and `-mphinix` after the owner admits it.
- **ADR-0022 category B:** activation is through the upstream options in point 1. A dedicated KNC option only if they
  cannot express a needed contract (point 5).
- **ADR-0021:** read with points 1 to 4. `-mphinix` is the execution-selection profile and respects overrides.
- **S16-77's region table and counters** are emitted only under `-mphinix`. Plain `-ftree-parallelize-loops` output
  keeps its upstream shape.
- **S16-81 audits compliance.** Its check is green on today's tree, with an expected-gap list keyed to follow-up
  tickets.
