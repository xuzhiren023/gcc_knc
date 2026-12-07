# S15-14: large allocations on 2 MiB pages (`-mknc-huge-alloc`)

Status 2026-11-19: card checks run once by the lead (about 01:00-01:12 EST, all exit 0, outputs
`.work/_state/s15-14-card/{blocks,fallback,streams,pb-cholesky,pb-ludcmp}.out`). Model and the S15-11 evidence:
`s15-11-huge-pages.md`. Staging: `tools/s15_14/stage.py`. These binaries were built at GCC 5b34e3dcf50, before the
lead's ruling removed the `-fopenmp` variant (`GOMP_KNC_HUGE_ALLOC`). The `-mknc-huge-alloc` code path is the same
after the ruling: blocks, stagger, fallback and free/realloc did not change. Only the runtime switch and the
report's startup read did.

## What it is

Linking with `-mknc-huge-alloc` (KNC only) adds `knc-huge-alloc.o` (libgcc). It replaces malloc, calloc, realloc,
free, posix_memalign, aligned_alloc and memalign in the program. Each block of 2 MiB or more gets its own
MAP_HUGETLB mapping, rounded up to whole 2 MiB pages. The block starts at 64 + (n mod 16) x 4 KiB + (17n mod 64) x
64 B, rounded up to the requested alignment. Everything smaller, and any mapping the kernel refuses, goes to glibc
without a message and is counted. Nothing else links it, `-fopenmp` included (lead ruling 2026-11-19). The option
leaves code generation unchanged (PolyBench cholesky's assembly is identical).

## Card results

| Check | Result |
| --- | --- |
| blocks: 7 entry points x 2 sizes | RESULT PASS; 14 blocks, all 14 at KernelPageSize 2048 kB in smaps, 0 fallbacks, 0 live at exit |
| fallback: RLIMIT_AS leaves 3 MiB | RESULT PASS; first 2 MiB request on glibc's 4 kB pages with no error (fallbacks=1), the same request after the limit on 2048 kB |
| streams: the 480 MiB region from one malloc | whole region at 2048 kB (`2m-alloc-verified`), RESULT streams3 PASS |
| PolyBench pairs | arrays identical in all 24 launches; every `.huge` launch has 2 blocks, both at 2048 kB |

Streams, ticks per line-iteration per thread, median of three reps (same run, rotated):

| Regime, streams, tpc | 4k | 2m (hand-mapped, S15-11 way) | 2m-alloc (runtime) | alloc / 2m |
| --- | --- | --- | --- | --- |
| mem 29 tpc4 (acceptance) | 10537 | 5530 | 5584 | **1.010** |
| l2 29 tpc4 (acceptance) | 6618 | 5556 | 5549 | **0.999** |
| mem 29 tpc1 / tpc2 | 2285 / 5160 | 1106 / 1906 | 1079 / 1898 | 0.975 / 0.996 |
| l2 29 tpc2 | 1720 | 1001 | 1037 | 1.036 |
| l2 29 tpc1 | 975 | 906 | 1120 | 1.236, noisy: reps 886/1120/1333 against 886/906/1222 |
| mem 8 tpc1 / tpc2 / tpc4 (controls) | 203 / 555 / 1550 | 361 / 518 / 1628 | 294 / 527 / 1643 | 0.81 / 1.02 / 1.01 |

Acceptance met: both 29-stream/tpc4 cells are within 1% of the hand-mapped rate (limit 10%). S15-11's
hand-mapped rates were 5599 (mem) and 5527 (l2). The l2/29/tpc1 cell varies by 38% between reps on both 2 MiB
sources and is equal in rep 0 (886 against 886), so it is not shown to be a placement effect. One block keeps every
thread's slot at the same offset, so the stagger is not tested by streams; the 8-stream controls are recorded only.

PolyBench, six alternating pairs each, launch to exit (`.base` without the option, `.huge` with it):

| Unit | base median (range) | huge median (range) | base / huge | S15-11 model |
| --- | --- | --- | --- | --- |
| PB-cholesky | 11.14 s (10.36-12.08) | 10.39 s (10.35-10.50) | **1.072** | 1.19 |
| PB-ludcmp | 17.65 s (16.75-18.23) | 16.10 s (16.04-16.26) | **1.096** | 1.15 |

Both gain, but less than the model, and the `.huge` runs are much steadier (spread 1-1.5% against 9-17%). Most of
both runs is setup (S15-11: init is 96% of cholesky). These are labelled runtime/OpenMP panel rows, never part of
the serial median. WRF pairs wait for S15-02. The pool job (a request larger than the free pool) was skipped by
the lead: the kernel would take free card memory page by page before refusing.
