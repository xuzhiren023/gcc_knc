# Progress review (GPT 6.2 consultant), forwarded by the owner 2026-11-29

Recorded as received, condensed. Input for review; the lead's adoption is in CURRENT_STATE (2026-11-29 progress
review entry), the S17 charter and the ticket notes dated 2026-11-29 13:20 EST.

- **Overall.** The results reinforce ADR-0020 and the S17 direction; no new major workstreams; do not expand the sprint.
- **1. HPCG: prioritize integration.** S16-73 and S16-79 are high-priority Milestone C candidates. If baselines are
  identical, phases do not overlap and interactions are favourable, 1.42x and 2.5x would combine to about 9.6x
  (a conditional projection, not a forecast). After integration measure individual and combined speedup, exactness,
  forward/backward Gauss-Seidel dependence preservation, schedule construction and amortization, synchronization and
  memory interaction, full solver validation, unchanged-source compiler applicability. Hand prototypes are not compiler
  acceleration. The 1.3x manual OpenMP result is not the ceiling.
- **2. S15-88 and S16-68.** Two deficiencies: not rejecting unprofitable parallel execution (S16-68) and choosing the
  wrong worker count (S15-88). Keep both acceptance criteria; serial is a candidate; regret against the best tested legal
  configuration including serial; investigate spectral-norm (about 5x) first; do not tune thresholds to the panel,
  validate across sizes and held-out configurations. Milestone B is incomplete until the combined policy prevents
  substantial regressions and keeps large-input gains.
- **3. S16-72.** Explain the 20-102 ulp difference before accepting MG: find the first divergent operation; distinguish
  wrong privatization, uninitialized or reused private storage, dependence violations, changed arithmetic order, x87
  excess-precision and spill rounding. An ADR-0003-permitted difference uses the documented exception procedure with
  independent evidence; a small relative difference alone is not legality.
- **4. S16-80.** Fixed-order parallel sums only when existing GCC options authorize reassociation; never under plain
  `-mphinix`; show end-to-end benefit before expanding; MilkyWay's neutral result is a legitimate negative finding.
- **5. S16-61.** Close conservatively: no consistent benefit; resolve the CG/MG discrepancy; if nothing remains, close and
  release the GCC slot; no further table refinement without a significant application bottleneck.
- **6. S16-74.** Agrees 1% is inappropriate; two exclusive runs are not a repeatability distribution; packed execution is
  screening only; exclusive confirmation for small differences, calibration and release acceptance; document it.
- **7. S16-82.** Consistent with ADR-0023; verify explicit `-fopenmp` still works and that future automatic threading
  never silently activates source OpenMP.
- **8. Priorities.** (1) Approve Milestone A; (2) fix S15-88's selection and integrate S16-68; (3) advance the exact HPCG
  transformations toward compiler implementation; (4) resolve the MG discrepancy; (5) close remaining single-core
  investigations and release slots under their stop rules.
- The consultant did not verify the repository, captures or combined HPCG behaviour.
