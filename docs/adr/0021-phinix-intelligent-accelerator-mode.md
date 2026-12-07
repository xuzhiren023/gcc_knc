# ADR-0021: `-mphinix` is GCC-KNC's intelligent accelerator mode

Status: accepted (owner, 2026-11-28, from the consultant's response on `-mphinix`, which the owner forwarded).
Related: ADR-0003 (FP contract), ADR-0017 (whole-card metric), ADR-0020 (automatic whole-card acceleration),
S8-16 (the flag, banner and progress bar), S15-87 (`-fopenmp` in `-mphinix`).

## Context

- `-mphinix` today is "one flag for the measured best set" (S8-16, owner 2026-11-10). It is `-O3` plus the KNC
  defaults, `-fno-math-errno` and `-fopenmp` (`docs/gcc-knc-flags.md`).
- It must win the best median on the M4 corpus, with no program more than 5% slower than `-O2 -march=knc` unless
  the cause is known.
- It does not turn on automatic thread parallelization (ADR-0020 "Why"; ADR-0017 amendment 1). There is no
  `-ftree-parallelize-loops` in the expansion.
- On a terminal it prints the rising-phoenix banner.

The owner wants `-mphinix` to be more than a set of aggressive flags. It should be the reason someone would want to
own a Xeon Phi again.

## Decision

1. **Three user experiences.**

   | Mode | Purpose |
   |---|---|
   | `-O2` | Reliable general-purpose compilation with KNC support. |
   | `-O3` | Aggressive but standards-compliant code optimization. |
   | `-mphinix` | Automatically use the whole accelerator wherever it is legal and profitable. |

2. **Intelligent, not indiscriminately aggressive.**
   - `-mphinix` never silently gives up numerical correctness. It stays inside ADR-0003: no `-ffast-math` and no
     part of it except `-fno-math-errno`.
   - A transformation that changes historical rounding joins `-mphinix` only through ADR-0020 decision 8 (stated
     class, independent bound, program verification, owner turns it on). The compile summary names it (point 6).
   - Floating-point reductions are reordered for parallel execution only where the user permits it. Permission comes
     either from flags (`-ffast-math`, or `-fassociative-math -fno-signed-zeros -fno-trapping-math`; GCC ignores
     `-fassociative-math` alone while signed zeros or trapping math are in effect) or from the source (OpenMP
     reduction clauses, C++ `std::execution::par`/`par_unseq` reductions, which `-fopenmp` in `-mphinix` runs in
     parallel).
   - Running serially when parallel execution would be slower is part of the mode, not a failure of it.

3. **What `-mphinix` coordinates over time.** Each part joins the expansion only after its own gate, under one of two
   bars:
   - **Serial and code-generation parts** (vectorization, selection, scheduling, prefetch, loop restructuring) use the
     S8-16 bar on the M4 corpus: best median, and no program more than 5% slower than `-O2 -march=knc` unless the
     cause is known.
   - **Parallel and worker-selection parts** use ADR-0017 rule 4 and the ADR-0020 Milestone B gate, with no "cause
     known" escape:
     - no small-input loss above 5% against the same build with autopar off;
     - within 5% of the best fixed worker configuration;
     - exact outputs;
     - selection regret reported (amendments 1 and 2).

   | Part | Status (2026-11-28) |
   |---|---|
   | Automatic IMCI vectorization | In `-mphinix` (`-O3 -march=knc`, vector math through `libknc_vmath`). |
   | KNC instruction selection and scheduling | In. S16-75 (class B scheduler defect) is being fixed. S16-61's tables wait for it. |
   | Automatic many-core parallelization | In, since S16-238, with adaptive worker selection. `-mphinix` adds the bare `-ftree-parallelize-loops` form; `-ftree-parallelize-loops=N`, `-fno-tree-parallelize-loops` and `-mno-knc-adaptive-autopar` override it. |
   | Adaptive worker-count selection | Not in. S15-88 (ready, not started) chooses the worker count, and S16-68 shares its cost model. |
   | Prefetching and memory optimization | `-fprefetch-loop-arrays` is in. S16-49's indexed prefetch is merged but opt-in (`-mknc-indexed-prefetch`); it joins only with application-level evidence (ADR-0020 amendment 2 point 4). |
   | Loop-nest restructuring and dependency analysis | Milestone C candidates, not chosen yet (S16-72 and S16-73 drafts, chosen from S16-64/S16-65 numbers). Graphite only as a dependence oracle; S15-59 is parked. |
   | Runtime-assisted specialization | Run-time guards only (next row). S15-108 is research. S15-46 is a parked ticket on lane gcc4. |
   | Automatic serial fallback | In, since S16-238: the adaptive selector declines unprofitable visits (S16-68, S16-141, S16-226), and S16-239 removes the per-visit decline cost. |

4. **Joining `-mphinix` stays the owner's decision.**
   - The owner's stated intent is that `-mphinix` is where automatic parallelization and adaptive worker selection
     belong. The decision itself remains the owner's, as ADR-0020 says.
   - When S16-69 passes, the lead sends the gate result to the owner's inbox with a recommendation, and the owner
     turns it on.
   - Milestone C's mechanisms join the same way, each after its own gate.
   - ADR-0017 amendment 1's earlier join condition (S15-96 merged, S15-88 choosing without a user N, at most 5%
     small-input loss) is part of what S16-69 tests. It is not a separate route into `-mphinix`.

5. **`-mphinix` is the flagship and the final performance acceptance target.**
   - Once a mechanism has joined `-mphinix`, its headline number is measured at `-mphinix` on the whole card
     (ADR-0017), with labels, against two baselines:
     - GCC 5.1.1 at its faster of `-O2` and `-O3` per program, one worker (ADR-0017 amendment 1a);
     - GCC-KNC `-O2`, one worker.
   - Before joining, M6a's own metrics stand: the mechanism behind its experimental flag against the same GCC-KNC
     with autopar off, on population B (ADR-0020). The `-mphinix` row is reported beside them and does not replace
     them.
   - This amends ADR-0017 amendment 1's headline row.
   - `-O2` and `-O3` keep their own gates as the dependable baselines: x86 identity, exactness, ADR-0003 and no
     regressions.
   - Release acceptance (M7) includes the `-mphinix` whole-card panel result.

6. **The banner reports what the compiler actually did** (S16-76).
   - The rising-phoenix banner and progress bar stay as they are (S8-16).
   - On a terminal, a `-mphinix` invocation that ran at least one compiler proper prints a summary at its end. The
     counts come from the passes themselves:
     - IMCI-vectorized loops;
     - automatically parallelized regions;
     - guarded parallel paths (with a serial fallback);
     - memory optimizations;
     - worker selection;
     - numerical semantics.
   - The numerical-semantics line says "Preserved" only when the effective per-function options (including those set
     by pragmas and attributes) relax nothing and no decision-8 transformation was applied. Otherwise it names each
     relaxation, each decision-8 transformation, and any parallel FP reduction the source requested.
   - The summary closes with the owner's lines: "GCC-KNC PHINIX / A second spring for Knights Corner / Compile
     ordinary code. Unleash extraordinary hardware."
   - It follows the banner's rules: terminal only, and never under `-###`, `-v`, `-E`, `-o -` or make's jobserver.
   - It never changes the exit status, diagnostics or any output file, including objects built with `-g` or
     `-frecord-gcc-switches`.

7. **A runtime report says what actually ran** (S16-77).
   - With an environment variable set, the program prints at exit, per compiler-generated parallel region:
     - how often it ran parallel or serial, and why;
     - the worker counts chosen;
     - the time spent.
   - When the variable is unset, the cost is one load and one predictable branch per region entry.
   - It gives S16-69's selection-regret scorecard per-path evidence when it lands first. S16-69 does not depend on it.

## Consequences

- ADR-0020's rule that joining `-mphinix` is the owner's call after S16-69 stands. ADR-0017 amendment 1's join
  sentence and its headline row are amended by points 4 and 5.
- `docs/gcc-knc-flags.md` keeps describing what `-mphinix` does today and points here for the direction.
- **S16-76 and S16-77 are diagnostics.** They answer ADR-0020 decision 6's proposal questions in their tickets. They
  take a free GCC slot before sprint 17 (Milestone B and C) work, because sprint 16 closes first (owner 2026-11-29,
  ADR-0020 decision 11), and S16-77 comes before S16-76 (S16-76 depends on S16-77).

**Read with ADR-0023 (2026-11-28).** `-mphinix` is primarily a hardware-acceleration and execution-selection profile. Every part of it is authorized by an upstream GCC option and yields to explicit user overrides. Mechanisms admitted to it become defaults under their upstream authorization, never behind a KNC flag users must learn.

**Owner decision (2026-11-28, ADR-0023).** `-mphinix` no longer turns on `-fopenmp` ("Remove fooenmo"). OpenMP pragmas run only when the developer asks for `-fopenmp`. S16-82 implements it, and until it lands the Context section above describes the old expansion.

**Owner decision (2026-11-28): "Autopar join mphinix".** This settles point 4. When S16-69 passes, autopar and adaptive worker selection join `-mphinix` with no further owner step: `-mphinix` adds the bare `-ftree-parallelize-loops` form (ADR-0023). Until the gate passes they stay out. Milestone C mechanisms join under the same gate rule.
**Point 4 status (2026-12-04, lead).** The owner authorized the join on 2026-11-28, conditional on S16-69. C2 passed at `ce1f78844d1`: every output exact; the small-input rule met under the 2026-12-02 waivers; regret median 1.2%, p90 12.3%; population B 1.76x. Three scorings agree. S16-145 then measured a per-visit decline cost on ordinary programs that do not fork: C1 +37%, C5 +13%, G4 +8%. The owner decided on 2026-12-04 to hold the default until S16-239 fixes that cost, with the default shipped as is if the fix runs over about 2 days. S16-238 therefore merges together with S16-239. On 2026-12-04 the owner chose to ship ("A"). S16-239 fixed C1 (paired F/C 1.333 → 0.967) and the width-3 decline (0.995). A matched-placement recheck found that most of the small-input "zero-visit" gap came from unmatched panel placement; PB-atax small still has about +1.2 ms. C5 (dlib, +8.7%) and G4 (acados, +6–8%) remain slower. The cause is worse serial code generation around the added parallel version (larger frames, spills, memory-resident induction variables), not runtime decisions, and the fix is a design change to keep the serial path undisturbed (follow-up ticket). The default ships with these as known regressions.


## Amendment 2026-12-03: -mphinix is bit-identical to -O2 (owner)

The owner set the goal of `-mphinix`: "a one-toggle flag to keep result exact while gaining most optimization", for users with little IMCI knowledge. On the owner's decision ("make it bit identical"), `-mphinix` no longer adds `-fno-math-errno`. It adds no numerical option the user did not ask for (see the correction below). Users who want vector math for `exp`/`log`/`pow`-class loops add `-fno-math-errno` or `-ffast-math` explicitly. Point 2's "except `-fno-math-errno`" is withdrawn. Implementation: S16-223.

## Correction 2026-12-03 18:08 EST: exact semantics, not bit identity (owner)

The S16-223 review showed that `-mphinix` cannot match `-O2 -march=knc` bit for bit on KNC. Scalar FP runs on x87 with excess precision, which is GCC's default for C, C++ and Fortran there, so any code generation change can move the last bit. Three sources of such changes were found:
- the implied `-O3`, through unrolling plus constant folding;
- autopar itself, through a different spill in a non-parallel loop (S16-213, Phantom);
- `-O3` loop transforms that let a few more loops of the side-effect-free functions (sin, cos and the like) bind to `libknc_vmath`.

The owner chose **"exact semantics"** and declined the alternative of strict bit identity. `-mphinix` keeps the numerical rules of `-O2`:
- no `-ffast-math` and no part of it, including `-fno-math-errno`;
- no reassociation and no FP-changing transformation the user did not opt into;
- vector math only where `-O2`'s own binding rule allows it, that is the side-effect-free functions, or after an explicit `-fno-math-errno` or `-ffast-math`.

Results are correctly rounded IEEE operations. They may differ from plain `-O2` in the last bit, as GCC's `-O3` does on any x87 target. Whether `-mphinix` should also imply `-mpc64` (x87 rounding to double) is open, pending S16-213's measurement.

**Owner, 2026-12-03 ~18:2x EST, on `-mpc64`: "ship it, opt-in".** S16-213 measured on the card that `-mpc64`, which sets x87 rounding to double precision, makes Phantom serial and par60 bit-identical with no speed cost (-0.42% / +0.13%). Results still differ from the default build in the last bit. KNC libgcc will ship the crtprec startup files (S16-213), and the docs will present `-mpc64` as the switch for reproducible serial-vs-parallel results. `-mphinix` does not imply it, so long double keeps 64-bit precision by default.

