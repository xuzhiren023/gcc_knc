# S15-07 phase 1: scalar double-to-int without an fnstcw/fldcw pair per conversion

Status: **closed, no-go for all three candidates** (lead ruling 2026-11-19: results stay exact, so no double rounding
of x87 values). The card probe (section 5) confirmed the model: `fldcw` costs 7.0 ticks, and the only exact form for
computed values is 40% slower than today's code in NPB IS `randlc`.

Compiler: installed gcc-knc-16.2.0-4 (knc 04233740366), compile only, `-O2` and `-O3 -march=knc` with each unit's
own flags (the M5 serial unit list of `tools/s15_13_census.py`). Held-out bzip2, Q3, Q5, PolyBench adi and durbin were
not compiled. Tool: `tools/s15_07_census.py run` (outputs `.work/_state/s15-07/census/`). knc-twin 0.4.0, profile
card-7120-measured, 1 context, L1 scenario; every twin number is an `unvalidated_scenario_estimate`.

## Result in one paragraph

Today's `(int) d` is `fldcw` (truncate), `fistpl`, `fldcw` (restore), with the control-word copy (`fnstcw`, or, store)
placed by GCC's mode-switching pass once per region (it is redone after every call, and inside a loop when the
conversion is on a conditional path). Only two development programs execute a conversion often: NPB-IS (`randlc`, four
per call, 43.4% of the serial run) and NPB-EP (one per accepted pair in the main loop, after the `log` call). The IS
anchor (192 ticks per `randlc` call measured, knc-twin 202 with `fldcw` = 7 cycles) says the control-word loads are
not expensive enough for any alternative to save 5% there: removing their cost entirely gives at most 19% of `randlc`
(8% of IS), and every exact alternative costs as much as or more than what it removes. EP cannot reach 5% even if a
conversion were free (ceiling 4.4%). Candidate (a), hoisting the switch out of a loop, does not apply to any hot loop:
each has rounding-dependent x87 arithmetic or a call between conversions. Candidate (b) is exact only for a value
loaded from memory; for a value computed in st(0) the store to a double first rounds away the excess precision of
`-fexcess-precision=fast` and can change the result. Candidate (c) needs a range proof that no hot site has.

## 1. Census (static, -O2; -O3 adds inlined copies of the same sites)

| Unit | Functions with conversions | Innermost loops with fldcw | Hot? (M4 serial profile, m4-baseline.md) |
|---|---:|---:|---|
| NPB-IS | 2 (`randlc`, `create_seq`) | 1 (`create_seq`, 4 calls) | **yes**: `randlc` 43.38% (5.193 s of 12.0 s), 4 conversions per call, 2^25 calls |
| NPB-EP | 3 (`MAIN__`, `randlc_`, `vranlc_` of randi8) | 1 (pair loop, 1 `call log`) | **yes**: one conversion per accepted pair (pi/4), 2^28 pairs, 97.4 s; randi8 converts once per call, not per element |
| NPB-CG, NPB-MG | 4, 2 (`makea`/`sprnvc`/`icnvrt`, randi8) | CG 1 (`sprnvc`) | no: matrix and input generation |
| MilkyWay | 45 (histograms, EMD, Lua, checkpoint, model generators) | 38 | no in the force code; `nbCreateHistogram` runs on likelihood steps only (see knc-boinc) |
| WRF | 29 (Thompson, RRTMG LW/SW table indices) | 45 | Thompson is 5.81% of the run with 1-3 conversions in loops of 40-370 instructions; radiation has no measured share |
| SQLite | 25 (date/time, affinity, printf) | 19 | no: none in `sqlite3VdbeExec` or the sorter |
| HPCG, STREAM, Q1/Q2 | 2, 2, 2 | 0, 1 (`checktick`), 0 | no: setup, timer, `write_color` per pixel |
| PolyBench (6 dev), zlib, Q4, Q6 | 0 | 0 | |

Outside evidence, knc-boinc S13-17 (read-only `probes/s13_17_dtoi.c`, their release at -O3): the compact outlier
pass converts `use[i]` loaded from memory, with `fnstcw` inside the loop (conditional path). Card: 19 ms per
likelihood call, `hist_outliers` 0.89 ms of 38.53 ms per step = **2.3% of the step** if the pass took no time at all.

## 2. Model (model-first, standard tier)

Region / work / share: IS `randlc` (one call, 4 conversions, p = 0.434); EP pair loop (one pair, 0.785 conversions,
p = conversion cost / 449 ticks per pair); knc-boinc compact pass (one body, p <= 0.023). Hardware 7120, 1 thread per
core (M4/M5 serial profile); TSC 1.232 GHz ~ core clock (knc-machine.yaml `characterization_tsc_clock`).
Inputs: `latency.x87_control` = 7 cycles is a P5 prior, not measured on KNC (knc-twin parameters.md); x87 add/mul 3.02
(`x87_dependency`, R), spill/reload pair 12.1 (`spill_reload_dependency`, R), vector double-to-int 7
(`vector_long_latency.double_to_int`, R), x87 compare chain 7.1 (`x87_compare_chain`, R). Kernels: the probe's own
functions (`.work/_shared/S15-07/dtoi.s`), twin runs in `.work/_state/s15-07/twin/`.

| Kernel (unit) | base | (a) hoist | (b) vec, inexact | (b) vecx, exact for loaded values | (b) vecg, exact for st(0) values | (c) rn | base, fldcw free |
|---|---:|---:|---:|---:|---:|---:|---:|
| randlc (call), fldcw 7 | 202 | n/a | 198 | 234 | 292 | 237 | 163 |
| randlc (call), fldcw 20 | 319 | n/a | 198 | 234 | 344 | 289 | |
| thr (element), fldcw 7 / 20 | 25.0 / 51.0 | 27.0 / 53.0 | 13.0 | 22.0 | | 42.0 / 55.0 | |
| bins (element), fldcw 7 / 20 | 64.9 / 115.9 | 49.3 / 87.6 | 42.4 / 55.4 | 51.2 / 64.2 | | 65.8 / 91.5 | |

T_meas anchors: IS `randlc` 5.193 s / 2^25 calls = 191.6 ticks per call (M4 serial PC profile, 1201 samples);
knc-boinc compact pass 112 ticks per body (card) against their twin 98. T_pred/T_meas for `randlc`: 1.05 with fldcw 7,
1.66 with fldcw 20, so the anchor rejects an expensive `fldcw` (about 7, at most about 12 from the knc-boinc gap).
Dominant terms (twin): `randlc` core busy and same-context spacing, then x87 serialization; the dependency chain
through three conversions is the span. Lower bound for any conversion change in `randlc`: 163 ticks (control words
free, fistp/fild round trip kept), i.e. -19%.

Gate arithmetic (whole program, serial):

| Program | Best legal candidate | Predicted gain | Needed for 5% | Verdict |
|---|---|---:|---|---|
| NPB-IS | vecg (exact) or vecx (only if the lead accepts the double rounding of st(0), see 3) | vecg -19%, vecx -7% of `randlc` (slower); ceiling +8.3% if conversions were free | `randlc` at most 0.884 x base (vecg <= 179 ticks) | no-go |
| NPB-EP | vecg or vecx | under 0.5% (3 ticks of 449 per pair at best) | 28.6 ticks saved per conversion; a free conversion saves about 25 | no-go |
| knc-boinc (outside) | vecx (loaded value) or (a) fnstcw hoist | -21% / -24% of the pass, 0.5% of the step | | no-go |
| MilkyWay corpus, WRF | | under 0.3% (Thompson 5.81% with a few conversions per hundreds of instructions) | | no-go |

## 3. Legality notes (what "exact as the current code" requires)

- NaN and out-of-range: x87 stores 0x80000000 and raises IE; `vcvtfxpntpd2dq` gives 0 for NaN and saturates
  (knc-conversions.md, ISA Table 6.5). The exact form adds an ordered `vcmpltpd` against 2^31 and merges 0x80000000
  into lanes that fail it (negative overflow already saturates to 0x80000000). Flags: IE lands in MXCSR instead of the
  x87 status word; the probe prints both paths' `fetestexcept` result for every edge value.
- Excess precision: under `-fexcess-precision=fast` (GNU C and gfortran default) a DFmode value in st(0) may carry 64
  mantissa bits. `fistpl` truncates that value; storing it to a double first rounds it (3 - 2^-60 truncates to 2, its
  double rounding to 3). So (b) is exact only for a value loaded from memory, or with a compare-and-fallback (vecg),
  which costs more than it saves. IS and EP convert computed values.
- (c) relies on the dynamic rounding mode being round-to-nearest (`-fno-rounding-math` permits assuming it) and on a
  proven range; GCC's frange cannot bound `*X` in `randlc` or `max(|t3|,|t4|)` in EP.
- (a) The mode-switching pass already hoists the control-word copy; the `fldcw` pair is inside the `fix_trunc`
  output (`output_fix_trunc`, i386.cc). Keeping the hardware word in truncate mode across instructions needs a
  rounding-sensitive mode on every x87 arithmetic insn, store and call; every hot loop found has such an insn between
  conversions. The only reachable part is moving `fnstcw` out of a call-free loop when the conversion is conditional
  (knc-boinc shape, -24% of that pass in the twin), worth under 1% on any program here.

## 4. Card probe (staged, not run)

Program `.work/_shared/S15-07/dtoi.mic` (source `tools/s15_07/dtoi_probe.c`, built and linted by
`python3.12.exe tools/s15_07_census.py stage`, flags `-O2 -march=knc -fno-tree-vectorize -fno-prefetch-loop-arrays`).
Cases thr, bins, randlc, micro as in section 2, each with 1 worker and 4 workers on one core; RESULT lines give TSC
ticks per element or per call (median of 7 samples of the median over workers, plus min/max). Output checks against
base and the edge-value check run first; `S15_07_CHECK PASS` is required for the timings to count.

Lead command (from the main checkout): `python tools/card_run --benchmark --threads 4 --timeout 300 .work/_shared/S15-07/dtoi.mic 7`
Expected card time: about 30 s (each sample at least 20 ms; 17 cases x 7 samples x 2 configurations).

Prediction (1 worker): `micro/fmul+fldcw2` - `micro/fmul` = 14 ticks per pair (7 per fldcw), `randlc/base` 190-205,
`randlc/vecg` 230-300, `randlc/vecx` 210-240, `thr/base` 22-28, `thr/vecx` 18-24, `bins/base` 60-70, `bins/vecx` 45-55.
Decision rule: phase 2 only if **both** hold: `randlc/vecg` (or `randlc/vecx`, if the lead rules the double rounding
acceptable) <= 0.884 x `randlc/base` (IS >= 5%), and base minus that variant >= 114 ticks per call (four conversions,
EP's 28.6 ticks each). Otherwise close as type research with this census. A `fldcw` pair costing 40 ticks or more
(`micro` delta) rejects the model's control-word input; then recompute the gate with the measured value before closing.

## 5. Card result (lead run 2026-11-19, `.work/_shared/S15-07/card.stdout`, `S15_07_CHECK PASS`)

TSC ticks, median of 7 samples (spread under 2% everywhere except micro/fmul at 4 workers, 9.4-10.6).

| Case | base | (a) hoist | (b) vec, inexact | (b) vecx | (b) vecg | (c) rn |
|---|---:|---:|---:|---:|---:|---:|
| randlc per call, 1 worker | 193.4 | | 189.3 | 217.3 | 270.9 | 261.9 |
| randlc per call, 4 workers | 441.1 | | 322.2 | 387.3 | 563.2 | 580.9 |
| thr per element, 1 / 4 workers | 20.2 / 60.8 | 21.2 / 64.8 | 11.1 / 27.3 | 18.2 / 40.8 | | 39.2 / 93.5 |
| bins per element, 1 / 4 workers | 55.3 / 138.1 | 43.9 / 113.4 | 38.2 / 90.3 | 43.9 / 101.4 | | 53.2 / 134.4 |

- `fldcw` alone: 7.03 ticks (8.19 with 4 workers); a pair inside an fmul chain adds 11.1 ticks (16.6 with 4 workers).
  The model input (7) holds; the twin's 202 for `randlc/base` was 4% above the card (193.4, IS profile 191.6).
- Decision rule: the exact candidate for IS and EP (vecg, computed values) is 1.40x base at 1 worker and 1.28x at 4,
  so the rule fails; vecx is excluded by the ruling (and is slower at 1 worker anyway). Verdict: **no-go for (a), (b), (c)**.
- What a fast-math-style permission would buy (not offered): the inexact vec form is 0.98x base at 1 worker and 0.73x
  at 4 workers in `randlc` (0.55x / 0.45x on independent conversions), worth about 1% (serial) to 12% (4 threads per
  core, if `randlc` keeps its 43% share there) of IS; it changes NaN, out-of-range and excess-precision results.
- Edge check: vecx matches base on all 25 values (NaN, infinities, int32 limits); the vecg guard restores the
  excess-precision case (3 - 2^-60: base 2, vecx 3, vecg 2). Flags differ for positive overflow (2^31, 2^32, 1e300,
  +inf): the masked vector path does not report IE where x87 does, a further reason vecx would not be exact.
- For knc-boinc's loop shape (loaded value, memory source) the exact vecx is 0.79x / 0.73x base and hoisting `fnstcw`
  0.79x / 0.82x; that is about 0.5% of their step, not a corpus gain.
