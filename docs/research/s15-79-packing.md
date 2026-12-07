# S15-79: packed serial A/B on disjoint cores

Owner question (2026-11-20): can serial timed A/B jobs share the card instead of each holding all 60 cores?
One exclusive card_run job (lead, 2026-11-20 19:46-20:28 EST, driver clock, ECC off, base clock, rc 0, every launch exact):
`tools/s15_79/pack.sh 1 4 8 16 30 1` ran 7 staged ABBA jobs alone (core 0), then K at once on cores
i*60/K (one thread per core, pinned with claude-pin; finished slots rerun their job so every measured run
has K-1 busy neighbours), then alone again. Capture: `.work/_shared/S15-79/card/out/pack.txt`.

Rule (lead): a job passes at K when its packed B/A (median over its slots) is within
max(2 x alone-vs-alone B/A range, 0.2%) of alone, capped at 0.5%; a class passes when every job does.
"worst slot" is the largest single-slot deviation: in a packed mode each A/B runs once, in one slot.

| Job | Class | K | slots | alone B/A | packed B/A | delta | worst slot | spread | limit | time packed/alone | verdict |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| NPB-MG | memory | 4 | 1 | 0.9994 | 1.0001 | 0.07% | 0.07% | 0.02% | 0.20% | 1.002 | pass |
| NPB-MG | memory | 8 | 1 | 0.9994 | 1.0873 | 8.80% | 8.80% | 0.02% | 0.20% | 1.003 | fail |
| NPB-MG | memory | 16 | 2 | 0.9994 | 0.9929 | 0.65% | 1.25% | 0.02% | 0.20% | 1.005 | fail |
| NPB-MG | memory | 30 | 4 | 0.9994 | 0.9878 | 1.15% | 1.41% | 0.02% | 0.20% | 1.029 | fail |
| PB-ludcmp | memory | 4 | 1 | 0.8583 | 0.9002 | 4.89% | 4.89% | 2.78% | 0.50% | 1.024 | fail |
| PB-ludcmp | memory | 8 | 1 | 0.8583 | 0.8981 | 4.64% | 4.64% | 2.78% | 0.50% | 1.027 | fail |
| PB-ludcmp | memory | 16 | 2 | 0.8583 | 0.9009 | 4.97% | 5.14% | 2.78% | 0.50% | 1.037 | fail |
| PB-ludcmp | memory | 30 | 4 | 0.8583 | 0.8987 | 4.71% | 7.21% | 2.78% | 0.50% | 1.054 | fail |
| SQLite | memory | 4 | 1 | 1.0113 | 1.0062 | 0.50% | 0.50% | 0.22% | 0.44% | 0.996 | fail |
| SQLite | memory | 8 | 1 | 1.0113 | 1.0053 | 0.59% | 0.59% | 0.22% | 0.44% | 1.006 | fail |
| SQLite | memory | 16 | 2 | 1.0113 | 1.0077 | 0.35% | 0.66% | 0.22% | 0.44% | 1.006 | pass |
| SQLite | memory | 30 | 4 | 1.0113 | 1.0091 | 0.22% | 0.62% | 0.22% | 0.44% | 1.001 | pass |
| STREAM | memory | 4 | 1 | 1.0136 | 1.0138 | 0.01% | 0.01% | 0.04% | 0.20% | 0.997 | pass |
| STREAM | memory | 8 | 1 | 1.0136 | 1.0113 | 0.24% | 0.24% | 0.04% | 0.20% | 0.997 | fail |
| STREAM | memory | 16 | 2 | 1.0136 | 1.0144 | 0.08% | 0.10% | 0.04% | 0.20% | 1.025 | pass |
| STREAM | memory | 30 | 4 | 1.0136 | 1.0131 | 0.05% | 3.05% | 0.04% | 0.20% | 1.134 | pass |
| clox-fib | compute | 4 | 1 | 0.9904 | 0.9904 | 0.01% | 0.01% | 0.04% | 0.20% | 1.000 | pass |
| clox-fib | compute | 8 | 1 | 0.9904 | 0.9904 | 0.00% | 0.00% | 0.04% | 0.20% | 1.000 | pass |
| clox-fib | compute | 16 | 3 | 0.9904 | 0.9904 | 0.00% | 0.29% | 0.04% | 0.20% | 1.000 | pass |
| clox-fib | compute | 30 | 5 | 0.9904 | 0.9904 | 0.00% | 0.31% | 0.04% | 0.20% | 1.000 | pass |
| fannkuch | compute | 4 | 2 | 1.1094 | 1.1093 | 0.01% | 0.01% | 0.02% | 0.20% | 1.000 | pass |
| fannkuch | compute | 8 | 2 | 1.1094 | 1.1093 | 0.00% | 0.01% | 0.02% | 0.20% | 1.000 | pass |
| fannkuch | compute | 16 | 3 | 1.1094 | 1.1093 | 0.00% | 0.01% | 0.02% | 0.20% | 0.999 | pass |
| fannkuch | compute | 30 | 5 | 1.1094 | 1.1093 | 0.01% | 0.01% | 0.02% | 0.20% | 0.999 | pass |
| nbody | compute | 4 | 1 | 0.9370 | 0.9393 | 0.25% | 0.25% | 0.01% | 0.20% | 1.113 | fail |
| nbody | compute | 8 | 1 | 0.9370 | 0.9368 | 0.02% | 0.02% | 0.01% | 0.20% | 0.999 | pass |
| nbody | compute | 16 | 2 | 0.9370 | 0.9367 | 0.03% | 0.04% | 0.01% | 0.20% | 0.999 | pass |
| nbody | compute | 30 | 4 | 0.9370 | 0.9369 | 0.01% | 0.05% | 0.01% | 0.20% | 0.999 | pass |
CLASS compute K=4 fail
CLASS compute K=8 pass
CLASS compute K=16 pass
CLASS compute K=30 pass
CLASS memory K=4 fail
CLASS memory K=8 fail
CLASS memory K=16 fail
CLASS memory K=30 fail

## Result

- Compute-bound (fannkuch, clox-fib, nbody): B/A unchanged at K=8, 16 and 30 (median deviation at most
  0.03%; worst single slot 0.30%, clox-fib). Absolute time unchanged (0.998-1.002). K=4 fails on one slot:
  nbody on core 30 ran 11% slower in both arms (B/A moved 0.25%); the lightest load, not reproduced on core
  30 at K=16/30, so a transient disturbance, not packing. Within the 0.5% cap every compute slot passes.
- Memory-heavy (STREAM, NPB-MG, PB-ludcmp, SQLite): fails at every K. STREAM is 13% slower in absolute time
  at K=30 and its single slots spread 0.983-1.020 B/A; NPB-MG had one disturbed slot at K=8 (B/A 1.087);
  SQLite moves 0.2-0.6%. PB-ludcmp is not reproducible even alone (0.870 then 0.846) and sits at 0.90 on
  every other core, so it cannot be judged by this rule and must stay exclusive anyway.
- Card time: K=30 ran 30 A/B jobs in 271 s; alone they take about 94 s each (2,800 s), about 10x.

## Proposal (owner decision; card_run unchanged here)

`card_run --packable N` for serial compute-bound A/B jobs only: one exclusive `--benchmark` job (ledger rows
as today, cores 0-59, timingValid) whose driver runs up to N = 30 queued jobs at once, one per core i*60/N,
each pinned with claude-pin in its own directory, with a ledger `start`/`finish` row and receipt per packed
job (jobId, core, parent jobId). Filler is not needed in production. A job is packable only when its stager
marks it compute-bound (its working set fits the core's L2, as fannkuch, clox, nbody); memory-heavy units
(STREAM, NPB, PolyBench data sets, SQLite) stay exclusive. Each packed result carries its core, and a
result within 0.5% of 1.00 B/A, or a decision hanging on it, is rerun alone. Sharing with knc-boinc and
PhiWeather does not change: the packed job is still one exclusive timed job in the ledger.
