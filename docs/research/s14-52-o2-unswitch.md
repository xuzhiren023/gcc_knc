# Loop unswitching for KNC automatic parallelization at -O2

S14-52 uses the existing GCC loop-unswitching pass before parloops. On KNC, speed-optimized `-O2` enables the pass when automatic parallelization requests more than one worker. This includes the bare `-ftree-parallelize-loops` option. An explicit `-fno-unswitch-loops` takes precedence. The pass keeps GCC's existing duplication budget (`max-unswitch-insns`, default 50).

## Paired compilation

Both arms used the private C, C++ and Fortran compilers built from GCC `4c755c37576` plus the S14-52 change. The S16-126 recipes used the installed 16.2.0-5 driver and header layout, with `-B` pointing to the private compiler passes. Both arms used `-O2 -march=knc -ftree-parallelize-loops=60 -fopt-info-loop-optimized`. Only the control added `-fno-unswitch-loops`. The driver put `-O2` last on parallel compilations so upstream makefiles could not raise the level.

The reach counter deduplicates each source path, line and column within a program. Moving a fork from an inner loop to its outer loop can contribute both a gain and a loss. A build failure in either arm excludes the pair from all totals. [S16-126 corpus and build recipes](devcorpus-build-report.md)

The text-size comparison uses one matching product per successful pair. The selection prefers a linked K1OM executable or shared library, then a target archive, then a target object. It selects the largest eligible file in that class in the first arm and sums `.text` and `.text.*` for the same path in both arms. Compile time is summed user and system CPU seconds reported by GCC `-time` for cc1, cc1plus and f951 in the parallel compilations. Each program was built once per arm, alternating which arm ran first. Host load and timing resolution affect the single-pair measurements.

| Stratum | Built / attempted | Source sites off → on | Gained | Lost | Text bytes off → on | Compiler CPU seconds off → on |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| N | 13/13 | 1,622 → 1,642 | 61 | 41 | 7,892,984 → 8,204,984 | 2,950.91 → 2,778.21 |
| S | 10/10 | 3,545 → 3,625 | 187 | 107 | 26,872,358 → 28,443,105 | 4,634.35 → 4,756.99 |
| H | 9/11 | 625 → 629 | 29 | 25 | 6,273,148 → 6,362,556 | 1,217.84 → 1,227.70 |
| C | 8/8 | 981 → 985 | 34 | 30 | 22,204,384 → 22,379,440 | 14,920.81 → 14,891.39 |
| G | 7/8 | 2,927 → 2,954 | 178 | 151 | 23,961,676 → 28,256,088 | 1,845.73 → 1,893.26 |
| B | 10/10 | 100 → 104 | 5 | 1 | 3,423,934 → 3,473,496 | 1,641.90 → 1,520.49 |
| **Total** | **57/60** | **9,800 → 9,939** | **494** | **355** | **90,628,484 → 97,119,669** | **27,211.54 → 27,068.04** |

The net gain was 139 sites (+1.42%). Of 57 comparable programs, 22 had more sites, eight had fewer, and 27 had equal counts. MFEM gained 105 sites and lost 41. Corpus application timing is pending.

Text grew 7.16% in aggregate and 1.23% at the program median. Libxc gained one site and grew by 4,067,712 bytes (+36.15%). Genann had the largest relative growth (+60.42%). Summed compiler CPU time fell 0.53%, with a median per-program increase of 0.80%.

Both arms failed for dav1d (Meson unavailable), llama.cpp (target headers lack `PR_SET_PTRACER`) and Halide (the recipe requires host LLVM and a frozen generated workload). The final counts include c-ray with its private utility headers searched after system headers, and SoX with its bundled GSM and LPC10 libraries built before the CLI. Both arms used the same recipe corrections.

Per-program counts, products and costs are in `.work/_shared/S14-52/reach/summary.tsv`. The adjacent `<ID>.sites` files give changed source locations, and each arm has a compressed build log.

## Code generation and native validation

The logging-flag T1 went from a missing fork to a `GOMP_parallel` call on the quiet path. In audit N23 the flattened scale loop (`n1_d_flat.c:4`) reached the outer row loop with unswitching. The control reached its inner loop. The original C5 matrix-wrapper source (`c15_matrix.cc`) had the same parallelization sites in both arms, including no outer-loop fork in `c15c`. Arm C, ordinary `-O2` without autopar, produced byte-identical objects for the logging probe with unswitching left at its default and explicitly disabled.

The staged card driver compares each array element and the order and count of reporting calls for 8 and 16,777,216 elements, with logging both off and on. It checks for exactly one fork in the large quiet candidate and zero in the other cases. Arm-F timing follows S16-143.
