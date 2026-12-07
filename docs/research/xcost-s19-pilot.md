# xcost S19 pilot

Input SHA-256 workload.json=f645e24f664f629979371944490aabcfffe1f512e354e26e80c8f6fa9b40c118 implementation.json=5fb845be214006f68951397e4cd0d1b99cab07304b7f9d5664db9aa26a0e4eb6 execution.json=2c47d85887bb5ea1f6bc5654bcfefdcbcfdf53b7da899c239ff3877f60f689f6 knc-machine.yaml=0469389853ced1d57f2c939bb866f1467cad7c8cc39484e39effff77e102cb48 knc-7120-runtime.json=4d585f6a7d5f910e8bbce2926438231c119d25aa9465fe645433ccec01c34897

Fresh process, launch to exit, including initialization, verification and output. Input staging and external comparison are outside. S14-09 host arm names and ranges come from docs/research/card-vs-x64-host.md. S16-145 card arms use ce1f78844d1, -mphinix and no source OpenMP. C pins one context with autopar off. F enables adaptive autopar. Each large median uses two timed rounds after warmup.

## Model

The floor uses the 60-core, four-context KNC 7120 runner at turbo, the documented 352 GB/s DRAM peak and the issue ceilings (R01 pp.19,23–24 and R17 slides 10–14, verified architecture). Scenarios overlap issue and arithmetic, then add disjoint calls and transfers. Process prices use S16-243 production-card probes. Times are seconds, with observed ranges for measurements and central 80% scenario intervals. S19 credits 80% of each exclusive saving. [ADR-0026](../adr/0026-cost-estimation-validation.md)

## HPCG

HPCG 3.1, 104³ with grids 104/52/26/13 and one CG set. Sparse SpMV rows read values and indirect x, reducing in source order. SYMGS updates x in place in two ordered sweeps per visit. Sources are S15-09 hpcg-3.1/src/{CG,ComputeSPMV_ref,ComputeSYMGS_ref,GenerateCoarseProblem,GenerateProblem_ref}.cpp and docs/research/s16-79-symgs-levels.md.

- plain build. Binary64. FMA enabled. Reference row order. HPCG VALID, 50 iterations and matching printed residual. Launch to exit. S14-09 HPCG/auto/workload.exe, GCC 14.4 -O3 -march=native, auto16. SpMV at 0x100405740 and SYMGS at 0x100405860.
- rewrite build. Binary64. FMA enabled. Ordered reductions, input-specialized stencil and wavefront. HPCG VALID, 50 iterations and matching printed residual. Launch to exit. S14-09 HPCG/.build/large/program.exe, SpMV at 0x100407040 and SweepGrid at 0x1004080e0/0x1004083e0. The matrix-free rewrite is ineligible for HPCG submission.
- C build. x87 extended scalar, binary64 vectors. Contracted vector paths. Serial reference row order. HPCG VALID and exact retained results. Launch to exit. S16-145 HPCG-large.tgz/bin.C gathers and divides at 0x4067bf/0x406a49. The scenario counts one divide per row and sweep across 313 assumed fine visits.
- F build. x87 extended scalar, binary64 vectors. Contracted vector paths. SpMV row order and SYMGS dependencies preserved. HPCG VALID and exact retained results. Launch to exit. S16-145 HPCG-large.tgz/bin.F, gather at 0x408393 and guarded SpMV/SYMGS dispatch. From HPCG-large.txt:1453–1454 and S16-79, charge two sweeps × (levels−1) over 313 visits each at 104³/120, 52³/30 and 26³/15. The model omits 160 fallback visits.

| Quantity | Seconds or ratio | Class and source |
| --- | ---: | --- |
| T_host plain | 57.6881 [57.5776–58.3097] | Measurement, `docs/research/card-vs-x64-host.md:339` |
| T_host rewrite | 19.7322 [19.7218–19.7681] | Measurement, `docs/research/card-vs-x64-host.md:339` |
| T_now C | 662.2759 [661.9616–662.5901] | Measurement, `.work/_shared/S16-145/card/out/HPCG-large.txt:2184–2195` |
| T_now F | 94.46736 [94.00132–94.9334] | Measurement, `.work/_shared/S16-145/card/out/HPCG-large.txt:2184–2195` |
| SpMV C / F | 196.566 / 15.2158 | Measured, 29.7% / 16.1% of wall, `.work/_shared/S16-145/card/out/HPCG-large.txt:2184–2195` |
| SYMGS C / F | 449.286 / 63.198 | Measured, 67.8% / 66.9% of wall, `.work/_shared/S16-145/card/out/HPCG-large.txt:2184–2195` |
| Validation C / F | 32.8659 / 4.48324 | Measured, 5.0% / 4.7% of wall, `.work/_shared/S16-145/card/out/HPCG-large.txt:2184–2195` |
| T_LB | 0.0472061 | Conditional floor (SpMV audited reads 0.0466303, SYMGS audited reads 0.000575785) |
| A. Guarded SpMV inspection and shared row team (S16-73/101) | 181.351 | Measured C-to-F saving, SpMV |
| A. Fused ordered SYMGS level scheduling (S16-107/108) | 386.088 | Measured C-to-F saving, SYMGS |
| T_AB from C | 208.3248 | Scenario, wall minus 80% of eligible savings |
| T_AB from F | 94.46736 | Scenario, wall minus 80% of eligible savings |

Floor audit. One benchmark CG chain includes an initial fine SpMV and at least 50 ordered SpMVs. Each reads 12 × (3×104−2)³ stored bytes (values and indices) in the frozen sparse representation. For SYMGS count only the coefficients of one fine forward sweep, 8 × (3×104−2)³ bytes. Subtract 34 MiB per sweep, a generous cache allowance from knc-machine.yaml l1_data_capacity and l2_physical_capacity (R01 pp.19,22–23, verified early architecture description). Use the raw interface ceiling and assume each ordered sweep accesses its stored inputs. Exclude x, allocation, writebacks, team barriers, divisions, extra passes and compiler-specific instructions. The host matrix-free rewrite is input-specialized and has a different storage contract. T_LB/T_now F is 0.04997%.

| Priced scenario term | Seconds | Share of measured wall | Resource seconds before overlap |
| --- | ---: | ---: | --- |
| C SYMGS fine-grid divides | 20.8298 [20.8298–20.8298] | 3.1% | x87_divide 20.83 |
| C startup_seconds | 0.00226723 | 0.0% | S16-243 process probe |
| C modeled subtotal | 20.8321 | 3.1% | Scenario estimate |
| C wall residual | 641.444 | 96.9% | Measured wall minus scenario |
| F SpMV entry at 120 | 0.0407692 [0.0399162–0.0690942] | 0.0% | entry 0.04077 |
| F SpMV entry at 60 | 3.82102e-05 [3.33528e-05–5.54906e-05] | 0.0% | entry 3.821e-05 |
| F SYMGS barriers, fine | 5.94885 [5.34126–8.43598] | 6.3% | barrier 5.949 |
| F SYMGS barriers, middle | 1.02323 [0.974339–1.27328] | 1.1% | barrier 1.023 |
| F SYMGS barriers, coarse | 0.296471 [0.295615–0.397775] | 0.3% | barrier 0.2965 |
| F startup_seconds | 0.00226723 | 0.0% | S16-243 process probe |
| F modeled subtotal | 7.31162 | 7.7% | Scenario estimate |
| F wall residual | 87.1557 | 92.3% | Measured wall minus scenario |

SYMGS dominates F, followed by SpMV. The residual includes their executor and guard costs. Validation includes sparse calls (tools/s16_65_phases.py), so subtracting it in full would overlap model charges. F already contains both class A changes. T_AB from F / plain host is 1.638× (different contracts, labelled, not ranked). T_AB from F / rewrite host is 4.787× (different contracts, labelled, not ranked).

**Verdict · plain and rewritten host — open, needs exclusive SYMGS executor time split into row work, loaded barriers and inspector/fallback, plus per-grid SpMV traffic at the observed teams.**

## NPB-EP

NPB 3.4.2 class A, 4,096 independent batches, 2^29 uniform draws, 2^28 candidate pairs and 210,832,767 accepted pairs. The modulo-2^46 stream feeds radius rejection, log, divide, sqrt, binning and ordered sums. Sources are S16-65/build/NPB-EP-large/C/{ep.f90:157–213,npbparams.h} and S15-90 NPB common/randi8.f90 and EP/verify.f90:31–35.

- plain build. Binary64. Contracted radii. OpenMP batch reduction. Benchmark verification, 1e-8 relative sums and pair count. Launch to exit. S14-09 NPB-EP-large/omp/workload.exe, GCC 14.4 -O3 -march=native. vranlc_ at 0x100402ae0, scalar log/divide/sqrt at 0x100401257–0x10040126d.
- rewrite build. Binary64. Contracted SIMD radii. Ordered fold of independent batches. Benchmark verification, 1e-8 relative sums and pair count. Launch to exit. S14-09 NPB-EP/.build/large/program.exe, scalar log at 0x100401230 and packed divide/sqrt at 0x100401291–0x1004012ba.
- C build. x87 extended intermediates. Uncontracted scalar Gaussian. Serial batch and sum order. 1e-8 relative verification and exact retained results. Launch to exit. S16-145 NPB-EP-large.tgz/bin.C. RNG 0x402a40–0x402a84 has 18 instructions per pair. Optimistic pairing gives 13 bundles for radii and rejection at 0x401650, and 24 outside libm for accepted-pair bridges, control word, binning and sums. Log at 0x4016c1, divide at 0x4016e6 and inline sqrt at 0x4016ea.
- F build. x87 extended intermediates. Uncontracted scalar Gaussian. Serial batch and sum order. 1e-8 relative verification and exact retained results. Launch to exit. S16-145 NPB-EP-large.tgz/bin.F declined batch parallelism. RNG at 0x4034c0–0x403504, radius at 0x401f10 and log/divide/sqrt at 0x401f81/0x401fa6/0x401faa match C counts.

| Quantity | Seconds or ratio | Class and source |
| --- | ---: | --- |
| T_host plain | 0.830618 [0.800786–0.850361] | Measurement, `docs/research/card-vs-x64-host.md:333` |
| T_host rewrite | 0.645331 [0.644847–0.645629] | Measurement, `docs/research/card-vs-x64-host.md:333` |
| T_now C | 93.22003 [93.16606–93.27401] | Measurement, `.work/_shared/S16-145/card/out/STREAM-large.txt:10441–10444,10662–10667` |
| T_now F | 93.5309 [93.32846–93.73334] | Measurement, `.work/_shared/S16-145/card/out/STREAM-large.txt:10441–10444,10662–10667` |
| S14-09 card versus rewritten host | 157.17× | Different contracts, labelled, not ranked. `docs/research/card-vs-x64-host.md:333` |
| Compute C / F | 93.2068 / 93.515 | Measured, 100.0% / 100.0% of wall, `.work/_shared/S16-145/card/out/STREAM-large.txt:10441–10444,10662–10667` |
| Validation C / F | 6.23445e-05 / 6.899e-05 | Measured, 0.0% / 0.0% of wall, `.work/_shared/S16-145/card/out/STREAM-large.txt:10441–10444,10662–10667` |
| T_LB | 0.000209715 | Conditional floor (RNG audited advance 0.000209715) |
| T_AB from C | ≤ T_now | Upper bound, batch parallelism unpriced |
| T_AB from F | ≤ T_now | Upper bound, batch parallelism unpriced |

Floor audit. Under the fixed-work contract the RNG advances the stream for each draw. Allow 16 draw advances per instruction and two instructions per bundle, granting ideal vector packing, pairing and perfect whole-card distribution. Exclude Gaussian work, the serial recurrence of the current inner loop, library calls and the current x87 sequence. A different implementation could overlap the regions. T_LB/T_now F is 0.0002242%.

| Priced scenario term | Seconds | Share of measured wall | Resource seconds before overlap |
| --- | ---: | ---: | --- |
| C RNG pairs | 3.62388 [3.62388–3.62388] | 3.9% | issue_bundles 3.624 |
| C Gaussian radii | 5.2345 [5.2345–5.2345] | 5.6% | issue_bundles 5.234 |
| C Accepted Gaussian pairs | 47.9172 [43.3632–64.4234] | 51.4% | issue_bundles 7.59, call:log 35.51, x87_divide 6.237, fsqrt assumption 6.167 |
| C startup_seconds | 0.00226723 | 0.0% | S16-243 process probe |
| C modeled subtotal | 56.7779 | 60.9% | Scenario estimate |
| C wall residual | 36.4421 | 39.1% | Measured wall minus scenario and 6.23445e-05 s of exclusive validation |
| F RNG pairs | 3.62388 [3.62388–3.62388] | 3.9% | issue_bundles 3.624 |
| F Gaussian radii | 5.2345 [5.2345–5.2345] | 5.6% | issue_bundles 5.234 |
| F Accepted Gaussian pairs | 47.9172 [43.3632–64.4234] | 51.2% | issue_bundles 7.59, call:log 35.51, x87_divide 6.237, fsqrt assumption 6.167 |
| F startup_seconds | 0.00226723 | 0.0% | S16-243 process probe |
| F modeled subtotal | 56.7779 | 60.7% | Scenario estimate |
| F wall residual | 36.753 | 39.3% | Measured wall minus scenario and 6.899e-05 s of exclusive validation |

S16-243 warm scalar log is the largest priced term. RNG recurrence and x87/GPR transfers remain in the residual. Gaussian issue includes caller bridges (R03 §§3.2.1–3, pp.15–22). G01 in knc-reference-gaps.md records a compiler heuristic that prices sqrt like divide. The inline fsqrt scenario assumes 3/39/70 cycles (scheduler, rounded divide-like heuristic and donor priors from s14-03-model-disagreements.md). Its endpoints are sensitivity assumptions. The S16-243 sqrt call includes a library boundary. Older M4 sampled exposure estimates are 36.794 s for log, 51.174 s for the caller transform and 8.402 s for RNG (m4-baseline.md). EP validation is the verify call at ep.f90:222–225. S16-239 decline-green.out:6,11 has probe-only F/C medians of 0.9989 and 1.9649 at widths 3 and 3456. EP declined once in the S16-145 preflight, and the S16-239 large recheck covered STREAM.

**Verdict · plain and rewritten host — open, needs a one-context KNC timing of inline fsqrt and x87/caller overhead on the accepted EP radii, and exclusive RNG/Gaussian timers with a same-contract batch/ordered-fold trial.**

## STREAM

16,777,216 binary64 elements per array, 20 timed passes each of copy, scale, add and triad. The copy and triad bodies read one and two arrays respectively and write one. The whole launch includes validation and writing all three arrays. Sources are S16-65/build/STREAM-large/C/{build.log:3,stream.c:309–358} and S16-64 tools/corpus/stream_capture.c.

- plain build. Binary64. Contracted Triad. Elementwise kernels and ordered validation sum. 1e-13 relative average absolute error per array. Launch to exit including arrays. S14-09 STREAM-large/omp/workload.exe, GCC 14.4 -O3 -march=native and OpenMP16, temporal stores and FMA at 0x100401126.
- rewrite build. Binary64. Contracted Triad. Elementwise kernels and ordered validation sum. 1e-13 relative average absolute error per array. Launch to exit including bulk array writes. S14-09 STREAM/.build/large/program.exe, OpenMP16 and non-temporal Copy and Triad stores at 0x1004014ae/0x1004016b4.
- C build. Binary64 kernels, x87 extended validation. Contracted Triad. Elementwise kernels and ordered validation sum. 1e-13 array check and exact retained results. Launch to exit including arrays. S16-145 and S16-239 STREAM-large.tgz/bin.C use NGO, completion fences and the same 8-wide Copy/Triad at 0x401928–0x401956 and 0x401b28–0x401b70. The issue estimate uses one bundle per instruction.
- F build. Binary64 kernels, x87 extended validation. Contracted Triad. Elementwise kernels and ordered validation sum. 1e-13 array check and exact retained results. Launch to exit including arrays. S16-145 and S16-239 STREAM-large.tgz/bin.F dispatch both loops at 60 workers. S16-239 Copy has split temporal stores at 0x40407d–0x404084. Triad FMA/stores at 0x4041a6/0x4041c6 (S16-145) and 0x404666/0x404686 (S16-239). The NGO estimate includes issue plus warm fork/join.

| Quantity | Seconds or ratio | Class and source |
| --- | ---: | --- |
| T_host plain | 2.30689 [2.22721–2.33663] | Measurement, `docs/research/card-vs-x64-host.md:329` |
| T_host rewrite | 0.957474 [0.915229–0.975937] | Measurement, `docs/research/card-vs-x64-host.md:329` |
| T_now C | 6.946109 [6.942413–6.949805] | Measurement, `.work/_shared/S16-239/panel/large.out:237–239,1810–1815` |
| T_now F | 1.820512 [1.805487–1.835538] | Measurement, `.work/_shared/S16-239/panel/large.out:237–239,1810–1815` |
| Prior T_now C | 6.947225 [6.945934–6.948516] | Measurement, `.work/_shared/S16-145/card/out/STREAM-large.txt:1027–1030` |
| Prior T_now F | 1.863098 [1.838085–1.888111] | Measurement, `.work/_shared/S16-145/card/out/STREAM-large.txt:1027–1030` |
| Init C / F | 0.324611 / 0.0447797 | Measured, 4.7% / 2.5% of wall, `.work/_shared/S16-239/panel/large.out:237–239,1810–1815` |
| Kernels C / F | 5.09348 / 0.22466 | Measured, 73.3% / 12.3% of wall, `.work/_shared/S16-239/panel/large.out:237–239,1810–1815` |
| Validation C / F | 0.279466 / 0.279093 | Measured, 4.0% / 15.3% of wall, `.work/_shared/S16-239/panel/large.out:237–239,1810–1815` |
| Report/output C / F | 1.11498 / 1.12479 | Measured, 16.1% / 61.8% of wall, `.work/_shared/S16-239/panel/large.out:237–239,1810–1815` |
| T_LB | 0.0188267 | Conditional floor (Copy audited reads 0.00560035, Triad audited reads 0.0132264) |
| A. Adaptive team for initialization and the four STREAM kernels | 5.14865 | Measured C-to-F saving, Init, Kernels |
| B. NGO in the outlined Copy and Triad loops | 0.0462458 | Scenario saving, 0.1284 preflight visit seconds minus 0.0821538 modeled NGO plus fork/join |
| T_AB from C | 2.790188 | Scenario, wall minus 80% of eligible savings |
| T_AB from F | 1.783516 | Scenario, wall minus 80% of eligible savings |

Floor audit. The benchmark requires separate timed Copy and Triad passes. Count only the input footprint of each pass, subtracting the same generous 34 MiB cache allowance for every pass. Exclude output traffic, cache-line acquisition, scale, add, validation and serialization. The documented raw interface ceiling applies at the selected core clock. T_LB/T_now F is 1.034%.

| Priced scenario term | Seconds | Share of measured wall | Resource seconds before overlap |
| --- | ---: | ---: | --- |
| C Copy | 0.440402 [0.440402–0.440402] | 6.3% | issue_bundles 0.4404 |
| C Triad | 0.629146 [0.629146–0.629146] | 9.1% | issue_bundles 0.6291 |
| C startup_seconds | 0.00226723 | 0.0% | S16-243 process probe |
| C io_seconds | 0.647947 | 9.3% | S16-243 process probe |
| C modeled subtotal | 1.71976 | 24.8% | Scenario estimate |
| C wall residual | 4.94688 | 71.2% | Measured wall minus scenario and 0.279466 s of exclusive validation |
| F Copy | 0.0335202 [0.031081–0.0363882] | 1.8% | memory_bytes 0.03276 (measured at the other clock) |
| F Triad | 0.0486336 [0.0451138–0.0526654] | 2.7% | memory_bytes 0.04787 (measured at the other clock) |
| F startup_seconds | 0.00226723 | 0.1% | S16-243 process probe |
| F io_seconds | 0.647947 | 35.6% | S16-243 process probe |
| F modeled subtotal | 0.732368 | 40.2% | Scenario estimate |
| F wall residual | 0.809052 | 44.4% | Measured wall minus scenario and 0.279093 s of exclusive validation |

Report/output dominates F. Validation is checkSTREAMresults() alone (stream.c:381–383 and tools/s16_65_clock.c). S16-239 supplied the newer C/F recheck. Class B uses PHINIX preflight at 1.330 ticks/ns (inferred from the S15-67 turbo TSC row), aligned chunks and fenced NGO completion (R27 pp.393–398). S11-06 sweep 2 predates the S15-33 turbo enable, so we widen its 60-worker copy/triad intervals by about 7.7%. The subtotal includes the NGO proxy and buffered output scenario (S16-243 and 3×16,777,216×8 payload bytes). T_AB from F / plain host is 0.7731× (different contracts, labelled, not ranked). T_AB from F / rewrite host is 1.863× (different contracts, labelled, not ranked).

**Verdict · plain and rewritten host — open, needs matched Copy/Triad timings for F versus NGO at the same pages and clock, and host/card wall timings with matched output duties.**
