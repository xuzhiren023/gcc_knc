# S15-11: 2 MiB pages for data on the card (TLB reach)

Status 2026-11-18: probe staged (`.work/_shared/S15-11/README.md`, sources `tools/s15_11/`) and run once by the lead
(card 2026-11-18 about 20:39-20:41 EST, exit 0, outputs `.work/_state/s15-11-card/{facts,column,streams}.out`).
One launch per job, three rotations inside each; whole-program gains below are predictions, not unit measurements.

## Card facts under MPSS 3.8.6 (facts job)

- Kernel 2.6.38.8+mpss3.8.6. The boot line carries `huge_page=1`, and the kernel starts with a **reserved hugetlb
  pool: nr_hugepages 1024 (2 GiB), all free, nr_overcommit_hugepages 7757**. `MAP_HUGETLB` works for an ordinary
  user with no root change (F6 and both timed jobs: KernelPageSize 2048 kB over the whole region).
- **THP gives nothing**, although `enabled` is `[always]`: AnonHugePages 0 for a 64 MiB malloc (F1), PolyBench's
  posix_memalign(4096) 2 MiB matrix (F2), a plain mmap (F3), a 2 MiB-aligned mmap (F4), aligned plus MADV_HUGEPAGE
  (F5, madvise returns 0) and a 64 MiB static .bss array (F7), and still 0 after 12 s (no khugepaged collapse).
  Static arrays (STREAM, NPB) and malloc'd arrays all stay on 4 KiB pages; only an explicit MAP_HUGETLB (or a
  hugetlbfs file) gets 2 MiB pages.
- Side observation: without MADV_NOHUGEPAGE, touching 64 MiB took 543 minor faults (32 for the aligned region) yet
  KernelPageSize stays 4 kB, so the MPSS fault path maps many small pages per fault; with MADV_NOHUGEPAGE it is one
  fault per 4 KiB page. Not a TLB effect; noted only so fault counts are not misread as page size.
- The PROT_NONE guards did not keep F1/F3 in separate VMAs (vma_kb 133 MB after 12 s), so the per-VMA numbers of
  F1/F3 cover both blocks; all are 0, so this changes nothing.

## Model and measurement

Inputs: first-level dTLB 64 entries for 4 KiB pages per core, shared by siblings (knc-machine.yaml
`small_page_dtlb_entries`, R, C4/S8-12); C4 miss cost 28.7 ticks at 1 thread (31.76 - 3.02), 7.6-9.6 ticks per
load per thread at 4 threads; 8 entries for 2 MiB pages (ticket, from R01 pp.22-23, not re-read here:
`.work/_shared/knc-refs` is not on the Z840). TSC 1.232 GHz. M5 scores every unit serial (ADR-0016).

### Column walk (PolyBench cholesky/ludcmp matrix build, serial)

`b[r][s] += a[r][t]*a[s][t]`, N=512, row pitch 4 KiB, so every iteration reads a new page (512 rows > 64 entries).
GCC-KNC -O2 code (counted in the probe's assembly): x87, unrolled by 8, vprefetch0/1 for the next eight rows issued
at the top of each group (`pf`); `nopf` is the same loop with -fno-prefetch-loop-arrays.

| Term | Formula | Inputs | Source | Value (ticks/iter) |
| --- | --- | --- | --- | --- |
| Translation, 4 KiB | walks/iter x miss cost | 1 new page per iteration, 28.7 | C4 S8-12 [R]; counted | 28.7 |
| Translation, 2 MiB | same | a and b one 2 MiB page each, 2 of 8 entries | R01 via ticket [V, not re-read] | 0 |
| Memory, pf | latency / MLP | 357 (memory_load_latency_idle, 1 thr [R]) / 8 rows in flight | machine file; counted | 45 |
| Memory, nopf | latency | one dependent-free miss at a time, no prefetch | machine file | 357 |
| L2 reuse | - | the column is 512 lines on 16 L2 sets x 8 ways = 128: misses at either page size | R01 geometry; inference | in memory |
| x87 issue | fld, fmul, fadd, fstp, address, prefetches | about 8 instructions | counted | 10-20 |

| Quantity | pf | nopf |
| --- | --- | --- |
| T_pred 4 KiB | 84-94 | 396 |
| T_meas 4 KiB (min of 3, spread 0.3%) | 111.5 | 396.1 |
| T_pred 2 MiB | 83 (T_meas - 28.7) | 367 |
| T_meas 2 MiB (spread 0.2%) | 93.3 | 369.1 |
| Saving per access, predicted / measured | 28.7 / **18.2** | 28.7 / **27.0** |
| Ratio 4 KiB / 2 MiB | **1.195** | 1.073 |
| T_lb 2 MiB / T_meas | 45 / 93.3 = 0.48 (memory over 8-deep MLP) | 357 / 369 = 0.97 |

Diagnosis. Without prefetch the walk adds its full C4 cost to a memory-latency-bound iteration (prediction exact
within 1%). With the compiler's prefetches about a third of the walk (10.5 ticks) hides behind the outstanding
misses; the other 18.2 ticks remain, 16% of the iteration. The probe's 4 KiB rate (111.5) is 11% above the units'
measured init rate (100; S11-15 knc b2ce6a9eebf vs gcc-knc-16.2.0 now), so ratios, not absolute ticks, carry over.

Whole-program prediction from the measured ratio (not measured on the units): PB-cholesky (init p=0.964)
1/(0.036+0.964/1.195) = **1.19x**; PB-ludcmp (init p=0.607 at 1.195, column reductions p=0.378 at 189 ticks per
access minus 18.2 x 0.97 = 1.10) = **1.15x**. Other development units, serial (sizes from tools/corpus.py, times
from m4-baseline.md): PB-gemm < 1%, PB-atax < 0.5%, PB-jacobi-2d and PB-heat-3d < 1%, NPB-CG and HPCG < 1%, NPB-EP
0; STREAM up to 4.9% and NPB-IS up to 16% (static arrays: only reachable if the runtime also maps .bss on huge
pages, which nothing proposed here does); zlib, SQLite, Q1/Q2, Q4, Q6, MilkyWay and WRF unknown without a profile.

### Many-stream kernel (streams job, every granted core, median of three reps)

29 streams = 28 read + 1 write per thread; regime `l2` 2 KiB per stream (no prefetch), `mem` 64 KiB per stream
(vprefetch0 8 lines, vprefetch1 32 lines). Ticks per line-iteration per thread, 4 KiB / 2 MiB:

| Regime, streams | 1 thread/core | 2 threads/core | 4 threads/core |
| --- | --- | --- | --- |
| mem, 29 | 1988 / 1112 = **1.78** | 4340 / 1945 = **2.23** | 9403 / 5599 = **1.68** |
| l2, 29 | 953 / 886 = 1.08 (4 KiB max 2.2k) | 1716 / 978 = **1.75** (4 KiB max 7.0k) | 6910 / 5527 = **1.25** |
| l2, 8 (control) | 87 / 87 = 1.00 | 157 / 157 = 1.00 | 476 / 323 = **1.47** |
| mem, 8 (control) | 174 / 346 = **0.50** | 537 / 519 = 1.03 | 1452 / 1622 = **0.89** |

Against the model: the l2 prediction (1.00 / 1.00-1.10 / 1.1-1.4) is met at 1 and 4 threads and far exceeded at 2;
the mem prediction (1.00-1.08) is wrong by a factor of up to two, and the 8-stream control is not neutral. Model
updates, each an inference to confirm, not a measured mechanism:

- **Prefetches lose most of their effect on small pages when many streams run.** mem/29 at one thread is 1.78x with
  only about 29-58 live pages (current page plus the 32-line target). The vprefetch1 target sits in the next page
  half the time; a prefetch that needs a walk is either dropped or late, and the L2 hardware prefetcher stops at
  every 4 KiB boundary (knc-machine.yaml `l2_hardware_prefetch_streams` note). The README rule (mem 29/tpc4 > 1.15
  means prefetches lose their effect) is met at every thread count.
- **The dTLB is set-associative, so the reach is smaller than 64 for regular layouts.** The l2 streams sit 8 KiB
  apart, so their pages start on even virtual page numbers; if the 64 entries are 4-way (16 sets, consistent with
  R01 as cited, not re-read) only half the sets serve the stream starts, and 58 pages at 2 threads overflow them:
  ratio 1.75 and 4 KiB max tails 6-7x the median. Power-of-two array pitches, common in real code, do the same.
- **l2/8 at 4 threads (1.47)** has only 32 small pages per core; the 2 KiB+offset streams span two pages each
  (64 pages per core) with the same even-page placement, so it overflows like l2/29 at 2 threads.
- **mem/8 at 1 thread is faster on 4 KiB pages (0.50), and mem/8 at 4 threads slightly (0.89), because 2 MiB pages
  fix the L2 colouring.** Eight 64 KiB streams per thread are 512 KiB, exactly the L2 (64 KiB per way, 8 ways). The
  physically indexed L2 takes set bits 12-15 from the physical page. On 4 KiB pages those bits are random, so part
  of the 512 KiB stays resident across sweeps (174 ticks, 157-165 GB/s aggregate, above the card's 163.7 GB/s
  triad: not a memory rate). On a 2 MiB page the physical bits equal the virtual ones, every set gets exactly its
  eight stream lines plus the pointer table, stack and code, and LRU then misses on every line (346 ticks, about
  the memory rate). At 2 threads/core (1 MiB per core) both page sizes stream from memory and agree (1.03). The
  4-thread 0.89 is the same alignment effect at the memory side: all 240 slots start on 2 MiB boundaries with
  identical stream offsets, so every thread presses the same GDDR channel/bank pattern at once (inference;
  KNC's channel interleave is not in the machine file).
  Consequence for any allocator: 2 MiB-aligned blocks that all start at offset 0 alias in L2 and in memory
  channels; the follow-up must stagger each block's start inside its huge page.

Model utilization at 4 KiB, mem/29: translation plus lost prefetch = 1 - 1112/1988 = 44% of the time at one
thread, 55% at two; that is the dominant removable term in many-stream loops, not a 5-10% tail.

## Decision

Lead's rulings (2026-11-18, under the owner's overnight preapproval, flagged to the owner):

1. 2 MiB pages need no card change: the boot line reserves a 1024-page pool and leaves 7757 overcommit pages;
   condition 2 of the go rule is met through **MAP_HUGETLB**, not THP (THP promotes nothing on this kernel).
2. The PolyBench cholesky/ludcmp result (1.195x on the matrix build, predicted 1.19x and 1.15x whole-program) is
   initialisation code; as on S15-10 it cannot carry the serial-score go on its own.
3. A GCC-KNC runtime allocation policy counts on a **labelled runtime/OpenMP panel** (as ADR-0015's labelled panels),
   not on the primary serial code-generation score.

Go rule, rewritten on that basis: **go** for a runtime path that places large allocations in MAP_HUGETLB pages,
because (a) the pool exists without root, (b) the many-stream kernel gains 1.25-2.23x at every thread count with
29 streams (from memory and in L2), (c) the column walk gains 1.195x (pf) and 1.073x (nopf) serially, and (d) the
only losses (0.50x, 0.89x) are layout aliasing that the allocator can avoid by staggering block starts. Its result
is reported on the labelled runtime/OpenMP panel (WRF, OpenMP side tracks, PolyBench as a secondary row), never in
the serial code-generation median. No-go for THP-based paths (madvise, M_MMAP_THRESHOLD with THP) on this kernel.

## Follow-up ticket text

> **Large allocations on 2 MiB pages (MAP_HUGETLB) in the GCC-KNC runtime (S15-11 follow-up; code, depth standard,
> new_test_files 2).** S15-11 found that MPSS 3.8.6 boots with a hugetlb pool (`huge_page=1`: nr_hugepages 1024 =
> 2 GiB reserved, nr_overcommit_hugepages 7757; ordinary users can MAP_HUGETLB) while THP backs nothing. On 2 MiB
> pages a 29-stream kernel ran 1.25-2.23x faster at 1/2/4 threads per core and the PolyBench matrix-build column
> walk 1.195x (docs/research/s15-11-huge-pages.md).
> **Do.** Add an opt-in runtime path, enabled by one link-time option under `-march=knc` (name it; e.g.
> `-mknc-huge-alloc`, adding a small runtime object) and by an environment switch in libgomp for OpenMP programs, so
> one implementation serves both. Requests of 2 MiB and more from malloc, calloc, realloc, posix_memalign,
> aligned_alloc and memalign (so gfortran ALLOCATE and C++ new follow) are served from MAP_HUGETLB mappings rounded up
> to whole 2 MiB pages; free/realloc recognise their own blocks (header or address table) and munmap them; everything
> smaller, and any MAP_HUGETLB failure (ENOMEM when the reserved pool and overcommit are used up, EINVAL or no pool on
> another image), falls back to glibc silently and is counted, never an error. Stagger each block's start inside
> its first huge page by a different multiple of 4 KiB plus 64 B (e.g. block n at (n mod 16) x 4 KiB + (n x 17 mod 64)
> x 64 B), so blocks do not alias in L2 sets or memory channels (S15-11's 0.50x/0.89x controls). Document in the
> option's help and docs: the pool is boot-time (`huge_page=1`, 1024 reserved pages, 7757 overcommit on this card);
> reserved pages are shared by every process and project on the card (knc-boinc, PhiWeather); overcommit pages come
> from free memory at fault time and can fail under pressure (then the fallback applies); each large block wastes
> up to 2 MiB plus the stagger; hugetlb pages are not swappable and count against the pool, not RSS.
> **Acceptance.** Host tests: rounding, stagger, alignment of the returned pointer for every entry point,
> free/realloc across small and large and across the two allocators, fallback when mmap fails (injected), thread
> safety under concurrent allocation. Card: smaps shows KernelPageSize 2048 for every block >= 2 MiB of the
> S15-11 streams kernel built with the option and of PB-cholesky/PB-ludcmp; fallback exercised with a pool
> request larger than the free pool; all programs pass their checks; streams 29/tpc4 within 10% of S15-11's
> hand-mapped 2 MiB rate. Report (labelled runtime/OpenMP panel, ADR-0015 pairs): PB-cholesky, PB-ludcmp, and WRF
> once its unit runs (S15-02), with and without the option. Model: S15-11 note; do not tune the threshold or the
> stagger on one program.

## Proposed knc-machine.yaml rows (lead-owned)

```yaml
huge_page_dtlb_entries:
  value: 8
  unit: pages per first-level data TLB (2 MiB)
  scope: core
  models: *models
  evidence: V   # once R01 pp.22-23 is re-read; until then E (ticket citation)
  source: "R01 pp.22-23 (as cited by S15-11 ticket); not re-read 2026-11-18"
small_page_dtlb_miss_cost:
  value: {threads_1: 28.7, threads_4: [7.6, 9.6]}
  unit: TSC ticks per load per thread (PTE lines cached)
  scope: core
  models: ["7120"]
  evidence: R
  source: "knc-characterization.md C4 S8-12 table, 2026-11-08; S15-11 column nopf saving 27.0"
small_page_column_walk_saving:
  value: {pf: 18.2, nopf: 27.0}
  unit: TSC ticks per strided access saved by 2 MiB pages (serial, 4 KiB row pitch)
  models: ["7120"]
  evidence: R
  source: "S15-11 column, 2026-11-18, gcc-knc-16.2.0 -O2, min of 3 (spread <= 0.3%)"
  note: One launch. pf hides about a third of the walk behind outstanding prefetches.
hugetlb_pool_mpss386:
  value: {reserved_pages: 1024, overcommit_pages: 7757, page_kib: 2048}
  unit: pages at boot
  evidence: R
  source: "S15-11 facts, 2026-11-18, cmdline huge_page=1"
  note: THP [always] backs nothing on 2.6.38.8+mpss3.8.6 (AnonHugePages 0 for malloc, aligned+madvise, .bss).
```
