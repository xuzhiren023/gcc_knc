# Development corpus candidates (2026-12-01): list for owner approval

Status: proposal only. Nothing has been downloaded. Facts come from a candidate search and an independent
verification pass that read only public project, license and release pages. "From memory" marks a claim that no
public page confirmed; it must be checked when the source is staged. Stratum B was completed in a second candidate
and verification round on the same day, under the same rules.

Owner's request (2026-12-01): "Make sure you cover all type of code that will use gcc to compile." Owner's directive
(2026-12-01): "most of code gcc-knc encountered in real life will be code written primarily for x64, even optimized
for them, not for knc. So our gcc-knc needs to enable optimization for x64 program." Stratum definitions:
[code-style-coverage.md](code-style-coverage.md); population V rules: ADR-0020 section 3.

## 1. Summary

**Recommendation: approve 60 programs across all six strata. 41 of them (68%) are ordinary x64-era code that
carries x64-specific features, and 30 of those ship hand SIMD, assembly or CPU dispatch with a portable fallback
that a k1om build must take. The listed downloads total about 0.43 GB; counting repository-size upper bounds for
projects with no published archive size, the total is at most about 1.0 GB, before the heavy dependencies listed
below.**

| Stratum | Recommended | Alternates | Languages (recommended) | Domains covered |
| --- | --- | --- | --- | --- |
| N naive/untuned (most important) | 13 | 2 | C 9, C++ 2, Fortran 2 | scientist MD and heat code, legacy F77/F90 chemistry and groundwater, student C++ algorithms, image filters, amateur path tracer, bioinformatics DP, from-scratch ML (MLP, transformer), audio effects, x64-"optimized" amateur code |
| S scientific | 10 | 2 | Fortran 4, C 3, C++ 3 | LBM CFD (C++ and Fortran 2008), SPH, N-body, climate radiation, FEM, stiff ODE, geospatial raster, production read aligner, AMR cosmology |
| H tuned HPC and libraries | 11 | 5 | C 8, C++ 3 | BLAS-like, AMG sparse solver, RNG (recurrence and counter-based), FFT, AV1 and JPEG codecs, audio codec, SDR DSP, quantized LLM inference, 2D physics (SIMD) |
| C abstraction-heavy C++ | 8 | 0 | C++ 8 (C++11 to C++20) | Eigen solvers (2), renderer, generic graph library, DNN training, gradient boosting, finance framework, JSON library |
| G generated code | 8 | 3 | C 6, C++ 2 | f2c LAPACK, chemistry-kinetics generator, Maple-generated DFT functionals, CasADi/MPC codegen, Halide C backend, FlatBuffers codegen, Ragel/table output, flex/bison front end |
| B branch-heavy | 10 | 4 | C 8, C++ 2 | LZ4 compression, BLAKE3 hashing, libsodium crypto, PCRE2 regex, simdjson SIMD JSON, QuickJS interpreter, LevelDB key-value store, coreutils sort and text tools, tcpdump/libpcap offline packet decoding, picohttpparser HTTP parser (kernel) |
| **Total** | **60** | **16** | **C 34, C++ 20, Fortran 6** | |

How x64-specific the recommended set is (owner's directive):

| x64 character | Count | Programs |
| --- | --- | --- |
| Hand SIMD, assembly or CPU dispatch (with a portable path) | 30 | CSC heat, Netpbm, FastGaussianBlur, c-ray, minimp3, OpenLB, REBOUND, MFEM, minimap2, BLIS, SFMT, Random123, PFFFT, dav1d, libjpeg-turbo, Opus, liquid-dsp, llama.cpp, Box2D, Ceres, Spectra, dlib, LightGBM, acados, Halide output, flatcc, BLAKE3, libsodium, simdjson, picohttpparser |
| Threading sized for x64 desktops/servers only | 11 | llama2.c, Phantom, ecRad, SUNDIALS, RichDEM, AMGCL, pbrt-v3, NWGraph, KPP (host-model pattern), LZ4, coreutils sort (its wc/cksum CPU dispatch is from memory, not yet confirmed) |
| No x64-specific feature | 19 | Moldy, MOPAC7, MODFLOW, TheAlgorithms, seq-align, genann, SoX, BGK2D, RAMSES, CLAPACK, Libxc, HarfBuzz, libconfig, QuantLib, nlohmann/json, PCRE2 (JIT off), QuickJS, LevelDB, tcpdump/libpcap |

**Main x64 finding for the compiler, not only the corpus.** k1om GCC defines `__x86_64__` but not `__SSE__` or
`__SSE2__`. Seven candidates assume "x86-64 implies SSE2" and select SIMD code from `__x86_64__` alone: bundled
`stb_image.h` (CSC heat, FastGaussianBlur, c-ray), minimp3 (where the auto-defined `MINIMP3_ONLY_SIMD` can
silently compile out the generic path, giving wrong PCM rather than a build error), Box2D v3, BLAKE3, and the
alternate zstd. Each has a documented switch (`STBI_NO_SIMD`, `MINIMP3_NO_SIMD`, `BOX2D_DISABLE_SIMD`,
`BLAKE3_NO_SSE2`..., `ZSTD_DISABLE_ASM`). Recommendation: record for every corpus program whether it builds
**unedited** with GCC-KNC, which switch was needed, and whether the portable path it took is the one autopar and the
vectorizer then improve. "Builds and runs the x64 program unchanged" is the first thing the owner's directive asks of
GCC-KNC, before any speedup. Stratum B adds three more forms of the same problem: simdjson compiles
westmere/haswell/icelake kernels with target attributes whenever `__x86_64__` is set and picks one by CPU detection
(the build fails if GCC-KNC rejects those target pragmas; `-DSIMDJSON_IMPLEMENTATION_ICELAKE=0` and the HASWELL and
WESTMERE equivalents leave the fallback kernel); coreutils wc and cksum (from memory) build AVX2/PCLMUL kernels
when a configure probe accepts `-mavx2`/`-mpclmul` and must then be rejected at run time on k1om; picohttpparser
selects its SSE4.2 path from `__SSE4_2__`, so k1om takes the scalar path with no switch.

Shipped parallelism usable as a manual reference: OpenMP in 15 programs (FastGaussianBlur, llama2.c, OpenLB,
BGK2D, Phantom, REBOUND, ecRad, MFEM, SUNDIALS, RichDEM, BLIS, AMGCL, llama.cpp, LightGBM, Spectra via Eigen),
pthread, std::thread, task or TBB pools in 12 (c-ray, minimap2, dav1d, Box2D, Ceres, pbrt-v3, dlib, LZ4, NWGraph,
simdjson parse_many, LevelDB compaction, coreutils sort --parallel). No program needs MPI. Fortran 2008: BGK2D (DO CONCURRENT); Fortran 2003: ecRad,
Phantom.

Download size by stratum (decimal MB from release pages; "bound" = GitHub repository size used as an upper bound
where no archive size is published; tag archives are usually smaller):

| Stratum | Listed | Upper-bound additions | Largest items |
| --- | --- | --- | --- |
| N | 179.7 MB | small unlisted repos | TinyStories stories42M model 167 MB (shared with llama.cpp) |
| S | 39.3 MB | 233.8 MB | RAMSES repo 102.6, ecRad repo 50.8 (includes test data) |
| H | 14.3 MB | small unlisted repos | Opus 10 MB |
| C | 136.1 MB | 19.0 MB | jeopardy.json 55.6, LightGBM complete source 27.6, dlib 20 |
| G | 28.0 MB | 303.7 MB | Halide repo 211.2, acados repo 56.6 |
| B | 34.1 MB | 2.0 MB (LevelDB 1.8, picohttpparser 0.2) | simdjson amalgamation 14.4, coreutils 6.4, QuickJS extras 5.8 |
| **Total** | **about 432 MB** | **about 558 MB** | **at most about 0.99 GB** |

Not in that total (sizes not published or not yet chosen): Boost headers (QuantLib; AMGCL only if its stock
driver is used), netCDF-C and netCDF-Fortran (ecRad), oneTBB (NWGraph), gflags (Ceres examples), SIMDe (minimap2
submodule), LLVM for the host-side Halide generator, an AV1 encoder or conformance streams (dav1d), one BAL problem
(Ceres), one pbrt-v3 scene, one OFL font (HarfBuzz), MNIST mirror (dlib, counted at 11 MB), the BLAKE3 tag
archive, and LevelDB's googletest and benchmark submodules (db_bench links gtest at tag 1.23).

**Not covered, and why:**

- **B suite overlaps kept, not excluded:** simdjson (pts/simdjson) and LevelDB (pts/leveldb, 1.23) have Phoronix
  Test Suite profiles. Rule 2 keeps out only SPEC CPU and GAP by default, so both stay recommended with the overlap
  recorded; if V will draw on Phoronix, the JSON and key-value cells fall back to partial (LMDB is the unverified
  key-value alternate). Lua went to the alternates because it is in the LLVM test-suite and QuickJS covers the cell.
- **B compression, one of two slots:** zstd (SPEC CPU 2026 777.zstd_r) is an alternate and XZ Utils (SPEC CPU 2026
  801.xz_s, built from 5.8.1) is dropped, because SPEC CPU 2026 is a likely source of population V.
- **N naive finance:** no well-licensed naive option-pricing program was found; the one candidate has no license file.
- **C physics engine:** Box2D v3 turned out to be C17 data-oriented SIMD code and moved to H. A C++ engine other
  than Bullet still needs a candidate.
- **C finance framework with a thread pool:** QuantLib is the realistic framework, but its parallelism is external;
  the cell is partly covered.
- **Production MD with x64 SIMD kernels:** GROMACS is the canonical case but is an alternate (old version in SPEC
  CPU2006, current in PRACE UEABS).

## 2. Recommended set (60 programs)

Each stratum has two tables: identity (what to download) and use (how it will run and why it matters). "x64 /
k1om path" records the owner's criterion: x64-specific features and the portable path a k1om build takes.

### 2.1 Stratum N: naive and untuned code (13)

| # | Program, version | Domain | Language | License | Archive size | Official URL | Dependencies |
| --- | --- | --- | --- | --- | --- | --- | --- |
| N1 | Moldy 2.12g | rigid-molecule MD written by a physicist (globals, Ewald, link cells) | C89 | GNU GPL, version not stated on the page; read COPYING when staged | moldy-2.12g.tar.gz 384,995 B | https://ccl.net/cca/software/SOURCES/C/moldy/moldy.README.shtml | make; build with USE_XDR off (glibc 2.32+ has no sunrpc) or with libtirpc |
| N2 | CSC Summer School 2D heat (serial version), tag summerschool-2026 | explicit 5-point heat stencil, teaching code, C/Fortran twin | C and Fortran 90 (check whether the tag's C version is now C++) | code MIT, text CC BY 4.0 | release asset sizes not shown | https://github.com/csc-training/summerschool | bundled stb_image/stb_image_write (no libpng) |
| N3 | MOPAC7 (1993 public-domain edition, CCL F77 original) | semi-empirical quantum chemistry, COMMON blocks, compiled array limits | Fortran 77 | Public domain (US Government work) | mopac7.tar.Z 606,379 B, plus mopac7-linux.diff.Z bug-fix patch (size not listed) | https://ccl.net/cca/software/LINUX/mopac7/ | gfortran (flags such as -std=legacy, -fno-automatic untested) |
| N4 | MODFLOW-2005 1.12.00 | USGS groundwater finite differences, fixed-form early F90 | Fortran 77/90 plus C (GMG) | USGS public domain, CC0 1.0 waiver (USGS software rights notice) | MF2005.1_12u.zip 6.4 MB | https://www.usgs.gov/software/modflow-2005-usgs-three-dimensional-finite-difference-ground-water-model | gfortran, C compiler |
| N5 | TheAlgorithms/C-Plus-Plus, pinned master commit | student C++: vector-of-vector matrices, Floyd-Warshall, Dijkstra, union-find, numerical methods | C++17 | MIT (code) | no releases; snapshot size not listed | https://github.com/TheAlgorithms/C-Plus-Plus | C++17 library, CMake |
| N6 | Netpbm 10.86.51 (super-stable) | hobbyist per-pixel filters (pnmconvol, pamgauss, pamscale, pamedge, pamflip) | C89 | mixed per program (doc/copyright_summary); record per chosen program | netpbm-10.86.51.tgz 2.9 MB | https://netpbm.sourceforge.net/ | GNU make, Perl, flex; BUILD_CC for host generator tools |
| N7 | FastGaussianBlur v1.2 | desktop-tuned box-blur Gaussian, OpenMP | C++17 | MIT | no releases; snapshot | https://github.com/bfraboni/FastGaussianBlur | bundled stb_image; OpenMP optional |
| N8 | c-ray v0.6.2 (vkoskiv; not the Phoronix c-ray) | amateur path tracer, BVH, pthread pool | C99 | MIT | pre-release with 4 assets, sizes not shown | https://github.com/vkoskiv/c-ray | CMake at this tag; bundled lodepng, stb_image, cJSON, pcg; SDL2 off |
| N9 | seq-align (noporpoise), pinned master commit dc419887 (replaces ClustalW, owner 2026-12-01) | pairwise Needleman-Wunsch, Smith-Waterman and LCS DP with affine gaps, one-person project | C99 | Public domain (Unlicense text in README; submodules string_buffer, seq_file, sort_r also state public domain) | snapshot 64,718 B plus submodule snapshots 27,335 + 29,070 + 4,344 B | https://github.com/noporpoise/seq-align | make; zlib (seq_file gzip input); links -lpthread; submodules libs/string_buffer 5a4f5ef9, libs/seq_file 150b2b04, libs/sort_r 1eb3da59 |
| N10 | genann, pinned master commit | from-scratch MLP with backprop | C99 | zlib | no releases; single .c/.h | https://github.com/codeplea/genann | libm only |
| N11 | llama2.c (run.c), pinned commit | one-file transformer inference | C99, OpenMP optional | MIT | repo 1.3 MB; model stories42M.bin 167 MB (Hugging Face karpathy/tinyllamas, MIT) | https://github.com/karpathy/llama2.c | libc, libm |
| N12 | SoX 14.4.2 | hobbyist-written FIR/IIR filters, reverb, resampling | C89 | sox program GPL-2 (or later, check headers), libsox LGPL-2.1 (or later, check) | sox-14.4.2.tar.bz2 935.4 kB | https://sourceforge.net/projects/sox/files/sox/ | autotools with all optional format libraries off; may need a newer config.sub for k1om |
| N13 | minimp3, pinned master commit | header-only MP3 decoder with SSE2/NEON intrinsics | C89/C99 | CC0-1.0 | no releases | https://github.com/lieff/minimp3 | none |

| # | Workload and input | Output check | Why it matters for autopar | x64 / k1om path | KNC risks |
| --- | --- | --- | --- | --- | --- |
| N1 | bundled control files (argon, water, tip4p, mgclh2o, quartz, clay); scale molecules and steps | printed energies, temperatures, pressures; Ewald and force sums need serial order for bitwise match | site-pair force scatter-add, per-k Ewald sums, per-molecule integrator loops: must refuse or keep order on FP reductions | none; its old -DPARALLEL path targets Cray/Convex, not x64 | XDR on modern glibc; check fixed RNG seed in control file |
| N2 | grid and steps on the command line (course uses 2000^2 to 4000^2) | final average temperature; stencil is order-free, final average kept serial | clean stencil in a serial time loop; C/Fortran twin of one algorithm | bundled stb_image picks SSE2 from `__x86_64__`; build with `-DSTBI_NO_SIMD` | trainer-written, so a mild N case; confirm serial-code location in the 2026 layout |
| N3 | molecule .dat decks written from public structures (50-100 atoms, MNDO/AM1/PM3 SCF with optimisation) | formatted .out text; exact match needs serial reduction order | Fock build over atom pairs into packed triangles, Householder/QL, COMMON-block aliasing | none | needs the CCL patch; SAVE semantics assumed |
| N4 | bundled samples scaled to e.g. 1000x1000x3 with PCG2 | listing heads, budget and binary head file (parse records) | assembly loops with IBOUND branches are legal; SIP is an ordered recurrence; PCG dot products are reductions | none | no SOR package in MF2005; product no longer maintained |
| N5 | constructed drivers per chosen file (Floyd-Warshall n=2000, LU n=1500, NN epochs); pick files before any run | asserts plus printed results; integer graph results exact | genuine student C++; legal Floyd-Warshall i/j nest inside serial k; Dijkstra and union-find must be refused | essentially none | drivers are constructed: mark them as such (as with Q2) |
| N6 | inputs generated by Netpbm itself with fixed seed (pgmnoise, ppmforge, pamseq) at about 8000x8000 | `cmp` of output images | row-streaming per-pixel loops between pnm_readpamrow/pnm_writepamrow calls | pamflip SSE2 transpose only with WANT_SSE=Y (default N, guarded by `__SSE2__`): scalar path by default | Perl-driven configure for cross builds |
| N7 | generated 16-64 Mpixel PNM, several sigmas/passes | output bytes; per-pixel independent, bitwise | does autopar rediscover the author's row parallelism; does desktop-sized OpenMP scale to 244 threads | OpenMP and block transposition tuned on a Ryzen 7 2700X; stb_image SSE2 hazard (`-DSTBI_NO_SIMD`) | templates give mild C character |
| N8 | bundled JSON scenes; scale resolution and samples | output image; v0.6.2 adds deterministic renders (verify per-pixel seeds) | per-pixel loops behind function pointers and recursion; must not break RNG stream order | pthread pool sized from host core count; stb_image SSE2 hazard | old pre-release tag vs moved master: decide which to stage |
| N9 | pairwise Needleman-Wunsch/Smith-Waterman alignments (bin/needleman_wunsch, bin/smith_waterman with --file) over a seeded generated sequence set (generator and seed recorded in the manifest) | alignment text and integer scores byte-exact | pairs are independent but the tool reads, aligns and prints each pair in a streaming loop; the three affine-gap DP matrices have only wavefront parallelism; matrix init loops are legal; traceback is serial | none found (no SIMD, no x86 macros in src/) | needs zlib built for k1om; libs/Makefile names a bit_array target that has no submodule (check at staging); unmaintained since 2017 |
| N10 | example4 (Iris) scaled by hidden size and epochs in a driver | printed accuracy/weights; fix the seed (examples may seed from time) | per-neuron dot products parallel; sample loop is ordered SGD | none | tiny defaults; scaling is all constructed |
| N11 | stories42M at temperature 0, fixed seed, 256-1024 tokens | generated text and token ids; row-parallel matmul is bitwise equal to serial | does autopar find the matmul rows and attention heads the author marked by hand | `#pragma omp` with host-core thread count; `runomp` target is clang `-Ofast -march=native` (use plain -O3) | model must fit card memory (it does, 167 MB) |
| N12 | `sox -n` synth (seeded with -R) then IIR, sinc FIR, reverb, rate, echo over 10-60 minutes of 48 kHz audio | output WAV bytes; dither off (-D) | FIR (legal) next to IIR recurrences (illegal) in one program | none known; optional OpenMP channel mode (from memory) | 2015 autotools; known input-parsing CVEs irrelevant for synthetic input |
| N13 | long MP3 generated once on the host, or repeated conformance vectors | PCM vs reference vectors (PSNR > 96 dB) and serial vs parallel bitwise | serial frame loop; only short inner loops: tests that autopar does no harm | SSE2 path keyed on `__x86_64__`; `MINIMP3_ONLY_SIMD` auto-defined; must build with `-DMINIMP3_NO_SIMD` and check output | most dangerous x64 assumption on the list: silent wrong output possible |

### 2.2 Stratum S: scientific code (10)

| # | Program, version | Domain | Language | License | Archive size | Official URL | Dependencies |
| --- | --- | --- | --- | --- | --- | --- | --- |
| S1 | OpenLB 1.9.0 (2025-12-18) | lattice Boltzmann CFD (lid-driven cavity, Poiseuille) | C++20 in practice (forum configs; not officially stated) | GPL-2.0-or-later | olb-1.9r0.tgz 5.3 MB | https://www.openlb.net/download/ (Zenodo 10.5281/zenodo.17899765) | C++20 compiler, make; MPI/OpenMP/CUDA optional |
| S2 | BGK2D, pinned main commit | 2D LBM, DO CONCURRENT backend | Fortran 2008 | MIT (file named `MIT` at repo root, Giorgio Amati 2023) | no releases; repo 32.8 MB (bound) | https://github.com/gamati01/BGK2D_GPU | gfortran |
| S3 | Phantom v2026.0.1 | astrophysical SPH with kd-tree and self-gravity | Fortran 90/2003, OpenMP | GPL-3.0-or-later with a section 7 term (keep the name "Phantom") | phantom-v2026.0.1.tar.gz 12,450,215 B | https://github.com/danieljprice/phantom | gfortran; MPI, HDF5 optional |
| S4 | REBOUND 5.2.3 | N-body gravity, Barnes-Hut tree, collisions | C99 | GPL-3.0-or-later | no source asset; repo 35.8 MB (bound) | https://github.com/hannorein/rebound | none |
| S5 | ecRad 1.8.0 (2026-11-25; facts checked on 1.7.2) | ECMWF atmospheric radiation, offline column driver | Fortran 2003, OpenMP | Apache-2.0; ifsrrtm/ BSD-3-Clause (AER) | no assets; repo 50.8 MB (bound, includes test data) | https://github.com/ecmwf-ifs/ecrad | netCDF-Fortran and netCDF-C (classic format), cross-built for k1om |
| S6 | MFEM 4.10 (serial build) | finite elements, AMR, PCG/GMRES | C++17 | BSD-3-Clause | mfem-4.10.tgz 4.8 MB | https://mfem.org/download/ | C++ compiler only (`make serial`) |
| S7 | SUNDIALS 7.9.0: CVODE 7.9.0 and ARKODE 6.9.0 | stiff ODE (BDF), additive Runge-Kutta, Krylov | C99, CMake | BSD-3-Clause | cvode-7.9.0.tar.gz 5,309,050 B; arkode-6.9.0.tar.gz 11,207,186 B | https://github.com/LLNL/sundials/releases | CMake, C compiler |
| S8 | RichDEM, pinned commit (no release since 2024) | terrain: depression filling, flow, slope/curvature | C++11/14 | GPL-3.0 | repo 11.8 MB (bound) | https://github.com/r-barnes/richdem | CMake; GDAL off; small driver over the header core |
| S9 | minimap2 2.31 | production long/short-read aligner | C99, pthreads | MIT | minimap2-2.31.tar.bz2 187,931 B | https://github.com/lh3/minimap2 | zlib; SIMDe submodule at a pinned commit (MIT) |
| S10 | RAMSES tag 2026.05 | AMR hydro plus particle-mesh N-body | Fortran 90 with -cpp | CeCILL v2.0 | no assets; repo 102.6 MB (bound) | https://github.com/ramses-organisation/ramses | gfortran (MPI=0) |

| # | Workload and input | Output check | Why it matters for autopar | x64 / k1om path | KNC risks |
| --- | --- | --- | --- | --- | --- |
| S1 | cavity2d/cavity3d at resolution N, fixed steps; no data download | console energy/density statistics and VTK fields, serial CPU_SISD bitwise | collide-and-stream stencil over runtime blocks; built-in OpenMP/MPI block decomposition is a manual reference | CPU_SIMD backend with AVX2/AVX-512 wrappers; portable CPU_SISD is the k1om path | heavy template compile on the cross compiler; C++20 libstdc++ for k1om |
| S2 | lid-driven cavity at 2048^2 or more, generated input | probe, diagnostic and field files from the SERIAL backend | Fortran 2008 cell: DO CONCURRENT and array loops; SERIAL backend is the autopar input | none (GPU-first code, weak on the x64 criterion) | experimental code; default single precision |
| S3 | phantomsetup built-in setups (sedov, disc) at 1e5-1e6 particles | dumps and .ev log; gather-based forces are deterministic | irregular neighbour gathers over a tree; own OpenMP build is a manual reference | OpenMP `schedule(runtime)`, x64 cache-tuned tree parameters, per-SYSTEM -march/-xHost flags (need a k1om SYSTEM entry) | OMP_STACKSIZE and memory per thread (from memory) |
| S4 | C examples (self-gravitating disc, shearing sheet) at 1e4-1e5 particles | binary snapshots or printed positions bitwise; tolerance only for its OpenMP tree reference | O(N^2) gravity outer loop parallel; IAS15 adaptive integrator must be left alone | WHFast512 AVX-512 behind an opt-in flag; -march=native in Makefile.defs (to check) | flag names unverified |
| S5 | `ecrad` on test/ifs (with REFERENCE output) and test/i3rc; replicate columns | output netCDF fluxes compared variable by variable | independent columns with deep call trees, lookup tables, branchy cloud logic; `OMPFLAG=-DNO_OPENMP` gives the plain input | OpenMP column blocks sized for x64 | netCDF cross-build is the only non-trivial library on the list; confirm 1.8.0 build interface |
| S6 | ex1/ex2 on bundled meshes; refinements and order on the command line | sol.gf bitwise; residual norms | assembly scatter-add conflicts, CSR SpMV, ordered CG dots | linalg/simd has x86 m128/m256/m512 paths, default `MFEM_USE_SIMD=NO` (portable AutoSIMD); OpenMP backend optional | templates give C character |
| S7 | cvDiurnal_kry, cvAdvDiff_bnd, cvRoberts_dns, ark_brusselator1D; enlarge MX/MY by local source edit | solution and integrator statistics; our own serial run is the reference once sizes change | data-dependent trip counts; parallel RHS/Jacobian loops, serial band LU | NVECTOR_OPENMP/PTHREADS modules sized for desktops | low |
| S8 | public-domain DEM tiles or a seeded fractal DEM, 10k x 10k | output rasters cell by cell | per-cell window ops parallel; Priority-Flood priority queue is a negative case | OpenMP pragmas (not confirmed) | GDAL-free I/O needs a driver; unmaintained since 2024 |
| S9 | reads simulated by a local script from a public or generated genome | PAF/SAM in input order, byte-exact, -t 1 vs autopar/-t N | pthread pipeline and data-dependent chaining DP; does GCC-KNC use a code base that ships its own threads and SIMD | SSE2/SSE4.1 ksw2 kernels with runtime CPUID dispatch; no plain-C build: Makefile.simde still passes -msse2/-msse4.1, so a local Makefile change lets SIMDe fall back to scalar | medium build risk (a modification, not a supported configuration) |
| S10 | Sedov, Sod, collapse namelists; NDIM=2 or 3 at build time | output snapshots bitwise; conservation lines | CIC deposition scatter, embarrassingly parallel particle push, multigrid relaxation over AMR octs; serial build has no OpenMP at all | none; default flags -O3 -flto -fwhole-program (tests LTO on k1om) | memory per level; cosmology ICs need FFTW elsewhere, so use non-cosmological tests |

### 2.3 Stratum H: tuned HPC and libraries (11)

| # | Program, version | Domain | Language | License | Archive size | Official URL | Dependencies |
| --- | --- | --- | --- | --- | --- | --- | --- |
| H1 | BLIS 2.1, `generic` configuration | BLAS-like dense linear algebra | C99 | BSD-3-Clause | no assets; tag archive (measure) | https://github.com/flame/blis | GNU make, bash, Python, Perl; pthreads at link time |
| H2 | AMGCL 1.5.1 | algebraic multigrid with Krylov solvers | C++11 header-only | MIT | tag archive (measure) | https://github.com/ddemidov/amgcl | our own driver with AMGCL_NO_BOOST, or cross-built Boost.program_options for the stock solver |
| H3 | SFMT 1.5.1 | SIMD Mersenne Twister (recurrence) | C99 | BSD-3-Clause (Hiroshima University, University of Tokyo) | not listed (small) | https://www.math.sci.hiroshima-u.ac.jp/m-mat/MT/SFMT/index.html | libc |
| H4 | Random123 v1.14.0 | counter-based RNG (Philox, Threefry) | C and C++ header-only | BSD-3-Clause | tag archive (small) | https://github.com/DEShawResearch/random123 | none |
| H5 | PFFFT v1.3.2 (marton78 fork) | real/complex FFT, radix 2/3/5 | C99 | FFTPACK/NCAR-UCAR-style BSD-like (LICENSE.txt) | tag archive (small) | https://github.com/marton78/pffft | CMake; FFTW and MKL comparators off |
| H6 | dav1d 1.5.5 | AV1 decoder | C99 (+ NASM) | BSD-2-Clause | dav1d-1.5.5.tar.xz 1,051,484 B | https://code.videolan.org/videolan/dav1d | Meson, Ninja, pthreads |
| H7 | libjpeg-turbo 3.2.1 | JPEG codec | C (+ NASM) | IJG + BSD-3-Clause + zlib; bundled libspng mostly BSD-2-Clause | libjpeg-turbo-3.2.1.tar.gz 2.43 MB | https://libjpeg-turbo.org | CMake; build with PNG I/O off (bundled zlib duplicates corpus zlib) |
| H8 | Opus 1.6.1 | audio codec (SILK, CELT, DNN PLC) | C99 | BSD-3-Clause with patent grants | opus-1.6.1.tar.gz 10 MB | https://opus-codec.org | autotools/CMake/Meson |
| H9 | liquid-dsp v1.8.3 | SDR DSP: filter banks, resamplers, modems | C99 | MIT | tag archive (measure) | https://github.com/jgaeddert/liquid-dsp | libc, libm; FIND_SIMD, ENABLE_SIMD, FIND_FFTW all OFF |
| H10 | llama.cpp v1.1.0 (ggml CPU backend) with TinyStories stories42M | quantized LLM inference | C11/C++17 | MIT (code and weights) | tag archive (measure); model shared with N11 | https://github.com/ggml-org/llama.cpp | CMake; GGML_NATIVE=OFF, no curl/TLS, GPU off |
| H11 | Box2D v3.2.0 (benchmark program) | 2D rigid-body physics (moved here from C) | C17 | MIT | not shown; v3.1.1 tag archive 780,115 B | https://github.com/erincatto/box2d | CMake; samples off |

| # | Workload and input | Output check | Why it matters for autopar | x64 / k1om path | KNC risks |
| --- | --- | --- | --- | --- | --- |
| H1 | dgemm/dtrsm/dsyrk drivers at m=n=k 2000-4000, generated in process | residual checks; hash C from a fixed-seed driver | can autopar add anything over the library's own 5-loop blocking and threading | CPUID selection of haswell/skx/zen inline-asm kernels; x64 cache blocksizes; `./configure generic` = reference C kernel (serial) vs `--enable-threading=openmp generic` | control trees and function pointers may hide loops |
| H2 | generated 3D Poisson (-n 100-150) or a Matrix Market file | iterations, residual and solution vector; bitwise only with serial reductions | OpenMP SpMV, smoothers and coarsening: manual reference on general sparsity | OpenMP sized for x64; no intrinsics | template-heavy |
| H3 | our deterministic consumer driver (histogram or Monte Carlo) over 1e9-1e10 numbers | shipped SFMT.<MEXP>.out.txt reference outputs, bitwise | recurrence must be refused; fill loops and consumers are parallel | HAVE_SSE2 and AVX2 paths; `make std` scalar SFMT.c is the k1om path | -fno-strict-aliasing on the std path; we write the driver |
| H4 | pi examples and timing harnesses at 1e9-1e10 Philox draws | KAT vectors (`make check`); integer counts bitwise | counter-based draws are legally parallel: clean positive case next to SFMT | AES-NI/ARS behind feature tests (keep off); Philox/Threefry portable | 64x64->128 multiply codegen on k1om |
| H5 | bench/test drivers over N = 2^10..2^20 and 3/5-smooth sizes | output hashes; FFTPACK reference with tolerance; bitwise per transform | strided butterfly passes; batch-of-transforms loops are the parallel chance | SSE/AVX/NEON from compiler macros; with no `__SSE__` k1om gets 4-wide scalar emulation, or pure scalar with both SIMD options OFF | FFT domain is next to the sealed FFTW unit (not excluded, but note) |
| H6 | `dav1d --muxer md5` on 1080p streams encoded on the host from Xiph derf sequences or conformance data (record licenses) | frame MD5, bit-exact by specification | bitdepth-templated pixel loops reached through function-pointer tables | CPUID dispatch to SSSE3/SSE4.1/AVX2/AVX-512 NASM kernels; frame/tile pthread pool; `-Denable_asm=false` C path | short block loops; needs an AV1 encoder on the host |
| H7 | tjbench/cjpeg/djpeg on 24-100 MP generated PPMs | JPEG bytes and decoded MD5 (accurate DCT) | serial library per image: autopar is the only parallelism; libjpeg state in cinfo may block it | runtime jsimd dispatch to SSE2/AVX2 NASM; `-DWITH_SIMD=0` C path | row-streaming API |
| H8 | opus_demo encode+decode of long PCM (test vectors plus open PCM) | conformance vectors (opus_compare), bitstream and PCM MD5 | frame-streaming state; short filter loops: expect mostly vectorization and correct refusals | RTCD dispatch to SSE/SSE4.1/AVX2 intrinsics; `--disable-intrinsics` or `--disable-rtcd` C path; fixed-point arm available | little outer parallelism |
| H9 | long synthetic IQ buffers (1e8-1e9 samples) through resamplers/channelizers, fixed seed | xautotest; output sample hash | independent per-channel/per-output loops in polyphase banks | SSE/SSE4/AVX/AVX-512 dot products chosen by host probing (FIND_SIMD) - must be forced off for cross builds | heap object API may obscure aliasing |
| H10 | greedy generation, fixed seed and prompt, N tokens, Q8_0 or Q4_K | token ids and text; logits only at equal reduction order | serial build vs its own expert thread pool | AVX/AVX2/AVX-512/VNNI quant dot products, runtime CPU-variant dispatch, llamafile x86 sgemm, thread pool sized to physical cores; GGML_NATIVE=OFF scalar kernels for k1om | already used in the project's LLM work: fine for a development corpus, weak as unseen evidence |
| H11 | benchmark/main.c scenes (pyramid, tumblers, rain, joint grid) at fixed steps, scaled scene size | upstream transform hash, bitwise across thread counts (FMA off) | graph-coloured solver, AABB tree, task model with atomics; strong FP-semantics test (any contraction breaks the hash) | SSE2 width-4 and AVX2 width-8 solvers selected on `__x86_64__`, not `__SSE2__`: needs `-DBOX2D_DISABLE_SIMD`; inline-asm `pause` (KNC uses `delay`) and an MXCSR read (KNC has VXCSR) - confirm in src/core.h at staging | spin-wait threading sized for desktops |

### 2.4 Stratum C: abstraction-heavy C++ (8)

| # | Program, version | Domain | Language | License | Archive size | Official URL | Dependencies |
| --- | --- | --- | --- | --- | --- | --- | --- |
| C1 | Ceres Solver 2.2.0, bundle_adjuster | nonlinear least squares on Eigen | C++17 | BSD-3-Clause; set `-DSUITESPARSE=OFF` (default ON links GPL/LGPL SuiteSparse if found) | GitHub tag archive 3,827,345 B (record which tarball is used) | https://github.com/ceres-solver/ceres-solver | CMake 3.16+, Eigen 3.4.1 (tar.bz2 2,157,363 B, unverified), glog or miniglog, gflags for examples (or a flag-free driver) |
| C2 | Spectra 1.2.0 | Lanczos/Arnoldi eigen-solver on Eigen | C++11 + Eigen | MPL-2.0 (Eigen MPL-2.0) | tar.gz 293,008 B; Eigen shared with C1 | https://github.com/yixuan/spectra | Eigen only |
| C3 | pbrt-v3, pinned commit (2023-09-03) | production-style ray tracer | C++11 | BSD-2-Clause; submodules BSD-3 (OpenEXR, glog), ptex BSD-style, zlib | repo 5.7 MB plus submodules; one scene | https://github.com/mmp/pbrt-v3 | CMake; recursive clone |
| C4 | NWGraph, pinned commit | generic C++20 graph library, GAP kernels | C++20 | BSD-3-Clause per SPDX, but custom Battelle text with a broader name-use clause (needs review) | repo 19.0 MB (bound) | https://github.com/pnnl/NWGraph | CMake 3.20+, oneTBB 2021+, docopt |
| C5 | dlib 20.1, DNN training example | template DNN and classic ML | C++17 | Boost Software License 1.0 | dlib-20.1.tar.bz2 20 MB; MNIST about 11 MB | https://github.com/davisking/dlib | CMake; DLIB_NO_GUI_SUPPORT, no BLAS, image libraries off |
| C6 | LightGBM v4.7.0, CLI training | gradient-boosted trees | C++17 + OpenMP | MIT (submodules MPL-2.0, MIT, Apache-2.0/BSL) | complete source tar.gz 27.6 MB | https://github.com/microsoft/LightGBM | CMake (3.28 minimum, unverified), OpenMP |
| C7 | QuantLib 1.44 | quantitative finance framework | C++17 | BSD-3-Clause | QuantLib-1.44.tar.gz 9,749,102 B | https://github.com/lballabio/QuantLib | Boost headers (Boost.Test "included" variant also for the benchmark) |
| C8 | nlohmann/json 3.12.0 | template JSON library | C++11/17 | MIT | json.tar.xz 114,576 B; jeopardy.json 55.6 MB from json_test_data | https://github.com/nlohmann/json | none |

| # | Workload and input | Output check | Why it matters for autopar | x64 / k1om path | KNC risks |
| --- | --- | --- | --- | --- | --- |
| C1 | BAL problem (grail.cs.washington.edu/projects/bal), ITERATIVE_SCHUR, fixed iterations | final cost, log and parameters bitwise at num_threads=1 | residual blocks behind virtual Evaluate, Jet autodiff, block-sparse Schur; autopar must stay out of Ceres's own ParallelFor regions | Eigen SSE/AVX packet math from `__SSE2__`/`__AVX__` (scalar on k1om); std::thread pool | glog/gflags cross build; BAL file in card RAM |
| C2 | constructed driver: k eigenpairs of a 1000x1000-grid Laplacian | eigenvalues and residuals bitwise (OpenMP off) | expression templates, SpMV inside a templated operator, Gram-Schmidt reductions | Eigen macro-selected packets; optional Eigen GEMM OpenMP | same Eigen family as C1; constructed driver |
| C3 | one small pbrt-v3 scene, fixed resolution and spp, `--nthreads 1` | image bitwise at one thread; tolerance or 0.5 box filter otherwise | virtual Shape/Material dispatch, BVH, MemoryArena; autopar inside and outside a thread pool | std::thread pool sized by hardware_concurrency (240 on the card) | vendored OpenEXR may carry x86 code; same domain as Q1/Q5 |
| C4 | sequential "version 0" GAP kernels on Matrix Market or generated graphs | BFS depths, CC labels, SSSP distances, TC counts exact; PageRank fixed iterations | iterator/range-heavy adjacency views and execution-policy algorithms | TBB plus std::execution designed for x64 servers | oneTBB does not target k1om: run version-0 kernels only or stub TBB; implements GAP algorithms (keep V away from GAP) |
| C5 | dnn_introduction_ex (LeNet, MNIST), fixed epochs and seed | loss trace and serialized net bitwise, single thread | nested-template layers, im2col+GEMM, batch-norm reductions | DLIB_HAVE_SSE2..AVX2 from compiler macros with generic simd4f/simd8f fallback; cpuid warnings; std::thread pools | confirm CMake does not add -msse2 for k1om; MNIST mirror |
| C6 | CLI training on a generated synthetic table (0.5-2M rows), deterministic=true, force_col_wise | model text and predictions bitwise | histogram scatter-add with privatization, split search, virtual learners; autopar beside and without OpenMP | OpenMP pools for x64 physical cores; CMake probes `_mm_prefetch`/`_mm_malloc` (falls back if k1om headers lack them) | timing-based row/col choice must be forced |
| C7 | constructed fixed-seed MC and FD driver printing `%a` (the upstream benchmark prints only timings) plus Examples | NPVs and Greeks bitwise | deep virtual hierarchies, Handle indirection, RNG state chains autopar must not break, FD steps that are parallel per time step | none; optional parallel test runner off | Boost staging; libm accuracy on the card |
| C8 | constructed driver: parse/walk/dump jeopardy.json, canada.json, citm_catalog.json; CBOR/MessagePack round trips | output text and binary byte-exact | negative and robustness control: autopar must not misfire or bloat | none | own Grisu2 float printing must round-trip |

### 2.5 Stratum G: generated code (8)

| # | Program, version | Domain | Language | License | Archive size | Official URL | Dependencies |
| --- | --- | --- | --- | --- | --- | --- | --- |
| G1 | CLAPACK 3.2.1 | f2c-translated LAPACK + reference BLAS | C89 (f2c output) | LAPACK modified BSD plus f2c/libf2c notice (confirm in tarball) | clapack.tgz 7,221,385 B | https://www.netlib.org/clapack/ | libc, libm; generate libf2c arith.h on the card (arithchk cannot run on the host) |
| G2 | KPP 3.5.0 | kinetic preprocessor: generated chemistry rate/Jacobian/LU code | C (generated) | GPL-3.0 (no generated-code exception) | no assets; repo 7.2 MB (bound) | https://github.com/KineticPreProcessor/KPP | flex, bison on the host |
| G3 | Libxc 7.1.2 | Maple-generated DFT exchange-correlation kernels | C99 | MPL-2.0 (COPYING) | GitLab archive, size not listed | https://gitlab.com/libxc/libxc | CMake or autotools |
| G4 | acados v0.6.1 + BLASFEO + HPIPM | CasADi-generated MPC model code and solver | C99 | BSD-2-Clause (all three, from LICENSE files) | no assets; acados repo 56.6 MB, BLASFEO 13.8 MB (bounds) | https://github.com/acados/acados | CMake; BLASFEO TARGET=GENERIC |
| G5 | Halide v22.1.0, frozen C-backend output of local_laplacian (or bilateral_grid) | compiler-emitted scheduled image pipeline | C++ with vector extensions | MIT (core); avoid apps/bgu and apps/linear_algebra | no assets; repo 211.2 MB (bound) | https://github.com/halide/Halide | LLVM on the host to generate once; a hand-written runtime shim on k1om |
| G6 | flatcc v0.6.4 | FlatBuffers code generator and runtime | C11 | Apache-2.0 | no assets; repo 3.0 MB (bound) | https://github.com/dvidelabs/flatcc | CMake on the host |
| G7 | HarfBuzz 15.2.0 | Ragel state machines, generated Unicode tables | C++11 | Old MIT; Unicode data license | harfbuzz-15.2.0.tar.xz 20,761,992 B | https://github.com/harfbuzz/harfbuzz | amalgamation harfbuzz.cc; an OFL font |
| G8 | libconfig v1.8.3 | flex/bison configuration-language parser | C (generated + hand-written) | LGPL-2.1-or-later | no assets; repo 11.9 MB (bound) | https://github.com/hyperrealm/libconfig | none (generated scanner/grammar are committed) |

| # | Workload and input | Output check | Why it matters for autopar | x64 / k1om path | KNC risks |
| --- | --- | --- | --- | --- | --- |
| G1 | TESTING/LIN and EIG drivers plus a constructed dgesv/dsyev/dgeqrf driver at N=1000-3000 | residual ratios; solution vectors in `%a` | translated loops through pointer offsets with no alias information: needs runtime alias versioning | none (on x64 normally linked to MKL/OpenBLAS; we keep the f2c BLAS) | `integer` is long on LP64; dlamch denormal probing; same family as Q4 |
| G2 | generated C for saprc99 with a Rosenbrock integrator; driver over 1e3-1e5 independent cells | concentrations per cell in `%a` | huge straight-line bodies; the batch loop over cells is the real host-model OpenMP loop; globals (VAR, FIX, RCONST) must be privatized | portable C; host models wrap it in x64-sized OpenMP (our driver reproduces that) | register pressure and compile time |
| G3 | constructed driver over all LDA/GGA/meta-GGA functionals, 1e5-1e7 seeded grid points | per-functional checksums bitwise; libxc regression tests | outer point loops are parallel; bodies are huge generated expressions with libm calls behind function pointers | none; callers use OpenMP | compile time and memory; cbrt/pow/exp accuracy |
| G4 | examples/c/nonlinear_chain_ocp_nlp.c with shipped chain_model files, nm=10, many MPC steps | iterates and trajectories in `%a` | small fixed-size unrolled blocks; Riccati recursion serial over stages; when not to parallelize | BLASFEO X64_AUTOMATIC selects AVX/AVX2/AVX-512 asm kernels by build-time probing; k1om must use GENERIC C | panel layout tuned for x64 caches |
| G5 | emit once on an x64 host with the shipped x64 schedule, freeze; run on a 4-16 Mpixel PPM | output image bytes | tiled, vectorized, already-parallel loop nests via halide_do_par_for: maps an x64 thread pool to KNC threads, AVX2-width vector code to IMCI | schedule written for AVX2 widths and host core counts; ISA-neutral C++ is the only k1om path | runtime shim; regeneration needs the host toolchain |
| G6 | shipped monster benchmark and benchflatccjson, raised iteration counts | checksums and byte-identical buffers/JSON | generated accessors and builder state: autopar must refuse correctly | optional experimental SSE4.2 in the JSON parser (off by default) | C11, `-std=gnu11` for posix_memalign |
| G7 | constructed driver on hb.h (hb-shape needs GLib) shaping large public-domain text in Indic/Khmer/Arabic scripts | glyph ids, clusters, positions byte-exact | branch-heavy generated automata: autopar must do no harm | none | choose and record an OFL font |
| G8 | constructed: parse and re-emit a seeded generated configuration file sized to card memory | re-emitted text byte-exact | table-driven LALR/DFA, global scanner state: refusal case distinct from re2c Q6 | none | in-memory tree several times the file size |

### 2.6 Stratum B: branch-heavy code (10)

The card's root filesystem is in RAM (8 or 16 GB), so every B input that the candidates sized at several GB is
scaled here to a few hundred MB, or hashed through a pipe.

| # | Program, version | Domain | Language | License | Archive size | Official URL | Dependencies |
| --- | --- | --- | --- | --- | --- | --- | --- |
| B1 | LZ4 1.11.1 | LZ4 compression, multithreaded CLI | C | lib BSD-2-Clause; CLI GPL-2.0-or-later | lz4-1.11.1.tar.gz 553,363 B | https://github.com/lz4/lz4 | pthreads |
| B2 | BLAKE3 C implementation 1.8.8 (1.8.9 came out today; pin 1.8.8) | tree-mode cryptographic hash | C | CC0-1.0 OR Apache-2.0 OR Apache-2.0 WITH LLVM-exception | no source asset; auto-generated archive, size not listed | https://github.com/BLAKE3-team/BLAKE3 | none; TBB path (C++20) optional and off |
| B3 | libsodium 1.0.22 | crypto library (AEAD, hashing, signatures) | C | ISC | libsodium-1.0.22.tar.gz 2,008,529 B | https://github.com/jedisct1/libsodium | autotools |
| B4 | PCRE2 10.49 (libpcre2-8 + pcre2grep), interpreter only | regular expressions and grep-style text search | C99 | BSD-3-Clause WITH PCRE2-exception (LICENCE.md); the JIT (BSD-2-Clause) and SLJIT are unused with JIT off; testdata/ public domain | pcre2-10.49.tar.bz2 2,185,271 B | https://github.com/PCRE2Project/pcre2 | none; no `--enable-jit`; pcre2grep/pcre2test without zlib, bzip2, readline or libedit |
| B5 | simdjson v5.3.0, amalgamated simdjson.cpp/.h | SIMD JSON parsing with runtime kernel selection | C++17 | Apache-2.0 OR MIT; bundled Boost-1.0/BSD-3-Clause/MIT parts unverified (read the LICENSE files when staged) | simdjson.cpp 3,476,188 B + simdjson.h 10,899,365 B (only these two files; repo 114 MB not needed) | https://github.com/simdjson/simdjson | C++17 libstdc++ for k1om; our own small driver (not its Google Benchmark suite) |
| B6 | QuickJS 2026-06-04 (qjs), bench-v8 from the extras archive | production JavaScript engine: bytecode interpreter, refcount and cycle GC | C11 with GCC extensions | MIT; bench-v8 BSD-3-Clause (Google, from memory: confirm in its files); Unicode data files under the Unicode license | quickjs-2026-06-04.tar.xz 621,500 B; quickjs-extras-2026-06-04.tar.xz 5,812,880 B | https://bellard.org/quickjs/ | libc, libm; pthreads only for os.Worker; qjsc and the Unicode/atom generators run at build time on the host |
| B7 | LevelDB 1.23 (2021-02-23), db_bench | embedded LSM-tree key-value store | C++11 (main has moved to C++17) | BSD-3-Clause | no release assets; repo 1.8 MB (bound) plus googletest and benchmark submodules | https://github.com/google/leveldb | CMake; at 1.23 db_bench links gtest/gmock, so a recursive clone with `LEVELDB_BUILD_TESTS=ON` or a recorded local CMake edit; snappy, zstd, crc32c, tcmalloc and sqlite3 are auto-detected with no switch, so they must be absent from the k1om sysroot |
| B8 | GNU coreutils 9.12: sort, plus wc, uniq, cut | parallel external merge sort and everyday text tools | C99 with gnulib | GPL-3.0-or-later | coreutils-9.12.tar.xz 6.4M | https://www.gnu.org/software/coreutils/ | autoconf cross build with `--disable-nls --without-selinux --without-libgmp`, no OpenSSL; pthreads |
| B9 | tcpdump 4.99.7 + libpcap 1.11.1, offline `-r` decoding | pcap parsing and protocol dissection | C99 | BSD-3-Clause (both); some older tcpdump files carry the UC/LBL advertising clause | tcpdump-4.99.7.tar.xz 1.4M; libpcap-1.11.1.tar.xz 734K | https://www.tcpdump.org/ | host flex and bison/byacc; libpcap `--disable-remote --without-libnl`, no DBus/RDMA/Bluetooth; tcpdump `--without-crypto --without-smi` |
| B10 | picohttpparser v1.5 (commit 54413dc), a kernel paired with B9 | HTTP/1.x request/response parser | C | MIT or Perl License, at the recipient's choice (README and source header; no LICENSE file) | tag archive, size not published; repo 178 KB (bound) | https://github.com/h2o/picohttpparser | none; picotest submodule (tests only) is not in the tag archive |

| # | Workload and input | Output check | Why it matters for autopar | x64 / k1om path | KNC risks |
| --- | --- | --- | --- | --- | --- |
| B1 | compress/decompress a deterministic generated multi-hundred-MB input; -T threads and -b benchmark mode | round trip byte-identical; frame bytes across thread counts | long serial match/decode chains: a no-loss case with a manual-threading ceiling | thread default from detected cores ("leave 1 + a quarter" to the system): desktop sizing | low |
| B2 | constructed driver hashing GB-sized generated buffers | hash values bitwise | tree mode is legally parallel, chained modes are not: positive and negative cases | `IS_X86_64` from `__x86_64__` assumes SSE2 (does not check `__SSE2__`); SSE2/SSE4.1/AVX2/AVX-512 dispatch; portable build needs `BLAKE3_NO_SSE2/SSE41/AVX2/AVX512` | default build fails on k1om: good x64-assumption test |
| B3 | bulk AEAD/hash/sign over generated buffers (driver, or its test programs in benchmark mode - from memory) | test-suite pass and output hashes | constant-time integer code and carry chains: refusal and no-harm case | assembly and intrinsics chosen by CPU detection; `--disable-asm` (its effect on intrinsics paths to be checked at staging) | verification of this entry was incomplete in the input |
| B4 | pcre2grep -c/-o with a fixed pattern set (literal, alternation, backreference, Unicode classes, bounded backtracking) over a few hundred MB of fixed-seed generated text; pcre2test on bundled testdata | match counts and matched substrings byte-exact; pcre2test expected outputs; match and depth limits fixed so output is deterministic | backtracking matcher with heap frames over a sequential line scan: no-loss case; the legal grain (file or line block) is not one a compiler can derive | weak: only the JIT (x86-64 SSE2/AVX2 literal search) is x64-tuned and it stays off; memchr comes from the card's glibc | weakest x64 signal of the B set; GNU grep (DFA) is the unverified alternate |
| B5 | our driver: parse, walk and minify generated JSON and a few hundred MB of fixed-seed NDJSON through the On-Demand, DOM and parse_many APIs; jsonexamples/ avoided (input licenses unverified) | minified output, sums and counts byte-exact; round trip of the minified output | stage 1 byte classification over 64-byte blocks with a carried quote/escape state, serial stage 2 tape build: can the vectorizer and autopar recover anything in the fallback kernel; the parse_many worker thread (`SIMDJSON_THREADS_ENABLED`) is off in the serial reference | strongest x64 multi-versioning case: on `__x86_64__` it compiles icelake, haswell and westmere kernels with target attributes and picks one by CPU detection on the first parse; `-DSIMDJSON_IMPLEMENTATION_ICELAKE=0` / `HASWELL=0` / `WESTMERE=0` leaves the fallback kernel; `SIMDJSON_FORCE_IMPLEMENTATION=fallback` is unverified (the official page shows only LoongArch values) | default build fails if GCC-KNC rejects the target pragmas: good x64-dispatch test; check whether shared code includes immintrin.h on `__x86_64__` alone; Phoronix pts/simdjson overlap |
| B6 | qjs on bench-v8 (Richards, DeltaBlue, Crypto, RayTrace, EarleyBoyer, RegExp, Splay, NavierStokes) with fixed iterations and printed checksums | printed results byte-exact; time-based scores not used | computed-goto dispatch, refcounting, shapes and GC: pure no-loss case | none explicit; 128-bit integers and `__builtin_clz` in bigint/dtoa; a desktop-tuned scalar interpreter | check whether the Makefile enables LTO and assumes host == target; pin exactly 2026-06-04 (the project reports it 42% faster than the previous release on bench-v8) |
| B7 | db_bench fillseq, fillrandom, overwrite, readrandom, readseq, readreverse, compact at 1-10 M entries with 100-byte values, fixed-seed keys | constructed dump: iterate all keys and hash key/value pairs, serial vs parallel build (db_bench prints timings only) | skiplist insert, block search and merge iterator are pointer chasing; autopar must stay out of lock-based and atomic code; one background compaction thread | weak: std::atomic/threads and mmap limits sized for 64-bit servers; SSE4.2 CRC only through the external crc32c library (absent), so the portable table CRC32C runs | "very limited maintenance" upstream; Phoronix pts/leveldb (1.23) overlap; 10-100 M entries would need 1-10+ GB of card RAM |
| B8 | `LC_ALL=C sort` (default, -n, -k2,2 -t, -u, --stable) of a few hundred MB of fixed-seed text with a small -S to force an external merge, TMPDIR on the RAM filesystem or NFS; wc -l/-w, uniq -c, cut on the same file | output byte-exact against the `--parallel=1` serial run | built-in `--parallel` merge tree is the manual reference; the `--parallel=1` build under autopar is a clean comparison; wc/uniq line reductions are no-loss cases | `--parallel` defaults to available processors "but limited to 8" (manual): desktop sizing against KNC's 228-240 threads; wc AVX2 and cksum PCLMUL/AVX kernels chosen by configure probe plus runtime cpuid (from memory): record whether the probe accepts `-mavx2`/`-mpclmul` and whether `__builtin_cpu_supports` rejects them on k1om | sort memory grows by a factor of log n; temporary files share card RAM |
| B9 | `tcpdump -tt -nn -vvv -e -X -r` over a few hundred MB fixed-seed synthetic trace from our own generator (recorded in the manifest), plus BPF filter expressions; bundled tests/*.pcap | text byte-exact (`-tt` or TZ=UTC), or hashed through a pipe; tests/*.out only through the tests' own harness | ordered printing and global state: no legal autopar; in_cksum reductions; byte-parsing no-loss case | none; portable C with GET_BE_U_* macros | `-X -vvv` output is several times the trace size |
| B10 | our driver parsing a few hundred MB of fixed-seed generated HTTP requests and responses (file or in memory), including phr_decode_chunked; bench.c only re-parses one fixed request | hash of all parsed fields, serial vs parallel | the request loop is sequential through returned offsets: no-loss case and a scalar-fallback quality check | SSE4.2 `_mm_cmpestri` under `#ifdef __SSE4_2__`, no runtime dispatch; k1om takes the unrolled scalar path with no switch (confirm the x86intrin.h include guard at staging) | a library, not a program: the driver is ours, so it counts as a kernel beside B9, not a full corpus vote |

## 3. Alternates (16)

| Program, version | Stratum | License | Size | Why an alternate |
| --- | --- | --- | --- | --- |
| NEC-2 UNIX double-precision port (yeti01) | N legacy F77 | public-domain status claimed, not stated in code | no releases | license is a claim, not a grant; MOPAC7 and MODFLOW cover the cell |
| KANN (attractivechaos) | N/H-lite ML | MIT | snapshot | professional code, not amateur; `__SSE__` guard with scalar fallback unverified |
| GROMACS 2026.4 | S/H production MD | LGPL-2.1-or-later | 44 MB | canonical x64-SIMD science, but SPEC CPU2006 435.gromacs and PRACE UEABS: take only if V will not draw on them |
| GeographicLib 2.7 | S geospatial | MIT | 1.8 MB | weaker autopar target (streaming I/O loop) |
| GAP Benchmark Suite (gapbs) v1.5 | H graph | BSD-3-Clause | tag archive | a benchmark suite and a strong V candidate |
| libvpx v1.17.0 | H codec | BSD-3-Clause + PATENTS | tag archive | large; encoder determinism across thread counts unchecked; dav1d and libjpeg-turbo cover the cell |
| ncnn 20261020 (unverified) | H ML inference | BSD-3-Clause | 24,676,014 B full source | benchncnn checks timing, not outputs |
| KissFFT 131.2.0 (unverified) | H FFT | Revised BSD | not listed | smaller x64 footprint than PFFFT |
| Nim 2.4.2 bootstrap C | G compiler-emitted | MIT | nim-2.4.2.tar.xz 17,078,328 B | negative control only; workload must be `--compileOnly` (no gcc on the card); Halide covers the cell |
| nanopb 0.4.9.3 | G serialization | Zlib | 1,204,728 B | flatcc covers the cell |
| GNU bc 1.08.2 | G/B flex-bison | GPL-3.0-or-later | 447K | time mostly in number.c arithmetic, not the parser; check prebuilt libmath.h for cross builds |
| Zstandard 1.6.0 | B compression | BSD-3-Clause OR GPL-2.0-only | 2,564,432 B | SPEC CPU 2026 777.zstd_r: take only if V will not draw on SPEC CPU 2026. Needs `-DDYNAMIC_BMI2=0 -DZSTD_DISABLE_ASM` (k1om assembler rejects huf_decompress_amd64.S) |
| dSFMT 2.2.3 (unverified) | H RNG | BSD | not listed | double-precision companion to SFMT |
| Lua 5.5.1 (2026-07-24) | B interpreter | MIT | lua-5.5.1.tar.gz 390K; lua-5.5.1-tests.tar.gz 150,553 B | in the LLVM test-suite (MultiSource/Applications/lua, older version): moderate V risk; pure C99 with little x64 coverage; QuickJS covers the cell. The project's MilkyWay-Nbody workload embeds Lua for parameter files (untimed development workload, not an exclusion) |
| LMDB (unverified) | B key-value store | OpenLDAP Public License 2.8 (unverified) | no release archive on its pages | B+tree over mmap with no x64-specific code; LevelDB covers the cell, and LMDB is the fallback if V draws on Phoronix |
| GNU grep 3.12 (unverified) | B regex / text search | GPL-3.0-or-later | grep-3.12.tar.xz 1.8 MB | DFA engine, if one is preferred to PCRE2's backtracking interpreter |

## 4. Coverage matrix

Status: covered = target count met; partial = some but fewer than the target; gap = none.

| Stratum | Cell (taxonomy) | Target | Recommended | Status |
| --- | --- | --- | --- | --- |
| N | scientist's first program (C) | 2 | Moldy, CSC heat | covered |
| N | legacy scientist Fortran | 2 | MOPAC7, MODFLOW-2005 | covered |
| N | student/hobbyist C++ | 2 | TheAlgorithms, (FastGaussianBlur also C++) | partial (1 pure student set) |
| N | naive image processing | 1 | Netpbm, FastGaussianBlur | covered |
| N | amateur ray/path tracer | 1 | c-ray | covered |
| N | naive graph algorithms | 1 | TheAlgorithms graph files | covered (shared program) |
| N | naive finance Monte Carlo | 1 | none | **gap** (no licensed candidate) |
| N | naive bioinformatics | 1 | seq-align | covered |
| N | from-scratch ML | 1 | genann, llama2.c | covered |
| N | naive signal processing | 1 | SoX | covered |
| N | x64-"optimized" amateur code | 1 | FastGaussianBlur, minimp3, llama2.c | covered |
| S | CFD / LBM (one Fortran 2008) | 2 | OpenLB, BGK2D | covered |
| S | MD / astro N-body / SPH | 1 | Phantom, REBOUND | covered (production MD with SIMD kernels only as alternate GROMACS) |
| S | climate/weather column physics | 1 | ecRad | covered |
| S | FEM / unstructured mesh | 1 | MFEM | covered |
| S | ODE/PDE libraries | 1 | SUNDIALS | covered |
| S | geospatial | 1 | RichDEM | covered |
| S | production bioinformatics with SIMD | 1 | minimap2 | covered |
| S | astrophysics / PIC | 1 | RAMSES | covered (AMR particle-mesh; no PIC plasma code) |
| H | dense LA with x64 kernels | 1 | BLIS | covered |
| H | sparse / graph library | 1 | AMGCL | covered |
| H | RNG / Monte Carlo | 1 | SFMT, Random123 | covered |
| H | FFT-like (not FFTW) | 1 | PFFFT | covered |
| H | image/video codecs | 2 | dav1d, libjpeg-turbo | covered |
| H | audio / SDR DSP | 1 | Opus, liquid-dsp | covered |
| H | ML inference engine | 1 | llama.cpp | covered |
| C | Eigen-style numerics | 2 | Ceres, Spectra | covered (one Eigen family) |
| C | physics / game engine | 1 | none (Box2D moved to H) | **gap** |
| C | renderer | 1 | pbrt-v3 | covered |
| C | generic graph / parallel STL | 1 | NWGraph | covered (TBB risk) |
| C | C++ ML training | 1 | dlib, LightGBM | covered |
| C | finance framework with thread pools | 1 | QuantLib | partial (parallelism external) |
| C | modern C++ text/data | 1 | nlohmann/json | covered |
| G | f2c-translated numerics | 1 | CLAPACK | covered |
| G | flex/bison front end | 1 | libconfig | covered |
| G | serialization codegen | 1 | flatcc | covered |
| G | model-based / control codegen | 1 | acados | covered |
| G | compiler-emitted C | 1 | Halide output | covered |
| G | symbolic/CAS-generated numerics | 1 | Libxc, KPP | covered |
| G | generated state machines/tables | 1 | HarfBuzz | covered |
| B | compression (not zlib/bzip2) | 2 | LZ4 | partial (zstd alternate, xz dropped: SPEC CPU 2026) |
| B | crypto and hashing | 2 | BLAKE3, libsodium | covered |
| B | regex / text search | 1 | PCRE2 | covered (JIT off, so a weak x64 signal) |
| B | JSON/XML/CSV parsing with SIMD fallback | 1 | simdjson | covered (Phoronix overlap) |
| B | interpreters / compilers | 1 | QuickJS | covered (Lua alternate: LLVM test-suite) |
| B | databases / key-value stores | 1 | LevelDB | covered (limited upstream maintenance; Phoronix overlap) |
| B | utilities / parallel sort | 1 | coreutils sort, wc, uniq, cut | covered |
| B | offline network protocol parsing | 1 | tcpdump/libpcap, picohttpparser (kernel) | covered |

No B candidate in this list is in SPEC CPU (any year) or GAP. Phoronix and LLVM test-suite overlaps are recorded per
program above; LMDB and GNU grep remain unverified alternates.

Languages and features across the recommended set:

| Language / feature | Programs |
| --- | --- |
| C (C89 to C17) | 34 |
| C++ (C++11 to C++20) | 20 (C++17: 9; C++20: OpenLB, NWGraph) |
| Fortran | 6 (F77: MOPAC7; F77/90: MODFLOW; F90: CSC twin, RAMSES; F2003: ecRad, Phantom; F2008: BGK2D) |
| OpenMP shipped (manual reference) | 15 |
| pthread / std::thread / task pools | 12 |
| No shipped parallelism (autopar is the only source) | 33 |
| Constructed driver needed (less evidence credit) | TheAlgorithms, genann, SFMT, Spectra, QuantLib, nlohmann/json, CLAPACK (part), KPP, Libxc, HarfBuzz, libconfig, BLAKE3, RichDEM, simdjson, LevelDB (output dump), picohttpparser |

## 5. Rules

1. **Development corpus, open to engineers.** Engineers may read, build, profile and tune against these programs.
   Results from it are development evidence, never product validation.
2. **Separate from population V.** V (ADR-0020) is selected later by a selector who sees no results; any program
   in this corpus is ineligible for V. To protect V, this list keeps out programs in SPEC CPU (any year, including
   SPEC CPU 2026) and the GAP benchmark suite by default (they sit in the alternates); the owner can swap them in
   if V will not draw on those suites. Suite overlaps are recorded per program.
3. **Never includes held-out units.** bzip2, Q3, Q5, PolyBench adi and durbin, and FFTW stay sealed. Burkardt's
   heated_plate was dropped because it is the same source family as the sealed Q3; PFFFT is a different code but
   the same domain as FFTW.
4. **Nothing is downloaded until the owner approves.** After approval, each archive (and each model or dataset)
   goes into its own new, empty directory `.work/_shared/devcorpus/<name>-<version>/`. For each one record in
   `.work/_shared/devcorpus/MANIFEST.tsv`: URL, version or pinned commit (for projects without releases), byte
   size, SHA-256, date fetched, license file path, and the suite memberships above. Archives are not committed to
   git. Builds run from a separate build directory, never from inside an extracted tree.
5. **Exactness first.** Every run compares serial and parallel output bit for bit under strict FP; a tolerance is
   allowed only for a fast-math arm, as listed per program.
6. **x64 build record.** For each program record: builds unedited with GCC-KNC (yes/no), the switch used to reach
   the portable path, and which x64 feature was bypassed.

## Appendix: dropped candidates

| Candidate | Reason |
| --- | --- |
| Burkardt heated_plate_openmp.c | Same source family as sealed held-out unit Q3 (Burkardt md.cpp): engineers studying it would weaken Q3. Verification also corrected two claims: it writes no output file, and its boundary mean is an OpenMP FP sum that must stay serial for bitwise results. |
| orlovt/optionspricingcpp | No license: README names LICENSE.md, which is absent (404 on main and master). It also needs Eigen 3 and macOS-style libomp paths. |
| XZ Utils 5.8.4 | SPEC CPU 2026 801.xz_s is built directly from XZ Utils 5.8.1 with its threading, so it is a likely V program; LZ4 is the non-SPEC compression pick. |
| ClustalW 2.1 (was N9) | Official site blocks automated download (clustal.org Cloudflare bot challenge, HTTP 403, 2026-12-01); owner chose the alternate seq-align for N9 (2026-12-01). |

The B follow-up round dropped no further candidate. Two entries failed verification on facts, not on the rules, and
are kept with corrections: LevelDB (wrong build switches, wrong SQLite pairing note, oversized workload) and
picohttpparser (it does have tags; it is a library, so it counts as a kernel). Lua passed but moved to the alternates.

Corrections applied from verification (selected): CSC heat uses bundled stb_image, not libpng; FastGaussianBlur
needs C++17; minimp3 can silently drop its generic path; KANN and minimp3 are professional code (KANN moved to
alternates); ecRad latest is 1.8.0; RAMSES latest tag is 2026.05 and needs NDIM set; BLIS has no
`--enable-threading=no` (serial is the default); PFFFT license is FFTPACK-style BSD-like; Ceres needs
`-DSUITESPARSE=OFF` and its tag archive is 3,827,345 B; Box2D is C17 and moved to H; dlib needs C++17; QuantLib's
benchmark prints timings only; HarfBuzz hb-shape needs GLib; minimap2 has runtime CPUID dispatch and no plain-C
build; BGK2D does have an MIT file; GROMACS removed its KNC path in 2022, not 2019.

Corrections from the B verification round: all multi-GB inputs (PCRE2 0.5-2 GB text, simdjson NDJSON, sort 1-4 GB,
tcpdump trace, picohttpparser stream) are scaled to a few hundred MB because the card's root filesystem is in RAM;
LevelDB db_bench at 1.23 needs the googletest submodule (not in the tag archive), `HAVE_SNAPPY=0` is not a switch,
and SQLite is an existing project workload (SPEC CPU 2026 708.sqlite_r), not part of this list; LevelDB is scaled to
1-10 M entries; picohttpparser has tags v1.1-v1.5 (pin v1.5, 54413dc); simdjson's `fallback` value for
`SIMDJSON_FORCE_IMPLEMENTATION` is unverified and its parse_many thread must be off in the serial reference;
QuickJS archive sizes were filled in from the project server; pcre2grep match limits must be fixed for deterministic
output; simdjson and LevelDB have Phoronix profiles and Lua is in the LLVM test-suite.
