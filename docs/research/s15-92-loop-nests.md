# S15-92: loop nests that change the order of outputs but not the arithmetic of any output

**Status: measured on the card, 2026-11-22 17:05-17:11 EST** (7120, one worker, ECC off, Turbo off; six jobs,
outputs in `.work/_shared/S15-92/card/out/`). Results and verdict are in the last two sections; the Model section
is kept as written before the run. The independent-source transfer test is open.

**What was built.** A hand-written prototype (not a pass, not generated) of the code a checked pass would emit,
for two programs, each in five arms from one compiler (gcc-knc-16.2.0-5, knc 975d3a900ea, the isl build),
`-O3 -march=knc`, one worker:

| Arm | Source | Nests |
| --- | --- | --- |
| stock | unmodified nests | as written |
| graphite | unmodified nests, `-floop-nest-optimize` | as written (opt-info on both: no "loop nest optimized" event) |
| x | checked interchange | guard, then the interchanged nest; original nest as serial fallback |
| xt | x plus a tile | four outputs, or four reduction steps of one output strip, handled together |
| naive | plain interchange (S15-10's form) | diagnostic: expected to FAIL the byte comparison |

Programs: PB-ludcmp and PB-cholesky (N=512, the corpus size). The independent panel update is not staged yet:
see "Independent source" below.
In every arm, stock included, `main` gets timing marks and byte dumps (outside the timers); nothing else changes
in the stock and graphite arms. Sources: `.work/_shared/S15-92/src/` (nests.h, s92_main.h, selfcheck.c),
patched copies in `gen/`, built by `python tools/s15_92.py stage`.

## Finding before any card time: "same reduction order" is not enough on KNC

Stock scalar code is x87 (ADR-0003 point 1). Read from the stock assembly (`ludcmp.c` at -O3):

- A reduction the source keeps in a local (`w -= A[i][k] * A[k][j]`, ludcmp) stays in an x87
  register at 80 bits for the whole k loop and is rounded once, at its store.
- An output the source updates in memory (`B[r][s] += A[r][t] * A[s][t]`, the input build) is rounded to double at
  every step (`fmul`, `fadd m64`, `fstp m64`).

So a transformed nest must keep each output's **rounding points**, not only its operand order. The plain
interchange moves them: the row form of LU stores the partial sum to double at every k, and the r-s-t input
build keeps the sum in a register. On the host with x87 arithmetic the naive arm differs from stock in bytes on
every size above 3 (consistent with S15-10's nonzero `max_rel_diff`, up to 4e-15). The vectorized row LU that gave
S15-10 its 22.97x is in the same class and cannot be byte-equal to stock under either contraction setting.
What keeps the bytes:

- input build (r-s-t): the accumulator goes through a double store at every step (x: one output, a store-to-load
  chain per step; xt: four outputs `B[r][s..s+3]` interleaved, so four chains overlap);
- ludcmp factorization (row form): row i is carried in an 80-bit strip (`long double`, 8 KiB for N=512, in L1);
  each multiplier is rounded to double by its store before use; xt applies four k steps per visit of the strip.

Class under ADR-0003 point 6: exact (no result change), so it needs no flag. FMA contraction does not enter the
transformed nests (x87 has no FMA); the two contraction settings matter only for untouched vectorized loops.

**Guards.** Input build: the A and B ranges (n rows at stride N, computed without overflow) must be disjoint.
LU in place: row stride >= n and the strip allocation succeeded. Otherwise the original nest runs.
PB-cholesky's factorization is not transformed (rows already contiguous; S15-10 "legal, no gain").

## Host oracle (tests/tools/test_s15_92.py, x87 through `-mfpmath=387`)

118 kernel comparisons (sizes 1 2 3 5 8 13 16 31 64 67; tight, padded stride n+3, overlapping), whole buffer
with padding: x and xt EQUAL everywhere, fast clone on disjoint ranges, fallback on overlap;
`--plant` (one flipped byte) gives 118 DIFFER and exit 1; `run.sh cmp` rejects one planted byte and a
missing dump. Whole programs on the host (N=120), both contraction settings: x and xt EQUAL to stock, naive
DIFFER, for both programs. None of this is a native pass.

## Model

Region / fixed work / share p / plausible s / cap: two nests. Input build N^3 = 134,217,728 updates (both PB
programs); ludcmp factorization 44,608,256 updates. p for
PB-ludcmp from S15-10 regions: build 11.50 s + factorization 7.198 s of about 18.8 s (the rest is unmeasured and
small: N^2 work), so p is about 0.99; PB-cholesky build 11.50 s of about 12 s (S11-15's 96% share is from a
disqualified profile and is not used).
Hardware / profile: 7120, full, one worker, ECC off, Turbo off. Unit: seconds per region. Evidence 2026-11-22.

| Term | Formula | Inputs | Source | Value |
| --- | --- | --- | --- | --- |
| stock page walks | one per inner iteration: the column walk cycles 512 pages through 64 entries | small_page_dtlb_entries 64 [R], reach 256 KiB [E] | ludcmp.c:59-62, 106-118 | build 134.2 M, factorization 44.6 M |
| stock line bytes | 64 B fetched per 8 B used | counted | same | build 8.59 GB + B rows 2.1 GB; factorization 2.86 GB |
| stock per iteration | T_meas / iterations | S15-10 A/B, 7120, one thread | s15-10-loop-nests.md | build 105.6 ticks, factorization 198.8 ticks |
| stock issue | 4 instructions per iteration, 1-2 cycles each | thread_issue_interval 2 [V] | stock assembly, unrolled loops | build 0.43-0.87 s, factorization 0.14-0.29 s |
| new page walks | one per row visited | counted | nests.h | build 262,144 (512x fewer); factorization 130,816 (341x fewer) |
| new line bytes | rows read once per visit | counted | nests.h | build 1.07 GB + 2 MiB of B (10x fewer); factorization 0.36 GB (8x fewer) |
| new memory | lines x 19.48 ticks | memory_effective_load_reciprocal_throughput [R], conditional at one thread | | build 0.27 s; factorization 0.09 s |
| build x chain | fadd 3.02 + store/reload 12.11 ticks per update | x87_dependency, spill_reload_dependency [R] | xt-arm assembly, one-output loop | 1.65 s |
| build xt issue | 20 instructions per 4 updates | counted in the xt-arm assembly | | 0.54-1.08 s (chain bound 0.41 s) |
| factorization x issue | 9 instructions per update, 80-bit load and store each | xt-arm assembly | | 0.32-0.65 s |
| factorization xt issue | 18 instructions per 4 updates | xt-arm assembly | | 0.16-0.32 s |
| 80-bit load/store cost | unknown | no machine-file key | | excluded from T_lb, not zero |

T_lb (conditional on the memory roof; issue with every instruction paired): build 0.54 s (xt) / 1.65 s (x, chain);
factorization 0.16 s (xt) / 0.32 s (x). Omitted: 80-bit load/store cost, loaded L2 latency (null in the file).
T_pred: build x 1.7-1.9 s (S15-10 measured 1.857 s for its memory-accumulating r-s-t form), xt 0.9-1.5 s;
factorization x 0.5-1.2 s, xt 0.3-0.8 s (the upper ends allow for a slow `fldt`/`fstpt`).
T_meas (reused, stock only): build 11.50 s, factorization 7.198 s (S15-10). Transformed arms: not measured.

| Term | T_i / T_meas (stock) | Interpretation |
| --- | --- | --- |
| stock issue, build | 0.04-0.08 | not issue bound |
| stock issue, factorization | 0.02-0.04 | not issue bound |
| memory roof on stock line bytes | 0.23 (build, B rows included), 0.10 (factorization) | not throughput bound either: latency per walk dominates |

Diagnosis: the stock nests pay a per-iteration latency (first-level DTLB miss plus a line that is not in L1) of
106 and 199 ticks; both throughput terms are far below the measurement. The dominant term is removed by visiting
rows instead of columns; what is left is x87 issue and the 80-bit strip traffic.

Predicted (falsifiable) results, one worker:

| Program | Stock whole | x whole | xt whole | Predicted end to end |
| --- | --- | --- | --- | --- |
| PB-ludcmp | about 18.8 s (11.5 setup + 7.3 solve) | 2.2-3.1 s | 1.2-2.3 s | x 6-8x, xt 8-15x |
| PB-cholesky | about 12 s (11.5 setup; solve unmeasured, small) | 2.1-2.4 s | 1.3-2.0 s | x 5-6x, xt 6-9x |

Rejects the mechanism: a stock/x ratio below 3 on the ludcmp solve phase or on either setup phase (then the
80-bit strip or the store chain costs as much as the walks it removes). Rejects the prototype: any BYTES DIFFER
for x or xt, or a non-zero `guard_fallback` in the whole programs.
knc-twin was not used: its validated loop shapes do not include x87 80-bit strips, and the stock side is a
latency term it does not model; the decision is taken on the card.

## Card jobs (lead; from the main checkout root; about 5.5 card minutes)

`run.sh PROG TAG REPS ARM...` runs stock then each arm, alternating per rep, prints one `S92` line per run
(setup, solve, whole seconds, guard counts) and one `BYTES ... EQUAL|DIFFER` line per arm against stock's dump of
the same rep (ludcmp: A after the build, then A, b, y, x after the kernel; cholesky: A twice). Exit 1 if x, xt or graphite differ or a program fails; naive may differ. Memory-bound
class: run exclusive, not packed. Peak memory under 100 MiB.

```
python tools/card_run --benchmark --threads 1 --timeout 60 .work/_shared/S15-92/card/selfcheck-off.mic
python tools/card_run --benchmark --threads 1 --timeout 60 .work/_shared/S15-92/card/selfcheck-def.mic
python tools/card_run --benchmark --threads 1 --timeout 240 --file-list .work/_shared/S15-92/card/ludcmp-off.list .work/_shared/S15-92/card/run.sh ludcmp off 1 graphite x xt naive
python tools/card_run --benchmark --threads 1 --timeout 240 --file-list .work/_shared/S15-92/card/cholesky-off.list .work/_shared/S15-92/card/run.sh cholesky off 1 graphite x xt naive
python tools/card_run --benchmark --threads 1 --timeout 480 --file-list .work/_shared/S15-92/card/ludcmp-def.list .work/_shared/S15-92/card/run.sh ludcmp def 3 graphite x xt naive
python tools/card_run --benchmark --threads 1 --timeout 360 --file-list .work/_shared/S15-92/card/cholesky-def.list .work/_shared/S15-92/card/run.sh cholesky def 3 graphite x xt naive
```

Expected seconds per rep: ludcmp 45, cholesky 30. Selfcheck prints 118 CASE lines and
`SELFCHECK ok cases=118 differ=0`.

## Independent source: not staged (needs a lead/owner step)

Lead ruling 2026-11-22: no Rodinia source (S15-57 breadth set); use netlib reference LAPACK `dgetf2` with `dger`,
`dscal`, `idamax`. The first draft's Rodinia `lud_base.c` arm was removed from the sources, tool, test and staging.
Why dgetf2 is not staged in this session:

1. The files are not on the host. `.work/_shared/genset/src/lapack-3.12.0` holds only `dgemm.f`, `lsame.f` and
   `xerbla.f` (the generalization unit's BLAS). `dgetf2.f`, `dger.f`, `dscal.f`, `idamax.f`, `dswap.f` and
   `dlamch.f` need a download, which an engineer session does not do on its own.
2. Read from the routine's published structure (to be confirmed on the files): `dger` already walks columns of a
   column-major array at stride 1, so there is no column walk and **the interchange arm has nothing to do**. Only
   the tile arm applies: defer the trailing update for four pivot steps and give every trailing element its four
   steps in one visit (the unblocked form of what `dgetrf` does). Its gain is the 4x smaller trailing-matrix
   traffic, not page walks; at N=512 the stock update is a prefetchable stream, so the expected solve gain is
   well under the PolyBench one (order 1.3-2.5x, not modelled further without the code).
3. Exactness is harder there, in the opposite way to PolyBench: the stock update rounds to double at every
   step, and the vectorized loop does that by itself, but any iterations stock runs in an x87 epilogue or peel
   are rounded differently from a vector FMA. A tiled version changes which elements fall in such iterations, so
   it is byte-equal only if stock's update loop uses masked vector epilogues throughout. That is to be read from
   the stock assembly first, and it is the same rounding-point rule as above.

## Results (card, medians of 3 at the default contraction; seconds)

| Program | Arm | Setup | Solve | Whole | Stock / arm, whole | Bytes vs stock |
| --- | --- | --- | --- | --- | --- | --- |
| PB-ludcmp | stock | 11.037 | 6.637 | 17.674 | 1 | - |
| PB-ludcmp | graphite | 10.983 | 6.631 | 17.614 | 1.00x | EQUAL |
| PB-ludcmp | x | 2.080 | 0.947 | 3.027 | **5.84x** | EQUAL |
| PB-ludcmp | xt | 1.728 | 0.559 | 2.287 | **7.73x** | EQUAL |
| PB-ludcmp | naive | 0.978 | 0.331 | 1.309 | 13.5x | EQUAL (see below) |
| PB-cholesky | stock | 10.913 | 0.340 | 11.254 | 1 | - |
| PB-cholesky | graphite | 11.379 | 0.340 | 11.719 | 0.96x | EQUAL |
| PB-cholesky | x | 2.080 | 0.339 | 2.419 | **4.65x** | EQUAL |
| PB-cholesky | xt | 1.723 | 0.340 | 2.064 | **5.45x** | EQUAL |
| PB-cholesky | naive | 1.001 | 0.341 | 1.342 | 8.39x | EQUAL (see below) |

- Phases: ludcmp setup 5.31x (x) and 6.38x (xt), solve 7.01x and 11.9x; cholesky setup 5.25x and 6.33x, solve
  unchanged (not transformed). Stock spread over the three reps: ludcmp whole 16.59-18.05 s, cholesky
  10.19-11.45 s (all in setup); the transformed arms repeat within 0.3%.
- `-ffp-contract=off` (one rep): same bytes verdicts, same times (ludcmp 17.218 / 3.029 / 2.283 s, cholesky
  11.755 / 2.430 / 2.069 s for stock / x / xt).
- Guards: fast clone taken every time in the whole programs (`guard_fallback=0`). Kernel self-check on the card,
  both contraction settings: `SELFCHECK ok cases=118 differ=0` (overlap takes the fallback, padding and sizes off
  the vector width equal).
- Graphite: no effect, as its opt-info said.

**The byte comparison on these two programs is weak, and the naive arm shows it.** PolyBench's matrix is built
from values k/512 + 1, and A = L L^T factors back into those same values, so at N=512 every product, sum and
quotient is exactly representable and no operation rounds. Any order and any precision then gives the same bytes;
that is why the naive arm is EQUAL here although it differs from stock on the host for every size above 3 with
data that round (and at N=120, where 1/120 is not exact). So: native evidence that x and xt keep the bytes on
rounding data is the card self-check (random data); native evidence that the naive form breaks them does not
exist yet (the card self-check has no naive arm; host x87 only). A pass cannot assume exact data, so its bound
is x or xt, not naive. The cost of exactness on this card is about 1.7x (xt 2.287 s against naive 1.309 s).

Model against measurement: build x predicted 1.7-1.9 s, measured 2.08 s for the whole setup; build xt predicted
0.9-1.5 s, measured 1.73 s, above the range, so the four overlapped store chains gain only 1.2x and the
double store itself, not its latency chain, is the cost (model wrong there). Factorization x 0.5-1.2 s predicted,
0.947 s measured; xt 0.3-0.8 s predicted, 0.559 s measured. End to end the predictions were high by 5-15%
(ludcmp 6-8x and 8-15x predicted; cholesky 5-6x and 6-9x). The mechanism test (stock/x below 3 rejects) passed
on all three phases: removing the column walk is worth 5-7x with x87 arithmetic unchanged.

## Verdict (ticket point 5)

- **Gate 1, one untouched development program above 2x end to end: met twice**, with equal bytes and safe
  fallback: PB-ludcmp 5.84x (x) and 7.73x (xt), PB-cholesky 4.65x and 5.45x. By the ticket's rule this says
  pursue a pass.
- Qualifications the decision should carry. (1) Both wins lean on the same synthetic input build: PB-cholesky's
  gain is setup only (the "stop after a phase-only win if setup dominates real inputs" clause applies to it), and
  ludcmp's solve phase alone (6.637 -> 0.559 s) would give 1.52x end to end. (2) Gate 2 (two independent solve
  phases above 2x) has one phase measured (ludcmp, 7-12x). **The independent-source transfer test is open**: the
  netlib `dgetf2` files await the owner's download decision, and that routine has no column walk for an
  interchange to remove (section above). (3) These are hand-written nests; a pass must still recognize the
  triangular, imperfect ludcmp nest, which GCC's interchange and Graphite do not.
- What a pass ticket must include, from this experiment: the rounding-point rule for x87 scalar code (80-bit
  strip or per-step store), the disjoint-range guard with the original nest as fallback, and an exactness test
  on data that round (PolyBench's own data cannot fail it).
- Not done: the team arm (ticket point 4, waits for S15-91); a card run of the naive arm on rounding data.
