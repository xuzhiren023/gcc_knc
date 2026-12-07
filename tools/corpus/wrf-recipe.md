# WRF 4.8.0 dm+sm for the M5 corpus (S15-02) - state and plan

Source: `.work/_shared/wrf-trial/WRF`, a clone of upstream v4.8.0 (HEAD 06d4240ae989), made with
`core.autocrlf=false`; submodules phys/{noahmp,physics_mmm,fire_behavior,MYNN-EDMF,MYNN-SFC,GFL,TEMPO} cloned
offline from PhiWeather's module stores at their lock commits (hpc-workflows, CI only, not needed). Windows cannot
create symlinks: 13 tracked symlinks (run/CAMtr_volume_mixing_ratio, test/em_fire, var/...) and
phys/noahmp/drivers/erf data links are stubs; none is used by em_real with this namelist.

Case: `tools/corpus/wrf-namelist.input` (provisional; derived from PhiWeather bt-20240106-MIA-HN12RLH-01,
RLH auxinput14, auxhist2, iofields file and Thompson table switches removed; replaces the lost S1126-04 pin).
Static tables are copied from `WRF/run/` by `corpus_wrf.prepare_case`.

Libraries (built, see below): per compiler, `wrf-trial/install-donor` and `install-knc`, same versions and options:
MPICH 3.4.3 (source copied from PhiWeather's experiments/mpich-nemesis-mmap, `measured-cross.env` for the k1om
cross answers), netCDF-C 4.9.2 `--disable-netcdf-4`, netCDF-Fortran 4.6.1. netCDF sources are NOT on this host.
WRF env: `NETCDF=<install> NETCDF_classic=1`, no NETCDF4/PNETCDF/WRF_CHEM; dm+sm, links
`-fopenmp -B<lib64> -L<lib64>` against `.work/_shared/donor-libgomp/lib64` for GCC 5.1.1.

MPICH (S15-02, started 2026-11-18): `tools/corpus/wrf-build-mpich.sh donor|knc` from the project Cygwin
(`MSYS_NO_PATHCONV=1 toolchain/cygwin/bin/bash.exe <script> <arm> /cygdrive/c/.../.work/_shared 6`). Configure:
`--build=x86_64-pc-cygwin --host=x86_64-linux-gnu --disable-shared --enable-static --disable-cxx
--enable-fortran=all --with-device=ch3:nemesis:tcp --with-pm=gforker --with-shared-memory=mmap
--with-cross=wrf-trial/src/measured-cross.env`; CFLAGS/FCFLAGS `-O2` (donor) or `-O2 -march=knc` (GCC-KNC);
LDFLAGS `-static-libgcc -static-libgfortran -Wl,--strip-debug`; donor binutils ar/ranlib for both. Build trees and
logs: `.work/_state/s15-02/build-mpich-<arm>`.

Thompson tables: the timed arms use `force_read_thompson=.true.`. `prepare_case` also writes
`namelist.thompson-tables` (write on, read off); the lead runs it once on the card with the GCC 5.1.1 control and
pins the files it writes (job `thompson-tables` in wrf-reference-jobs.json).

netCDF: `tools/corpus/wrf-build-netcdf.sh donor|knc` (classic: `--disable-netcdf-4 --disable-dap --disable-byterange
--disable-nczarr --disable-plugins --disable-utilities`, static, same options both arms; netCDF-Fortran
`--disable-fortran-type-check`). Sources fetched 2026-11-18 into `wrf-trial/src`: GitHub tag tarballs
Unidata/netcdf-c v4.9.2 and Unidata/netcdf-fortran v4.6.1. GCC-KNC arm adds `-fallow-argument-mismatch` to the
Fortran flags (MPICH configure and netCDF-Fortran require it with GCC 16; GCC 5.1.1 rejects the option).

Sources fetched 2026-11-18 (owner approval): `.work/_shared/genset/src` (raytracing.github.io tag v4.0.2, Burkardt
md.cpp dated 27 Dec 2014 from people.math.sc.edu, Reference-LAPACK v3.12.0 BLAS dgemm/lsame/xerbla, smallpt.txt
from kevinbeason.com/smallpt, re2c-3.1.tar.xz GitHub release) and `.work/_shared/corpus` (NPB3.4.2 from nas.nasa.gov,
polybench-c-4.2.1-beta from SourceForge, hpcg-3.1 from hpcg-benchmark.org, stream.c 5.10 from cs.virginia.edu,
zlib 1.3.1 GitHub release, bzip2 1.0.8 from sourceware.org, sqlite-amalgamation-3460100 from sqlite.org/2024).
Q1-Q6 and MilkyWay restaged into `.work/_shared/S14-56` (host oracles frozen, ten serial builds, launcher, correctness-jobs.json).

netCDF-C 4.9.2 patch (classic-only build, S15-02): libdispatch/dinstance.c lacks a forward declaration of
`dump_datar` when USE_NETCDF4 is off; one line added after the `#endif` of the forward block
(`#ifndef USE_NETCDF4 static int dump_datar(int, nc_type, Position*, NCbytes*); #endif`). Same source for both arms.

netCDF-Fortran 4.6.1 (classic-only C library, S15-02): the Fortran sources hide constants (NC_ENOPAR, quantize, ...)
behind `USE_NETCDF4`, so it is built with `make FCFLAGS=... -DUSE_NETCDF4`; the netCDF-4 wrappers stay unused (static
archive, WRF uses the classic F77 interface). netCDF-C 4.9.2 classic: libnetcdf.a also gets the objects of
`libsrc4/*.c` (libdispatch calls NC_getglobalstate etc.). Same sources for both arms.

## WRF dm+sm build (S15-02, 2026-11-18)

Entry point: `corpus_wrf.build_wrf` runs `tools/corpus/wrf-build.sh donor|knc <shared> <jobs>` in the project Cygwin
(`MSYS_NO_PATHCONV=1 toolchain/cygwin/bin/bash.exe tools/corpus/wrf-build.sh <arm> /cygdrive/c/.../.work/_shared 6`).
`donor` = GCC 5.1.1 (`toolchain/cross/bin`), `knc` = GCC-KNC (`gcc-knc-16.2.0/bin`); both put `toolchain/cross/bin`
(binutils) after the compiler on PATH. Each arm builds its own copy of the pristine tree (`tar --exclude=.git`) in
`wrf-trial/build-donor` and `wrf-trial/build-knc`; never two compiles in one tree. Log: `<tree>/compile.log`
(configure: `configure.out`).

Build-system changes to the copy only (`tools/corpus/wrf-patch-tree.py`; the S12-35 ones, no model source): `configure`
no longer runs a target Fortran program for the gfortran version (it uses `$SFC -dumpversion`, so GCC 16 gets
`-fallow-argument-mismatch -fallow-invalid-boz` in FCCOMPAT and GCC 5.1.1 gets none) and no longer probes rpc/types.h;
`phys/Makefile` checks the seven physics directories instead of `git submodule update` and gets `.NOTPARALLEL`.

Configure: environment `NETCDF=<wrf-trial/install-ARM> NETCDF_classic=1
NETCDF_LDFLAGS="-L$NETCDF/lib -lnetcdff -lnetcdf -lm -ldl"`, with NETCDF4/PNETCDF/HDF5/PHDF5/ADIOS2/WRF_CHEM/WRF_KPP/WRF_HYDRO
unset; `printf '1
1
' | ./configure -os Linux -mach k1om` (option 1 = dm+sm, nesting 1 = basic). The new arch entry
`tools/corpus/wrf-arch.entry` ("Linux k1om, GCC k1om cross dm+sm") is inserted before the first stock `#ARCH` stanza
(the configure reader appends the postamble when it meets the next `#ARCH`). Options, identical for both arms:
`FCOPTIM = -O2 -march=knc -ftree-vectorize -funroll-loops` (the stock GNU line plus -march), `FCNOOPT = -O0 -march=knc`,
`CFLAGS_LOCAL = -w -O3 -march=knc -DRPC_TYPES=1 -c`, `OMP = -fopenmp`, `DMPARALLEL = 1`,
`DM_FC/DM_CC = $(SFC)/$(SCC) -I<install-ARM>/include` (stock MPICH 3.4.3, no wrappers),
`LIB_LOCAL = <install-ARM>/lib/libmpifort.a <install-ARM>/lib/libmpi.a -lm -lpthread -lrt`,
`LDFLAGS_LOCAL = -march=knc -static-libgcc -static-libgfortran`. Only these differ: the compiler, `-fallow-*` (added by
configure for GCC > 9) and, for GCC 5.1.1, `-fopenmp -B<donor-libgomp/lib64> -L<donor-libgomp/lib64>` in the link
(static `libgomp.a`; GCC-KNC links its own shared libgomp, staged beside the binaries). Compile: `./compile -j 6 em_real`.

Run on the card (`corpus_wrf.run_job`, listed by `corpus_m5.py stage-wrf`): 8 MPI ranks x 15 OpenMP threads,
`./mpiexec -n 8 ./wrf.exe` (the gforker mpiexec of the same MPICH build), `OMP_NUM_THREADS=15`.
THM + 1 ULP: `corpus_wrf.perturb_theta` raises the input `T` (theta - 300) at every point of wrfinput_d01 and d02 so that
THM = T + 300 is exactly one float32 ULP higher (checked: all 217800 values of d02 differ by exactly one ULP). This
is our reading of "THM perturbed by 1 ULP"; the lead should confirm it. `corpus_wrf.py make-reference --plain DIR
--thm DIR` writes `references/WRF.txt` from the two finished runs.

Found at the first WRF compile (both arms): the installed MPICH `mpif.h` kept fixed-form `C` comment lines and WRF
`INCLUDE`s it from free-form source ("mpif.h:1:0: Error: Unclassifiable statement"). Fix, same for both arms: comment
lines `C` -> `!` in `install-ARM/include/mpif.h` (MPICH's own step; now the last line of `wrf-build-mpich.sh`).

### Build results (2026-11-18)

GCC-KNC arm: `build-knc/main/wrf.exe` (102 MB) and `real.exe` (73 MB) link; no stub symlink is needed (the only
`ln -s` steps of `compile` are the run/ and test/em_real data links, not used by the link). Build log
`.work/_shared/wrf-trial/build-knc/compile.log`; a full build is about 2 h, almost all in
`dyn_em/module_first_rk_step_part1.f90`: GCC-KNC at the stock `-O2 -ftree-vectorize -funroll-loops -march=knc` needed more than 50 min and
4.4 GB for that one file (same file: `-O1` 158 s, `-O2 -ftree-vectorize -fno-unroll-loops` 323 s, `-O2 -fno-tree-vectorize`
over 900 s with the machine loaded). A compile-time finding for the compiler lane, not a failure.
libnetcdf.a (both arms) needed one more stub object (`wrf-netcdf-stub.c`: NC_find_equal_type, see `wrf-build-netcdf.sh`).

GCC 5.1.1 arm: blocked, three stops in `build-donor/compile.log` (no WRF source changed):
1. `module_ra_cam`, `module_ra_goddard`, `module_mp_nssl_2mom`: "Error: unable to find a register to spill" at every
   -O1 and -O2 variant tried on module_ra_goddard (with and without -fopenmp, -ftree-vectorize, -funroll-loops, -mknc
   instead of -march=knc, -fno-ivopts); only -O0 compiles.
2. `phys/module_mp_tempo_driver.F`: `error stop '...' // filename // '...'` (F2018 non-constant stop code) is rejected
   by GCC 5.1.1 ("Parameter 'filename' ... does not reduce to a constant expression"); TEMPO is not used by this namelist.
3. `module_fr_fire_util.F` (fire_behavior): `use omp_lib`, and the donor's libgomp (`donor-libgomp`) has no `omp_lib.mod`.
Everything after those depends on them, so no `wrf.exe` is produced.

### GCC 5.1.1 control-arm patches (lead decision 2026-11-18; applied identically to both arms)

- Per-file `-O0 -march=knc` (FCNOOPT) for `phys/module_ra_cam`, `module_ra_goddard`, `module_mp_nssl_2mom`: appended to
  `arch/noopt_exceptions_f` by `wrf-patch-tree.py --late`. None runs in this case (RRTMG, Thompson). The GCC-KNC arm
  recompiles the three objects at -O0 too, so the flags match.
- `phys/TEMPO/src/module_mp_tempo_driver.F90`: the two `error stop` statements whose code is a concatenation with
  `filename` (Fortran 2018) now carry constant text (missing-table and wrong-table-size aborts; TEMPO is not selected).
- `omp_lib.mod`: no source patch. The GCC 5.1.1 `omp_lib.mod`, `omp_lib_kinds.mod`, `omp_lib.h` of the libgomp that
  `donor-libgomp` came from are copied (read-only) from PhiWeather `parallel-runtime-futex/lib/gcc/k1om-mpss-linux/finclude`
  to `wrf-trial/donor-omp-include` and added with `-I` to the GCC 5.1.1 arm's `DM_FC` only (GCC-KNC finds its own).
All pinned in `M5_SOURCES['WRF']['build']`.
