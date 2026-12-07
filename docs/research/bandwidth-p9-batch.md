# P9: register-batched read and write phases for copy and triad (S15-37)

Source: P9 of `docs/research/knc-bandwidth-moonshot.md` (S14-68). Question: does reading a short burst of
lines into registers and then writing them as whole-line NGO stores, with worker phases synchronized or
staggered, raise native copy/triad bandwidth over today's line-interleaved kernel? No temporary in memory.
Status: **NO-GO by bound** (lead, 2026-11-20 17:13 EST: no card run). The probe stays staged (section Card lines).

Already settled and used here: the full-card write ceiling does not depend on the store cadence (S15-36,
KILLED); reads and writes interfere mainly on a shared channel, and read/write segregation gained 4.6%
(S15-68, NO-GO); ECC off did not raise full-card rates (S15-34). Card state for this job: ECC off, base
clock 1.238 GHz (micras), since 2026-11-20 15:03 EST.

## Probe

Parked outside git (lead, 2026-11-20): `.work/_shared/S15-37/source/` holds the probe source (`membw.c`, membw with a
`--batch LIST` option; `membw-README.diff`), `build.py`, `card.sh`, `analyze.py` and the host test `test_s15_37.py`
(5 tests passed on the host at commit ed801d32, which also has the same files in git). The probe's membw gains `--batch LIST` (copy and triad only; NGO stores, shared hints, one
schedule). Each sample rotates through up to eight variants on one allocation, each re-initialized and
validated in full as before (exact results; a dropped batched store fails validation, host test). Variant
`0` is the existing line-interleaved kernel; `B` (4, 8, 16) issues the same per-line hints, loads and adds as
the baseline for B lines into B vector registers, then B `vmovnrngoaps`; `sB` starts worker i's groups
`i*B/threads` lines into every chunk (staggered phases). Timing is membw's completion envelope (earliest
start to latest finish, final fence included); no barrier inside a sample. Same arithmetic per element, so
FP results are identical (`-ffp-contract=off`, as membw).

Hot loops counted in `.work/_shared/S15-37/p9.s` (same compile as `membw.mic`): no vector spill; triad keeps
one scalar end-bound compare on the stack per group, as the baseline does per four lines.

| Kernel | Instructions per group | Per line | Prefetch / load / add / NGO per line |
| --- | ---: | ---: | --- |
| copy B=4 / 8 / 16 | 24 / 40 / 74 | 6.0 / 5.0 / 4.6 | 2 / 1 / 0 / 1 |
| triad B=4 / 8 / 16 | 45 / 85 / 157 | 11.3 / 10.6 / 9.8 | 4 / 2 / 2 / 1 |
| triad baseline (unroll 4) | 48 | 12.0 | 4 / 2 / 2 / 1 |

Card job `card.sh p9`: endpoints (read 120 threads small pages 8/64; NGO write 60 huge 8/32), then copy
(60 spread threads, huge, 32/128) and triad (60, huge, 8/64), each with `--batch 0,4,8,16,s4,s8,s16,0`
(baseline first and last), then the endpoints again. Best density = the third-sweep references, as in
S15-34 (triad at 120 threads is the known collapsed case and is not used). 2 GiB per array, 32 passes,
5 samples per variant.

## Model (standard tier)

```text
Region / fixed work: copy (68.7 GB read + 68.7 GB written) and triad (137.4 + 68.7) per sample; p, Amdahl: N/A (probe)
Hardware: 7120P, ECC off, 1.238 GHz; 60 cores x 1 thread; installed GCC-KNC 16.2.0-5 -O2
Accounting unit: one sample (all 60 workers finish 32 passes); time unit s; evidence 2026-11-20
```

| Term | Formula | Inputs | Source | copy | triad |
| --- | --- | --- | --- | ---: | ---: |
| Pins | bytes / 352 GB/s | | V: R01 p.27 | 0.390 | 0.586 |
| Endpoints (shared path) | read bytes / R + written bytes / W | R 193.06, W 178.07 GB/s | R: S15-34 `B.out` (this card state) | 0.742 | 1.098 |
| Issue, batches | lines/core x instr/line x 2 cycles / 1.238 GHz | 17.9 M lines per core | counted `p9.s`; machine `thread_issue_interval` (V, upper: no pairing) | 0.13-0.17 | 0.28-0.33 |
| Measured baseline | | copy 178.70, triad 185.67 GB/s | R: S15-34 `B.out` | 0.769 | 1.110 |

T_lb: pins (rigorous); the endpoint term is a conditional empirical roof (a mixed stream at the separate
best read and write rates). T_lb(cond)/T_meas: copy 0.965, triad 0.989. Issue overlaps memory and is not
binding (at most 17-30% of the sample). knc-twin is not used: it cannot model the write or mixed ceiling
(S15-36, S15-68 section 3).

Diagnosis before the run: both kernels are within 4% of the endpoint roof, so the whole inferred mixed
penalty is +3.7% for copy and +1.1% for triad (`analyze.py model`). Sensitivity: with S15-34's fixed-work
block read rate 199.8 as R, +5.1% copy and +3.4% triad. A 5% gain therefore needs batching to remove all of
the copy penalty, or to beat the endpoint model itself.

Predictions [E], written before any run:

| Quantity | Prediction |
| --- | --- |
| Baseline copy / triad | 175-182 / 182-189 GB/s |
| Copy batch / baseline, B = 4, 8 | 0.97-1.04, central 1.00 |
| Triad batch / baseline, B = 4, 8 | 0.97-1.02, central 1.00 |
| B = 16, either kernel | 0.92-1.02 (a 16-store burst fills the 16-entry write-out buffer while the in-order core stops issuing hints) |
| Staggered / synchronized, each B | 0.98-1.02 (worker phases drift apart within microseconds without a barrier) |
| Endpoint drift, opening to closing | under 1% |
| Verdict | **KILLED** expected |

Falsifiable mechanism: if per-core read/write alternation caused the mixed penalty, a batch would recover
part of the 3.7% (copy) and a GO would mean the penalty is larger than the endpoint model allows. A result
within 5% of the baseline for every variant rejects per-core alternation as a lever.

## Decision rule (`analyze.py p9`, fixed now)

| Gate | Rule |
| --- | --- |
| validity | INCOMPLETE on a failed or missing probe, a missing variant row or no `END` line; INVALID if any row fails validation, a huge-page probe is not on 2 MiB pages, an endpoint's closing median differs from its opening one by over 3%, or a workload's last baseline slot differs from its first by over 3% |
| per variant | ratio = variant median / pooled baseline median (10 samples); GAIN if at least 1.05 and every variant sample is above every baseline sample; LOSS if at most 0.95 without overlap |
| verdict | **GO** if any copy or triad variant is a GAIN; otherwise **KILLED** (native improvement below 5%). The doc's other kill (only a DRAM temporary wins) cannot occur: no variant has a temporary |
| reported, not gating | inferred mixed penalty (endpoint model / baseline), share of it recovered by the best variant, stagger ratios `sB/B`, LOSS rows |

Go/no-go for the release: GO only on a GO verdict.

## Card lines (not run; kept for a later measurement. Lead; main checkout root; one exclusive job, about 4-7 card minutes, cap 12)

```text
mkdir -p .work/_state/s15-37-card
python tools/card_run --benchmark --threads 240 --timeout 720 --file .work/_shared/S15-37/membw.mic .work/_shared/S15-37/card.sh p9 > .work/_state/s15-37-card/p9.out
python .work/_shared/S15-37/analyze.py p9 .work/_state/s15-37-card/p9.out
```

Each probe has membw's 400 s alarm. All comparisons are inside this one job.

## Phase 2 ticket text (for a GO only)

> KNC code generation: register-batched streaming copy/triad with NGO stores (code, depth deep). S15-37
> measured on the 7120P (ECC off, 1.238 GHz, 60 threads, huge pages, completion envelope) batch [B] at
> [R] GB/s against [R] for the line-interleaved kernel (+[R]%). Do: in the KNC loop path that already
> emits `vmovnrngoaps` for whole-line streaming stores, group [B] lines of loads (with their hints) before
> their [B] stores, only where the output provably does not alias any input of the group and has no reuse,
> and only within a register budget that leaves no spill. Same per-element arithmetic and order (no
> reassociation); the batch is a profitability choice carried across KNC, not tuned per program. Opt-in
> flag until the gate shows no program slower. Acceptance: exact results on the membw copy/triad checks
> and the OpenMP panel, x86 unchanged, the membw class reproduces at least +5% on the card, no loss on
> loops where the alias proof fails (they keep the current code); never the held-out programs.

## Result (2026-11-20): NO-GO by bound, no card run

The lead decided not to run the card job (ticket answer 2026-11-20 17:13 EST): the bound is below the kill
line, so no outcome of the experiment could be a GO.

The bound. The P9 lever can at most remove the mixed read/write penalty, i.e. raise a kernel to the
endpoint model (each read byte at the best read rate, each written byte at the best write rate, on one
shared path). Inputs, all R from `.work/_state/s15-34-card/B.out` (S15-34, lead run 2026-11-20, ECC off,
1.238 GHz, the state of this ticket), median of 5 samples, membw reference settings:

| Case (membw) | GB/s |
| --- | ---: |
| read, 120 threads, small pages, 8/64 (R) | 193.06 |
| NGO write, 60 threads, huge, 8/32 (W) | 178.07 |
| copy, 60 threads, huge, 32/128 | 178.70 |
| triad, 60 threads, huge, 8/64 | 185.67 |

Endpoint model: copy 185.26 GB/s, **+3.7%** over the measured kernel; triad 187.79, **+1.1%**
(`python .work/_shared/S15-37/analyze.py model`). Both are below the doc's 5% kill line. Sensitivity: with
the fixed-work block read rate of S15-34 / S15-68 (199.8 GB/s, `.work/_state/s15-68-card/fixed-eccoff.out`,
a different probe) as R, the ceilings are +5.1% copy and +3.4% triad; copy would then reach the line only
if batching removed the entire inferred penalty with no cost, which the measured cadence-independence of
writes (S15-36) and the 4.6% of full read/write segregation (S15-68) give no reason to expect.

Decision: **NO-GO.** No phase 2 ticket. The parked `--batch` membw source, the staged binary and the card line
above remain for anyone who wants the measurement; the predictions and rule above are unchanged and
untested.
