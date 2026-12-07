# S14-54 model: short-row masked tails and tiny clears (issue #32)

**Verdict (2026-11-18): no-go.** The unaligned masked pair tail is ruled out by ADR-0007 point 7 and ADR-0008 point 7
without a proven page guard, and the twin rows disagree with each other. The inline short-clear lowering stays below
the 5%-on-two-programs gate: it caps under 2% on WRF and does not apply to the other development units. No GCC change
was made. The bench rows in `tests/bench/knc-char/s14_54_tails.py` stay as card evidence for a possible later ticket.


Engineer note, 2026-11-18, knc-twin 0.4.0 (profile card-7120-measured), GCC-KNC at `knc` 8c8cd85ee61.
No card run yet (card blocked that night). Every twin figure is an `unvalidated_scenario_estimate`; a twin
cycle count is a prediction, never a measurement. Scripts and raw outputs: `.work/_state/s14-54/`.

## What the compiler emits today (xgcc, -O2, unknown alignment, n < 16)

- Tail of `s[i] += dt * t[i]`: two `vgatherdps` retry loops, a blend, a masked FMA, one `vscatterdps` retry loop.
  A gather or scatter execution serves one cache line, so an access that crosses a line runs its loop twice.
- `for (i < n) a[i] = 0` becomes `jmp memset` (loop distribution); constant 8 or 10 floats are already inline `movq`.
- The shipped k1om glibc 2.21 `memset` (`libc.so.6` at 0x7eea4) is scalar x86: build an 8-byte fill (12 ops),
  a byte loop until 8-byte aligned, 8-byte stores, a byte tail. Read from the binary, not from memory.

## Model table (one row = one short row of n = 8 floats; y = x + 1 shape of C6)

| Quantity | Value | Source |
|---|---|---|
| Hot region | the tail of a short row; WRF `rk_update_scalar` n = 6-10 is all tail | issue #32, w16 rows |
| Share p of whole run | not measured here (WRF whole-program share unknown) | no Amdahl figure claimed |
| memset body, 32 B, dst 8-aligned | 48 dynamic instr, 77 cycles | twin on the libc binary, 1 context |
| memset body, 32 B, dst 4 mod 8 | 80 dynamic instr, 111 cycles | same; four byte stores to align |
| memset body, 24-40 B | 71-83 (8-aligned), 105-117 (4 mod 8) cycles at 1 context; 153-237 at 4 | same, cold-start estimate |
| Inline store of ones, gather form (`fill.gather`) | 12 (no line cross), 19 (cross), 1 context; 28 / 60 at 4 | twin, kernels.s |
| Inline store, pack pair with guard (`fill.pair`) | 16 / 16, 1 context; 32 / 28 at 4 | twin |
| Tail y = x + 1, gather (`tail.gather`) | 27 (no cross), 45 (cross) at 1 ctx; 56 / 116 at 4 | twin |
| Tail y = x + 1, pack/unpack pair with guard (`tail.pair`) | 27 / 32 at 1 ctx; 56 / 53 at 4 | twin |
| Same pair without guards (`tail.pair0`, unsafe at a page end) | 20 at 1 ctx; 29 at 4 | twin, a floor only |
| 32 rows, rotating offsets, n = 8 (`rot`) | gather 35.0 / 42.2 / 82.3, pair 29.4 / 31.6 / 55.0 (1, 2, 4 ctx) | twin |
| Same, n = 10 | gather 37.3 / 46.0 / 89.8, pair 30.0 / 31.7 / 54.7 | twin |

Reading it:
- Tiny clears: a call to this memset costs at least 48 dynamic instructions and about 77-117 cycles for 24-40 bytes
  (plus call, return, PLT jump, argument setup), against 12-19 cycles for one masked scatter of zero and 4 tests.
  The saving is about 60 cycles per clear at one context, more at four. Lower bound on the instruction count:
  48, counted. The cycle figures are twin estimates; the instruction counts are exact for the shipped libc.
- Tails: the pair wins only when the access crosses a line (gather runs its loop twice, about +18 cycles per
  gather or scatter in the twin). With rotating offsets (an odd row pitch, as in WRF) the twin gives the pair
  16-17% fewer cycles at 1 context, 25-26% at 2, 33-39% at 4. Without crossing they tie (gather 27.2, pair 27.2 at
  1 context). The guard costs 7 cycles in the twin (`pair0` against `pair`).
- Not in the model: the cost of a mispredicted guard branch (C10: +5 ticks at 1 thread, about 2.7 per core at 4), the
  twin's 21-26% over-prediction at one context on WRF rows (w16), and its under-prediction of scatter at 2-4 contexts
  (-44/-48%, knc-twin T1-09), which would favour the pair further.
- Open discrepancy: a whole-function twin run of the compiled `drv` loop (3 accesses per row) shows the gather
  tail flat at 66.3 cycles per row for n = 6, 8, 10 and for any row alignment, and a three-guard hand-written pair
  slower (77-79). The kernels.s rows above do see line crossing. I did not find why the compiled loop does not
  (the twin charges 11 cycles per gather at every row). The card rows below decide; do not trust either twin figure
  alone.

## Bound and gate

- Memset: clears the 5% bar for any loop whose short clear is at least a twentieth of its row (60 of about 100-150
  cycles). Needs a size guard (< 64 B), a dword test on `dst | size`, and a mask; byte arrays keep the libcall.
  Alignment: loop distribution leaves the memset destination at alignment 8 bits (`A8` in the RTL), so the expansion
  cannot assume dword alignment and tests it at run time.
- Pair tail: the twin says 16-39% of tail time on rotating offsets, below 5% only if every row is line-aligned
  (n = 8 at float offsets 0-8 tie). It is conditional on the guard branches predicting; the card must say.
- `partial-vector-usage=2` (the lead note): w16 card rows already show B0 73.9 against P2 69.7 ticks at one context
  and 51.7 against 48.0 at two (5.7% and 7.2% on `rk_update_scalar` n = 8), so that part has card evidence of its own.
  It needs a trip-count estimate below one vector, and a runtime bound `ite - its + 1` has none; not started.

## Card checks staged (lead job, not run by the engineer)

`python tools/run.py --name s14-54-tails --inputs tests/bench/knc-char -- python tests/bench/knc-char/build.py --out S14-54`
(`KNC_GCC_SLOT=4`) builds and lints `.work/_shared/S14-54/knc-char.mic`; host catalog checks pass. One launch per case,
at 1 thread and at 4 threads per core:

```text
python tools/card_run --benchmark --threads 1 --timeout 120 ../_shared/S14-54/knc-char.mic --native --cores 1 --threads 1 --case CASE
python tools/card_run --benchmark --threads 4 --timeout 120 ../_shared/S14-54/knc-char.mic --native --cores 1 --threads 4 --case CASE
```

CASE: `rot.gather.n8 rot.pair.n8 rot.gather.n10 rot.pair.n10 tail.gather.n8.o0 tail.pair.n8.o0 tail.gather.n8.o13
tail.pair.n8.o13 tail.pair0.n8.o13 fill.gather.n8.o13 fill.pair.n8.o13 zero.memset.n8.o0 zero.memset.n8.o3
zero.memset.n8.o13 zero.wrapper`. Each prints ticks per invocation (C6 convention) and passes the harness's output gate
(`tail correctness gate`) for every row except `zero.*` (memset writes zeros over zeros). Decision: `rot.pair` below
`rot.gather` by more than 5% at both thread counts clears the tail lowering; `zero.memset` minus `zero.wrapper` above
`fill.gather` by more than 20 ticks clears the clear lowering. Twin per-invocation predictions to compare with are in the
table (1 context, then 4).

## Lead change 2026-11-18 05:25: scope and corpus bound

The pair-tail lowering is dropped (ADR-0007 point 7, ADR-0008 point 7); its T1 is removed. The `tail.*`, `rot.*` and
`fill.pair` rows stay in the bench catalog as card evidence only. Only the clear lowering remains.

Whole-program bound for the clear lowering (static, no profile: the corpus sources other than MilkyWay are not staged
on this host and there is no network):
- It only changes clears of runtime size below 64 bytes that loop distribution turned into a memset call. A clear of
  constant size is already expanded inline and is untouched.
- WRF: the only source of such clears named in the repository is `rk_update_scalar` (zeroing at lines 1690 and 1741,
  docs/research/s12-26-wrf-scalar.md) and one radiation pass (LW 3469). The whole of `rk_update_scalar` is 2.00% of
  run time (that note, ticket shares), so even if the clears were all of it the cap is 2%, below 5%. The radiation pass
  has no time share on record.
- MilkyWay N-body: the `memset` calls in `nbody/src` are all of constant `sizeof` (struct headers, event arrays), once
  per step or per run, not in the force loops; no effect.
- PolyBench, NPB, HPCG, STREAM, zlib, SQLite: sources are not on this host. Their clears are known to be of whole
  arrays or hash tables (large, where the libcall is right), but I have no count of small runtime-size clears or of
  calls per run, and did not guess.
Result: at most one program (WRF, under 2%) is bounded, and none is shown to clear 5%. The gate "5% on two programs"
is not met on the evidence available; the ticket is a measured no-go unless the lead has a profile showing otherwise.
