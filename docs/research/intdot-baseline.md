# Integer dot-product baseline (S15-67)

**Point.** This is the speed GCC-KNC reaches on plain C integer dot products when it sees
only the source, and it is the reference for any future hand-written kernel. The compiler
facts come from the assembly and the vectorizer reports of build `gcc-knc-16.2.0-5` (knc
975d3a900ea). The card numbers come from the lead's runs of 2026-11-20, with Turbo on and
every sum checked.

- `vpmadd231d` runs at full rate: 1.05 ticks per core at 4 threads, the same as
  `vfmadd213ps`. Folded `{uint8}`/`{sint8}` memory operands cost nothing extra. The core's
  integer MAC ceiling is 16 per cycle, the same as its float FMA ceiling.
- `-O3` and `-mphinix` (identical `loops.s`) vectorize int8, uint8 x int8 and int16 with
  up-converting loads and `vpmadd231d`. With 60 cores streaming they reach 167-169 GB/s,
  about 90% of the read roof. The sdot_prod/udot_prod/usdot_prod optab follow-up the ticket
  anticipated is therefore **not needed** for these three loops. The open gaps are elsewhere
  (see "Gap"). In L1 at 1 thread, s8s8 reaches 2.0 MAC/cycle, 75% of its own loop's issue
  bound. The 3.85 MAC/cycle of a two-issue loop is an issue-only upper bound that no code
  has reached yet.
- `-O2` vectorizes nothing, because KNC's narrow up-converting loads must be aligned (see
  the general result below for the cost-model detail). This costs 36x in L1 and 23x when
  streaming on 60 cores, against `-O3`.
- Packed 4-bit stays scalar at every option. The block-scaled loop vectorizes only its
  32-element inner sum.
- GCC 5.1.1 `-O2` is scalar: its vectorizer is off at `-O2`, and even at `-O3` it has no
  k1om vector modes.

## General result: `-O2` does not vectorize narrow-integer loads of unknown alignment

**Finding.** At `-O2`, GCC-KNC leaves scalar any loop that reads int8 or int16 data through
KNC's up-converting loads when it cannot prove the pointers aligned. This covers every
ordinary `const int8_t *` or `const int16_t *` argument. It is not specific to dot
products: a plain widening loop `y[i] += x[i]` (int8 into int32) is refused the same way.

**Why.** The narrow loads must be aligned to the bytes they read [R27 p.29, p.32, per
lowprec-packed-arithmetic-review.md §3]. A run-time alignment test is needed when the
pointers' alignment is unknown, and only the `dynamic` cost model, the default at `-O3`,
adds one by versioning the loop. `-O2` uses the `very-cheap` model, which adds no run-time
check. `-fvect-cost-model=cheap` was also tried and does not add one either. This is the
one place the note states the cost-model rule; the other places refer back here.

**The line.** With `-fopt-info-vec-missed-internals` (knc 975d3a900ea):

```text
loops.c:12:24: missed:   unsupported unaligned access
loops.c:13:15: missed:   not vectorized: relevant stmt not supported: _3 = *_2;
```

`-fopt-info-vec-all` shows only `missed: couldn't vectorize loop` and
`missed:  unsupported SLP instances`, so a user cannot see the cause without the
internals flag.

**Checked on the same int8 dot product at `-O2`.** Each of these vectorizes it with
`vpmadd231d`:
- `-fvect-cost-model=dynamic`, which gives "loop versioned for vectorization to enhance
  alignment";
- `-O3` or `-mphinix`;
- `__builtin_assume_aligned(p, 64)` on both pointers, with no versioning.

**Not covered.** A float `axpy` is also scalar at `-O2`, but not for this reason. It was
not investigated here.

## Loops (`tests/bench/intdot/loops.c`)

These are ordinary C, written the way a user would write them. The prototypes have no
`restrict` and the pointers carry no alignment hints. The file is compiled alone, so
nothing is inlined into the harness.

| loop | element types | bytes per MAC | note |
|---|---|---|---|
| s8s8 | int8 x int8 -> int32 | 2 | `s += a[i] * b[i]` |
| u8s8 | uint8 x int8 -> int32 | 2 | same |
| s16s16 | int16 x int16 -> int32 | 4 | same |
| q4s8 | 4-bit (two per byte, offset 8) x int8 -> int32 | 1.5 | low nibble is element 2j, high is 2j+1; shift and mask |
| blk32 | int8 x int8, 32-value blocks, one float scale per block | 2.125 | int32 inner sum; float outer sum `s += scale[k] * (float)t` in source order |

**Lengths.** L1 is n = 4096 elements (`--size l1`). Streaming is n = 256 Mi elements
(`--size stream`): 512 MiB for the int8 loops, 1 GiB for s16s16 and 384 MiB for q4s8.

**Checks.** Every call's result is checked, and the exit status is 1 on any wrong result.
- Integer loops are compared with an int64 reference (`ref.c`, `-O0`). That reference also
  records the largest |prefix| of the sequential sum. Above `INT32_MAX` the run stops as
  `UNSAFE`, because the int32 loop would then be undefined behaviour.
- blk32 must match the bit pattern of the same source order at `-O0`.
- Scalar float on KNC is x87 (`__FLT_EVAL_METHOD__` 2). The loops and references are
  therefore built with `-std=c11`, whose standard excess precision makes that order a fixed
  bit pattern.
- **The blk32 reference is the x87 value.** The outer sum is carried in extended precision
  and rounded to float once, at the return. A kernel that rounds every partial sum to
  float32 in the same order is just as legitimate, but it gives a different bit pattern,
  so this check rejects it. A hand-written blk32 must either match this value or be
  checked against its own float32-order reference. Either way, say which one in the
  comparison.
- **Data.** Signed int8 data covers -128..127. It is drawn from 257 outcomes (-128 once,
  127 twice), so the u8s8 sum does not drift with n. int16 data covers -R..R with R beyond
  int8, chosen from n so that five standard deviations of the int32 sum stay below 2^31:
  R = 4487 at n = 4096, 280 at 256 Mi. Every 1024 elements also hold sign-paired
  -32768/32767 values in each array. The `UNSAFE` gate stays: the largest prefix on the
  host is 3.1e8 for s16s16 at n = 4096 and 6.9e8 at 256 Mi. The data changed after the
  timed card runs (`peak` in those runs is for the older ±127 data). The code's timing
  does not depend on the values.
- **Untimed correctness pass** (`--check`). Every loop runs on lengths that are not
  multiples of 16 or 32, following its own rule on n:
  - s8s8, u8s8, s16s16: 24 lengths from 0 to 12345, including the 4080/4096/4097 and
    8176/8192 points where GCC switches between its loop variants.
  - q4s8: 15 even lengths.
  - blk32: 10 block counts.

  Each length runs with 7 pointer offsets: (0,0), (1,0), (0,1), (3,5), (7,2), (0,16) and
  (16,32) elements, and blk32 also offsets its scale array. Every result is compared with
  `ref.c`. This covers the peeled, alignment-versioned, scalar-fallback and tail paths
  that the aligned timed runs never take. It has passed on the host. On the card it is
  the staged `check` job.
- `--plant-wrong` perturbs the expected value and must fail. The host test
  `tests/bench/intdot/test_intdot.py` checks this for every loop, both in the timed runs
  and in `--check`.

## Compiler best effort (from assembly and `-fopt-info-vec-all`)

Per-option files are in `.work/_shared/S15-67/<option>/`: `loops.s`, `vec.txt` and
`summary.txt`, which lists each loop's inner loop. GCC emits two or three variants of each
vectorized main loop and picks one at run time from n. The table names the variant that
runs at each size. "Issues/16 MAC" counts vector
instructions, prefetches included, in the main loop, per 16 multiply-adds.

**Measured columns.** These are from card runs with **Turbo on** (the lead's batch setting,
2026-11-20, boot 7947cfd6, every `check=ok`). The raw output is in
`.work/_shared/S15-67/out-serial.txt` and `out-par60.txt`. Ticks ran at 1.330 per ns,
which matches `scaling_cur_freq` 1.333 GHz in `out-x1.txt`. A tick is therefore taken as
one core cycle here, so "MAC/cycle" is the harness's `mac_per_tick_per_core`. Absolute GB/s
and GMAC/s are at about 1.33 GHz, not the nominal 1.238 GHz. `knc-O3` and `knc-mphinix`
run the same code. Their 60-thread rows differ by up to 5% (s8s8: 83.7 against 80.1),
which is the run-to-run noise of these rows.

| loop | option | vectorized | main loop | issues/16 MAC | why not / note | L1 1T MAC/cycle | stream 1T MAC/cycle (GB/s) | stream 60T GMAC/s (GB/s; MAC/cycle/core) |
|---|---|---|---|---|---|---|---|---|
| s8s8 | knc-O2 | no | scalar `movsbl`x2, `imull`, `addl` | scalar, 7 insns/MAC | `unsupported unaligned access` on the int8 loads; no run-time alignment check at `-O2` (see the general result) | 0.055 | 0.052 (0.14) | 3.7 (7.3; 0.046) |
| s8s8 | knc-O3 | yes | 2x `vmovdqa32 {sint8}` + `vpmadd231d`, x4 unroll, 1 accumulator. L1 runs `.L8` (no prefetch, n/16-1 <= 510); stream runs `.L5` (4 prefetches) | L1 3; stream 4 (3 + 1 prefetch) | alignment-versioned (16 B), scalar fallback; scalar tail up to 15; 6-op horizontal sum | 1.995 | 1.978 (5.26) | 83.7 (167.4; 1.049) |
| s8s8 | knc-mphinix | yes | identical to knc-O3 | L1 3; stream 4 | `loops.s` identical to `-O3` | 1.994 | 1.974 (5.25) | 80.1 (160.2; 1.004) |
| s8s8 | gcc511-O2 | no | scalar | scalar | vectorizer off at `-O2`; no k1om vector modes at `-O3` either | 0.052 | 0.050 (0.13) | 3.5 (6.9; 0.043) |
| u8s8 | knc-O2 | no | scalar | scalar | as s8s8 | 0.055 | 0.052 (0.14) | 3.6 (7.3; 0.046) |
| u8s8 | knc-O3 | yes | `{uint8}` + `{sint8}` loads + `vpmadd231d`. L1 runs `.L45` (no prefetch); stream runs `.L42` (prefetch) | L1 3; stream 4 | as s8s8 | 1.994 | 1.975 (5.25) | 84.2 (168.4; 1.055) |
| u8s8 | knc-mphinix | yes | identical to knc-O3 | L1 3; stream 4 | | 1.994 | 1.972 (5.24) | 80.2 (160.3; 1.005) |
| u8s8 | gcc511-O2 | no | scalar | scalar | as s8s8 | 0.055 | 0.052 (0.14) | 3.6 (7.2; 0.045) |
| s16s16 | knc-O2 | no | scalar | scalar | as s8s8 | 0.055 | 0.050 (0.27) | 3.5 (14.1; 0.044) |
| s16s16 | knc-O3 | yes | 2x `{sint16}` loads + `vpmadd231d`. L1 and stream both run `.L78` (x2 unroll, 4 prefetches per 32 MAC), because n/16-1 = 255 > 254 already at n = 4096. `.L81` (x4, no prefetch) runs only for n <= 4080 | 5 (3 + 2 prefetch) | alignment-versioned (32 B); as s8s8 | 1.526 | 0.988 (5.26) | 42.2 (168.9; 0.529) |
| s16s16 | knc-mphinix | yes | identical to knc-O3 | 5 | | 1.526 | 0.990 (5.27) | 41.8 (167.2; 0.524) |
| s16s16 | gcc511-O2 | no | scalar | scalar | | 0.052 | 0.048 (0.25) | 3.3 (13.3; 0.042) |
| q4s8 | knc-O2 | no | scalar, 2 `imull` per byte | scalar, 8 insns/MAC | `SLP build failed` | 0.050 | 0.048 (0.10) | 3.3 (5.0; 0.042) |
| q4s8 | knc-O3 | no | scalar | scalar | `Build SLP failed: op not supported by target` (`& 15`, `>> 4` on byte lanes); stride-2 `b` | 0.050 | 0.048 (0.10) | 3.3 (5.0; 0.042) |
| q4s8 | knc-mphinix | no | scalar | scalar | as knc-O3 | 0.050 | 0.048 (0.10) | 3.3 (5.0; 0.042) |
| q4s8 | gcc511-O2 | no | scalar | scalar | | 0.051 | 0.049 (0.10) | 3.4 (5.1; 0.043) |
| blk32 | knc-O2 | no | scalar inner sum + x87 | scalar | inner: unaligned access; outer: `complicated access pattern` | 0.051 | 0.049 (0.14) | 3.4 (7.2; 0.043) |
| blk32 | knc-O3 | inner only | 4 `{sint8}` loads, `vpmulld` + `vpmadd231d`, 6-op horizontal sum, store/reload, x87 per block | 8.5 (17 per 32 MAC) | outer loop not vectorized (in-order float sum); per-block 16 B alignment test | 0.333 | 0.303 (0.86) | 22.1 (46.9; 0.277) |
| blk32 | knc-mphinix | inner only | identical to knc-O3 | 8.5 | | 0.332 | 0.303 (0.86) | 21.8 (46.4; 0.274) |
| blk32 | gcc511-O2 | no | scalar | scalar | | 0.049 | 0.046 (0.13) | 3.2 (6.8; 0.040) |

Notes.
- The `-O2` reason comes from `-fdump-tree-vect-details`: `unsupported unaligned access`,
  then `not vectorized: relevant stmt not supported` (cost-model rule: see the general
  result). At `-O3` the same loops are "versioned for vectorization to enhance alignment". Data that is not 16-byte aligned
  (32-byte for int16) runs the scalar loop even at `-O3`. The harness's arrays are
  aligned, so it measures the vector path.
- None of the vectorized loops folds a load into `vpmadd231d`, although its memory operand
  takes `{uint8}`, `{sint8}`, `{uint16}` and `{sint16}` [R27 Table 2.5 p.31, verified per
  lowprec-packed-arithmetic-review.md §3; R27 p.490]. All use one accumulator.
- `-mphinix` on the host prints that `-mknc-card=native` found no card and used `generic`.

## Machine ceilings

| quantity | value | source |
|---|---|---|
| MACs per `vpmadd231d` | 16 (int32 lanes, low 32 bits kept) | R27 p.490 |
| vector issue | 1 per core-cycle; one thread issues every other cycle | [M] knc-characterization.md point 1 (2.08 ticks at 1 thread, 1.05 per core at 4) |
| `vpmadd231d` rate, register form | **full rate**: 1.038 ticks per core at 2 threads, 1.053 at 4 (2.07 at 1 thread, lat 4.02) | X1, `out-x1.txt`; 1 thread from S8-07 |
| `vpmadd231d` with folded memory operand | 1.036 ticks per core at 4 threads for full, `{uint8}`, `{sint8}` and `{1to16}` (2.077 at 1 thread) | X1, L1-hot, 64-byte aligned |
| core compute ceiling, measured | 15.2 MAC/cycle at 4 threads (16 / 1.053), 15.4 at 2, 7.7 at 1 thread | above |
| card compute ceiling | 60 x 1.333 GHz x 15.2 = 1215 GMAC/s at Turbo (1188 at nominal 1.238 GHz and 16) | X1; `nominal_core_clock` 7120 |
| dot-product compute ceiling (2 issues per 16 MAC: 1 load + `vpmadd231d` with a folded load) | 7.7 MAC/cycle per core at >= 2 threads, 3.85 at 1 thread | arithmetic on the X1 rows |
| read roof | 189 GB/s best (S11-09 read), about 185 typical | `stream_read_s11_09_bandwidth` |
| streaming MAC ceiling at the roof | s8s8, u8s8 92.5; s16s16 46.3; q4s8 123; blk32 87 GMAC/s (185 GB/s / bytes per MAC) | arithmetic |

X1 shows full rate, so the compute rows stand as written (see "Card results").

## Model (knc-twin 0.4, `knc-O3` main loops that run at n = 4096, 1 context)

All shapes are `unvalidated_scenario_estimate`. Treat these as predictions, not
measurements. Runs are in `.work/_shared/S15-67/twin/`.

The first version of this table modelled the wrong loops for s8s8 (`.L5`, the streaming
variant) and s16s16 (`.L81`, which does not run at n = 4096). The rows below model the
loops that actually run. The measured column is the whole call, including entry, the
horizontal sum and the return.

| loop | twin MII (static body) | twin prediction | predicted MAC/cycle | measured MAC/cycle (L1 1T) |
|---|---|---|---|---|
| s8s8 (`.L8`, 64 MAC/iter, 12 vector + 3 scalar) | 24 cycles (ResMII 24, RecMII 16) | 2306 cycles for 64 iterations (36.0/iter) | 1.78 | 1.995 (32.1 ticks/iter) |
| u8s8 (`.L45`, same shape) | 24 | 2306 for 64 | 1.78 | 1.994 |
| s16s16 (`.L78`, 32 MAC/iter, 6 vector + 4 prefetch) | 18 (ResMII 18, RecMII 8) | 2415 for 127 iterations (19.0/iter) | 1.68 | 1.526 (21.1 ticks/iter) |
| q4s8 (`.L112`, scalar, 2 MAC/iter) | 16 (ResMII) | 61441 for 2048 | 0.067 | 0.050 |

The twin is 11% pessimistic on `.L8` and `.L45`, and 10% optimistic on `.L78`. blk32 was
not modelled: its x87 entry state needs a hand-built init.

## Gap (measured best effort against the ceilings)

| loop | case | GCC-KNC best (`-O3`) | ceiling | gap |
|---|---|---|---|---|
| s8s8, u8s8 | L1, 1 thread | 1.995 MAC/cycle | 3.85, issue-only upper bound (2 issues per 16 MAC, not yet reached) | up to 1.9x |
| s16s16 | L1, 1 thread | 1.526 MAC/cycle | 3.85, same bound | up to 2.5x |
| s8s8, u8s8 | stream, 60 x 1 thread | 83.7-84.2 GMAC/s, 167-168 GB/s | 92.5 GMAC/s at 185 GB/s (94.5 at 189) | 1.10x |
| s16s16 | stream, 60 x 1 thread | 42.2 GMAC/s, 169 GB/s | 46.3 GMAC/s at 185 GB/s | 1.10x |
| q4s8 | stream, 60 x 1 thread | 3.3 GMAC/s, 5.0 GB/s (scalar) | 123 GMAC/s at the roof | 37x |
| blk32 | stream, 60 x 1 thread | 22.1 GMAC/s, 46.9 GB/s | 87 GMAC/s at the roof | 3.9x |

- **L1-resident, 1 thread: s8s8 and u8s8.** At n = 4096 the loop that runs is `.L8`
  (`.L45`), not the prefetching `.L5`. It has 12 vector instructions per 64 MACs, which is
  3 issues per 16. At about 2 cycles per issue at 1 thread, its issue bound is 24 cycles
  per iteration, or 2.67 MAC/cycle. The measured 32.1 ticks per iteration is about 75% of
  that bound. The cause is not identified. The 4-tick chain on the single accumulator
  (16 ticks per iteration) is below the bound, and the twin (36 cycles per iteration) does
  not explain the gap either.
- **L1-resident, 1 thread: s16s16.** n = 4096 is just above GCC's switch point
  (n/16-1 = 255 > 254), so it runs the prefetching x2 loop `.L78`. That loop has 5 issues
  per 16 MACs: 4 prefetches per 32 MACs that L1-resident data does not need. Its 10-issue
  bound is 20 cycles per iteration, and it measures 21.1, about 95%. What limits it is
  GCC's choice of the prefetch variant at this size. The no-prefetch `.L81` would need
  3 issues per 16 MACs.
- **What a hand-written loop could reach.** One folded load gives 2 issues per 16 MACs,
  so 3.85 MAC/cycle at 1 thread and 7.7 per core at 2 or more threads. This is an
  issue-only upper bound: it ignores the chain and loop overhead, and no code has reached
  it yet. GCC's own loops at 2 or more threads per core were not measured.
- **Streaming, 60 cores.** The int8 and int16 loops are memory-bound at about 90% of the
  read roof: 1.05 MAC/cycle per core against 1.98 at 1 thread. A hand-written kernel can
  gain at most about 1.1x on streaming dot products. The gap is in cache-resident data and
  in the q4s8 and blk32 forms.
- **One thread streaming.** s8s8, u8s8 and s16s16 all read about 5.26 GB/s. For s16s16
  that is about 65% of its L1 MAC rate, so it is bound by what one thread can stream. s8s8
  streams at its L1 MAC rate, which also sits on that 5.26 GB/s line. Which limit binds
  for s8s8 cannot be told from these runs.
- **q4s8 and blk32.** These are compute-bound far below the roof. q4s8 is scalar
  (0.05 MAC/cycle). blk32 reaches 0.33 MAC/cycle at 1 thread and 0.28 per core at 60, held
  back by a horizontal sum and x87 work per 32-value block.

## How to compare a hand-written kernel

1. Write a replacement for `loops.c` with the same five `dot_*` prototypes, in C or `.s`.
2. Build it with the same harness, references and lint:
   `python tools/run.py --name intdot-hand --inputs tests/bench/intdot -- python tests/bench/intdot/build.py --kernel NAME FILE`.
   This stages `.work/_shared/S15-67/card/intdot-NAME.mic`.
   Rebuild the baseline with `python tests/bench/intdot/build.py`.
3. Run the same jobs, adding `NAME` after the mode. Run `check` first, and do not time a
   kernel that fails it. These are the full commands, from the main checkout:

   ```text
   python tools/card_run --benchmark --threads 240 --timeout 600 --file .work/_shared/S15-67/card/intdot-NAME.mic .work/_shared/S15-67/card/card.sh check NAME > .work/_shared/S15-67/out-check-NAME.txt
   python tools/card_run --benchmark --threads 240 --timeout 900 --file .work/_shared/S15-67/card/intdot-NAME.mic .work/_shared/S15-67/card/card.sh serial NAME > .work/_shared/S15-67/out-serial-NAME.txt
   python tools/card_run --benchmark --threads 240 --timeout 600 --file .work/_shared/S15-67/card/intdot-NAME.mic .work/_shared/S15-67/card/card.sh par60 NAME > .work/_shared/S15-67/out-par60-NAME.txt
   ```
4. Compare the `intdot` lines field by field with the baseline:
   `mac_per_tick_per_core` (L1 and serial),
   `gmac_per_s` and `gbyte_per_s` (streaming), and `check=ok`.
   Ticks are TSC ticks. In the baseline runs (Turbo on) they ran at 1.330 per ns, matching
   the 1.333 GHz core clock. Run the hand-written kernel with the same Turbo setting, and
   record it.

### Card jobs (lead; from the main checkout)

```text
python tools/card_run --benchmark --threads 240 --timeout 2400 --file .work/_shared/S15-67/knc-char/knc-char.mic .work/_shared/S15-67/card/card.sh x1 > .work/_shared/S15-67/out-x1.txt
python tools/card_run --benchmark --threads 240 --timeout 2700 --file .work/_shared/S15-67/card/intdot-knc-O2.mic --file .work/_shared/S15-67/card/intdot-knc-O3.mic --file .work/_shared/S15-67/card/intdot-knc-mphinix.mic --file .work/_shared/S15-67/card/intdot-gcc511-O2.mic .work/_shared/S15-67/card/card.sh serial > .work/_shared/S15-67/out-serial.txt
python tools/card_run --benchmark --threads 240 --timeout 1800 --file .work/_shared/S15-67/card/intdot-knc-O2.mic --file .work/_shared/S15-67/card/intdot-knc-O3.mic --file .work/_shared/S15-67/card/intdot-knc-mphinix.mic --file .work/_shared/S15-67/card/intdot-gcc511-O2.mic .work/_shared/S15-67/card/card.sh par60 > .work/_shared/S15-67/out-par60.txt
python tools/card_run --benchmark --threads 240 --timeout 600 --file .work/_shared/S15-67/card/intdot-knc-O2.mic --file .work/_shared/S15-67/card/intdot-knc-O3.mic --file .work/_shared/S15-67/card/intdot-knc-mphinix.mic --file .work/_shared/S15-67/card/intdot-gcc511-O2.mic .work/_shared/S15-67/card/card.sh check > .work/_shared/S15-67/out-check.txt
```

The time estimates are about 22, 15, 9 and under 2 minutes. All four ran on
2026-11-20. **check** is the short correctness job: it
runs the untimed `--check` pass for each option, one thread, and the binaries are rebuilt
with the hardened harness. On the host each option's pass takes about a second, and on
the card it should take well under a minute.
- **x1** runs 29 X1 rows at 1, 2 and 4 threads on one core. It then runs the existing
  `vpmulld`, `vpmadd231d`, `vfmadd213ps` and `vpaddd` rt rows at 2 and 4 threads. Per-core
  ticks per op are `cycles=` divided by the thread count.
- **serial** runs L1 and streaming with one thread for each option.
- **par60** runs streaming with 60 threads, one per core.
- **check** runs `--check` for each option. Pass means four `RC 0` and 20
  `intdot-check ... check=ok` lines.

Each launch prints `RUN ...` and then `RC n ...`.

## Card results

These are the lead's runs of 2026-11-20 with Turbo on, boot 7947cfd6. Every launch
returned `RC 0`, and every `intdot` line has `check=ok`. The intdot rows are in the
compiler table above.

**Correctness pass** (`out-check.txt`, lead run 2026-11-20, boot 7947cfd6). All four
options returned `RC 0`, and every loop shows `wrong=0 check=ok`:

| loop | cases per option | wrong (knc-O2 / knc-O3 / knc-mphinix / gcc511-O2) | largest prefix |
|---|---|---|---|
| s8s8 | 168 (24 lengths x 7 offsets) | 0 / 0 / 0 / 0 | 1387416 |
| u8s8 | 168 | 0 / 0 / 0 / 0 | 1628720 |
| s16s16 | 168 | 0 / 0 / 0 / 0 | 1373124310 (below `INT32_MAX`) |
| q4s8 | 105 (15 even lengths x 7) | 0 / 0 / 0 / 0 | 83546 |
| blk32 | 70 (10 block counts x 7), bit-exact | 0 / 0 / 0 / 0 | 129303 |

Every odd length and every pointer offset therefore gives the reference sum on the card,
for every option. That includes the peeled, alignment-versioned, scalar-fallback and tail
paths of the `-O3` loops.

**Same code as the timed runs.** `loops.c` and `ref.c` have not changed since f9b3155a,
the commit the timed binaries were built from. The rebuilt `knc-O3/loops.s` is identical
to the one the first twin runs read. Only the harness
(`intdot.c`: data and `--check`) changed after the timed runs.

**X1** (`out-x1.txt`). The values are TSC ticks per instruction per core: `cycles=`
divided by the thread count, averaged over workers. Every row was accepted, and the
largest spread was 0.007.

| row | 1 thread | 2 threads | 4 threads |
|---|---|---|---|
| `vpmadd231d` reg rt (existing row) | 2.07 (S8-07) | 1.038 | 1.053 |
| `vpmulld` reg rt (existing row) | | 1.035 | 1.054 |
| `vfmadd213ps` reg rt (existing row) | | 1.038 | 1.052 |
| `vpaddd` reg rt (existing row) | | 1.038 | 1.053 |
| `vpmadd231d` mem full / `{uint8}` / `{sint8}` / `{1to16}` rt | 2.077-2.078 | 1.038-1.039 | 1.036 |
| `vpmulhud` reg rt / lat | 2.077 / 4.022 | 1.038 / 2.043 | 1.051 / 1.059 |
| `vpsrld` reg rt / lat | 2.077 / 4.026 | 1.037 / 2.043 | 1.052 / 1.056 |
| `vpsrad` reg rt / lat | 2.077 / 4.027 | 1.038 / 2.042 | 1.054 / 1.056 |
| `vpandd` reg rt / lat | 2.077 / 4.027 | 1.038 / 2.043 | 1.052 / 1.055 |
| `vpmulhud`, `vpsrld`, `vpsrad`, `vpandd` mem, all four forms, rt | 2.077-2.078 | 1.037-1.039 | 1.036 |
| mix: `vfmadd231ps` and `vpmadd231d` alternating, per instruction | 2.077 | 1.038 | 1.051 |

What this shows:
- The int32 multiply-add is **full rate**: one per core-cycle at 2 or more threads, the
  same as float FMA. It is not the half rate that the review's §3 left open.
- Up-converting `{uint8}`/`{sint8}` and broadcast `{1to16}` memory operands from L1 cost
  no issue time beyond the instruction itself, for every instruction tested.
- Mixing `vfmadd231ps` and `vpmadd231d` gives one instruction per cycle in total, so the
  two share the single vector issue slot. Integer and float MACs do not add.
- The 4-tick latency of these integer operations is hidden at 4 threads, and halved per
  core at 2.

## Proposed machine-file rows (for the lead; `knc-machine.yaml` not edited)

```yaml
vpmadd231d_reciprocal_throughput:
  value: {"1_thread": 2.07, "2_threads_per_core": 1.038, "4_threads_per_core": 1.053}
  unit: TSC ticks per instruction per core
  scope: core
  models: ["7120"]
  profiles: [full]
  evidence: R
  source: "intdot-baseline.md Card results X1, S15-67, lead run 2026-11-20, boot 7947cfd6; 1 thread from S8-07"
  hardware_status: production project card, Turbo on, TSC 1.330 ticks/ns
  note: Register form, eight destinations. Full rate, same as vfmadd213ps. 16 int32 MACs per instruction (R27 p.490).

vpmadd231d_folded_narrow_operand_throughput:
  value: {"1_thread": 2.077, "2_threads_per_core": 1.038, "4_threads_per_core": 1.036}
  unit: TSC ticks per instruction per core
  scope: core
  models: ["7120"]
  profiles: [full]
  evidence: R
  source: "intdot-baseline.md Card results X1, S15-67, lead run 2026-11-20, boot 7947cfd6"
  hardware_status: production project card, Turbo on
  note: Same for full, {uint8}, {sint8} and {1to16} memory operands; L1-hot, 64-byte aligned. vpmulhud, vpandd, vpsrld, vpsrad memory forms measure the same.

int32_mac_core_ceiling:
  value: {"1_thread": 7.7, "4_threads": 15.2}
  unit: int32 MACs per TSC tick per core
  scope: core
  models: ["7120"]
  profiles: [full]
  evidence: R
  source: "16 / the vpmadd231d_reciprocal_throughput rows; S15-67"
  hardware_status: production project card, Turbo on
  note: Shares the one vector issue slot with float FMA (X1 mix row 1.051 per instruction at 4 threads); integer and float MACs do not add. A dot product needs a second issue for its other load, so it is bounded at half this.

int_vector_op_issue_and_latency:
  value: {"rt_4_threads_per_core": 1.05, "lat_1_thread": 4.02}
  unit: TSC ticks per instruction per core
  scope: core
  models: ["7120"]
  profiles: [full]
  evidence: R
  source: "intdot-baseline.md Card results X1, S15-67, lead run 2026-11-20, boot 7947cfd6"
  hardware_status: production project card, Turbo on
  note: vpmulhud, vpsrld, vpsrad, vpandd register forms; range 1.051-1.054 rt and 4.022-4.027 lat.
```

## Follow-up ticket: condition not met

The ticket asks for optab follow-up text if X1 shows full rate **and** GCC does not
vectorize these loops. X1 shows full rate. But `-O3` and `-mphinix` already vectorize
s8s8, u8s8 and s16s16 with up-converting loads and `vpmadd231d`, and they stream at 90% of
the roof. sdot_prod/udot_prod/usdot_prod optabs would not reach the loops GCC leaves
scalar:
- At `-O2` the blocker is alignment.
- q4s8 is blocked by byte-lane shift and mask.
- blk32 is blocked by its outer loop.

So no optab ticket text is written. The candidates below are measured gaps, ranked by size,
for the lead to choose from.

## Follow-up candidates (for the lead)

These are not the optab ticket. GCC already reaches `vpmadd231d` for these loops. Each item
gives the measured gap it addresses.
1. Fold one up-converting load into `vpmadd231d`'s memory operand, and use 2-4 accumulators
   for integer reductions. Reassociation is exact for integers. This takes the loop from
   4 to 2 issues per 16 MACs (from 3 for `.L8`, 5 for `.L78`) and breaks the 4-tick
   chain. Gap: up to 1.9x in L1 at 1 thread, against an issue-only bound not yet reached.
   It gains nothing on streaming, which is already at 90% of the roof. A smaller related
   case: s16s16 at n = 4096 runs the prefetching variant, at 5 issues instead of 3.
2. Vectorize at `-O2` when the only obstacle is alignment of the narrow loads: version
   or peel under the very-cheap model, or use an unaligned narrow load if one exists (to
   be checked in R27). Gap: 36x in L1 and 23x streaming on 60 cores.
3. q4s8: unpack the nibbles in int32 lanes after a `{uint8}` load (`vpandd`, `vpsrld`), and
   handle the stride-2 `b` access. Gap: 37x below the roof. X1 shows `vpandd` and `vpsrld`
   with folded `{uint8}` at full rate.
4. blk32: vectorize the integer block sums of 16 blocks at once (outer-loop vectorization
   of the integer part), and keep the float outer sum scalar and in source order. Gap: 3.9x
   below the roof.
