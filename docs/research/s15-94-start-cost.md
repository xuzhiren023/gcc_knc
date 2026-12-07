# S15-94: libgomp's start cost on KNC, and a parloops guard by work

**Cause** (card 2026-11-22, `.work/_shared/S15-94/card/out.txt`; probe `.work/_shared/S15-94/s15_94_probe.c`,
an empty program timed fork to `preinit_array` / to `main` / reaped, 21 launches). Library initializers
took 26.1 ms with libgomp and 59 us without; loading libgomp adds 0.7 ms (`LD_DEBUG=statistics`). Of the
26 ms, 23 ms is the KNC topology read: sysfs `thread_siblings_list` of 244 CPUs, about 94 us per file, for the
default core places or, under `OMP_PROC_BIND=false`, for the core count (24 ms; hence S15-91). The other
reads are small: `/proc/cpuinfo` MHz 0.19 ms, meminfo and arena cap 0.23 ms, CPU count 0.25 ms.

**Fix** (GCC 550751c1af9, libgomp only). The KNC constructor reads nothing from the card;
`gomp_knc_card_init` (env.c) does the topology, core count, clock and arena-cap reads once (`pthread_once`)
at the first need: `gomp_icv` outside a team (every team start, `omp_get_max_threads`), the place queries,
`omp_get_num_procs`, the target fallback, `omp_capture_affinity`, `omp_display_env`. Same values as before;
the arena cap is still set before libgomp starts a thread. Differences: a program's own threads that malloc
before its first OpenMP use are not under the cap yet, and until then the spin count assumes 1100 MHz.
`gomp_card_init` is empty elsewhere; on x86_64-pc-cygwin 13 affected objects are byte-identical at `-O2 -g0`.
Host check `tests/tools/test_s15_94.py` reads the built library's call graph.

**Before / after** (`.work/_shared/S15-94/ab/out.txt`; A knc, B fix, medians in us)

| program | A ctors | B ctors | A total | B total |
|---|---|---|---|---|
| no libgomp (e0 / ept) | 62 / 59 | 63 / 58 | 4,080 / 4,978 | 4,173 / 4,397 |
| `-fopenmp` / parloops=60, empty | 26,266 / 26,158 | 862 / 863 | 31,235 / 30,824 | 5,489 / 5,750 |
| Q1 serial / par60 | | | 23,222 / 50,944 | 23,202 / 25,476 |
| Q4 serial / par60 | | | 46,725 / 75,398 | 46,682 / 50,212 |

Region cost (pstl_probe) A / B: 12.8 / 11.2 us at 16 threads, 44.9 / 38.5 at 60, 133.7 / 136.0 at 240.
Places, partitions, the initial thread's view and `OMP_DISPLAY_ENV=verbose` identical for A and B under 5
environments (`.work/_shared/S15-94/knc_place_check.c`, 15 comparisons).

**Open** (lead accepted 0.86 ms): 0.25 ms of B's start is the CPU count; about 0.6 ms is not attributed.
Inference: lazy binding of the constructor's first calls to about 40 libc functions. `.work/_shared/S15-94/ab/run2.sh`
(with and without `LD_BIND_NOW=1`) tests it; not run.

## Parloops guard by work (proposal for S15-88; not built)

Today an unknown count is guarded by `niters >= N * parloops-min-per-thread` (6,000 at N = 60), whatever the
body costs. A region costs 13 / 46 / 131 us at 16 / 60 / 240 threads (S15-85/86), about 16 k / 57 k / 162 k
cycles at 1238 MHz. Proposed: `niters * body_cycles >= 2 * region_cycles(N)`, `body_cycles` from
`estimate_num_insns` times a KNC CPI that S15-88 measures, `region_cycles` a target hook (generic: today's rule).
At N = 60: a 5-cycle body needs 22,800 iterations (today taken from 6,000 and loses), 100 cycles 1,140 (today
refused below 6,000 though it would gain), 1,000 cycles 114. S15-83's taken loops with no gain (bullet
`updateNormals` 8.8%, `solveConstraints` 7.8%; tramp3d-v4 `ExpressionKernel` 12.9%) cannot be placed: S15-83
recorded no per-call trip counts. S15-88 should count calls and iterations per guarded loop first.
