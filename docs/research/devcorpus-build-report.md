# Development corpus k1om build report

S16-126 used the pinned downloads in `.work/_shared/devcorpus/` and GCC-KNC `gcc-knc-16.2.0-5` for C, C++ and Fortran. The archive check matched 71 files against the supplied `SHA256SUMS`. Extraction went to `.work/_shared/S16-126/src/`. HPIPM's archive contained an absolute link under `experimental/andrea/notes/`. Extraction skipped that link and preserved the build inputs.

Both arms use `-O2 -march=knc -fopt-info-loop-optimized`. The second adds `-ftree-parallelize-loops=60`. Per-project logs and outputs are under `.work/_shared/S16-126/corpus/{serial,parallel}/<ID>/`. The build recipes in `tools/devcorpus/build.sh` record the switches and any edits applied to build copies. The SIMD column describes build selection. Runtime dispatch and output equivalence await card runs.

## Build results

Pair is serial/par60. `Y` means the selected executable or library target built. `N` means the build failed or lacked a prerequisite. `Unedited` is yes when both arms built with compiler options, configure switches or declared build inputs alone. A library target still needs the candidate workload driver where the upstream package supplies none.

| ID | Program | Pair | Unedited | Build options, SIMD path, dependencies or patch |
| --- | --- | --- | --- | --- |
| N1 | Moldy | Y/Y | Yes | `XDR=` and `-std=gnu17`. Pre-SIMD C path. |
| N2 | CSC 2D heat | Y/Y | Yes | Both serial C++ and Fortran examples. `SOLUTION=serial`, `STBI_NO_SIMD` for bundled PNG support. |
| N3 | MOPAC7 | Y/Y | No | GNU Make source enumeration and cross linker in legacy Makefile. Use `SECOND()` in `polar.f` and `writmo.f` and legacy Fortran flags. |
| N4 | MODFLOW-2005 | Y/Y | Yes | `F90` cross compiler, `-std=legacy`, `-fallow-argument-mismatch`. Scalar Fortran plus C GMG. |
| N5 | TheAlgorithms/C-Plus-Plus | Y/Y | Yes | `floyd_warshall` target with `USE_OPENMP=OFF`. OpenGL unavailable, outside this target. |
| N6 | Netpbm | Y/Y | Yes | `config.mk.in` template, `CC_FOR_BUILD=gcc` for host generators, static Netpbm and `WANT_SSE=N`. |
| N7 | FastGaussianBlur | Y/Y | Yes | `STBI_NO_SIMD`, C++17, serial build. No OpenMP. |
| N8 | c-ray | Y/Y | No | SDL2 and stb_image SIMD off. Compiler flags supply legacy libc declarations. CMake patch links the generated revision source and labels it as an archive. Native pthread pool remains. |
| N9 | seq-align | N/N | No | Three supplied submodules and GNU C99. Both builds stop at missing `zlib.h` in `seq_file`. Scalar alignment path. |
| N10 | genann | Y/Y | Yes | `example4`; override default `-march=native`. Scalar C. |
| N11 | llama2.c | Y/Y | Yes | Standalone `run.c`, `-lm`; no OpenMP. |
| N12 | SoX | Y/Y | Yes | Link the `src/sox` and libsox targets with optional audio libraries and plugins disabled. The unrelated sample-test target failed on a missing `fabs` declaration. |
| N13 | minimp3 | Y/Y | Yes | Build decoder from `minimp3_test.c` with `MINIMP3_NO_SIMD`. Disables the SSE2-only assumption. |
| S1 | OpenLB | Y/Y | Yes | `cavity2d`, C++20, `CPU_SISD`, `PARALLEL_MODE=OFF`. Set compiler flags in the supplied `config.mk` to preserve appended platform defines. |
| S2 | BGK2D | Y/Y | No | `serial`, single precision. Extend the existing non-quad constants guard in `storage.F90` for k1om. |
| S3 | Phantom | Y/Y | Yes | `SYSTEM=gfortran`, `SETUP=sedov`, OpenMP disabled. |
| S4 | REBOUND | Y/Y | No | `selfgravity_disc`, `UNAME_M=k1om`, `SERVER=0`, `FFTW=0`. Disable the WHFast512 source guard to match omission of AVX-512 assembly. |
| S5 | ecRad | N/N | No | `OMPFLAG=-DNO_OPENMP`. Cross-built netCDF-C and netCDF-Fortran needed. `netcdf.mod` missing. |
| S6 | MFEM | Y/Y | Yes | GNU Make `serial`, METIS off, then `ex1` and `ex2`. Use `-rpath-link` for the sysroot's `librt` dependencies. Native CMake could not resolve the generated header path. |
| S7 | SUNDIALS | Y/Y | Yes | CVODE `cvDiurnal_kry` and ARKODE `ark_brusselator1D`, static libraries and serial vectors. |
| S8 | RichDEM | N/N | No | Required OpenMP detection needs the compiler's `libgomp` path. CLI includes `gdal_priv.h` even with `USE_GDAL=OFF`. Target GDAL or a header-library driver is needed. |
| S9 | minimap2 | N/N | No | Release omits `Makefile.simde` and the SIMDe dependency needed for an SSE emulation build. Default SSE/CPUID path remains unbuildable for this recipe. |
| S10 | RAMSES | Y/Y | Yes | GNU Fortran, `MPI=0`, `NDIM=2`. Default vectorization emitted an unresolved `_ZGVkN8v_atan`. Both arms use `-fno-tree-vectorize`, and the par60 flag also links libgomp. |
| H1 | BLIS | Y/Y | Yes | Static, `generic`, no threading. Reference C instead of x64 microkernel dispatch. |
| H2 | AMGCL | Y/Y | Yes | Poisson tutorial with `AMGCL_NO_BOOST`; C++ builtin backend. |
| H3 | SFMT | Y/Y | Yes | `test-std-M19937` with `-fno-strict-aliasing`. Portable RNG, no SSE2. |
| H4 | Random123 | Y/Y | Yes | C/C++ pi examples using portable Threefry, no AES-NI. |
| H5 | PFFFT | Y/Y | Yes | Target `PFFFT` with SIMD and scalar vector emulation disabled. `test_alloc_fail` otherwise includes SSE despite the library flags. |
| H6 | dav1d | N/N | No | Meson and Ninja unavailable. Recipe selects `enable_asm=false` for the C decoder. |
| H7 | libjpeg-turbo | Y/Y | Yes | Disable SIMD and TurboJPEG for scalar `cjpeg`/`djpeg`; `SPNG_DISABLE_OPT` disables the bundled libspng SSE path. |
| H8 | Opus | Y/Y | Yes | Disable asm, RTCD and intrinsics; build `opus_demo` with the portable codec. |
| H9 | liquid-dsp | Y/Y | No | `FIND_SIMD`, `ENABLE_SIMD` and `FIND_FFTW` off. Patch runtime x86 probe guards to require `__SSE2__` and exclude rejected `xgetbv`. |
| H10 | llama.cpp | N/N | No | `llama-simple` with native tuning, x64 SIMD, llamafile, OpenMP and curl disabled. Target headers lack `PR_SET_PTRACER`. |
| H11 | Box2D | N/N | No | Benchmark with `BOX2D_DISABLE_SIMD=ON`, samples and tests off. `platform.h` still includes SSE intrinsics for x64. |
| C1 | Ceres | N/N | No | miniglog, SuiteSparse/LAPACK/CUDA off. Eigen headers missing from k1om environment. |
| C2 | Spectra | N/N | No | CMake examples require Eigen headers. Eigen packet selection unavailable until dependency is supplied. |
| C3 | pbrt-v3 | N/N | No | Tag snapshot lacks dependency submodules (OpenEXR, Ptex, glog and zlib). |
| C4 | NWGraph | N/N | No | Local oneTBB discovery, no dependency fetch. oneTBB unavailable for target. |
| C5 | dlib | Y/Y | Yes | `dnn_introduction_ex`; disable GUI, BLAS, LAPACK, CUDA and optional image/video libraries. |
| C6 | LightGBM | Y/Y | Yes | Command-line trainer, OpenMP/GPU/CUDA off. CMake selected `_mm_malloc` for aligned allocation. |
| C7 | QuantLib | N/N | No | CMake examples, test suite off. Requires Boost headers. |
| C8 | nlohmann/json | Y/Y | Yes | Portable header-only library instantiated by a JSON and CBOR/MessagePack round-trip driver. |
| G1 | CLAPACK | Y/Y | Yes | Reference BLAS and LAPACK subtargets in `gnu89` mode. Complete workload link still needs libf2c and `arith.h`. |
| G2 | KPP | Y/Y | Yes | Host flex/bison generator, SAPRC99 C output, Rosenbrock and general driver. |
| G3 | Libxc | Y/Y | Yes | CMake generated functionals, tests and Fortran interface off. |
| G4 | acados | Y/Y | Yes | Supplied BLASFEO and HPIPM snapshots, `GENERIC` target, OpenMP off, examples on. |
| G5 | Halide | N/N | No | Host LLVM and frozen C-backend output are missing. No target kernel built. |
| G6 | flatcc | Y/Y | Yes | Target runtime/compiler, tests off. Generated benchmark needs a separate host code-generation build. |
| G7 | HarfBuzz | Y/Y | Yes | `harfbuzz.cc` amalgamation object, no GLib-dependent CLI. Needs font and shaping driver for a workload. |
| G8 | libconfig | Y/Y | Yes | C and C++ libraries using the bundled generated parser and scanner. Optional CMake examples fail to locate `libconfig.h`. |
| B1 | LZ4 | Y/Y | Yes | Upstream `programs/lz4`, `OS=Linux TARGET_OS=Linux` to avoid linking a Windows resource object. CLI retains its thread path. |
| B2 | BLAKE3 | Y/Y | No | `BLAKE3_SIMD_TYPE=none` disables SIMD implementations. Patch x64 dispatch header guard to require `__SSE2__` and select portable C. |
| B3 | libsodium | N/N | No | `--disable-asm` still leaves an inline `cmove` in Ed25519 ref10 that the target assembler rejects. |
| B4 | PCRE2 | Y/Y | Yes | `pcre2grep` and `pcre2test`, JIT off. Optional compression and line editing libraries disabled. |
| B5 | simdjson | Y/Y | No | Amalgamation object with Icelake, Haswell, Westmere, shared SSE2 escaping and parser threads off. Patch the x64 ISA probe guard to exclude `xgetbv` on k1om. |
| B6 | QuickJS | Y/Y | No | `qjs` with a Cygwin `qjsc` generator, Linux executable naming and LTO disabled. Extend the allocator include and declaration guard for the host compiler. |
| B7 | LevelDB | Y/Y | Yes | Static library. `db_bench` also needs the googletest and benchmark submodules missing from the release. |
| B8 | coreutils | Y/Y | Yes | `sort`, `wc`, `uniq`, `cut`. Turn off NLS, SELinux, GMP and OpenSSL. Generate gnulib headers before selected targets. Configure left AVX2 and AVX-512 line counting and x64 CRC acceleration disabled. |
| B9 | tcpdump/libpcap | Y/Y | Yes | Portable C offline decoder linked with the supplied static libpcap. Disable remote capture, libnl, DBus, RDMA, Bluetooth, crypto and SMI. Optional libcap-ng headers unavailable. |
| B10 | picohttpparser | Y/Y | Yes | Parser object, scalar path selected without `__SSE4_2__`. Needs the HTTP stream driver for an executable workload. |

## Reach and card staging

`tools/devcorpus/reach.py --sources <src> --work <output> --baseline <prefix> --candidate <prefix>` builds both compilers with par60. Omit `--candidate` for serial versus par60 with one compiler. Positional corpus IDs select a subset. Run through `tools/run.py` with Cygwin Python and the project cross tools, Cygwin and CMake on `PATH`. Following S16-111, the comparison deduplicates `optimized: parallelizing inner/outer loop` diagnostics by source path, line and column, including sites in instantiated headers. It excludes failed pairs. The same-prefix llama2.c control reported one site per arm and zero changes in `s16_126_reach_control-20261201-123138.log`.

The staged workloads in `.work/_shared/S16-126/card/` are Moldy bundled argon, CSC heat at 2000x2000 for 100 steps (C++ and Fortran), a generated 4096x4096 grayscale blur, and up to 256 greedy TinyStories tokens. Ten binaries passed k1om lint in `s16_126_card_lint-20261201-122825.log` and `s16_126_moldy_card_lint-20261201-123840.log` under `run-state/logs/`. `compare.sh` compares each pair on the card and prints each result. llama2.c also takes `stories42M.bin` from the download directory. Card executions are pending.

The paired build succeeded for 46 of 60 entries. Par60 added 3,211 distinct source locations across those pairs. Per-stratum paired builds and site gains and losses N 12/13 (+787, -0), S 7/10 (+951, -0), H 8/11 (+328, -0), C 3/8 (+121, -0), G 7/8 (+978, -0), B 9/10 (+46, -0). N is naive, S scientific, H hand-tuned, C abstraction-heavy, G generated, and B branch-heavy.

### Sprint 17B loop ledger

Use Cygwin Python and the same cross tools and CMake on `PATH`. With `shared` set to the
absolute Cygwin path of `.work/_shared`, the default ledger builds the frozen 46-program roster.

```sh
export KNC_RUN_STATE="$shared/S16-148/run-state"
python3.12 tools/run.py --name s17b-loop-ledger --inputs tools/devcorpus -- \
    python3.12 tools/devcorpus/reach.py --ledger --sources "$shared/S16-126/src" \
    --baseline "$shared/gcc-knc-16.2.0-s17b-pre-entry" --work "$shared/S16-148/wave0"
```

`ledger.json` records the compiler commit, per-arm build exits and rows keyed by program ID, source
file, line and column. `ledger.tsv` contains the same rows. Loop sites come from located compiler
diagnostics. Inline chains and template counts describe the instances visible in GCC optimization
records. SIMD path and HSF stay empty until `--labels` supplies a JSON array with the same four key
fields and `simd_path` and `hsf` values. Keep category B evidence in the `category_b` column.

Raw reports live under `<arm>/<program>/build/reports/`. Each report directory identifies its
translation unit in `tu.json`, including any GCC record-size failure that prevented inline context.
S and L collect opt-info for every program translation unit. Once S16-149 supplies
times, pass `--tu-times` with a JSON object keyed by program ID. Each value contains `total_seconds`
and a `tus` object mapping the canonical TU filenames to seconds. L then dumps details only for TUs
accounting for at least 1% of the total. Positional IDs select a subset. `--arms` selects optional
arms by comma-separated name from `tools/devcorpus/reach.json`.

When the frozen S17B entry prefix exists, use `--entry` with that prefix and pass the pre-entry
`ledger.json` through `--compare-ledger`. This builds S, L and P and flags S/L sites that differed.
P records its requested card environment in the ledger header. Runtime fates come from the card run.

## S16-129 naive and scientific card workloads

The table above records the S16-126 baseline. S16-129 uses the same compiler and flags for replacement builds in `.work/_shared/S16-129/corpus/`. The remaining pairs come from the S16-126 builds.

| ID | Replacement build |
| --- | --- |
| N9 | Link the Smith–Waterman CLI with the supplied submodule sources and OpenLB's target zlib. Set `KNC_ZLIB_INCLUDE` to S16-126's serial S1 `build/source/external/zlib` and `KNC_ZLIB_ARCHIVE` to `build/source/external/lib/libz.a`. |
| N10 | Seed the genann example with 1 for repeatable training and classification. |
| S4 | Run the self-gravitating disc example to time 0.3 with seed 1 and print integrated positions and velocities. The build selects `SERVER=0` and `FFTW=0`. |
| S5 | Select the upstream gfortran profile and dummy Dr Hook with OpenMP disabled. Reuse NetCDF-C 4.9.2 and NetCDF-Fortran 4.6.1 from `.work/_shared/wrf-trial/install-knc`. With that prefix as `netcdf`, set `KNC_NETCDF_INCLUDE="-I$netcdf/include"` and `KNC_NETCDF_LIBS="-L$netcdf/lib -lnetcdff -lnetcdf -lm -ldl"`. The build drops the NetCDF-4-only fill import and uses the existing classic NetCDF path with a fixed output history string. |
| S8 | Compile a driver for RichDEM's in-memory D8 depression filling on a generated terrain. This API requires neither GDAL nor OpenMP. |
| S9 | Point `KNC_SIMDE_INCLUDE` at `.work/_shared/simde/src/simde-0.8.2` and reuse target zlib. Select the upstream `sse2only=1` object set, disable native and vector representations in SIMDe, enable emulation in the KSW guards, and guard a SIMDe shuffle that requires vectors. |

Set `prior`, `shared`, and `compiler` to the absolute Cygwin paths of S16-126, S16-129, and gcc-knc-16.2.0-5 under `.work/_shared`. From the ticket worktree with Cygwin and cross tools on `PATH`, run the following.

```sh
export KNC_RUN_STATE="$shared/run-state"
python3.12 tools/run.py --name ns-build --inputs tools/devcorpus -- \
    python3.12 tools/devcorpus/reach.py --sources "$prior/src" \
    --work "$shared/corpus" --baseline "$compiler" N9 N10 S4 S5 S8 S9
python3.12 tools/run.py --name ns-stage --inputs tools/devcorpus tools/knc_lint -- \
    python3.12 tools/devcorpus/stage_ns.py --prior "$prior" --builds "$shared/corpus" \
    --compiler "$compiler" --output "$shared/card"
```

The stage script writes one file list per workload and lints the executables and staged libraries. The full set covers 26 workload pairs across 23 programs, including both CSC heat languages, both MFEM examples, and both SUNDIALS examples. N11 uses the upstream tokenizer and a fixed synthetic checkpoint. The staged libstdc++ copy has its debug sections stripped so the MFEM jobs fit the SSH staging cap. The scientific inputs include shortened cavity and Sedov runs, bundled ecRad meridian profiles, and upstream meshes.

The comparator runs each arm in a separate directory. It compares scientific fields, images, audio, alignments or application output byte for byte after excluding wall-clock diagnostics. Each result is printed on stdout between `BEGIN` and `END` markers. Card results await the lead's batch.

## S16-130 hand-tuned and generated card workloads

This staging recipe reuses the S16-126 compiler, arm flags and completed builds.
The replacement builds go in `.work/_shared/S16-130/corpus/`.

| ID | Build and compared result |
| --- | --- |
| H1–H4 | BLIS level-3 results, AMGCL iterations and residual on a 20³ Poisson system, the SFMT 32-bit sequence and the Random123 pi estimate. |
| H5–H7 | PFFFT's real spectrum at length 1024, up to 32 dav1d frames in `yuv4mpeg2` format, and JPEG encoding and decoding of a fixed RGB image. H6 needs Meson and Ninja on `PATH`. Its scalar CLI selects `enable_asm=false` and a static libdav1d. Both arms append `-fno-fast-math` to override upstream's `-ffast-math`. |
| H8–H9 | Encode and decode a 48 kHz PCM tone with Opus, and compare the liquid-dsp FIR filter output and frequency response. |
| H10 | The simple greedy decoder uses one application thread. CMake emits relative unity-build includes for the Cygwin compiler. The build guards optional `PR_SET_PTRACER`, selects the existing NUMA fallback without a getcpu syscall declaration and uses the generic spin hint without SSE2. |
| H11 | Box2D joint-grid steps, contacts and constraints with one application worker. Both arms use CMake Release with `-DNDEBUG` and retain `-O2`. This selects the full 10,000-body, 500-step grid and disables debug assertions. The scalar build guards the SSE header, MXCSR and spin hint and links the benchmark with `-pthread`. |
| G1, G2, G4 | Dense DGESV solution, SAPRC99 concentrations and the acados DAE solution and solver status. G1 generates `arith.h` with the LP64 little-endian Cygwin host compiler, builds libf2c with the target archive tools and omits the optional object-file stripping step. |
| G3 | Libxc 7.1.2 fails on k1om with GCC-KNC at `-O0`, `-O1`, `-O2` and `-O2 -fno-tree-vectorize`, and with GCC 5.1.1 at `-O0`. Both compilers' builds crash in `xc_lda_exc`. The cause was not investigated further. |
| G5 | Not built: no host Halide 22.1.0 generator. |
| G6–G8 | Generate FlatCC Monster headers with a Cygwin host build and link the sample to each arm's runtime. Compare the generated sample's output, HarfBuzz's Urdu glyphs and positions, and libconfig's parsed inventory. The libconfig example uses the package's `lib/` headers explicitly. |

Stage AOM test vector `av1-1-b8-01-size-226x226` (two frames, 1,079 bytes)
at `inputs/clip.ivf` and the TinyStories model at `inputs/model.gguf` under
the ticket's shared directory.
[Upstream TinyStories Q4_0 model](https://huggingface.co/ggml-org-dev/stories15M/blob/main/stories15M-q4_0.gguf)

Use the absolute Cygwin paths of S16-126, S16-130 and gcc-knc-16.2.0-5 as
`prior`, `shared` and `compiler`. Put Cygwin, the cross tools, CMake, Meson and
Ninja on `PATH`. With the native Windows Ninja wheel, unset `MSYSTEM` and set
`KNC_WINDOWS_NINJA=1` so the generated commands run through Cygwin Bash. Invoke
Meson through a launcher in its private wheel installation so Ninja subprocesses
can import it.

```sh
export KNC_RUN_STATE="$shared/run-state" KNC_BUILD_JOBS=12
python3.12 tools/run.py --name hg-build --inputs tools/devcorpus -- \
    python3.12 tools/devcorpus/reach.py --sources "$prior/src" \
    --work "$shared/corpus" --baseline "$compiler" H6 H10 H11 G1 G6
python3.12 tools/run.py --name hg-stage --inputs tools/devcorpus tools/knc_lint -- \
    python3.12 tools/devcorpus/stage_hg.py --prior "$prior" --builds "$shared/corpus" \
    --compiler "$compiler" --output "$shared/card"
```

The stage command defaults to 17 workloads for card smoke checks. Pass `G3`
explicitly to stage the failing pair for diagnosis. Staging writes a file list
for each selected workload and lints its executables and runtime libraries.
Each arm loads its own project libraries. The comparator prints a result for
every output between `BEGIN` and `END` markers and includes small text outputs.

The card validation batch staged 18 pairs and passed k1om lint on 38 executables
and their runtime libraries. The job file lists are under `.work/_shared/S16-130/card/`.
Host build and lint logs are under `.work/_shared/S16-130/run-state/codex/logs/`.
The original validation built, staged and ran H1–H11, G1, G2, G4 and G6–G8
without failure and returned equal output (17 of 18 staged pairs). H6 passed
on rerun with the `yuv4mpeg2` muxer. The original H11 run used the debug grid
of 400 bodies and 10 steps. The Release grid and its transform comparison are reported in S16-212.

The results are smoke checks. Parallel execution was not shown, and the
workloads are not timing-grade (S16-212). Most inputs fall below the parloops
many-iterations guard of about 6,000 iterations for an innermost loop and
about 120 for an outer loop at 60 threads. No job recorded a parallel region
running. H3, H4, G6 and G8 had no parloops sites. Most arms finished in under
one second. H10 decoded at 3.64 and 3.62 tokens/s in the serial and par60 arms.

G3 exited 139 in the serial arm before a comparison. Card logs are under
`.work/_shared/S16-130/card-logs/`, including `H6-rerun.log` and `G3-gcc5.log`.

The G3 diagnostics use the upstream `examples/basic.c` input of five densities
for `XC_LDA_X` (functional 1). They print flushed progress through Libxc's
version call, initialization, evaluation and cleanup. The library and driver use
the same flags in each arm. The `-O2` arm runs once with the inherited stack
limit and once at 64 MiB. The other arms use 64 MiB. `G3-gcc5` uses the released
k1om GCC 5.1.1 for the same driver and library at `-O0 -march=knc`. Both `-O0`
arms reached functional 1 and exited 139 during `xc_lda_exc`.
Both use the k1om sysroot and identical generated `config.h` files.
The target compilers agree on `sizeof(float)` (4), `sizeof(double)` (8), and
the `xc_dimensions` layout.

```sh
python3.12 tools/run.py --name hg-libxc --inputs tools/devcorpus tools/knc_lint -- \
    python3.12 tools/devcorpus/stage_libxc.py --prior "$prior" --builds "$shared/libxc" \
    --compiler "$compiler" --output "$shared/card" G3-O2 G3-O0 G3-O1 G3-O2-novec
python3.12 tools/run.py --name hg-G3-gcc5 --inputs tools/devcorpus tools/knc_lint -- \
    python3.12 tools/devcorpus/stage_libxc.py --prior "$prior" --builds "$shared/libxc" \
    --compiler "${shared%/*}/toolchain/cross" --output "$shared/card" G3-gcc5
```

## S16-131 C++ and branch-heavy card workloads

S16-131 uses the S16-126 compiler and flags. Unchanged libraries and executables
come from the S16-126 arm directories. Replacement pairs go to
`.work/_shared/S16-131/corpus/`. Build input locations and target selection follow.

| ID | Build and workload |
| --- | --- |
| C1 | Use the Eigen 3.4.0 headers bundled with LightGBM and Eigen's generated package config. Build the upstream curve fit with miniglog and fixed-size Schur specializations disabled. |
| C2 | Compile the upstream Spectra Davidson example directly using the same Eigen headers. Compare the five computed eigenvalues. |
| C3 | Set `KNC_PBRT_DEPS` to the unpacked upstream submodules in `openexr`, `glog`, `ptex` and `zlib`. Build OpenEXR's four lookup-table generators with Cygwin GCC and point the target build rules at those host tools. Disable the optional timer profiler's runtime probe with `HAVE_ITIMER=OFF`. Build `pbrt_exe` and render a fixed scene as PFM. |
| C4 | Set `KNC_TBB_SOURCE` to the unpacked oneTBB 2021.13.0 source. Build static TBB in each arm and use its generic POSIX implementation when SSE2 is unavailable. Use the upstream topological-sort example and omit the docopt fetch, which only serves other targets. Stage the bundled target names and convert the graph to one-based Matrix Market `pattern general` coordinates. |
| C5 | Link the dlib convolution and classification driver against the prior static libraries. It generates fixed images in memory and seeds the network initializer. |
| C6 | Set `CMAKE_RUNTIME_OUTPUT_DIRECTORY` per arm since the upstream recipe writes executables into the source directory by default. Compare the model and predictions from a fixed training table. |
| C7 | Set `KNC_BOOST_INCLUDE` to the directory containing the Boost headers. Build the static-library-backed `EquityOption` example with the test suite off. |
| C8 | Use the existing JSON round-trip driver with generated nested UTF-8 and escaped strings. |
| B1–B4 | Exercise an LZ4 frame round trip, BLAKE3, Ed25519 signing and verification, and PCRE2 matching. Libsodium signs and verifies four fixed messages using a fixture-only deterministic RNG at initialization. Select its existing C equality function when the compiler lacks `__SSE2__`, alongside `--disable-asm`. |
| B5–B7 | Read typed JSON through simdjson, group JSON records with QuickJS, and replace and scan keys in LevelDB. QuickJS selects its existing no-op pause hint when the compiler lacks `__SSE2__`. |
| B8–B10 | Group and count records with cut, sort, uniq and wc, decode the supplied offline BFD capture, and parse a generated HTTP request stream. |

Use the absolute Cygwin paths of S16-126, S16-131 and gcc-knc-16.2.0-5 as
`prior`, `shared` and `compiler`. With Cygwin, the cross tools and CMake on
`PATH`, the build and staging commands are below. Positional IDs select subsets
whose prerequisites are available.

```sh
export KNC_RUN_STATE="$shared/run-state"
export KNC_PBRT_DEPS="$shared/deps/pbrt"
export KNC_TBB_SOURCE="$shared/deps/onetbb"
export KNC_BOOST_INCLUDE="$shared/deps/boost_1_88_0"
python3.12 tools/run.py --name cb-build --inputs tools/devcorpus -- \
    python3.12 tools/devcorpus/reach.py --sources "$prior/src" \
    --work "$shared/corpus" --baseline "$compiler" C1 C2 C3 C4 C6 C7 B3 B6
python3.12 tools/run.py --name cb-stage --inputs tools/devcorpus tools/knc_lint -- \
    python3.12 tools/devcorpus/stage_cb.py --prior "$prior" --builds "$shared/corpus" \
    --compiler "$compiler" --output "$shared/card"
```

The stage command lints executables and runtime libraries and writes a file list
for each job. The card comparator reports byte equality for each output on
stdout, between `BEGIN` and `END` markers. Small text outputs are included there.

All eight C programs and all ten B programs have staged and linted serial/par60
pairs. The staging set contains 42 executables, including the additional
coreutils commands. Build and lint logs are under
`.work/_shared/S16-131/run-state/logs/`. The initial card run found 16
byte-identical pairs. B3 timed out during its serial arm and C4 aborted while
opening its graph. The corrected B3 and C4 workloads await card reruns.

## S16-212 native card batch

- All 16 jobs exited zero. The pair records in `.work/_shared/S16-212/card-logs/group-1.log` through `group-16.log` show 62 staged pairs, 60 measured serial arms and 59 in the 10–60 s band. N6 took 68.74 s. N5 exited 134 and G3 exited 139 in serial and B8 and S2 lack parallel probe data, leaving 58 complete pairs. Sixteen pairs entered parallel regions (16/62, 25.8%, below 70%), all with 60 workers. S3 differed in `sedov01.ev` and is under investigation in S16-213.
- Each cell gives serial wall time summed over the shown run count, regions @ threads, capture kind and comparison result. These results supersede the S16-129/130/131 smoke comparisons. A byte match applies to the listed capture, which for some workloads is rounded or partial. The report uses “0, no site” for the 14 pairs without an imported region entry and “0, no dispatch” for the 28 with an import but no observed dispatch. The runner printed “no parloops site” for both. Zero-region pairs stay outside the timing and exactness denominators.
- Serial arms shared the card on distinct cores and par60 arms ran individually. Repeated process startup adds overhead, including libgomp initialization where linked. B9 ran 321 times at about 37 ms per serial run. B3, B9, C1, C4, G6, G8 and H3 took about 1.8–2.1× as long in par60 with zero regions.
- H6 restores upstream `-ffast-math`. H11 retains `-O2`, `-DNDEBUG` and `-ffp-contract=off` and compares final transforms directly. S16-214 covers N/S/H and S16-215 covers C/B/G and the consolidated gate report. They will rebuild from the current knc head, scale within an invocation, cap process repeats at ten and address labels, captures and incomplete pairs.

| N and S | C and B | H and G |
| --- | --- | --- |
| **N1** · 28.19 s (1 run)<br>0, no dispatch · Thermodynamic summary text<br>Byte match | **C1** · 12.01 s (219 runs)<br>0, no dispatch · Fitted parameters, summary text<br>Byte match | **H1** · 29.48 s (1 run)<br>0, no dispatch · Matrices, 17-digit text<br>Byte match |
| **N2-cpp** · 51.00 s (1 run)<br>0, no dispatch · PNG and mean temperature text<br>Byte match | **C2** · 12.18 s (14 runs)<br>0, no dispatch · Eigenvalues, default-precision text<br>Byte match | **H2** · 16.63 s (3 runs)<br>6 @ 60 · Binary double solution vector<br>Byte match |
| **N2-fortran** · 34.25 s (1 run)<br>0, no dispatch · PNG and mean temperature text<br>Byte match | **C3** · 12.87 s (2 runs)<br>434 @ 60 · Floating-point PFM bytes<br>Byte match | **H3** · 12.00 s (291 runs)<br>0, no site · Generated integer sequence<br>Byte match |
| **N3** · 12.04 s (92 runs)<br>0, no dispatch · Heat of formation and energy text<br>Byte match | **C4** · 12.04 s (221 runs)<br>0, no dispatch · Topological order text<br>Byte match | **H4** · 12.31 s (16 runs)<br>0, no site · Pi estimate text<br>Byte match |
| **N4** · 12.02 s (113 runs)<br>0, no dispatch · Trimmed listing text<br>Byte match | **C5** · 12.11 s (58 runs)<br>0, no dispatch · Classification labels<br>Byte match | **H5** · 12.49 s (19 runs)<br>190 @ 60 · Binary float FFT spectrum<br>Byte match |
| **N5** · —<br>— · Distance matrix text<br>Serial exit 134 | **C6** · 22.76 s (2 runs)<br>2 @ 60 · Model and prediction files<br>Byte match | **H6** · 38.49 s (1 run)<br>0, no dispatch · Decoded Y4M bytes<br>Byte match |
| **N6** · 68.74 s (1 run)<br>0, no dispatch · PGM bytes<br>Byte match | **C7** · 17.10 s (1 run)<br>816 @ 60 · Option-price text<br>Byte match | **H7** · 12.27 s (10 runs)<br>0, no dispatch · JPEG and PPM bytes<br>Byte match |
| **N7** · 21.53 s (1 run)<br>0, no dispatch · PNG bytes<br>Byte match | **C8** · 14.74 s (1 run)<br>0, no site · Round-trip JSON text<br>Byte match | **H8** · 13.62 s (5 runs)<br>325 @ 60 · Opus packets and PCM bytes<br>Byte match |
| **N8** · 37.97 s (1 run)<br>0, no dispatch · BMP bytes<br>Byte match | **B1** · 12.30 s (8 runs)<br>0, no dispatch · LZ4 and decoded records<br>Byte match | **H9** · 13.96 s (7 runs)<br>0, no dispatch · FIR and response, 9-digit text<br>Byte match |
| **N9** · 28.89 s (1 run)<br>0, no site · Alignment text<br>Byte match | **B2** · 12.01 s (24 runs)<br>0, no site · BLAKE3 digest text<br>Byte match | **H10** · 22.39 s (1 run)<br>1 @ 60 · Generated story text<br>Byte match |
| **N10** · 13.10 s (5 runs)<br>0, no site · Classification accuracy text<br>Byte match | **B3** · 12.03 s (278 runs)<br>0, no site · Signature output bytes<br>Byte match | **H11** · 31.06 s (1 run)<br>1 @ 60 · Binary body transforms<br>Byte match |
| **N11** · 15.98 s (4 runs)<br>0, no dispatch · Generated story text<br>Byte match | **B4** · 13.95 s (5 runs)<br>0, no site · Matched lines<br>Byte match | **G1** · 12.42 s (14 runs)<br>0, no dispatch · Binary double solution vector<br>Byte match |
| **N12** · 13.96 s (7 runs)<br>7875 @ 60 · Resampled WAV bytes<br>Byte match | **B5** · 12.23 s (18 runs)<br>0, no site · Parsed records text<br>Byte match | **G2** · 12.62 s (20 runs)<br>0, no dispatch · Species concentration text<br>Byte match |
| **N13** · 12.02 s (84 runs)<br>0, no dispatch · Decoded PCM bytes<br>Byte match | **B6** · 14.95 s (5 runs)<br>5 @ 60 · Group totals text<br>Byte match | **G3** · —<br>— · Libxc example output<br>Serial exit 139 |
| **S1** · 31.71 s (1 run)<br>0, no dispatch · Energy summary and VTI files<br>Byte match | **B7** · 18.96 s (1 run)<br>0, no site · Ordered database records<br>Byte match | **G4** · 12.10 s (90 runs)<br>0, no dispatch · Solver output and status text<br>Byte match |
| **S2** · 15.30 s (2 runs)<br>— · Diagnostic text<br>Missing probe data | **B8** · 17.61 s (2 runs)<br>— · Frequency and count text<br>Missing probe data | **G6** · 12.01 s (331 runs)<br>0, no site · Decoded sample text<br>Byte match |
| **S3** · 37.38 s (1 run)<br>63 @ 60 · Event-series diagnostic text<br>**Different** | **B9** · 12.01 s (321 runs)<br>0, no dispatch · Decoded packet text<br>Byte match | **G7** · 12.01 s (26 runs)<br>0, no dispatch · Glyph IDs and positions<br>Byte match |
| **S4** · 12.94 s (2 runs)<br>80 @ 60 · Particle positions and velocities, 17-digit text<br>Byte match | **B10** · 12.24 s (43 runs)<br>0, no site · Parsed requests text<br>Byte match | **G8** · 12.01 s (235 runs)<br>0, no site · Parsed configuration text<br>Byte match |
| **S5** · 12.49 s (8 runs)<br>1888 @ 60 · Flux NetCDF bytes<br>Byte match |  |  |
| **S6-ex1** · 14.40 s (4 runs)<br>1188 @ 60 · Grid-function text, 8-digit precision<br>Byte match |  |  |
| **S6-ex2** · 12.62 s (10 runs)<br>0, no dispatch · Grid-function text, 8-digit precision<br>Byte match |  |  |
| **S7-arkode** · 12.50 s (23 runs)<br>0, no dispatch · Solution files in text<br>Byte match |  |  |
| **S7-cvode** · 12.12 s (90 runs)<br>0, no dispatch · Console concentration text<br>Byte match |  |  |
| **S8** · 12.09 s (24 runs)<br>0, no site · Terrain array bytes<br>Byte match |  |  |
| **S9** · 26.13 s (1 run)<br>2 @ 60 · PAF alignment text<br>Byte match |  |  |
| **S10** · 14.86 s (4 runs)<br>152 @ 60 · AMR and hydro files<br>Byte match |  |  |

## S16-214 N, S and H corpus timing

Both arms use GCC 16.2.0 at `knc` revision `bd2f2d7d6f9`, installed after S16-193 and S16-195. The par60 arm adds `-ftree-parallelize-loops=60` and `-mknc-phinix-region-report`. The runner checks linked binaries for PHINIX sites and reads the runtime counters to distinguish unvisited sites, serial fallbacks and teams that ran. The team histogram includes one-worker fallbacks. The region count includes only teams of more than one worker.

The installed prefix initially lacked `libknc_vmath.a`. For each `MEMBERS` source in `tools/knc_vmath.py`, the build uses the head compiler with `-march=knc -S`, `LIB_FLAGS` and `KNC_LIB_FLAGS`, plus `-fno-math-errno` for `NO_ERRNO` members. It assembles each file with `k1om-mpss-linux-as --march=k1om` and packages the objects with `k1om-mpss-linux-ar rcs`. The recipe builds and staging use `KNC_CORPUS_ROUND2=1` and `KNC_CORPUS_DRIVER_FLAGS=-B<archive-directory>/`.

Each arm processes its scaled input once for timing. The runner measures the workload recipe, including output capture and the par60 region counters, and compares the captured files afterward. H7 and H8 include encode and decode stages, and S3 includes setup and integration. Serial arms in a group run on distinct cores, followed by one par60 arm at a time. The diagnostic runner adds one untimed serial replay and records byte, size, checksum and text evidence when comparisons fail.

The sizing estimates use S16-212 wall times divided by the number of invocations. They assume constant cost per unit of work under that compiler. N12 doubles the staged sample count from about 2 s to an estimated 4 s, H2 increases the grid from 36³ to 44³ cells from about 5.5 s to an estimated 10 s, and H4 increases the draw count from 10 million to 160 million from about 0.77 s to an estimated 12 s. The estimates guide the input sizes for the native runs.

All nine card groups completed. The N12 preflight counted 4,500 multithreaded regions, all at 60 workers. N5 completed at the scaled input with equal distance matrices and no abort. S2 produced usable PHINIX data, including 27 multithreaded regions at 60 workers. Both N2 pairs matched on binary initial and final temperature fields, and both S6 grid functions matched at 17-digit precision. The native records are in `.work/_shared/S16-214/card-logs/group-{1..9}.log`. Staging and lint passed in `.work/_shared/S16-214/run-state/logs/corpus_round2_stage-20261203-125541.log`.

Both arms cleared the 1 s floor in **36 of 37 pairs** in the first batch. N4 was the exception at 0.22 s serial and 0.42 s par60 with 100 steps per steady-state period. The revised fixture reaches **4.81 s serial and 5.37 s par60** at 4,000 steps per period, clearing the floor with zero dispatches. The table uses the revised N4 timing. There are 21 pairs in the 10–60 s band. N6 alone is above it, at 62.18 s serial and 76.05 s par60.

Zero-region par60 slowdowns remained with one timed invocation. For example, N6 took 62.18 → 76.05 s, S7-cvode took 2.87 → 3.43 s, and N10 took 12.04 → 13.47 s. These single samples leave run-to-run variation unmeasured. Serial concurrency and the par60 counters also affect the comparison. N6 and N8 compare their encoded images, and N10 compares classification counts. Those matches cover the captured application outputs.

At least one multithreaded region ran in **24 of 35 site-present pairs (68.6%)**. Each of the 11 site-present misses recorded guard fallbacks, with the one-worker counts in the table. H3 and H4 had no linked parloops site. There were 33 byte matches and four non-exact captures.

The diagnostic job `.work/_shared/S16-214/card-logs/diff-evidence.log` reproduced all four rejected captures. Every untimed serial replay matched, including the longer N4 case. The field helper received an extra shell argument and exited 2 before scanning the binary outputs. A corrected run recorded the complete field comparisons in `.work/_shared/S16-214/card-logs/field-only.log`.

- **N1, class E.** The first thermodynamic value differed by 951 ULP at default precision. The full capture matched byte for byte at 53-bit x87 precision. [S16-233 native comparison](s16-213-phantom-precision.md#s16-233-moldy-and-modflow-follow-up)
- **N4, class E.** Both inputs ran zero multithreaded regions. At default precision, 46,414 of 60,000 N4 head values differed, up to 117,524,148 ULP. Both full head captures matched byte for byte at 53-bit x87 precision. [S16-233 native comparison](s16-213-phantom-precision.md#s16-233-moldy-and-modflow-follow-up)
- **S5, class E.** The complete field scan in `.work/_shared/S16-214/card-logs/field-only.log` found differences of at most 2 ULP (`flux_up_lw` 789 values at 1 ULP, `flux_dn_lw` 447 values at up to 2 ULP), and `pressure_hl` was identical. This is the same x87 last-bit class as S3.
- **S3, class E.** The initial event thermal energy differs by one ULP, `1.00000000000000000` versus `1.00000000000000022`. The current serial solver reproduced the current par60 `sedov01.ev` byte for byte after replacing only `set_unifdis.o` in the serial setup. This confirms the S16-213 x87 excess-precision diagnosis for this run. The changed initialization propagates into downstream fields, and the result conforms to the owner's exact-semantics contract. [S16-213](../../work/tickets/S16-213.md) · [ADR-0021 correction](../adr/0021-phinix-intelligent-accelerator-mode.md)

## Consolidated 62-pair gate

This table supersedes the capture comparisons in S16-129, S16-130, S16-131 and S16-212. It folds in S16-214's revised N4 timing and the class E findings from S16-213 and S16-233. The N12 row keeps the S16-214 timing, and the S16-215 preflight validates its region count. G3 remains in the inventory as an exclusion because both compilers crashed. G5 had no built pair.

S16-215 gave **24 byte matches**, and every untimed serial replay matched. Across the 61 runnable pairs, **57 matched at default precision and four are class E**. Of the 34 pairs with observed multithreaded execution, 31 matched at default precision and N1, S3 and S5 are class E. The other class E pair, N4, took the guard path. Comparisons for zero-region pairs record reproducibility of their captured application outputs.

S16-215 observed multithreaded execution in **10 of 21 site-present pairs (47.6%)**. B1, B3, B9, G1, G2, G7 and G8 recorded guard fallbacks. B4, B5, B7 and B8 registered sites and recorded zero visits on these inputs. Across both rounds, five pairs had no parloops sites and **34 of 56 site-present pairs (60.7%)** dispatched, including 24 of 35 in S16-214. Both arms cleared 1 s in **all 61 runnable pairs**.

| Pair | GCC | Serial s | Par60 s | Runs (serial / par60) | Regions | Team size × calls | Capture | Result / zero-region reason |
| --- | --- | ---: | ---: | --- | ---: | --- | --- | --- |
| N1 | 16.2.0/bd2f2d7d6f9 | 25.91 | 27.53 | 1 / 1 | 1 | 1×2,271,408, 60×1 | 17-digit thermodynamic text | Non-exact (E) at default precision |
| N2-cpp | 16.2.0/bd2f2d7d6f9 | 46.15 | 43.28 | 1 / 1 | 7 | 1×65,994, 60×7 | Binary FP64 fields | Byte match |
| N2-fortran | 16.2.0/bd2f2d7d6f9 | 31.77 | 31.19 | 1 / 1 | 3 | 1×44,000, 60×3 | Binary FP64 fields | Byte match |
| N3 | 16.2.0/bd2f2d7d6f9 | 6.03 | 6.33 | 1 / 1 | 0 | 1×224,352 | 17-digit energy text | Byte match, site present, no region ran (guard) |
| N4 | 16.2.0/bd2f2d7d6f9 | 4.81 | 5.37 | 1 / 1 | 0 | 1×1,265,075 | Binary hydraulic heads | Non-exact (E) at default precision, site present, no region ran (guard) |
| N5 | 16.2.0/bd2f2d7d6f9 | 20.24 | 20.26 | 1 / 1 | 2 | 1×2,561, 60×2 | Integer distance matrix | Byte match |
| N6 | 16.2.0/bd2f2d7d6f9 | 62.18 | 76.05 | 1 / 1 | 0 | 1×589,859 | PGM image | Byte match, site present, no region ran (guard) |
| N7 | 16.2.0/bd2f2d7d6f9 | 20.16 | 19.71 | 1 / 1 | 2 | 1×196,606, 60×2 | PNG image | Byte match |
| N8 | 16.2.0/bd2f2d7d6f9 | 33.11 | 32.66 | 1 / 1 | 0 | 1×423 | BMP image | Byte match, site present, no region ran (guard) |
| N9 | 16.2.0/bd2f2d7d6f9 | 26.88 | 26.94 | 1 / 1 | 0 | 1×2 | Alignment text | Byte match, site present, no region ran (guard) |
| N10 | 16.2.0/bd2f2d7d6f9 | 12.04 | 13.47 | 1 / 1 | 0 | 1×3,750,000 | Classification counts | Byte match, site present, no region ran (guard) |
| N11 | 16.2.0/bd2f2d7d6f9 | 10.96 | 11.11 | 1 / 1 | 1 | 1×6,144, 60×1 | Generated text | Byte match |
| N12 | 16.2.0/bd2f2d7d6f9 | 3.27 | 3.42 | 1 / 1 | 4,500 | 1×25,120, 60×4,500 | Resampled WAV | Byte match |
| N13 | 16.2.0/bd2f2d7d6f9 | 7.26 | 7.44 | 1 / 1 | 0 | 1×1,113,360 | Decoded PCM | Byte match, site present, no region ran (guard) |
| S1 | 16.2.0/bd2f2d7d6f9 | 29.55 | 29.84 | 1 / 1 | 14 | 1×292, 60×14 | 17-digit statistics and VTI | Byte match |
| S2 | 16.2.0/bd2f2d7d6f9 | 13.19 | 14.14 | 1 / 1 | 27 | 1×491,576, 60×27 | 17-digit diagnostics | Byte match |
| S3 | 16.2.0/bd2f2d7d6f9 | 34.28 | 35.93 | 1 / 1 | 73 | 1×191,997, 60×73 | 17-digit event series | Non-exact (E) |
| S4 | 16.2.0/bd2f2d7d6f9 | 5.65 | 5.81 | 1 / 1 | 40 | 60×40 | 17-digit particle states | Byte match |
| S5 | 16.2.0/bd2f2d7d6f9 | 9.40 | 8.14 | 1 / 1 | 6,923 | 1×575,905, 60×6,923 | FP64 Flux NetCDF | Non-exact (E), at most 2 ULP |
| S6-ex1 | 16.2.0/bd2f2d7d6f9 | 3.17 | 4.00 | 1 / 1 | 303 | 1×670,747, 60×303 | 17-digit grid function | Byte match |
| S6-ex2 | 16.2.0/bd2f2d7d6f9 | 44.03 | 43.32 | 1 / 1 | 1,009 | 1×364,703, 60×1,009 | 17-digit grid function | Byte match |
| S7-arkode | 16.2.0/bd2f2d7d6f9 | 2.82 | 3.11 | 1 / 1 | 152 | 1×770,497, 60×152 | 17-digit solution series | Byte match |
| S7-cvode | 16.2.0/bd2f2d7d6f9 | 2.87 | 3.43 | 1 / 1 | 0 | 1×1,708,529 | 17-digit concentration text | Byte match, site present, no region ran (guard) |
| S8 | 16.2.0/bd2f2d7d6f9 | 8.36 | 8.41 | 1 / 1 | 1 | 60×1 | Binary terrain | Byte match |
| S9 | 16.2.0/bd2f2d7d6f9 | 24.20 | 24.31 | 1 / 1 | 7 | 1×2,089, 60×7 | PAF text | Byte match |
| S10 | 16.2.0/bd2f2d7d6f9 | 11.96 | 10.03 | 1 / 1 | 62 | 1×22,430, 60×62 | Binary AMR and hydro fields | Byte match |
| H1 | 16.2.0/bd2f2d7d6f9 | 30.02 | 30.21 | 1 / 1 | 0 | 1×368,129 | 17-digit matrix text | Byte match, site present, no region ran (guard) |
| H2 | 16.2.0/bd2f2d7d6f9 | 9.62 | 9.99 | 1 / 1 | 150 | 1×192,867, 60×150 | Binary FP64 solution | Byte match |
| H3 | 16.2.0/bd2f2d7d6f9 | 1.85 | 1.88 | 1 / 1 | 0 | — | Binary RNG sequence and integer text | Byte match, no parloops site |
| H4 | 16.2.0/bd2f2d7d6f9 | 10.90 | 10.92 | 1 / 1 | 0 | — | Integer counts and 17-digit π estimate | Byte match, no parloops site |
| H5 | 16.2.0/bd2f2d7d6f9 | 5.26 | 4.73 | 1 / 1 | 15 | 1×18, 60×15 | Binary FP32 spectrum | Byte match |
| H6 | 16.2.0/bd2f2d7d6f9 | 35.27 | 41.69 | 1 / 1 | 121,856 | 1×7,665,664, 60×121,856 | Decoded Y4M | Byte match |
| H7 | 16.2.0/bd2f2d7d6f9 | 4.05 | 4.13 | 1 / 1 | 0 | 1×7 | JPEG and decoded PPM | Byte match, site present, no region ran (guard) |
| H8 | 16.2.0/bd2f2d7d6f9 | 12.50 | 13.38 | 1 / 1 | 321 | 1×1,034,120, 60×321 | Opus packets and decoded PCM | Byte match |
| H9 | 16.2.0/bd2f2d7d6f9 | 3.71 | 3.78 | 1 / 1 | 0 | 1×1 | 9-digit FP32 FIR and response | Byte match, site present, no region ran (guard) |
| H10 | 16.2.0/bd2f2d7d6f9 | 20.77 | 21.25 | 1 / 1 | 84 | 1×8,804, 60×84 | Generated text | Byte match |
| H11 | 16.2.0/bd2f2d7d6f9 | 28.82 | 28.88 | 1 / 1 | 1 | 1×2,694, 60×1 | Binary body transforms | Byte match |
| C1 | 16.2.0/bd2f2d7d6f9 | 12.17 | 17.55 | 1 / 1 | 131 | 1×22,503,694, 60×131 | 17-digit fit parameters | Byte match, pricing loss (+44.2% wall time) |
| C2 | 16.2.0/bd2f2d7d6f9 | 17.76 | 17.72 | 1 / 1 | 28 | 1×129,075, 60×28 | 17-digit eigenvalues | Byte match |
| C3 | 16.2.0/bd2f2d7d6f9 | 12.69 | 12.69 | 1 / 1 | 217 | 1×1,090, 60×217 | Binary FP32 PFM | Byte match |
| C4 | 16.2.0/bd2f2d7d6f9 | 14.78 | 15.09 | 1 / 1 | 4 | 1×1,356, 60×4 | Traversal order text | Byte match |
| C5 | 16.2.0/bd2f2d7d6f9 | 9.05 | 12.16 | 1 / 1 | 129 | 1×18,497,664, 60×129 | Integer classification labels | Byte match, pricing loss (+34.4% wall time) |
| C6 | 16.2.0/bd2f2d7d6f9 | 10.48 | 11.42 | 1 / 1 | 10 | 1×5,437, 60×10 | Full-precision model and predictions | Byte match |
| C7 | 16.2.0/bd2f2d7d6f9 | 14.96 | 15.69 | 1 / 1 | 1,161 | 1×2,020,841, 60×1,161 | 17-digit option values | Byte match |
| C8 | 16.2.0/bd2f2d7d6f9 | 13.53 | 13.74 | 1 / 1 | 20 | 1×26, 60×20 | Round-trip JSON bytes | Byte match |
| B1 | 16.2.0/bd2f2d7d6f9 | 3.07 | 3.31 | 1 / 1 | 0 | 1×1,740,672 | LZ4 and decoded bytes | Byte match, site present, no region ran (guard) |
| B2 | 16.2.0/bd2f2d7d6f9 | 8.55 | 8.57 | 1 / 1 | 0 | — | BLAKE3 digest | Byte match, no parloops site |
| B3 | 16.2.0/bd2f2d7d6f9 | 13.68 | 13.70 | 1 / 1 | 0 | 1×8,193 | Ed25519 signatures | Byte match, site present, no region ran (guard) |
| B4 | 16.2.0/bd2f2d7d6f9 | 5.67 | 5.99 | 1 / 1 | 0 | — | Matched lines with positions | Byte match, site present, no region ran (input path) |
| B5 | 16.2.0/bd2f2d7d6f9 | 2.44 | 2.44 | 1 / 1 | 0 | — | Parsed JSON records | Byte match, site present, no region ran (input path) |
| B6 | 16.2.0/bd2f2d7d6f9 | 11.54 | 11.59 | 1 / 1 | 1 | 1×523,265, 60×1 | Integer group totals | Byte match |
| B7 | 16.2.0/bd2f2d7d6f9 | 17.69 | 14.70 | 1 / 1 | 0 | — | Ordered database records | Byte match, site present, no region ran (input path) |
| B8 | 16.2.0/bd2f2d7d6f9 | 8.11 | 8.11 | 1 / 1 | 0 | — | Frequencies and record counts | Byte match, site present, no region ran (input path) |
| B9 | 16.2.0/bd2f2d7d6f9 | 1.86 | 1.90 | 1 / 1 | 0 | 1×2 | Decoded BFD packets | Byte match, site present, no region ran (guard) |
| B10 | 16.2.0/bd2f2d7d6f9 | 3.70 | 3.76 | 1 / 1 | 0 | — | Parsed HTTP requests | Byte match, no parloops site |
| G1 | 16.2.0/bd2f2d7d6f9 | 7.26 | 7.56 | 1 / 1 | 0 | 1×1,731 | Binary FP64 solution | Byte match, site present, no region ran (guard) |
| G2 | 16.2.0/bd2f2d7d6f9 | 12.87 | 13.21 | 1 / 1 | 0 | 1×1,078,878 | Binary FP64 concentrations | Byte match, site present, no region ran (guard) |
| G3 | — | — | — | — | — | — | Libxc example | Excluded, crash with GCC-KNC and GCC 5.1.1 |
| G4 | 16.2.0/bd2f2d7d6f9 | 1.42 | 2.39 | 1 / 1 | 4 | 1×1,324,474, 60×4 | 17-digit solver arrays and status | Byte match, pricing loss (+68.3% wall time) |
| G6 | 16.2.0/bd2f2d7d6f9 | 6.58 | 6.54 | 1 / 1 | 0 | — | Binary FlatBuffer | Byte match, no parloops site |
| G7 | 16.2.0/bd2f2d7d6f9 | 11.73 | 11.96 | 1 / 1 | 0 | 1×852,022 | Glyph IDs, clusters and positions | Byte match, site present, no region ran (guard) |
| G8 | 16.2.0/bd2f2d7d6f9 | 2.74 | 2.80 | 1 / 1 | 0 | 1×1,101 | Parsed inventory, 17-digit prices | Byte match, site present, no region ran (guard) |

## S16-215 C, B and G corpus timing

Both arms use the same GCC 16.2.0 `bd2f2d7d6f9` build as S16-214, per the lead's compiler decision. The `knc` head advanced to `cff917ac90bfb` before this round. The intervening changes concern IMCI intrinsic headers (S16-198/199/206), `-mphinix` (S16-223), opt-in prefetch (S16-221), and optional x87 precision startup files (S16-213). The workload recipes exercise the portable code paths with those options disabled. A differing capture is replayed in the original executables with S16-233's 53-bit x87 constructor preloaded in both arms.

The libsodium recipe skips intrinsic probes in its portable `--disable-asm` build. The PHINIX site check covers every executable in B8's pipeline and the shared solver libraries in G4. G2 captures the complete FP64 species state at each output step, and G4 captures its solver vectors as 17-digit text.

The N12 preflight matched in both arms and counted 4,500 multithreaded regions, all at 60 workers. All eleven C/B/G jobs and all three follow-up jobs completed with zero infrastructure failures. Each arm timed one workload invocation and the runner ran one untimed serial repeat per pair. Twelve C/B/G pairs had both arms in the 10–60 s band, and all 24 cleared the 1 s floor. Native evidence is in `.work/_shared/S16-215/card-logs/` (`preflight.log`, `c-group-{1..3}.log`, `b-group-{1..7}.log`, `g-group-1.log`, `followup-{1,2}.log` and `g2-duration.log`).

The C1 row uses the 4,096-copy fixture in `followup-1.log`, which supersedes the 256-copy run at 0.80 s serial and 1.45 s par60 in `c-group-1.log`. Both runs entered 131 multithreaded regions. Guard fallbacks rose from 1,406,734 to 22,503,694 as the par60 wall-time penalty grew from 0.65 s to 5.38 s. That pattern makes cumulative guard overhead a plausible contributor. The wall times combine guard costs, team start and other execution costs. C1, C5 and G4 are pricing losses to check in S16-145 after S16-226's first-fork pricing change.

B8's initial run lost the report when `sort` closed stderr before PHINIX's exit callback. Keeping stderr open while reporting recovered the counters for the 8.11 s rerun. G2's earlier runs used the five-day horizon set by `Initialize()`, which overwrote the driver's duration. The corrected recipe assigns the 120-day horizon after initialization. In `g2-duration.log` both arms captured 1,820,792 identical bytes, covering 2,881 snapshots of 79 FP64 concentrations, at 12.87 s serial and 13.21 s par60.

### Model

The useful work is one scaled input per workload. These changes size fixtures and upgrade comparators, with no compiler or kernel optimization. Hot-region shares and the card's per-pair startup costs are unknown. There is no Amdahl or hardware-utilization estimate for these end-to-end timings.

For sizing, let `t_ref` be the reference serial wall time per process invocation and `t0` the unknown fixed process and fixture setup cost. The table uses S16-212 timings except where indicated. The prediction for `k` times the work is `t0 + k × (t_ref − t0)` if per-unit cost is unchanged. For `k ≥ 1` and `0 ≤ t0 ≤ t_ref`, `k × t_ref` is the conditional upper endpoint of that model. Larger working sets, solver iteration counts, changed compiler behavior and parallel guards can all change the cost per unit.

| Workload | Reference serial seconds/invocation | Work term and sizing | Model upper endpoint |
| --- | ---: | --- | ---: |
| C2 Spectra | 0.87 | Dense work scales with `n²` per matrix-vector pass, 1,000 to 4,096 | 14.6 s at the same iteration count |
| C3 pbrt | 6.44 | Same samples per pixel, 384 × 288 instead of 256 × 192 | 14.5 s |
| B2 BLAKE3 | 0.50 | Hash 24 copies of each input block in one stream | 12.0 s, includes the old input-read cost |
| B4 PCRE2 | 2.79 | Scan 144/64 times as many records | 6.28 s |
| B6 QuickJS | 2.99 | Parse and group four times as many JSON records | 12.0 s |
| G1 CLAPACK | 0.89 | Factorization scales with `n³`, order 704 to 1,728 | 13.2 s |
| G2 KPP | 0.58 (S16-215 five-day run) | 2,881 hourly snapshots over 120 days versus 121 over five days | 13.8 s at the same cost per snapshot |
| G4 acados | 0.13 | 800 versus 20 stages, with the same state dimensions and horizon time | 5.38 s at the same iteration count and linear stage scaling |

C1, C4, B3, B9, G6 and G8 were startup-sensitive at the previous scale. C1's increase from 256 to 4,096 copies of the observations gave a modeled serial upper endpoint of 12.8 s and a measured time of 12.17 s. G2's measured serial time of 12.87 s is within its 13.8 s sizing estimate.
