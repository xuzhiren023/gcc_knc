# Phantom Sedov, x87 precision and automatic parallelization

On KNC GCC 16.2.0 at `bd2f2d7d6f9`, changing how the serial lattice initializer rounds its coordinates accounts for the entire observed serial/par60 difference in `sedov01.ev`. Replacing only `set_unifdis.o` in the serial setup reproduced all eight par60 input arrays. The unchanged serial solver then reproduced every printed par60 field. The evidence supports closing the suspected automatic-parallelization correctness defect.

## Where the results first diverge

The vetted S3 recipe uses `-O2 -march=knc`, double-precision default real, and `OPENMP=no`. The parallel arm adds `-ftree-parallelize-loops=60`. Both native arms repeated exactly. Eleven of 76 printed values differed across arms. At time zero only `xcom` differed. At the next three times `totmom`, `xcom` and `ycom` differed, as did `angtot` at the first nonzero time.

The close-packed lattice has 10,560 particles. In `src/setup/set_unifdis.f90:453`, Phantom assigns `xmin + 0.5*delx` to `xstart`. It adds a layer offset where required and uses the result at line 476 to calculate the particle's x coordinate. Both builds execute that loop serially. The serial build retains the intermediate in an x87 register. The par60 build moves the calculation outside the loop and stores the intermediate to binary64 with `fstpl` before reuse.

Particle 3 was the first x difference. Its binary64 representation was `bfd8cccccccccccd` in serial and `bfd8cccccccccccc` in par60. Computing the two rounding sequences in particle order predicted these bits, the count of 4,752 differing x coordinates and the printed initial `xcom` values of 3.6421486318e-17 and 4.4004622238e-17. Native comparison also found 5,760 differing y coordinates, 1,760 z coordinates and 622 internal energies. All velocity components and smoothing lengths matched.

In `src/main/energies.f90:297–299`, Phantom accumulates three mass-weighted velocity components. Line 706 computes their norm. Both KNC objects emit the same scalar multiply/add sequence for the accumulation, with no OpenMP worker in the module. On x86 GNU Fortran 14.4.0, a separate control enabled the application's explicit OpenMP reduction only in `energies.o`. With the same setup dump, the first nonzero `totmom` changed from 1.4533866663e-19 to 1.2882449403e-17 with four threads requested. That reference illustrates how sensitive the diagnostic is to evaluation order. The KNC single-object substitution identifies the lattice as the cause in S3.

Native evidence is in `.work/_shared/S16-213/head-card.log` and `lattice-card.log` in the same directory.

## C assignment semantics and Fortran

GCC's Fortran front end selects `EXCESS_PRECISION_FAST` and rejects `-fexcess-precision=standard` (`gcc/fortran/options.cc:290–295`). In C, standard excess precision rounds at assignments and casts to the semantic type. An expression can still use wider intermediates between those boundaries (GCC manual, “Optimize Options”, `-fexcess-precision`).

A reduced C calculation uses the same x-origin assignment, optional half-spacing offset and final coordinate expression. In the KNC disassembly, C with `-fexcess-precision=standard` stores and reloads the double at the x-origin assignment and again after the optional assignment. Explicit fast excess precision keeps the origin in a register. On the card, fast and standard differed in 26 of the 40 column/offset combinations at default startup precision. For particle 3 they produced `bfd8cccccccccccd` and `bfd8cccccccccccc`, respectively. At 53-bit startup precision both produced the latter value, and all 40 combinations matched. Serial and par60 agreed within each C mode.

## Testing 53-bit startup precision

GCC's `-mpc64` selects `crtprec64.o` at the final link. Its constructor sets the x87 precision-control field to 53 significand bits. This changes the arithmetic environment of code called by the executable, including libraries that use extended precision. Assignment rounding in a C translation unit and startup precision control have different scopes (GCC manual, “x86 Options”, `-mpc64`; `libgcc/config/i386/crtprec.c`).

The driver at `bd2f2d7d6f9` requested the object, but the KNC installation lacked it. For this experiment the same compiler built GCC's own `crtprec.c` with `-D__PREC=64`. A ticket-local `-B` directory supplied it to the driver's existing spec alongside the baseline vector-math archive.

With `-mpc64` on both setup and solver, **all eight setup arrays and all 76 printed event fields matched byte-for-byte between arms**. Each arm also repeated exactly. Both precision-controlled records differed from their respective plain builds. The native C probe read precision-control field 2 (53 bits) with `-mpc64` and field 3 (64 bits) by default.

| Mean elapsed time, setup plus solve | Plain | With `-mpc64` | Change |
|---|---:|---:|---:|
| Serial | 34.395 s | 34.250 s | −0.42% |
| Par60 | 34.135 s | 34.180 s | +0.13% |

The two passes used the same card allocation and CPU placement in opposite run orders. The measured changes were below half a percent in both arms. Per-run timings, record comparisons and C probe results are in `.work/_shared/S16-213/precision-card.log`.

## Owner decision, 2026-12-03

Ship GCC's three precision startup objects in KNC libgcc and keep `-mpc64` opt-in at final link. Plain builds and `-mphinix` retain full x87 significand precision for `long double`. Applications can select 53-bit arithmetic to eliminate spill-dependent differences like Phantom's. Explicit OpenMP reductions can still combine terms in a different order. The executable-wide precision change also applies to library routines that rely on extended intermediates.

## S16-233 Moldy and MODFLOW follow-up

Moldy (N1) and MODFLOW (N4 and N4-long) are class E. The molecular dynamics simulation and iterative solver amplify x87 rounding differences within the exact-semantics contract. The S16-214 serial and par60 binaries were built with `-O2` and no fast-math at `bd2f2d7d6f9`. With the same inputs and runtime libraries, the original executables differed at default precision and matched byte for byte with the `crtprec64` constructor preloaded. This kept the original linked vector-math routines, which differed from the available archive. Relinking the same workload objects with `-mpc64` also yielded byte-identical serial and par60 captures. [ADR-0021 correction](../adr/0021-phinix-intelligent-accelerator-mode.md)

| Capture | Original at default precision | At 53-bit x87 precision (preload and relink) |
| --- | --- | --- |
| N1 `thermo.txt` | First value differed by 951 ULP. One 60-worker region ran. | Byte match in both comparisons (32,948 bytes each). |
| N4 `heads.bin` | 46,414 of 60,000 values differed, up to 117,524,148 ULP. Zero multithreaded regions ran. | Byte match in both comparisons (480,000 bytes each). |
| N4-long `heads.bin` | 1,013,972 of 2,400,000 values differed, up to 46,035,799 ULP. Zero multithreaded regions ran. | Byte match in both comparisons (19,200,000 bytes each). |

Default-precision evidence is in `.work/_shared/S16-214/card-logs/diff-evidence.log` and `.work/_shared/S16-214/card-logs/field-only.log`. The controlled native run exited 0 and is recorded in `.work/_shared/S16-233/precision-card.log`.
