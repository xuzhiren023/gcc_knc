# S15-93: automatic parallelization with a run-time overlap check

## Model (written 2026-11-22 before any code; nothing below is a card result of this ticket)

Region / fixed work / share p: the loops S15-83 classed `alias` in the three programs with the largest share,
whole program as timed by S15-83 (`knc-ser`, median of 3). Hardware 7120, full profile, ECC off, Turbo off, 60 threads
on 60 cores (one per core, libgomp KNC default places), compiler `knc` at 3d4b27771ae plus this ticket.
Accounting unit: one whole-program launch, seconds. Uncertainty band 25% (regions are short; see sensitivity).

Inputs (all from earlier tickets; no new measurement):

| Term | Formula | Inputs | Source | Evidence |
|---|---|---|---|---|
| Serial loop time W | p x T_ser | T_ser and p per program below | S15-83 `detail.md`, `report.md` (card 2026-11-22) | R |
| Team throughput s(60) | 60 if compute- or latency-bound per thread; 20 as the low case | one thread per core | S15-91 model table; spectral-norm reached 14.5x to 47x of 60 | E |
| Region entry r(60) | 46 us per region | 5 + 0.55 T us, table value at 60 | S15-91 note (S15-86 card table) | R |
| Thread creation | 0.44 ms x 59 = 26 ms, once | | S15-17, as used by S15-91 | R |
| libgomp start-up L | 27 ms per launch | already inside S15-83's `par60` times; S15-94 may have removed it | S15-83, S15-91 | inference |
| Guard | 2 pointer compares per range pair, plus one add or multiply per bound, once per region entry | below 20 ns against 46 us of region entry | counted from the design below | E |
| Memory roof | 186 GB/s read, 164 to 179 GB/s with writes | traffic of 60 threads at the serial per-thread rate | `stream_sweep2_bandwidth` | R |

Which loop is taken is read from the source and the S15-83 census dump (`knc-census`), not yet from a build.

| | PB-cholesky | PB-gemm | PB-jacobi-2d |
|---|---|---|---|
| T_ser (S15-83) | 11.898 s | 0.909 s | 0.699 s |
| Hot `alias` loop, share p | `cholesky.c:49` in `init_array` (`B[r][s] += A[r][t] * A[s][t]`, t outermost), 96.3% | `gemm.c:93` (inside :92, :89), 83.3% | `jacobi-2d.c:76` and `:79`, 79.4% |
| Loop the change can take | the `r` loop (:48). The `t` loop (:47) is a real dependence: every `t` writes all of `B` | the `i` loop (:89): each `i` writes only row `C[i]` | the two `i` loops (:75, :78). The `t` loop (:73) is a real dependence |
| Range pairs in the guard | 1 (A, B) | 2 (C-A, C-B) | 1 per loop (A, B) |
| Regions entered | 512 (one per `t`) | 1 | 200 (2 per time step, 100 steps) |
| W | 11.46 s | 0.757 s | 0.555 s |
| Traffic at 60 threads | 45 GB/s (one missing line per 85 ns per thread), below the roof | 81 GB/s (B, 2 MB, streamed once per `i`), below the roof | 4 MB per region, resident per thread after the first step |
| Loop after, s = 60 | 0.191 + 512 x 46 us + 0.026 = 0.24 s | 0.013 + 0.026 = 0.039 s | 0.009 + 200 x 46 us + 0.026 = 0.045 s |
| Loop after, s = 20 | 0.62 s | 0.064 s | 0.063 s |
| Whole program after (T_pred) | 0.71 to 1.09 s | 0.20 to 0.23 s (0.918 - 0.757 + loop; `par60` already pays L and takes the init loops) | 0.22 to 0.23 s (0.699 - 0.555 + loop + L) |
| Predicted gain over `ser` | 11x to 17x | 4.0x to 4.6x | 3.0x to 3.2x |
| Amdahl cap 1/(1-p) | 27x | 6.0x | 4.9x |

T_lb: none claimed. The parallel run time is set by the runtime protocol (region entry, creation) and by how 60 threads
share lines of one array, neither of which has a bound in the machine file (`openmp_barrier_cost` is null).
T_meas: not measured (card runs are staged for the lead).

Diagnosis and decision. The dominant term in all three is serial work in a loop whose iterations are independent
whenever two pointers do not overlap; the guard costs nothing measurable, so the decision does not depend on its cost
but on the number of range pairs staying small (a limit, `--param=parloops-max-alias-checks`, keeps the guard and the
duplicated loop from growing without bound, and 0 switches the change off, which is the "before" arm).
Sensitivity: jacobi-2d spends as long entering regions as working (46 us against 46 us per region); if r(60) were 100 us
the whole program would be 0.24 s (2.9x). cholesky's column walk misses the cache on every load (85 ns per iteration
against `memory_load_latency_idle` 356 ticks, so several misses already overlap); 60 threads read the same 512 lines of
one column, and the cost of serving one line to 60 cores is not in the machine file: this is the reason for the s = 20 case.

What the change will not do. S15-83's 20.9% is an upper bound: a loop's class is its first refusal. `cholesky.c:90`
(the kernel, 2.8% with :93) and `ludcmp.c:105` are real dependences on one array and stay serial; in PB-ludcmp the 64%
is again `init_array` (:61), the same loop as cholesky's. The in-order sums (`fp_reduction`) are S15-91's subject.

Rejects the mechanism: PB-cholesky above 2 s, PB-gemm above 0.35 s or PB-jacobi-2d above 0.45 s at 60 threads with the
loops reported as parallelized; any output byte that differs from serial is a bug, not a result.

## Design

- A candidate loop is refused today as soon as one dependence relation is unknown. With this change parloops collects
  those relations. Each is accepted when both references have an address that is an affine function of the candidate
  loop and the loops inside it, with strides and inner trip counts that do not change in the candidate loop, and when
  the two addresses start from different pointers (the same pointer means the dependence analysis itself failed, and a
  range check would be false on every call). Any other unknown relation refuses the loop as before.
- The guard is built in front of the loop, in the place where parloops already versions on the iteration count:
  for each distinct start pointer one byte range [lowest address, highest address + access size) over the whole
  execution of the candidate loop, and for each pair of start pointers with an unknown relation between them
  `end_a <= start_b || end_b <= start_a`. The original loop stays as the other branch.
- The vectorizer's builder (`create_runtime_alias_checks`) takes segments of one loop (start, step, trip count of the
  loop being vectorized) and may use names computed inside an outer loop; a candidate here is usually an outer loop,
  so its ranges are the sum over the nest and are built from the scalar evolution of the address. The comparison is
  the same form as the vectorizer's last-resort check (`create_intersect_range_checks`).
- Exact results: iterations are unchanged and each runs once; with disjoint ranges no iteration reads what another
  writes through the checked pairs, and every other relation was proven by the existing analysis.

## Host results (2026-11-23 EST; GCC 97d4c74002c on `knc` 3d4b27771ae, slot 2, prefix `gcc-knc-16.2.0-2`; no card result yet)

- The roots are grouped: all references that start from one pointer share one range (lowest start to highest end, a
  run-time minimum and maximum when the offsets are not constants), so `a[i-1]`, `a[i]`, `a[i+m]` cost one pair.
  Two references from the same pointer with an undecided relation refuse the loop as before (limit: `p[i]` against
  `p[i+n]` stays serial). A same-array pair through two different pointer values is versioned and falls back on
  every call; its cost is the second copy of the loop.
- T1 `knc-parloops-alias-guard.c` green (was red on the message): stencil 1 pair, rows 2 pairs, the inlined shifted
  call stays serial with no guard.
- Loops reported by the build logs, before (`--param=parloops-max-alias-checks=0`) and after, 60 threads:

| program | before | after (all new ones behind a guard) |
|---|---|---|
| PB-cholesky | none | `cholesky.c:48` (the predicted `r` loop) and `:51` (the copy back), 1 pair each |
| PB-ludcmp | none | `ludcmp.c:60` and `:63` (the same two loops of `init_array`), 1 pair each |
| PB-jacobi-2d | none | `jacobi-2d.c:75`, `:78` (the two predicted loops) and `:32` (init), 1 pair each |
| PB-gemm | 3 init loops | the same 3. **The model was wrong here:** the `i` loop (`gemm.c:89`) is refused with "cannot analyze data dependencies" before any reference is looked at, because it holds two inner loops side by side (`find_loop_nest` takes only a perfect nest); the `alias` line S15-83 quoted belongs to the `k` loop, a real dependence (every `k` rewrites row `C[i]`). No gain is expected; it needs the dependence analysis to take such nests, or the loop split in two |
| PB-heat-3d | none | none: 62 iterations per loop, under the 2 x 60 parloops asks of an outer loop (class `cost`, S15-83 item 3), so the guard is never reached. No gain is expected |
| fannkuch-redux | 2 | the same 2 |
| tramp3d-v4 | 19 messages (4 places) | 118 messages (9 places), 92 behind a guard. Its loops are short (S15-83: taken loops gained nothing), so this may lose time |

- Compiler crashes: 6,615 C files of GCC's own tests (`gcc.c-torture/compile` and `execute`, `gcc.dg/vect`, `autopar`,
  `graphite`) at `-O3 -march=knc -ftree-parallelize-loops=2 --param=parloops-min-per-thread=2`: 430 loops got a guard,
  0 internal compiler errors (`python tools/s15_93.py ice`). They were compiled, not run.
- Other targets: the change is in `tree-parloops.cc` and one new parameter; the pass runs only when
  `-ftree-parallelize-loops` is above 1, so code without that flag cannot change. The lead's x86 identity run shows it.
- Staged, not run: the card test `.work/_shared/S15-93/test` (17 calls: bytes against the serial build of the same
  kernels, and teams started per call counted through `--wrap=GOMP_parallel`: disjoint calls must fork once,
  overlapping calls not at all, including ranges that touch and ranges that share one element), and the 7 programs
  `.work/_shared/S15-93/card/lead.sh` (arms `knc-ser`, `knc-off60` = before, `knc-par60` = after; an arm with the
  serial arm's code is not run). The predictions above for PB-cholesky and PB-jacobi-2d stand; PB-ludcmp, not modelled,
  has the same loop as cholesky for 64% of 18.1 s.

## Card results (lead run 2026-11-23 04:47-04:54 EST, 7120, ECC off, Turbo off; captures `.work/_shared/S15-93/card/out`, `test/out.txt`)

**Failures first: none in results, one loss in time.** 0 output mismatches or unverified arms: every arm's printed
results and PolyBench arrays equal the serial arm's bytes. tramp3d-v4 is 5.7% slower with the check than without.

Card test (`overlap.mic`): PASS, 17 of 17 calls. Every call's pool equals the serial build's bytes; the 8 calls with
disjoint ranges started one team each (including the three whose ranges touch end to start), the 9 overlapping calls
started none (including the three that share exactly one element).

Median of 3 launches, seconds, whole program; before = `--param=parloops-max-alias-checks=0`, same compiler:

| program | serial | before (60) | after (60) | after over serial | predicted | launches after |
|---|---:|---:|---:|---:|---|---|
| PB-cholesky | 11.644 | 11.841 | 0.758 | 15.4x | 11x to 17x (0.71 to 1.09 s) | 0.720, 0.760, 0.758 |
| PB-jacobi-2d | 0.703 | not run (serial arm's code) | 0.227 | 3.10x | 3.0x to 3.2x (0.22 to 0.23 s) | 0.235, 0.226, 0.227 |
| PB-ludcmp | 16.164 | 19.229 | 5.906 | 2.74x | not modelled; cap 1/(1-0.64) = 2.8x | 5.937, 5.906, 5.591 |
| PB-gemm | 0.912 | 0.965 | 0.960 | 0.95x | none after the host finding (model said 4.0x to 4.6x: wrong loop) | 0.961, 0.960, 0.960 |
| PB-heat-3d | 0.394 | not run | not run | - | none (under the iteration threshold) | - |
| fannkuch-redux | 1.707 | 1.760 | 1.759 | 0.97x | none | 1.757, 1.759, 1.760 |
| tramp3d-v4 | 2.535 | 2.550 | 2.696 | 0.94x | "may lose time" | 2.696, 2.697, 2.663 |

- PB-cholesky and PB-jacobi-2d land inside the predicted ranges; neither rejection threshold (2 s, 0.45 s) is near.
  cholesky is at the s = 60 end, so 60 threads reading one column did not cost what the low case allowed for.
- PB-ludcmp's serial and before launches spread by 15 to 30% (15.1 to 20.1 s); the after launches do not (5.6 to 5.9).
- **tramp3d-v4: +0.146 s (2.550 to 2.696), all three launches.** 92 more loops are parallelized behind a guard, in 5
  more source places; S15-83 measured that the loops this program already had parallelized gain nothing. The guard is
  not the cost (a few compares): the regions are. parloops decides by iteration count (6,000 for an innermost loop, 120
  for an outer one), not by work, so short loops that are now legal get a 46 us region each. That is S15-83's item 3
  (cost model by work), not changed here; `--param=parloops-max-alias-checks=0` gives the old code. Not profiled per loop.
- The 0.03 to 0.05 s that `before` loses to serial in gemm and fannkuch is the same in `after`: not this change.
