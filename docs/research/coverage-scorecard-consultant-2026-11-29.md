# Optimization coverage and product scorecard (GPT 6.2 consultant), forwarded by the owner 2026-11-29

Owner: "I have asked consultant about broad optimization on all kind of programs. Here's the answer. Review it with
Fable 5.2 agent in extra high think depth." Recorded as received, condensed. Input for review, not an adopted decision.

- **Thesis.** Measure optimization coverage, not only performance. Population B's 1.28-1.36x comes almost entirely from
  NPB-CG: a successful optimization, not yet a broadly successful compiler feature.
- **1. Mechanism coverage matrix.** Classify each mechanism by the computational pattern it supports: independent-output
  parallelization (HPCG SpMV; sparse/solvers), dependency-preserving wavefront scheduling (HPCG Gauss-Seidel; solvers,
  grids), scratch-array privatization (NPB-MG; weather, engineering, imaging), histogram privatization (NPB-IS;
  statistics, imaging, classification), ordered map-and-fold (NPB-EP; reductions), C++ alias analysis (tramp3d;
  engineering software, abstraction-heavy code), dynamic SIMD lane scheduling (future; databases, trees, ray tracing).
  Potential, not demonstrated. The lead must show each mechanism recognizes a general pattern, not one benchmark.
- **2. Code categories H/S/N/C/G/B as a product matrix.** H tuned HPC (stronger), S scientific (promising, S17 focus),
  N naive (insufficient evidence), C abstraction-heavy C++ (limited), G generated code (insufficient), B branch-heavy
  (limited acceleration). Risk: an excellent scientific compiler with little benefit to ordinary software.
- **3. Product scorecard beside the geomean:** compilation success rate, correct execution rate, acceleration rate,
  neutral rate, regression rate, parallelization coverage (share of time parallelized), vectorization coverage (share of
  scalar computation moved to IMCI), mechanism generality (independent programs benefiting). Example: 10 programs at 10x
  against 75 programs at 1.5x.
- **4. Three populations:** development (engineers may inspect), mechanism validation (correctness of transformations),
  independent product validation (unseen, chosen by a validation agent across all six categories before testing,
  compiled unchanged; same GCC-KNC build autopar on/off, plus legacy GCC where applicable).
- **5. Proposed GA targets (objectives, not predictions):** 100% correctness on the declared supported validation
  population; at least 60% of programs meaningfully accelerated; at least 30% at 1.5x or more; no reproducible
  unexplained regression above 5%; validation covering all six categories; no source changes. Supports "accelerates most
  programs in its tested domain", not "most arbitrary C, C++ and Fortran".
- **6. Management.** Keep the S17 plan; make generality a permanent acceptance dimension. Four questions per mechanism:
  what general pattern; how much real execution time; which unrelated programs benefit; what happens outside supported
  conditions. The 1.5x indicator measures engineering progress; the share of unseen programs that benefit should
  eventually measure product success. The portfolio, not each mechanism, must cover most intended workloads. Not based on
  an audit of the implementations.
