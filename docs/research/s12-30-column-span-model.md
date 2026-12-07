# S12-30 column-span threshold: model before the card (2026-11-18)

Task from the 2026-11-15 16:1x and 2026-11-18 05:00 lead notes. The data are
the window 6 and window 8 numbers recorded in `s12-30-phase1.md` ("Window 6:
every case and sample") and in the lead notes on the ticket. The raw outputs
(`.work/_shared/tmp/claude-s12-window6/` and `-window8/`) are not on this host,
so nothing here was re-derived from raw samples. Every figure is a prediction
from those recorded medians, never a measurement. Machine values come from
`knc-machine.yaml` (TSC 1.232 GHz on the card, ticks times 0.81 ns).

## What the policy must decide

The hinted arm adds work per nonzero and removes miss stalls. It is faster only
when the x loads miss often enough. The compiler can read, once per nest, the
span of sampled column indices; span times 8 bytes is a lower bound on the x
footprint F. The question: at which F does the hint start to pay?

## Model table (one core, one thread, x87 strict sum, flat CSR)

| Term | Symbol | Value | Source and status |
| --- | --- | --- | --- |
| Compute per nonzero, everything in L1 | t_c | 16.8 ns (20.7 ticks) | window 6, 32 rows, n=13: 7.007e-6 s / 416. Measured. |
| Stream and loop cost on top, x in L1 | t_s | 10.9 ns | window 6, 32768 rows, x 32 KiB, off: 27.7 ns minus 16.8. Assumes x misses are negligible there, which is why that case is the base. Inference. |
| Base, off arm | t_base | 27.7 ns (n=13), 26.2 ns (n=27) | window 6 off, 32768 rows, 32 KiB. Measured. |
| L2 hit latency | L2 | 19.8 ns (24.4 ticks) | knc-machine.yaml l2_load_latency_idle, R, 1 thread. |
| Memory latency, idle | Lmem | 289 ns (356.5 ticks) idle; 311 ns implied | yaml memory_load_latency_idle (R). The implied value is window 6 off, 16 MiB: 327.7 ns per nonzero minus t_base. 7% above idle; TLB walks over 4096 pages are the likely cause (inference). |
| Concurrency, off arm | C_off | 1 | in-order x87: the product waits for the x load, so one demand miss at a time. Consistent with the 16 MiB point. |
| Concurrency, hint arm | C_on | 7.1 to 7.5 | fitted: Lmem / (43.6 ns hinted time per nonzero at 16 MiB, window 6). Memory service is not the limit at one core: 76 B per nonzero at 43.6 ns is 1.7 GB/s. Inference: a per-thread outstanding-miss limit near 8; not a measured loaded value (yaml memory_load_latency_loaded is null). |
| Hint overhead per nonzero | t_h | 3.6 ns (n=13), 3.9 ns (n=27) | window 6 compiler hint arm vs off at 16384/32768 rows, x 32 KiB: 31.3 vs 27.7 and 30.1 vs 26.2. Measured; includes the extra index load, compare, vprefetch. |
| x miss fraction, L1 to L2 | q(F) | c (1 - 32 KiB / F), c = 0.51 | fitted to window 6 off, CG-A size (14000 rows, F = 112 KB): (34.9 - 27.7) / 19.8 = 0.36 at n=13 and (33.6 - 26.2) / 19.8 = 0.37 at n=27. The two n agree, which supports the form. The 32 KiB x loses all its misses to the base by construction. Fit of one point. |
| x miss fraction to memory | p2(F) | 1 - 512 KiB / F once F exceeds the core's L2 | structural; at 16 MiB p2 = 0.97. Remote L2 hits via the tag directory are not modelled. |

Predicted time per nonzero:

* off: t_off(F) = t_base + q(F) * L2 + p2(F) * Lmem / C_off
* hint: t_on(F) = max( t_base + t_h + (1 - eta) * q(F) * L2 , p2(F) * Lmem / C_on )
  with eta the hidden share of the L2 latency.

Fit of eta: window 8 `knc-switch-on-min4` at CG-A size gains 1.124 (CSR, per
lead note 2026-11-15 09:28), so t_on = 34.9 / 1.124 = 31.0 ns. With t_base +
t_h = 31.3 ns and q * L2 = 7.2 ns that needs eta = 1.0 or higher, so the hint
hides the whole L2 latency; I use eta = 1. That is a fit to one point from a
lead note, so it is the weakest term.

## Checks against recorded data

| Case (window 6) | Predicted ns per nonzero, off / hint | Recorded | Verdict |
| --- | --- | --- | --- |
| 32768 rows, 32 KiB, n=13 | 27.7 / 31.3 | 27.7 / 31.3 | fitted, not a test |
| 14000 rows, 112 KB, n=13 | 34.9 / 31.3 | 34.9 / 31.0 (min4); forced hand-written 38.6 | model matches the compiler arm; the forced hand kernel is 0.90x and the model has no term for it (its hint form differs) |
| 14000 rows, 112 KB, n=27 | 33.6 / 30.1 | 33.6 / not recorded by window 8 note | off matches (no fit freedom beyond c) |
| 32768 rows, 16 MiB, n=13 | 330 / 43.6 | 327.7 / 43.6 | fitted (C_on from this point); off is close because Lmem came from it |
| 32768 rows, 16 MiB, n=27 | 330 / 43.0 | 324.6 / 43.0 | within 2% on both arms, not fitted separately |
| per-row, 16 MiB, n=13 | not modelled | off 380 ns, on 105 ns | the per-row form has a different index stream; out of scope here |

## Predicted threshold

The hint pays when t_h < eta * q(F) * L2, so q(F) > 3.7 / 19.8 = 0.187, so
F > 32 KiB / (1 - 0.187 / 0.51) = 51.8 KiB (range 50.2 to 53.4 KiB for t_h from
3.5 to 4.0 ns). That is a span of about 6,600 doubles.

* Gain at 64 KiB: q = 0.255, saves 5.0 ns and pays 3.7 ns, so 1.3 ns out of
  28.4 ns, about 4.6%. Positive but inside noise of the fit.
* Gain at 96 KiB: q = 0.34, saves 6.7 ns, net 3.0 ns, about 9.7% of 33.9.
* Loss at 32 KiB: 3.7 ns, 12 to 13% (recorded 0.867-0.891).
* Beyond L2 (F above 512 KiB per core): the hint gain grows to the C_on limit,
  up to 7.5x at 16 MiB.

Recommendation, stated as a prediction: set the span threshold at 64 KiB of x
(8192 doubles). It is above the model's break-even of 52 KiB with margin for the
fit error, below the 112 KB case that gains, and above the 32 KiB case that
loses. The model cannot separate 48, 64 and 80 KiB within its error, so the
card must decide: the lead's requested case (x 64 KiB, 32768 rows, n=13 and 27,
both forms) should be joined by 48 KiB and 96 KiB. The rule needs the span
sample of the first three rows only (span of sampled first indices is a lower
bound on max minus min, so it errs toward the scalar arm).

## What this does not cover

* The model is for one thread on one core. At 240 threads each thread keeps
  C_on = 7 misses in flight: 1,680 requests against a card limit that is not
  known (yaml production_usable_outstanding_lines has no proven value). A
  bandwidth bound at 76 B per nonzero and 125 GB/s (GEMV row, yaml) is 0.61 ns
  per nonzero for the card. The off arm at 240 threads and 328 ns each gives
  1.37 ns per nonzero for the card, so the memory-resident gain is capped near
  2.2x by bandwidth in the multi-thread case, against 7.5x at one thread. This
  is the likely reason 1.3 to 1.6 is the fair application expectation, and it
  is not measured.
* Per-row (HPCG pointer) and struct forms: no fitted terms.
* The stencil case is excluded by the first-index gap rule, not by span; the
  104^3 stencil spans the whole grid, so a span rule alone would send it to the
  hinted arm. Both rules stay (the lead's 09:28 note keeps the locality sample).

## knc-twin result (cache-resident only)

`knc-twin 0.4.0`, `batch fixtures/batch/manifest.json` (the window 8 32-row CSR
kernels, one frozen profile, seven candidates): all seven `ok`, class
`unvalidated_scenario_estimate`, limiting `miss_stall, spacing` (min4:
`spacing, x87_serial`), 11,429.7 to 11,584 cycles per call for six candidates
and 12,724.7 for min4 (ratio 1.10). The measured switch-off time per call is
6.853e-6 s, 8,443 ticks, so the twin is about 37% above the card on this shape,
and it does not separate donor, switch-off, switch-on and the two-nest control
(spread under 1.4%, card spread 1.3%). Bound gap 3.3 against the card. The twin
therefore supports "the cache-resident arms are the same code within 1.4%" and
nothing about memory. It does not model the hint's overlap of misses (concurrency
term), so the column-span threshold above rests on the analytic table, not on
the twin. Twin status, assumptions and unsupported items are as in that run's
`summary.md` (candidate list, `unvalidated_scenario_estimate`).

## Span rule as implemented (2026-11-18, GCC `b78371a923c` in slot 3)

The once-per-nest sample now also requires `max - min` of the three sampled
first indices, times the element size, to reach a byte threshold from the
target hook (`min_span_bytes`): default 64 KiB, `--param=knc-indirect-prefetch-min-span-kib=N`
(48 and 96 are the card settings; 0 selects the default). The row cutoffs fall to
64 (nest forms) and 1024 (lone loop, unmeasured), because the span carries the
profitability decision and a 240-thread worker interval of NPB-CG class A is
about 58 rows (14000 / 240).

Power of a 3-sample span, computed for uniformly random columns over a footprint F
(P[range < r F] = 3 r^2 - 2 r^3; not measured):

| F | threshold 48 KiB | 64 KiB | 96 KiB |
| --- | --- | --- | --- |
| 32 KiB | never | never | never |
| 112 KB (CG-A) | hint in 61% of nests | 39% | 6% |
| 128 KiB | 66% | 50% | 22% |
| 256 KiB | 90% | 84% | 66% |
| 16 MiB | 100% | 100% | 100% |

The rule never hints a footprint below the threshold (the span is at most F),
so it cannot repeat the 0.87x loss at 32 KiB. It does decide stochastically near
the break-even, per nest (per outlined worker interval), so at CG-A size only a
fraction of intervals take the hinted arm (about 4 in 10 at 64 KiB). The card
data for 48/64/96 KiB decides between a lower threshold and more samples; more
samples cost one more row load each, once per nest.

## Card gate result and the default (2026-11-18)

Lead card run of `compiler-gate-hpcg` (81 children, 0 failures): switch-on never
slower than off; memory-sized 2.2-7.5x; the 48 KiB setting caught the CG-A-sized
cases at 1.10-1.11x with no loss anywhere, and 64 KiB missed them (the 3-sample
span under-estimates the footprint, as the table above predicts: 39% of nests at
64 KiB against 61% at 48 KiB). The default of
`--param=knc-indirect-prefetch-min-span-kib` is therefore 48 (GCC `f352895c7ad`).
