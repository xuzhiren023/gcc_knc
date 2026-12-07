# GCC-KNC supplemental assessment: automatic many-core parallelization

Lead's answer, 2026-11-28 (Eastern). This is a read-only evidence sweep, corrected after a fact check and an overclaim review. Nothing was built, nothing ran on the card, and no file was changed.

**Labels:**
- **FACT**: checked at the source (file:line, log, ticket or commit).
- **HYP**: an inference.
- **UNKNOWN**: there is no evidence.

**Key to the arms:**
- **"one" / "one_o3"**: GCC-KNC at `-O2` or `-O3 -march=knc`, one worker, autopar off.
- **"donor" / "donor_o3"**: GCC 5.1.1 serial at `-O2` / `-O3`. The panel has no GCC 5.1.1 parallel arm, either autopar or source OpenMP (`tools/s15_90.py:15-19`).
- **"fixed60"**: `-O2 -march=knc` plus `-fopenmp` for panel OpenMP recipes or `-ftree-parallelize-loops=60` for serial recipes (`tools/s15_90.py`). MilkyWay used the serial recipe for this arm, although its source contains OpenMP.
- **"phinix_par60"**: `-mphinix -ftree-parallelize-loops=60`.
- **"choice"**: `-mphinix` alone.

Panel source: `.work/_shared/S15-90/head-results.md` and `tools/s15_90.py`.

## Corrections to the questionnaire's premise

1. **Automatic thread parallelization is not on in the shipped configuration.**
   - **FACT:** `-ftree-parallelize-loops` is off by default.
   - **FACT:** `-mphinix` adds `-O3`, prefetch, small-loop unrolling, cacheline alignment, `-fno-math-errno` and `-fopenmp`, but not autopar (`.work/_shared/gcc/gcc/config/i386/linux-k1om.h:108-122`).
   - **FACT:** On 2026-11-22 at 20:48 the lead decided that autopar "stays off in -mphinix until S15-88's cost model" (`work/tickets/S15-87.md:54`).
   - **FACT:** S15-88 is `ready` and has not started (`work/tickets/S15-88.md:4`).
   - The infrastructure exists, but an ordinary user gets **0%** automatic thread parallelism by default.
2. **Rodinia LUD 119.39x measures the whole invocation with verification enabled.**
   - **FACT:** LUD is an OpenMP-source program. With its own pragmas it runs at 0.87x of one worker (fixed60 253.3 s against one 219.55 s; `head-results.md:794-800`).
   - **FACT:** The 119x arm is `-mphinix` plus autopar: 7.31 s. That is 30.0x faster than GCC-KNC's `-O2` one worker, and 119x faster than GCC 5.1.1 `-O3` serial at 872.5 s.
   - **FACT:** The run passes `-v` (`tools/s15_90.py:34` gives `-n {team} -s 64 -v`; `tools/s15_57/s15_57_rodinia.py:116` gives the large run `-s 2048 -v`).
   - **FACT, supporting evidence:** the program's own OpenMP at 240 threads barely changes the whole run (`.work/_shared/S15-57/report.json`):
     - GCC-KNC: 241.9 s serial against 239.2 s with OpenMP.
     - GCC 5.1.1: 851.7 s serial against 807.8 s with OpenMP.
   - **FACT, S16-66:** the frozen follow-up compiler outlines the cubic reconstruction loop in `lud_verify` and the quadratic initialization loop in `create_matrix`. With source OpenMP held on, adding autopar cuts the invocation from 310.420 to 7.891 s at 60 workers, with 99.98% of the saving outside factorization. This points to the verifier as the dominant source. Keeping autopar and disabling source OpenMP raises the LU kernel timer from 0.136 to 3.160 s. [Claims audit](autopar-claims-audit.md)
   - **FACT, ratios by arm** (`head-results.md:794-802`):
     - Matched one-worker `-O3`: 3.03x for GCC-KNC against GCC 5.1.1. From GCC-KNC one_o3 to phinix_par60 (288.3 → 7.31 s), 39.4x with a flag and worker-count change.
     - Matched one-worker `-O2`: 4.10x for GCC-KNC against GCC 5.1.1. From GCC-KNC one to phinix_par60, 30.0x with a flag and worker-count change.
     - phinix_par60 against fixed60 (source OpenMP at `-O2`, autopar off): 34.7x.
   - **FACT, small input:** phinix_par60 runs at 0.176x of one worker and fixed60 at 0.161x (`head-results.md:790-791`).
   - **FACT:** The 119.39x is whole-card GCC-KNC vs one-worker GCC 5.1.1 `-O3`. The historical capture discarded the kernel-only `Time consumed(ms)` line (`lud/omp/lud.c:123`). The follow-up captures it separately from the exact-output comparison.
3. **MilkyWay-Nbody is a source OpenMP application.**
   - **FACT:** `nbody_grav.c:166-167` contains `#ifdef _OPENMP #pragma omp parallel for`.
   - Its `-mphinix` arms therefore run source OpenMP. Its `fixed*` arms (no `-fopenmp`) stayed at one worker.
   - The S16-66 `-mphinix -fno-openmp` arm confirms one worker versus 240 with source OpenMP on, with the same formatted likelihood at both sizes. Small wall time was 15.454 s with source OpenMP off and 16.217 s with it on. Large wall time was 153.122 s off and 153.539 s on. [Claims audit](autopar-claims-audit.md)
   - The pragma-free population below has 12 programs. The historical 13-program populations include MilkyWay as a source OpenMP case.
4. **The "order-preserving loop-nest transformation" (S15-117 colwalk) is a single-thread locality pass.**
   - **FACT:** It emits no `GOMP_parallel`.
   - **FACT:** It is on by default at `-O3 -march=knc` (`i386-knc.cc:1324-1326`).
5. **The source of the exact-results rule.**
   - **FACT:** Parallel output must be byte-equal to one-worker output, including 80-bit intermediates. That rule comes from ADR-0017 point 3 and amendment 1 (`docs/adr/0017-whole-card-metric.md:27-29,49-51`) and S15-96 rule 3 (`work/tickets/S15-96.md:32-33`).
   - **FACT:** ADR-0003 allows vector/scalar last-bit differences, but only for single-thread code generation (`docs/adr/0003-fp-defaults-and-division.md:38`).
   - So "x87 rounding equivalence" for threads is a project rule (ADR-0017). It is stricter than ADR-0003 alone.

---

## 1. Maturity: thread autopar compared with SIMD vectorization

**Short answer (FACT):** SIMD vectorization is a default-on production feature gated by milestones. Thread autopar is an opt-in research feature: upstream GCC parloops plus three targeted legality extensions. It has no KNC cost model, no automatic thread count, no milestone and no user documentation.

| Dimension | SIMD vectorization | Thread autopar (parloops) |
|---|---|---|
| Default | On at -O2/-O3, with the IMCI backend | Off. Not in `-mphinix` (`linux-k1om.h:108-122`). Not in `docs/USING.md` or `docs/gcc-knc-flags.md` |
| Code against GCC 16.2 (`78d4ac73dd3`..`bc010429bf5`) | About 134 lines in `tree-vect-*.cc`. `config/i386` has 7,930 insertions and 203 deletions (8,212 insertions at knc head `443b2c322f7`), mostly IMCI (`imci.md` +2,638, `i386-knc.cc` +3,357). It also holds non-SIMD code: `knc-driver.cc` +547, `linux-k1om.h` +149, `i386-knc.h` | `tree-parloops.cc` +462/−16; the `KEEP_EXCESS` internal function and optab; one param, `parloops-max-alias-checks` (default 10, `params.opt:935-937`). Colwalk (single-thread) is +506 lines |
| Milestones | M2 accepted 2026-11-07. M4 passed 2026-11-16 with a 17-program median of 2.194x (lower bound 2.162x) against GCC 5.1.1 -O2 serial (`docs/research/m4-result.md:3-12`). That figure covers all serial optimization, not vectorization alone (HYP) | None. M4 did not run autopar. ADR-0017 amendment 1 (`docs/adr/0017-whole-card-metric.md:55-60`) keeps autopar out of `-mphinix` until S15-88 |
| Breadth | S15-57: 315 verified programs or loops. Median 1.351x at -O2 and 1.498x at -mphinix. TSVC-2 median 2.875x. Without TSVC-2 the median is 1.115x, and with one vote per suite it is 1.088x (`s15-57-breadth.md:3-7,61`) | S15-83: 25 programs. S15-90 subset: 12 pragma-free programs and source OpenMP MilkyWay, at 2 sizes |
| Static coverage | 79/325 TSVC-2 sites (24.3%), 28/129 panel C sites (21.7%) (`vectorization-target-2026-11-27.md`) | 9,116 census loops. 287 are legal with the cost model off. 204 of the 287 (with the loops inside them) are taken at N=60, about 2.2%. Separately, the par60 build logs hold 132 "parallelizing" messages (`.work/_shared/S15-83/detail.md` §2). All of this predates S15-93/96 |
| Time-weighted coverage | Proxy only. TSVC-2 cases with a vectorized site make up 28.9% of KNC case seconds. llama.cpp vector PCs are 0.53% of prefill and 0.28% of decode (`vectorization-target-2026-11-27.md:31,34`) | 12.3% of serial run time sits in loops taken at N=60, as a per-program mean over 23 profiled programs (`s15-83-serial-shape.md:22-24`). Pre-S15-93/96 |
| Cost model | GCC vector cost model plus KNC tuning | Upstream iteration count only (§9) |
| Thread count | n/a | Fixed N at compile time |
| Tickets | About 95 VEC tickets, 72 done | 14 compiler-autopar tickets (4 done) plus 4 measurement tickets (§11) |
| Tests | 14 T1 files check vectorizer opt-info | 3 T1 parloops tests (`tests/t1/knc-parloops-{alias-guard,gather-read,refused}.c`) and 1 colwalk test. ICE sweeps: 0 ICEs over 6,615 files (S15-93) and 5,413 files (S15-117) |

**What the three extensions do (FACT):**
- **S15-93:** a run-time pointer-range overlap guard. Merged as `680eead3831` on 2026-11-23 at 09:33 EST.
- **S15-96:** read-only indirect row loops, plus an 80-bit carry of x87 values that are live after the loop. Merged as `0e8d54b9506` on 2026-11-23 at 20:40 EST.
- **S15-96 part C:** refuses a loop that uses an 80-bit value defined before it.

**Whole-program effect, autopar on against autopar off.** Source: S15-90 head panel, finished 2026-11-27 at 12:41 EST, one launch per arm. Every GCC-KNC arm was byte-exact.

| Ratio | Large (12 pragma-free) | Large (13, incl. source OpenMP MilkyWay) | Small (13, incl. source OpenMP MilkyWay) |
|---|---|---|---|
| fixed60 / one (-O2) | median 1.010x, geomean 1.534x | median 0.997x, geomean 1.484x. 5 gain >5%, 1 loses >5% | median 0.888x, geomean 0.753x. 0 gain, 9 lose >5% |
| phinix_par60 / choice (same `-mphinix` flags, autopar added) | n/a | median 1.002x, geomean 1.495x | median 0.994x, geomean 0.813x |

**Caveat (FACT, see §3a):** of the 5 large-input wins, 3 are in PolyBench setup (`init_array`) and 1 is in a constructed test harness (Q2). Only PB-jacobi-2d is in a timed kernel. The application-class programs (zlib, SQLite, MilkyWay, bullet, clox, tramp3d-v4, HPCG) gain about 1.0x.

**Maturity verdict (HYP):** autopar's legality machinery is real, and it is exact where it fires. To be turned on safely by default it still needs a work-based guard, thread-count choice, a nesting rule and a milestone. On application-class code it has so far shown no measured gain.

## 2. Share of original run time parallelized with no OpenMP directives, intrinsics or source change

| Measure | Value | Label | Source |
|---|---|---|---|
| Default build (`-mphinix`), pragma-free code | **0%** | FACT | linux-k1om.h; S15-87. In the panel's `choice` arm, every pragma-free program ran one worker; MilkyWay's workers came from source OpenMP |
| Opt-in `-ftree-parallelize-loops=60`: share of serial time in *taken* loops, each program counted once (23 profiled of 25) | **12.3%** | FACT | `s15-83-serial-shape.md:22-24`; S15-83 card run 2026-11-22, compiler gcc-knc-16.2.0-5 |
| Same, weighted by serial seconds (1,327.5 s total, of which HPCG is 709.9 s) | 1.7% (3.6% without HPCG). About half of the 1.7% is bullet (about 10.8 s), whose taken loops gained nothing | derived | `.work/_shared/S15-83/report.md`, `detail.md` |
| Corpus serial seconds saved at N=60, all 25 programs | 1.68% (1,327.5 → 1,305.2 s); 1.44% at 120 and 240 | derived | detail.md |
| Same, real savings only | **0.68%**: spectral-norm 1.99 + STREAM 4.57 + Q2 2.36 + atax 0.12 = 9.0 s. 14.0 s of the 22.3 s comes from HPCG (9.81 s, one launch, no loop taken), NPB-CG (2.28), ludcmp (1.39) and cholesky (0.55), which S15-83 calls run-to-run noise | derived | detail.md medians; `s15-83-serial-shape.md` "+5 to +8% with no hot loop taken" |
| After S15-93 and S15-96, *taken*, each program counted once (no re-census) | about 26.8% | HYP | 12.3 plus (cholesky 96.3 + jacobi-2d 79.4 + ludcmp 64.1 + NPB-CG 93.5)/23. Excludes tramp3d's 92 extra guarded regions (taken, −5.7%) |
| After S15-93/96, *accelerated* only, each program counted once | about 24.6% (spectral-norm 100, STREAM 59, Q2 29, atax 44, cholesky 96.3, jacobi-2d 79.4, ludcmp 64.1, NPB-CG 93.5, divided by 23), of which about 8.9 pp is PolyBench setup code (atax, cholesky, ludcmp) | HYP | as above |
| After S15-93/96, saved seconds | 5.2% (CG, cholesky, jacobi-2d and ludcmp substituted) or 4.4% (all 8 §3b substitutions); 9.6% without HPCG | HYP | cross-campaign substitution |

**Per-program distribution (FACT, `report.md`, 23 profiled programs):**
- 15 programs have 0% of their time in taken loops.
- nbody (4%), tramp3d (13%), bullet (17%) and zlib (17%) have time in taken loops but gained nothing.
- Only 4 programs have 25% or more: Q2 29% (test harness), atax 44% (initialization), STREAM 59%, spectral-norm 100%.

**Cautions:**
- **"Taken" is not "accelerated" (FACT).** bullet and tramp3d-v4 did not gain (`s15-83-serial-shape.md:29-32`). After S15-93, tramp3d-v4 was 5.7% slower (`s15-93-parloops-alias-guard.md:134-138`).
- **Both weightings depend on the input sizes chosen for the corpus (FACT).** HPCG alone is 710 s. "Weighted by original execution time" is therefore partly an artefact of how the corpus was built.
- **The census predates S15-93/96/117.** Every "after" number is HYP until a re-census is run.

## 3. Whole-program performance comparisons

**Caveat for every ratio below (FACT):** the GCC 5.1.1 arms are serial only. Neither S15-83 nor S15-90 ran GCC 5.1.1 with `-ftree-parallelize-loops`, which that compiler also has, or with source OpenMP. A "KNC parallel vs GCC 5" ratio therefore does not show that GCC-KNC's compiler-generated parallelism beats GCC 5.1.1's. The established compiler-against-compiler figure is the matched one-worker column.

### 3a. Pragma-free programs and source OpenMP MilkyWay (S15-90 head panel, large inputs)

**Setup:**
- Wall seconds, one launch per arm.
- Compiler: slot 1, `.work/_shared/gcc-knc-16.2.0`. It includes S15-93, S15-96, S15-70 and S15-122 ("installed 2026-11-24", `.work/_shared/S15-90/lead-channel/LEAD-ANSWER-6.md:5`). Its binaries are dated 2026-11-23 23:18 EST.
- **FACT:** that build excludes S15-117 colwalk, which merged as `7fabe5e308c` on 2026-11-27 at 01:04 EST.

**Columns:**
- "KNC autopar off vs GCC 5" uses the faster of `one` and `one_o3` against the faster *exact* donor of either setting. For example, ludcmp 3.09 = 52.57/17.03 and Q2 1.76 = 17.42/9.91. ADR-0017 headlines need both settings verified, so these are not headlines.
- "diff" means the GCC 5.1.1 output differs from GCC-KNC's, so that ratio is raw time only.
- "Where the gain sits" uses `s15-93-parloops-alias-guard.md:90-91`, `s15-117.md:26-30` and `s15-83-serial-shape.md` ("What autopar gains today").

| Program (L) | GCC 5.1.1 best serial | KNC -O2 1w (autopar off) | KNC fixed60 (workers) | fixed60 / 1w | Where the gain sits | KNC autopar off vs GCC 5 | KNC phinix_par60 vs GCC 5 |
|---|---:|---:|---:|---:|---|---:|---:|
| PB-cholesky | both donors timed out at 36 s | 11.93 | 0.774 (60) | **15.42** | setup: `init_array` `cholesky.c:48/:51`; setup is 10.9 of 11.25 s | ≥3.0 (censored) | ≥47 (censored) |
| PB-jacobi-2d | 1.537 (diff) | 0.693 | 0.230 (60) | **3.02** | timed kernel (`jacobi-2d.c:75/:78`) | 2.23 | 6.87 |
| PB-ludcmp | 52.57 (diff) | 19.72 | 8.117 (60) | **2.43** | setup: `init_array` `ludcmp.c:60/:63`; setup is 62% of the run | 3.09 | 6.61 |
| Q2 | 17.42 | 11.05 | 7.423 (60) | **1.49** | constructed alias test harness (`q2.cpp:1`) | 1.76 | 2.37 |
| PB-atax | 1.502 (diff) | 0.479 | 0.358 (60) | **1.34** | initialization | 3.14 | 4.21 |
| zlib | 1.325 | 1.254 | 1.222 (60) | 1.03 | application; noise level | 1.07 | 1.05 |
| SQLite | 3.801 | 3.524 | 3.626 (1) | 0.97 | application; no team | 1.08 | 1.08 |
| MilkyWay-Nbody* | 152.7 | 159.2 | 159.7 (1) | 1.00 | application; no team | 1.00 | 1.00 |
| PB-heat-3d | 1.131 | 0.500 | 0.502 (1) | 0.99 | refused (62 iterations < 2N) | 2.96 | 2.91 |
| Q6 | 0.880 | 0.904 | 0.929 (1) | 0.97 | none | 0.98 | 0.95 |
| Q1 | 0.163 (diff) | 0.174 | 0.180 (1) | 0.97 | none | 0.94 | 0.91 |
| PB-gemm | 2.39 | 0.897 | 0.943 (60) | 0.95 | taken, loses | 2.67 | 2.55 |
| Q4 | 0.542 | 0.553 | 0.650 (60) | **0.85** | taken, loses | 1.00 | 0.90 |

\* MilkyWay's `-mphinix` arms enable source OpenMP (see premise correction 3).

**Application-class population (FACT):** autopar on against off.
- S15-90, large inputs: zlib 1.03x, SQLite 0.97x, MilkyWay 1.00x.
- S15-83 (`detail.md`, recomputed): bullet 0.998x, clox 0.996x, tramp3d-v4 0.987x (0.94x after S15-93), HPCG 1.014x (one launch, no loop taken; 1.00x exact on the S15-96 head).
- **Measured application-class gain: about 1.0x.**

**Small inputs, 12 pragma-free programs and source OpenMP MilkyWay (FACT):**
- fixed60 / 1w: median 0.888x, geomean 0.753x. No program gains.
- zlib (0.25x) and Q2 (0.25x) started 58-60 workers on tiny work.
- The other small cases lose 0-18% with no team running: atax 0.82, gemm 0.85, ludcmp 0.87, jacobi-2d 0.88, cholesky 0.89, Q4 0.92, Q6 0.94, Q1 0.96, SQLite 0.99, heat-3d 0.99, MilkyWay 1.00.
- fixed60 is built at `-O2`, so `-O3` is not the cause. **HYP:** libgomp link and start-up (about 0.3-2 ms) on runs of a few milliseconds.

**Population statistics (computed from head-results.md):**

| Ratio | Small (12 pragma-free + source OpenMP MilkyWay) | Large (12 pragma-free + source OpenMP MilkyWay) | Large, pragma-free only (n=12, primary) |
|---|---|---|---|
| Autopar gain, fixed60 / KNC -O2 1w | median 0.888, geomean 0.753 | median 0.997, geomean 1.484 | median 1.010, geomean 1.534 |
| Time-weighted (Σ 1w / Σ fixed60) | 0.992 | 1.142 | 2.071 |
| KNC autopar off vs GCC 5.1.1 serial, exact donors only | n=10, median 1.013, geomean 1.101 | n=8, median 1.075, geomean 1.410 | n=7, median 1.079 |
| KNC phinix_par60 vs GCC 5.1.1 serial, exact donors only | n=10, median 0.816, geomean 0.721 | n=8, median 1.065, geomean 1.425 | n=7, median 1.083 |

**FACT, headlines:** 7 pragma-free large-input programs have a verified headline.
- Autopar decides only Q2 decisively.
- zlib's best arm is also an autopar arm (fixed60 1.2224 s against choice 1.2289 s), but only by 0.5%.
- MilkyWay's best arm is phinix_par60, by 0.2%, and that arm runs source OpenMP.
- The big wins (cholesky, jacobi-2d, ludcmp, atax) have no headline, because the GCC 5.1.1 donor timed out or its output differs.

### 3b. Second pragma-free population: S15-83 (25 programs, 3 launches per arm, pre-S15-93/96)

- **FACT:** par60 / serial gives median 1.000x and geomean 1.118x.
  - Gains: spectral-norm 14.54x, STREAM 1.95x, PB-atax 1.34x, Q2 1.32x.
  - Losses: Q1 0.45x and Q4 0.60x, caused by libgomp start-up cost.
  - S15-94 removed most of that start-up cost (26.3 → 0.86 ms), but both still lose. Q1 par60 went 50.9 → 25.5 ms against 23.2 serial, and Q4 went 75.4 → 50.2 ms against 46.7 serial, so both remain about 7-9% slower (`work/tickets/S15-94.md:59`). In the panel, Q4 large fixed60 is still 0.85x.
  - The other 19 programs sit between 0.984x and 1.08x.
  - Sources: `detail.md`, `report.md`.
- **HYP composite:** substituting the later S15-93 and S15-96 head results gives median 1.00x and geomean about 1.44x, with 8 programs gaining and 3 losing. The substituted results are NPB-CG 7.12x, cholesky 13.90x, jacobi-2d 3.11x, ludcmp 2.71x, HPCG 1.00x, gemm 0.95x, fannkuch 0.97x and tramp3d 0.94x.
- **HYP, cross-campaign:** the 6 S15-63 whole programs against GCC 5.1.1 -O2 (S15-63 ran with Turbo on, S15-83 with Turbo off).
  - Only spectral-norm gains from autopar: 2.33 s → 0.147 s, about 15.9x.
  - nbody, fannkuch-redux, tramp3d-v4, bullet and clox are all flat or slightly slower than KNC serial.

### 3c. The same program: compiler autopar against manual parallelism (kept separate)

| Program | GCC-KNC serial | Compiler autopar, no source change | Manual parallel version | Source |
|---|---|---|---|---|
| NPB-CG class A | Separate GCC-KNC one-worker baselines | **7.12x** (30.65 → 4.30 s), unchanged source, `-O3 -march=knc` plus `-ftree-parallelize-loops=60`, source OpenMP off, 17 numerical result lines matched | **7.3x** (31.14 → 4.28 s), hand-edited 60-worker row team, same base flags with `-fopenmp -D_GNU_SOURCE` on matvec, result lines and final vector bytes matched. The hand 240-worker result was 7.8x. | [Flags, output checks and captures](autopar-claims-audit.md) |
| spectral-norm n=100 / 300 / 1000 / 3000 | n=1000: 2.13 s; n=3000: 18.23 s | 0.48x / 2.9x / 14.3x / 43.0x (14.5x at the S15-83 size) | Hand h60 16.0x at n=1000, 41.3x at n=3000 | `s15-91-outer-parallel.md:135-150` |
| Synthetic S15-91 row kernels: small / mid / large / wide | large 3.695 s, wide 2.057 s | 0.15x / 1.1x / 1.8x / 1.2x (loop refused) | Hand h60 22.3x large, 17.9x wide | same |
| NPB-IS | 11.5 s | 0.998x (indirect histogram refused) | OpenMP source 30.7x, exact | report.md; head-results |
| NPB-EP | 98.7 s | 1.00x | OpenMP source about 51x, output differs | same |
| NPB-MG | 21.3 s | 0.999x | OpenMP source about 30x, output differs | same |
| STREAM | 7.22 s (-O2 1w) | 1.95x (S15-83) | OpenMP source 3.73x, exact | same |
| HPCG | 710-717 s | 1.00x, exact on the combined run (710 → 713 s). S15-83's HPCG arm was one launch and unverified | OpenMP source 1.29x, exact | `work/tickets/S15-96.md:63` |
| Rodinia LUD n=2048 `-v` | 219.6 s | phinix_par60 30.0x over 1w for the full invocation. The frozen dump outlines verification and setup. Small input 0.176x | Its own pragmas 0.87-0.90x | head-results.md:790-802, [claims audit](autopar-claims-audit.md) |
| Rodinia NW n=2048, penalty 10 | Source OpenMP at 60 workers in all matched arms | Adding autopar to `-mphinix` gives 1.67x (166.305 → 99.511 ms). Outlined loops are in setup. | The `-O2 -march=knc -fopenmp` control takes 164.920 ms. The wavefront uses source OpenMP in all arms. | [Claims audit](autopar-claims-audit.md) |
| llama.cpp Qwen3.5-0.8B Q4_0 GGUF, 256-token prefill | GGML 1 worker without autopar unmeasured | Unmodified `1094646c`, GCC-KNC `810360d0522`, generic CPU, FP16 KV, batch and microbatch 256. `-mphinix -ftree-parallelize-loops=60`, one GGML pthread worker: 0.118541 tok/s (one sample). | 60 GGML pthread workers with `-O3 -march=knc`: **51.4x**. 120 GGML OpenMP workers with `-mphinix`: **54.8x**. Model load and execution checked. Logits were unmeasured. | `.work/_shared/llm-codex/REPORT.md` (Card 6), [claims audit](autopar-claims-audit.md) |

**Manual application acceleration, separate from the compiler (FACT):**
- **Mistral Q5_K_M (manual SIMD, cross-version):** hand-IMCI PR 6440 against current llama.cpp, both built with GCC-KNC, gives 4.49x prefill and 3.00x decode. This is hand-written SIMD, not manual parallelization, and the ratios include different graph code and scheduling (`REPORT.md` Card 4, item 2). The isolated Q5_K provider effect is 4.45x / 3.04x (Card 5). The compiler change alone (GCC 5.1.1 → GCC-KNC) gave +3.9% and +4.2% (`REPORT.md:124-131`).
- **PSTL (S15-84):** the gains need `std::execution::par` in the source, so they are manual.

### 3d. OpenMP-source programs (31 historical panel OpenMP recipes per size)

- The original 31-recipe group excludes MilkyWay, whose source OpenMP arms are in §3a.
- **FACT:** best exact OpenMP team against KNC one worker:
  - Large (n=23 exact): median 1.287x, geomean 1.648x. 13 gain, 7 lose.
  - Small (n=25 exact): median 0.488x, geomean 0.476x. 17 lose.
- **FACT, BOTS task programs, large inputs:** 9 of 12 lose, time out or fail.
  - Gains: alignment 1.96x, strassen 1.68x, fft 1.26x.
  - Losses: concom, fib, knapsack, sort and sparselu.
  - Timeouts: floorplan, health and nqueens. uts fails.
  - On small inputs, 11 of 12 lose or are unverified; only alignment gains.
  - **UNKNOWN:** whether GCC 5.1.1's libgomp loses the same way. The panel ran no donor OpenMP arm, and `s15-57-breadth.md:140-144` reports only time caps, segfaults and verdicts.
- **FACT, equal-thread comparison:** S15-57 ran the same manual OpenMP on GCC-KNC and on GCC 5.1.1, with card runs "requested with 240 threads" (`s15-57-breadth.md:24-25`). That is the card allocation; the OpenMP team size is not stated. Over 20 verified pairs: median 1.114x, geomean 1.208x. This is the only compiler-against-compiler comparison of parallel code at equal thread count.
- **FACT, original whole-panel headline (whole-card GCC-KNC vs one-worker GCC 5.1.1):**
  - Large: median 1.201x, geomean 2.186x (29 of 44 verified).
  - Small: median 0.996x (33 of 44 verified).
  - Source: `.work/_shared/S15-90/head-results.md`. See the [panel report](whole-card-panel.md#head-matrix-results) for figures after S16-41 rejudged NPB.
  - The large geomean is driven by manual-OpenMP wins against a serial donor: NPB-IS 36.1x, STREAM 12.6x, lavaMD 17.4x, srad_v1 11.7x and heartwall. In the matched one-worker column the same programs are only 0.92-1.15x (`whole-card-panel.md` table).

## 4. Refusal reasons weighted by original execution time

**Source:** S15-83 census, 2026-11-22.
- Each sample goes to the innermost loop holding its line, and each loop is labelled with its first refusal at N=60.
- The **per-program** column is the published figure (FACT; `report.md` last line; `s15-83-serial-shape.md:22-24`).
- The **seconds-weighted** columns are derived from the same per-program shares and serial medians. HPCG is 53% of corpus seconds.

| Class (census rule) | Each program once | Weighted by seconds | Seconds, without HPCG |
|---|---:|---:|---:|
| alias ("dependence analysis failed", "don't know") | **20.9%** | 2.4% | 5.2% |
| exit (multiple exits, unknown trip count) | 13.9% | 14.3% | 30.8% |
| outside (libraries, kernel, no source line) | 13.2% | 4.9% | 9.4% |
| other (carried scalar, "cannot analyze", real dependence) | 13.1% | 5.6% | 12.1% |
| **parallel (already taken)** | 12.3% | 1.7% | 3.6% |
| fp_reduction (in-order reduction) | 11.5% | **49.9%** | 11.9% |
| noloop (code outside any loop) | 8.3% | 10.8% | 23.2% |
| indirect (non-affine subscript) | 3.7% | 8.5% | 1.0% |
| cost (legal, not taken) | 2.0% | 0.9% | 2.0% |
| call ("statement clobbers memory") | 1.2% | 0.4% | 0.9% |
| outer | 0.0% | 0.0% | 0.0% |

**By loop count instead (FACT, static over 9,116 loops; `detail.md` §2; not a time weighting):** exit 46.1%, cost or cold 22.7%, other 10.4%, alias 7.1%, call 4.5%, parallel 3.1%, fp_reduction 3.0%, indirect 2.9%.

**The labels have known defects (FACT):**
- The label belongs to the innermost loop, while the loop that would run in parallel is often the enclosing one. NPB-CG's 97% is labelled fp_reduction, but the real blockers were lost points-to information and an x87 value (`s15-96-gather-read.md:15-41`).
- fp_reduction cannot see types: zlib adler32 is an integer loop.
- PB-gemm's "alias" is really an imperfect nest, and PB-heat-3d's "alias" is really cost (`s15-93-parloops-alias-guard.md:93-94`).
- The interpreter and compressor loops (clox, SQLite `sqlite3VdbeExec`, zlib `deflate_slow`) are labelled "exit" because that refusal comes first. They are really genuine state carried from one iteration to the next.
- There is no x87 class, no taken-but-no-gain class, and no runtime or synchronization class.

The table above is therefore the best existing distribution, not a correct one. Missing items 1-3 below would fix it. §5 re-sorts it by cause.

## 5. Refusals by the consultant's categories

Units are percentage points of the S15-83 per-program mean. "Now" means after S15-93/96.

| Category | Run-time share (pp) and programs | Status now | Label |
|---|---|---|---|
| Uncertain alias | 10.4: PB-cholesky 4.19 (setup), jacobi-2d 3.43, ludcmp 2.78 (setup) | **Solved** by the S15-93 range guard: 15.4x, 3.10x, 2.74x, exact | FACT |
| | about 1.0: tramp3d-v4 (23%) | Taken behind guards after S15-93, but 5.7% slower, so it is now a profitability case | FACT |
| | 1.2: HPCG SpMV (no `restrict` on struct fields) | Still refused on the S15-93/96 head; the current refusal line was not recorded | FACT / UNKNOWN |
| | 1.6: fannkuch-redux | Examined in S15-93: the same 2 loops are taken, 0.97x. Not solved | FACT |
| | about 1.3: Q2, NPB-MG, bullet, SQLite | Not examined | UNKNOWN |
| Insufficient compiler analysis | 4.2: NPB-CG (points-to lost after PRE) | **Solved** by S15-96 part A plus the carry: 7.1x, exact | FACT |
| | 3.6: PB-gemm (imperfect nest; `find_loop_nest` handles perfect nests only) | Unsolved; card 0.95x | FACT |
| | 2.1: PB-atax `y[j]` | Imperfect nest. Distribution plus interchange would keep each `y[j]` in i-order, so no reassociation is needed. Unsolved | HYP |
| | about 0.8: ludcmp `:113/:114` (18.2%), enclosed by ":113 other (cannot analyze)". For fixed i, its j-loop has independent outputs | Unsolved | FACT label; independence HYP |
| | about 0.8: tramp3d-v4 and NPB-MG zran3, "cannot analyze" | Unsolved | FACT |
| | 2.3: NPB-MG resid:609 and psinv:538 (53.6%), "not a part of reduction" | NPB's own OpenMP marks `u1,u2` private, so the likely gap is array privatization | HYP |
| Historical x87 rounding equivalence (project rule, ADR-0017) | Shared cause of NPB-CG's 4.2: 25 of 26 row loops needed the 80-bit carry. Before S15-96 the compiler silently rounded such values at the fork. That violated the project's exact-results rule (ADR-0017), not ADR-0003 (`s15-96-gather-read.md:34-38`) | Solved for values live after the loop (`KEEP_EXCESS`). Loops that use such values inside are refused: cg.f90:332, :253 and :607, plus llama.cpp `ggml-cpu.c:824` and `vec.h:118` (inlined) | FACT; remaining share UNKNOWN |
| FP reduction semantics (ADR-0003) | about 0.4: NPB-MG norm2u3, tramp3d ReductionKernel. 2.35: NPB-EP `ep.f90:160` (54%), blocked by the RNG seed chain plus the `sx/sy` sums | Kept serial by design. The route is a map plus an ordered fold (S16-14, draft) | FACT / HYP |
| Genuine serial dependence | about 16.4 in total: interpreter and compressor state 7.9 (clox 3.61, SQLite 2.30, zlib 2.0), nbody force loop 4.17, HPCG SYMGS 2.38, HPCG SYMGS outer 0.65 (census: "evolution of base is not affine", a Gauss-Seidel sweep), ludcmp `:105/:107` 0.75 (17.3%), NPB-EP `vranlc` 0.39, cholesky kernel 0.13 | Cannot be parallelized exactly as loops | FACT (vranlc HYP) |
| Indirect writes (histograms) | 2.8: NPB-IS 2.09, zlib deflate 0.70 | Refused (`knc-parloops-refused.c` index_write). No inspector/executor, and no ticket for integer histogram privatization | FACT |
| Unsupported control flow | 6.0: Q2 2.30, bullet 1.48, fannkuch 1.22, MilkyWay 0.52, tramp3d 0.48 | Q2, bullet and fannkuch exit loops were never examined. S16-11 is a draft | FACT / UNKNOWN |
| Unknown function side effects | 1.2: bullet, NPB-IS `randlc`, tramp3d, `fprintf` loops | No purity inference. `-fno-math-errno` (in `-mphinix`) removes errno from libm calls, but its effect was not measured | FACT |
| Profitability | 4.9: cost 2.0 plus PB-heat-3d 2.91 (62 iterations < 2N) | Iteration-count guard only. S15-88 is `ready`; a work guard is proposed but not built | FACT |
| Runtime and synchronization | Not a refusal. They appear as losses: taken-but-no-gain loops (bullet, tramp3d, zlib, gemm, Q4), small-input geomean 0.753x, tramp3d −5.7% | Start-up cost fixed (S15-94). Region cost about 28-46 µs at 60 threads and 118-146 µs at 240 (S15-86 `work/tickets/S15-86.md:48,50,56`; S15-17) | FACT |
| Not loop code | 21.5: outside 13.2 plus noloop 8.3 | Partly reachable: library time inside an enclosing loop becomes parallel with that loop. Examples: NPB-EP's 37.4% libm time inside `ep.f90:160`, and STREAM's 38% `memcpy` | FACT / HYP |

**Note (FACT):** the 24 "not a part of reduction" verdicts in llama.cpp's `quants.c` are inner dot loops whose outer loops GGML already threads by hand. They are not counted as evidence for the FP-reduction class.

**Weighted by seconds instead (derived):** HPCG dominates (53% of corpus seconds). About 29 of its 53 points are SYMGS, a genuine dependence, and about 15 are SpMV, unproven alias. By seconds, genuine dependence and one unsolved alias case are therefore the largest blockers.

## 6. Independent outer iterations with sequential inner arithmetic

**Mechanism (FACT):** parloops parallelizes the outermost loop it can prove independent. Each iteration runs whole on one thread, so an inner in-order sum keeps its order and operands (`s9-19-auto.md`; spectral-norm "parallelized, outer", `s15-91-outer-parallel.md:31-43`). A reduction carried by the parallelized loop itself is refused, which is correct under ADR-0003.

**Successes (FACT, card, exact output):**

| Case | Where | Result | Source |
|---|---|---|---|
| spectral-norm | kernel | 0.48x-43.0x by size (14.3x at n=1000, 43.0x at n=3000); within 11% of a hand team at large sizes | `s15-91-outer-parallel.md:135-150` |
| NPB-CG (S15-96) | kernel | 7.03x against the fastest serial launch; solve time 0.86 s against the hand team's 0.87 s | `s15-96-gather-read.md:101-125` |
| PB-jacobi-2d (S15-93) | kernel | 3.10x | `s15-93-parloops-alias-guard.md:110-127` |
| PB-cholesky / ludcmp (S15-93) | setup (`init_array`) | 15.4x / 2.74x | same; `s15-117.md:26-30` |
| Rodinia `lud_verify` | verification | Likely (HYP); see premise correction 2 | |

**Failures (FACT, measured before S15-93/96 unless noted; `.work/_shared/S15-83/detail.md`, "Enclosing loops of the hot ordered sums"):**
- PB-gemm `gemm.c:89` (83%): imperfect nest.
- NPB-MG `mg.f90:607/608` (51%): carried scalar or privatization.
- NPB-EP `ep.f90:160` (54%): RNG seed chain plus the `sx/sy` sums.
- HPCG SpMV (28%): still refused after S15-96.
- llama.cpp `mul_mat`: 2 "cannot analyze", 4 "data dependencies exist", 1 success (BF16→FP32 conversion). See the Qwen prefill worker and throughput comparison in §3c.
- Application-class programs: no gain (§3a).

**Assessment:**
- Effective where the outer loop is a perfect nest over plain arrays and pointers that can be range-checked. In the measured population that is mostly benchmark kernels and benchmark setup code.
- Ineffective on imperfect nests, scratch arrays that need privatization, function-pointer dispatch, and x87 values used inside the loop.
- **HYP:** coverage of this shape, as a per-program mean (not seconds-weighted), rose from 12.3% taken to about 26.8% taken, or about 24.6% accelerated, with S15-93/96. About 8.9 pp of that is PolyBench setup.
- **UNKNOWN:** the measured figure. The census was not rerun.

## 7. Nest transforms that partition outputs and keep each output's order, for thread parallelism

**No (FACT):** no pass transforms a loop nest to expose thread parallelism. Parloops partitions the outermost proven-independent loop as written.

- **S15-117 colwalk (done; on at `-O3 -march=knc`):**
  - **FACT, design:** output tiling in blocks of 8 rows by 256 bytes. Each cell keeps its order, lane and update expressions, and the nest is versioned on S15-93's range check (`docs/research/s15-117.md:14-26`).
  - **FACT, card at one worker:** cholesky 2.78x, ludcmp 1.76x, all 12 paired dumps identical.
  - **FACT, limits:** single-thread only. The model predicted 8-18x on setup, and setup measured 2.58-2.95x.
  - **UNKNOWN:** colwalk combined with autopar. Both passes are in the pipeline (`passes.def`: parloops at 316, colwalk at 327), but the combination has never been measured, and the S15-90 panel compiler predates colwalk.
- **S15-92 hand prototype:**
  - **FACT:** interchange plus tiling, guarded and byte-identical: ludcmp 7.73x and cholesky 5.45x at one worker.
  - **FACT, key finding:** on x87 the transform must keep each output's *rounding points*, not just its operation order (`s15-92-loop-nests.md:25-45`).
  - **FACT:** the PolyBench byte oracle is weak, because a deliberately wrong arm also compared equal (:179-190).
  - **FACT:** the team arm was not done (:210).
- **S15-125 (part B, step interchange with 80-bit strips):** `draft`.
- **Graphite (FACT):** unsafe and not better.
  - `-floop-parallelize-all` changed NPB-MG's error norm (`s15-83-serial-shape.md:7-11`).
  - The source's verdict is "never better" (`:32-33`). Graphite arms do beat serial on STREAM (1.90), atax (1.34), Q2 (1.27) and cholesky (1.08), and edge plain autopar only at noise level (cholesky gra240 1.081 against par240 0.992; zlib gra60 1.038 against 1.020).
- **Map plus ordered fold** (the knc-boinc shape, 86 → 0.36 ms by hand, `CURRENT_STATE.md:351`): no compiler implementation. S16-14 is a draft.

## 8. Guarded parallel versions with inexpensive run-time checks

**Yes, for pointer-range overlap only (S15-93; FACT):**
- **Mechanism** (`tree-parloops.cc:893-1048`, `parloops_dr_range` from 893, `parloops_overlap_guard` 974-1048):
  - It applies to a loop refused only because of unknown dependences between references from different base pointers, whose addresses are affine over the nest.
  - Each base pointer gets one byte range over the whole nest. The check is `end_a <= start_b || end_b <= start_a` per pair, with at most 10 pairs.
  - It is combined with the upstream iteration guard, and the serial loop is kept as the fallback.
- **Card test:** 17 of 17 calls correct. 8 disjoint calls forked; the 9 overlapping calls never did.
- **Whole programs:**
  - Gains: cholesky 15.4x (setup), jacobi-2d 3.10x (kernel), ludcmp 2.74x (setup).
  - No gain or a loss: gemm 0.95x, fannkuch 0.97x, tramp3d 0.94x. tramp3d had 92 more short regions, which passed the guard on iteration count.
  - 0 output mismatches.
- **Limits:**
  - The same base pointer with an undecided offset is refused.
  - Same-array aliasing through two pointer values always falls back to serial.
  - Loops below 2N iterations never reach the guard (PB-heat-3d).

**Other guards that exist (FACT):**
- Upstream iteration guard: `niter >= MIN_PER_THREAD·N` for inner loops (100·N; `params.opt:939-941`), 2N for outer loops (`tree-parloops.cc:3318-3345`).
- The colwalk range check (single-thread).
- Vectorizer alias versioning inside outlined bodies, which lose `restrict` (`s9-19-auto.md:19`).

**Not supported (FACT):**
- Inspector/executor for indirect writes.
- A work-based guard (proposed in `s15-94-start-cost.md:36-45`, not built).
- A guard against autopar inside an active user team (S16-12, draft). S15-87 found 6 such loops in NPB-CG `sparse()`, running as 1-thread nested teams.
- Versioning for x87 values used inside the loop (refused statically).
- Callee purity checks.

## 9. KNC-specific profitability model

**There is none (FACT).**
- The decision is upstream GCC's iteration count plus a skip for loops in cold code (`tree-parloops.cc:4339-4354, 3318-3345`).
- There is no KNC hook or param override for parloops in `config/i386`.
- `--param knc-threads-per-core` selects the processor cost table (`i386-knc.cc:271`), the x87 tail limit (`:777`) and scheduling latency (`x86-tune-sched.cc:311`), and it feeds vector, prefetch and unroll costs. Parloops does not read it.

| Factor | Compiler | Runtime | Evidence |
|---|---|---|---|
| Problem size | Iteration count only (6,000 at N=60 for inner loops, 120 for outer). No work term | No | FACT: tramp3d −5.7%; Q4 0.85x; zlib/Q2 small 0.25x |
| Worker creation | No | Mitigated (parking, S15-20), not modelled | FACT: 0.44 ms per thread (S15-17); one-time team cost 20/78/126 ms at 60/120/240 (S15-91) |
| Hardware contexts | No: fixed `num_threads(N)` | Default team is mask × density 4 (`card.h:68-78`). Autopar's explicit N bypasses it | FACT |
| Synchronization | No | Reduced (S15-17, S15-86), not modelled | FACT: region about 28-46 µs at 60, 118-146 µs at 240 (S15-86 `work/tickets/S15-86.md:48,50,56`; S15-17 146 µs empty region at 240) |
| Memory bandwidth | No | No | FACT: STREAM autopar 1.95/1.91/1.85x at 60/120/240 (S15-83). The bandwidth roof is used only in hand models |
| Cache contention | No | No | FACT: colwalk tiles are fixed params and single-thread |
| Existing parallel regions | Static skip of already-outlined functions only | Stock rule: a nested region runs with 1 thread (`libgomp/parallel.c:39-60`) | FACT: NPB-CG `sparse()` case (S15-87) |
| x87 legality | Refusal or 80-bit carry (not cost) | n/a | FACT (`tree-parloops.cc:1206-1420`) |

**What exists toward a model (FACT), none of it built:**
- Region entry about 5 + 0.55T µs: a model input in S15-91 taken from S15-86 card data, not measured by S15-91 (`s15-91-outer-parallel.md:82`, marked R).
- S15-91's break-even row work: about 0.6/5/20/78/126 ms at 4/15/60/120/240 threads.
- The S15-94 formula `niters·body_cycles ≥ 2·region_cycles(N)`.
- S15-83's finding that fixed N=60 was best or tied wherever a hot loop was taken.
- S15-88's specification (`ready`).
- S15-91's hand dispatcher, which was invalid on the card because it read a 4-CPU mask.
- **S15-46** (automatic thread-density note under `-mphinix=train`; density is applied automatically only when the training run shows bit-identical outputs). State `lead`; deferred 2026-11-20 at 12:56 for S15-74 (`work/tickets/S15-46.md:4,27`).

## 10. Runtime: persistent teams, adaptive thread counts, serial fallback

libgomp KNC is about 2,500 lines in `libgomp/config/linux/knc/`, shared by manual OpenMP and autopar.

- **Persistent worker teams: yes (FACT).**
  - Stock pool docking, plus parking of surplus threads (S15-20: growing from 60 to 240 threads went from 80 ms to about 0.5 ms).
  - Workers spin with DELAY for 200 ms, then sleep on a futex (S9-15).
  - Fork prefetch: an empty region at 240 threads went from 321 to 146 µs (S15-17).
  - Lazy topology reads: start-up went from 26.3 to 0.86 ms (S15-94).
  - S15-91 found that fusing regions buys nothing measurable, because the pool already keeps the team.
  - Weak spot: waking after more than 200 ms idle is serial, about 4 ms at 240 threads. S15-21 (tree wake) is a draft.
- **Adaptive thread counts: no (FACT).**
  - The team is chosen once per program, and autopar's compile-time N ignores `OMP_NUM_THREADS`.
  - **S13-02 outcome (FACT):** a per-region density rule failed. The per-region bound over the best single setting was CG 5.5%, EP 13% (density alone 1.8%), MG 9.2%, IS 3% and STREAM 1.2%. Replaying mixed team sizes was much slower (MG 11.6 s against 0.77 s). The fixed per-program rule also failed (EP class B +2.6%, HPCG +11%). The ticket therefore shipped a manual knob, `GOMP_KNC_THREADS_PER_CORE=1..4`, and kept 4 per core as the default (`work/tickets/S13-02.md:35,53-55`, 2026-11-18). This predates parking (S15-20), and the per-region result has not been re-measured since (UNKNOWN).
  - The only thread-count adaptation that exists is that manual environment knob. S15-46's automatic hint is not built.
  - `OMP_DYNAMIC` and the bare `-ftree-parallelize-loops` form (team chosen at run time, `tree-parloops.cc:3026-3037`) have never been measured on the card (UNKNOWN).
- **Inexpensive serial fallback: partly (FACT).**
  - Compiler-side versioning on iteration count and range overlap: a few compares per region entry.
  - There is no work-based cut-off, so taken short loops pay a full region (about 28-46 µs at 60 threads).
  - Nested regions are forced to 1 thread; their cost per call is UNKNOWN.
  - A program that links libgomp but never forks pays 0.86 ms at start-up.

## 11. Development effort: single-thread compared with automatic whole-card

**Method:**
- Hand classification of all 504 tickets, plus `git log` on main and on the fork.
- The classes and scripts are this sweep's own; tickets have no topic field.
- Ticket counts and churn are proxies, not hours. Per-ticket hours are UNKNOWN.
- **Denominators:** 393 done tickets (one is unclassified in the done column), and 349 non-merge fork commits from `78d4ac73dd3` to `bc010429bf5` (352 to the knc head; one commit is unclassified).

| Group | All tickets | Done tickets | Fork commits | Fork churn (-w) |
|---|---|---|---|---|
| Compiler autopar plus whole-card measurement (strict) | 18 (3.6%) | 7 (1.8%) | 6 (1.7%) | 583 (3.0%) |
| … plus parallel runtime (libgomp KNC, PSTL, density) | 46 (9.1%) | 30 (7.6%) | 34 (9.7%) | 4,027 (20.5%) |
| Single-thread non-SIMD (scalar/x87, scheduling, one-worker nests, flags) | 110 (21.8%) | 68 (17.3%) | 70 (20.1%) | 3,523 (18.0%) |
| Vectorization | 95 (18.8%) | 72 (18.3%) | 156 (44.7%) | 8,556 (43.6%) |
| Bring-up, libraries, infrastructure, measurement, bandwidth | 240 (47.6%) | 222 (56.5%) | 88 (25.2%) | 3,516 (17.9%) |
| LLM | 13 (2.6%) | 0 | 0 | 0 |

**FACT:**
- **Calendar:**
  - All compiler-autopar implementation (S15-93, S15-96) happened between 2026-11-22 22:49 and 2026-11-23 20:41 EST.
  - Before that there was only S9-19, on 2026-11-10: created 19:10, started 19:26, approved 19:44, card note 20:56 EST. S9-19 also covered AutoFDO.
  - No autopar ticket has started since 2026-11-23.
- **Owner's goal and S16:**
  - The owner stated the goal of spreading serial hot loops over the cores on 2026-11-21 (`CURRENT_STATE.md:162`).
  - Of the 101 tickets in sprint S16, 69 are single-thread (46 non-SIMD, 23 SIMD).
  - 11 are compiler-automatic whole-card, and none of those has started (e.g. S15-88 `ready`; S15-125, S16-11, S16-12, S16-14 `draft`).
- **ADR-0019:** charters much of S16 as one-hardware-thread work.
- **Rounded answer:** about 40% of tickets (205/504) and about 65% of fork commits (226/349) went to single-thread code generation. Automatic whole-card acceleration got 3.6% of tickets and 1.7% of fork commits, or about 9% and 10% if the shared runtime is included.

## 12. Greatest remaining opportunity without relaxing ADR-0003

Shares are S15-83 per-program-mean points and are upper bounds. Gains and feasibility are HYP.

1. **Make the existing autopar safe to turn on by default.** This is the largest and cheapest lever for benchmark kernels. Its measured application-class gain is about 1.0x.
   - **What it needs:** S15-88 thread choice, the S15-94 work guard, and a nesting rule (S16-12).
   - **What it would unlock:** about 26.8 pp of run time that is already legal and taken (24.6 pp accelerated, of which about 8.9 pp is PolyBench setup). Today 0% of users reach it.
   - **Evidence:** pragma-free large inputs show 15.4x (setup), 3.0x (kernel), 2.4x (setup), 1.49x (test harness) and 1.34x (initialization). Kernel-level evidence outside the panel: NPB-CG 7.1x, spectral-norm 14.5x at the census size.
   - **Blockers:** the small-input losses (geomean 0.753x) and the taken-but-losing loops (Q4, tramp3d, gemm).
   - **Risk:** no new legality proofs and no FP risk. The gate is ADR-0017's rule of at most 5% small-input loss.
2. **Wider outer-loop legality with each output keeping its order (about 13 pp):**
   - array and scalar privatization: NPB-MG resid/psinv, 2.3 pp;
   - a map plus in-order fold split: NPB-EP `ep.f90:160`, 2.35 pp, or up to 4.3 pp for EP's whole run ((54 + 37.4 libm + 8.6)/23), since the libm time is inside that loop;
   - imperfect-nest dependence analysis or distribution: PB-gemm 3.6, PB-atax 2.1 (initialization);
   - HPCG SpMV, 1.2;
   - ludcmp `:113/:114` (about 0.8, insufficient analysis) through S15-125 plus a team. The `:105/:107` part (0.75) is genuinely carried and is not counted here.
   - Manual OpenMP ceilings (not exact) are 30x on MG and 49-53x on EP.
3. **Loop collapse and other fixes for small trip counts (about 4.9 pp):** PB-heat-3d and the cost class. This depends on item 1's work guard.
4. **Integer histogram privatization (NPB-IS, about 2.1 pp):** exact, because it is integer-only. The exact OpenMP-source ceiling is 31x.
5. **Library time inside parallel loops** (STREAM `memcpy`, S16-13): about 1.65 pp.
6. **Low or no evidence:**
   - Early-exit loops: 6.0 pp after the interpreter and compressor state (7.9 pp, genuine dependence) is removed. Q2, bullet and fannkuch were never examined.
   - Pipeline or task parallelism: no census exists.
   - llama.cpp: autopar is not the lever. Its outer loops are already hand-threaded, and its dot kernels are single-thread vectorization work.
7. **A separate population (manual OpenMP, not compiler acceleration):** the libgomp task runtime. 9 of 12 BOTS programs lose, time out or fail on large inputs, and no ticket covers it.

**HYP:** the remaining x87 question (values used inside the loop, S15-125's strips) costs engineering effort, not speed. NPB-CG kept 7.1x with the carry.

---

## Missing evidence for subsequent investigation

| # | Missing measurement | How to obtain | Where |
|---|---|---|---|
| 1 | Census and time-weighted refusal classes at the current `knc` head (after S15-93/96/117), labelled by enclosing loop, with x87, type-aware reduction, interpreter-state and "taken but no gain" classes, and with a setup/kernel/verify tag per taken loop | Rerun `tools/s15_83.py` census/collect; change the host classifier to label enclosing loops | Host + card (S15-83 follow-up) |
| 2 | Per-loop trip counts and calls per taken or guarded loop (bullet, tramp3d, zlib, Q2, Q4); guard pass and fallback counters | Instrumented rerun; calibrates S15-94's work guard | Card (S15-88) |
| 3 | Automatic thread choice against the best fixed N, under ADR-0017's 5% rule | Implement and measure S15-88 | Card (S15-88) |
| 4 | Bare `-ftree-parallelize-loops` (team chosen at run time) and `OMP_DYNAMIC` | Two extra S15-83 arms | Card |
| 5 | LUD verification vs factorization and NW's historical 1.41x | Capture LUD's `Time consumed(ms)` separately from compared text. Use parloops dumps and matched flag controls to distinguish mechanisms. SRAD v1 had phinix_par60 10.45 s against fixed60 10.57 s. | [S16-66 host and card results](autopar-claims-audit.md#matched-card-controls) |
| 6 | Source OpenMP contribution in MilkyWay | `-mphinix -fno-openmp` control | [S16-66 card results](autopar-claims-audit.md) |
| 7 | Panel repeated with 3 or more launches per arm (ABBA), at a head that includes S15-117; colwalk plus autopar A/B on cholesky and ludcmp | `tools/s15_90.py` rerun | Card |
| 8 | Donor gaps where autopar wins (cholesky large timeout; atax, jacobi-2d, ludcmp, Q1 donor outputs differ) | Longer caps; a tolerance or program-verification oracle for the donor | Card (S15-90/S16-41) |
| 9 | GCC 5.1.1 parallel arms: `-ftree-parallelize-loops=60` on the pragma-free programs, and source OpenMP on the OpenMP programs, so parallel code can be compared compiler against compiler | Two donor arms in the panel | Card (S15-90) |
| 10 | Manual OpenMP ceilings for NPB CG, MG and EP | S16-41 reran the six rows and retained compared output. CG and MG still lack byte-exact donor comparisons. EP's verified headlines use one-worker GCC-KNC. | [S16-41 results](whole-card-panel.md#output-differences) |
| 11 | First refusal for HPCG SpMV, NPB-MG resid/psinv, ludcmp `:113`, Q2 `common.h:16`, fannkuch, bullet exit loops, llama.cpp `mul_mat` outer loops | `-fdump-tree-parloops2-details` at head plus source reading | Host only |
| 12 | Exact hand prototypes: EP map plus ordered fold, MG privatization, the S15-92 team arm, S15-125 with a team; colwalk exactness on data that rounds | As S15-91 did for CG | Card (S15-125, new tickets) |
| 13 | Cost per call of an inactive nested region; autopar called from many user pthreads (oversubscription risk) | Microbenchmark | Card (S16-12) |
| 14 | Per-region density re-measured with S15-20 parking; S15-21 idle-wake cost per program | libgomp probes (S13-02 rerun) | Card |
| 15 | llama.cpp compiler-only baseline (GGML 1 worker, no autopar); autopar decode | Two more arms | Card (S17) |
| 16 | Autopar over the 315 S15-57 pragma-free programs | Add an autopar arm (measure only, no tuning) | Card |
| 17 | Hand-parallel references for pragma-free M5 units (ADR-0017 point 2) | Hand teams like S15-91 | Card |
| 18 | Application-class autopar population beyond 7 programs (e.g. the S15-57 application suites), with time in taken loops | Census plus autopar arm on application programs | Host + card |
| 19 | SIMD time-weighted coverage (vector elapsed fraction) beyond the TSVC-2 and llama.cpp proxies | PC-sample classification of vector against scalar instructions over the panel | Card |
| 20 | Effort in hours and card-seconds per class | Session logs or a token ledger; the card job ledger summed by ticket; a `topic:` field on tickets | Host |

## Executive summary

- **FACT, default:** automatic thread parallelization exists but is off by default and not in `-mphinix`, so ordinary users get 0% automatic thread parallelism today. SIMD vectorization is default-on and milestone-gated.
- **FACT, coverage:** at S15-83, opt-in autopar (N=60) had 12.3% of serial run time in taken loops (per-program mean). 15 of 23 programs had none. It saved 1.68% of corpus seconds, of which about 0.68% is real; the rest is noise.
- **HYP, coverage after S15-93/96:** about 27% taken, or about 25% accelerated, of which about 9 pp is PolyBench setup. No re-census exists.
- **FACT, panel:** on 12 pragma-free panel programs, autopar preserves the compared output.
  - Large inputs: median 1.01x, geomean 1.53x.
  - Of the 5 large-input wins, 3 are benchmark setup and 1 is a test harness. Only jacobi-2d (3.0x) is a timed kernel.
  - Small inputs: geomean 0.75x, with no wins.
  - Application-class programs (zlib, SQLite, MilkyWay, bullet, clox, tramp3d, HPCG): about 1.0x.
- **FACT, kernels:** NPB-CG's 60-worker autopar and hand-team whole-program ratios are 7.12x and 7.3x under the separate conditions in §3c. Spectral-norm ranges from 0.48x to 43x by size. Open issues include imperfect nests, privatization, indirect writes and function-pointer kernels. The Qwen throughput comparison in §3c varies GGML worker count and build flags.
- **Premise corrections:**
  - LUD's 119.39x compares the whole `-v` invocation with whole-card GCC-KNC vs one-worker GCC 5.1.1. In the matched follow-up, 99.98% of the autopar saving is outside factorization. The dump points mainly to the verifier, with matrix setup also outlined.
  - MilkyWay is a source OpenMP program.
  - Colwalk is single-thread.
  - No GCC 5.1.1 parallel arm exists, so whole-card ratios against GCC 5.1.1 are not compiler-against-compiler comparisons.
- **FACT, model and runtime:** there is no KNC profitability model, only an iteration count. The runtime has persistent, parked, prefetched teams, but no adaptive thread count (only the manual `GOMP_KNC_THREADS_PER_CORE` knob) and no work-based serial fallback.
- **FACT, effort:** effort went mostly to one thread: about 40% of tickets and 65% of fork commits, against 3.6% and 1.7% for automatic whole-card work. No autopar ticket has started since 2026-11-23.
- **HYP, best next step:** the biggest gain that keeps ADR-0003 is making existing autopar safe by default (S15-88 plus the work guard). That is the largest lever for benchmark kernels, but no application-class gain has been measured. Next is wider order-preserving outer-loop legality (about 13 pp): privatization, map plus ordered fold, imperfect nests.

---

**Reconciliation notes (lead, on the reviewers' corrections):**
- Not applied: the fact check's `params.opt` line numbers (934-936 / 938-940). Line 934 is blank; the option entries begin at 935 and 939, so the draft's 935-937 and 939-941 are kept.
- LUD's timing line is `lud.c:123`, not :122 as one reviewer wrote.
- "Excludes S15-117" is upgraded to FACT. The slot-1 binaries are still dated 2026-11-23 23:18 EST, and S15-117 merged on 2026-11-27 at 01:04.
- All other corrections were applied as given or checked at source: BOTS 9 of 12 (`head-results.md:47-69`), S15-94 Q1/Q4 (`S15-94.md:59`), S13-02 and S15-46 states, the cholesky and ludcmp setup loops (`s15-93-parloops-alias-guard.md:90-91`, `s15-117.md:26-30`), and 393 done tickets.
