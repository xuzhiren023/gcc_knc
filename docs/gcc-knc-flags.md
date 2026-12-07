# GCC-KNC flags

ADR-0009 point 8. What to pass, what `-march=knc` already does, and how ICC's `-mmic` flags map.
Card checks C1-C12 are in [knc-characterization.md](research/knc-characterization.md); tickets
are in [work/tickets](../work/tickets/).

## Recommended flags

| Flag | Why |
|---|---|
| `-O2 -march=knc` | The defaults below; `-march=knc` also sets `-mtune=knc`. |
| `-O3` | Turns on 12 optimizer flags that KNC `-O2` leaves off (gcse-after-reload, ipa-cp-clone, loop-interchange, loop-unroll-and-jam, peel-loops, predictive-commoning, split-loops, split-paths, tree-loop-distribution, tree-partial-pre, unroll-completely-grow-size, unswitch-loops), switches the vectorizer cost model from cheap to dynamic (early-break vectorization, alignment versioning) and raises five inlining limits. Measured on the card (S15-09): none is worth adding to `-O2`; `-fpeel-loops` gives PolyBench heat-3d 1.31x, while the cost model (SQLite) and partial PRE (NPB-EP) each cost about 3%. |
| `-fopenmp` | 4 threads per core is the tuned case (ADR-0009 point 2). |
| `-std=c++17 -fopenmp` | C++17 parallel algorithms (`std::sort(std::execution::par, ...)`, `transform`, `reduce`, `for_each`) use libgomp threads only with explicit `-fopenmp`, including when compiling with `-mphinix`. They run serially by default or with `-D_GLIBCXX_USE_OPENMP_PAR_BACKEND=0`. Compile every file that uses them with the same choice. `reduce` and `transform_reduce` may add in another order, so floating-point sums can differ in the last bits ([S15-84](../work/tickets/S15-84.md)). |
| `--param knc-threads-per-core=N` | Running 1-3 threads per core: more reduction chains (C7, [knc-costs.md](research/knc-costs.md)) and a longer L1 prefetch distance (C5). |
| `-fno-math-errno` | Allows loops of `expf`, `logf`, `powf`, `exp`, `log`, and `pow` to use vector calls (next table). The vector calls leave `errno` alone and can differ from scalar libm in the last bit. C and C++ require an explicit opt-in, including with `-mphinix`. Fortran uses `-fno-math-errno` by default. |
| `-ffast-math` | Only to match ICC's default FP model; see the last table. |
| `-mpc64` | Pass at the final link of both executables for reproducible serial/par60 results when x87 intermediate precision causes last-bit differences. Phantom Sedov produced byte-identical event records with this option. It rounds x87 arithmetic to 53 significand bits, including `long double` operations in called libraries, and can change results relative to plain `-O2`. The default and `-mphinix` retain 64 significand bits. [Phantom measurements](research/s16-213-phantom-precision.md) |

Do not pass SSE, AVX or MMX options: `-march=knc` rejects them (ADR-0002).

## Safe long double cube root

With `-march=knc`, calls recognized as `cbrtl(long double)`, `__builtin_cbrtl`,
the standard `std::cbrt(long double)` overload, and C's type-generic `cbrt` on
a long double use `__knc_cbrtl` from libgcc. MPSS libm's `cbrtl` can fault on
finite inputs, including `1e-5L`. The compiler warns at each surviving call
site with `-Wknc-unsafe-cbrtl`, enabled by default. `-Wno-knc-unsafe-cbrtl`
silences the diagnostic while retaining the replacement. Calls folded to
constants before lowering need no runtime replacement. x86 is unaffected.

The scalar implementation normalizes by an exact power of two, uses an x87
Newton core with a binary128 residual correction from libgcc's soft-fp
helpers, and rescales exactly. It has no libm dependency. It preserves signed
zeros, infinities and NaNs and supports negative and subnormal inputs. Against
192-bit MPFR in round-to-nearest, the measured worst error was
**0.499999954905 ULP** over 16,974,074 inputs: all normal exponents with three
significands and both signs, subnormal boundaries, specials, and 2^24 random
values. Native bit-for-bit validation is staged for the lead; this host result
is not a native result. `tests/vmath/qualify_v1.c` keeps its existing
`screen_cbrt` scaling rule; its recognized `cbrtl` call also gets this replacement
when rebuilt with the KNC compiler.

An indirect function-pointer call, a call lacking a matching declaration with
`-fno-builtin`, a previously compiled object, or a symbol obtained with `dlsym`
is not covered. Rebuild callers and use a direct, correctly declared call.
Where this is impossible, explicitly declare and call
`extern long double __knc_cbrtl(long double);` (with `extern "C"` in C++).
With `-nostdlib` or `-nodefaultlibs`, also provide libgcc and its usual runtime
dependencies on the link line. The replacement does not interpose MPSS's
symbol for other objects.

`python tools/run.py --name cbrtl-audit --inputs tools/s10_13_checks.py -- python tools/s10_13_checks.py audit`
checks every installed target archive and shared-library symbol table for
unsafe references. The `model` action produces the host reference corpus;
`stage` builds and lints the card programs and prints the exact `card_run`
commands. Four reference files keep each staged command below 64 MiB. Run
all four comparison commands with `--threads 240`, then run the fault probe
separately; the latter deliberately calls MPSS and is expected to fault.

## What `-march=knc` implies

Each default yields to an explicit user setting.

| Default | Evidence |
|---|---|
| Short loops and remainders are masked vector code that never touches an unmapped page (`vect-partial-vector-usage=1`) | C6; [S8-02](../work/tickets/S8-02.md) |
| `-fprefetch-loop-arrays` at `-O2` and above: `vprefetch1` 32 lines ahead (`knc-prefetch-l2-distance`), `vprefetch0` 16 (`knc-prefetch-l1-distance`, halved for many streams) | C2, C5; [S8-03](../work/tickets/S8-03.md), [S8-12](../work/tickets/S8-12.md) |
| No-read streaming stores for write-only loops larger than L2, with a fence after the loop | C1; [S8-13](../work/tickets/S8-13.md) |
| `-O2` vectorizes with the cheap cost model and `-fversion-loops-for-strides` | [S8-09](../work/tickets/S8-09.md) (corpus loops vectorized at `-O2`: 17 to 64) |
| At `-O3`, no alignment peeling (`vect-max-peeling-for-alignment=0`) and no code growth from complete unrolling before the vectorizer (`cunrolli-grow-size=0`): both put x87 code on the hot path (a peel of up to 15 x87 iterations; a flattened inner loop loses the outer-loop vector form) | [S8-22](../work/tickets/S8-22.md) (M2 at `-mphinix`: mat16 12.9x, short 1.27x slower than `-O2`) |
| `-malign-data=cacheline`; local arrays of 64 bytes or more start a line | [S8-14](../work/tickets/S8-14.md) |
| Cache parameters: L1 32 KB, line 64 B, L2 256 KB (the DTLB reach, not the 512 KB cache) | C4; [S8-14](../work/tickets/S8-14.md) |
| OpenMP shared blocks and per-thread arrays start their own 64-byte line | C11; [S8-10](../work/tickets/S8-10.md) |
| Vector reduction chains from the thread density: one at the default 4 threads per core, two at 1-3 (`knc-threads-per-core`) | C7; [knc-costs.md](research/knc-costs.md) |
| Unroll a vector loop of at most 16 insns 4 times at `-O2` (`-munroll-only-small-loops`); a stream (at most one vector op per vector store) 2 times at `knc-threads-per-core` 1-2 and not at 3-4; larger loops and scalar loops as x86 | C9; [S8-15](../work/tickets/S8-15.md), [S8-20](../work/tickets/S8-20.md) |
| `-mveclibabi=knc`: a vectorized loop calls `libknc_vmath` for 22 functions, as `__knc_vmath_<name>_<lanes>` (16 lanes float with the `f` suffix, 8 lanes double): `exp exp2 exp10 expm1 log log2 log10 log1p pow sin cos tan atan2 sinh cosh tanh acos asin cbrt hypot erf erfc` and `atan` (float only). `sincos` is not an entry point: a `sin` and `cos` of the same argument become the `sin` and `cos` pair, and an explicit `sincos` call stays scalar. Not bound, so loops with them stay scalar: double `atan`, `acosh`, `asinh`, `atanh` (both precisions) and `sincos` calls ([S15-120](../work/tickets/S15-120.md)). Accuracy: within 1 ULP, round to nearest, IEEE special values, no fast-math flag needed, except double `erf` (1.05 ULP, host maximum 0.9975) and double `erfc` (1.75 ULP, host maximum 1.468), the bounds the Arm routines state; the host maxima of the others are 0.88 ULP or less, and the card (S10-08, S10-11) is the reference for double sin, cos, tan and atan2. Only where GCC may vectorize the call. With `-fmath-errno` (the C and C++ default) GCC refuses calls it believes set `errno`: measured, only `sin cos tan tanh erf cbrt` (and their float forms) are bound without `-fno-math-errno`; `exp log pow log2 log10 log1p expm1 exp2 exp10 acos asin atan2 cosh sinh erfc hypot` need `-fno-math-errno`, which C and C++ users can enable explicitly with `-fno-math-errno` or `-ffast-math` at either `-O2` or `-mphinix`. Fortran uses `-fno-math-errno` by default. Not with `-frounding-math`. The driver names `libknc_vmath.a` in every link, after `-lm`, and only the functions used are linked; with `-nostdlib` or `-nodefaultlibs`, name it yourself. Another `-mveclibabi=` turns it off | ADR-0014; [S10-02](../work/tickets/S10-02.md), [S10-03](../work/tickets/S10-03.md), [S10-07](../work/tickets/S10-07.md), [S10-08](../work/tickets/S10-08.md) |

`-mtune=knc` (tune flags, all listed in [knc-costs.md](research/knc-costs.md)):

| Default | Evidence |
|---|---|
| No 0x66/0x67-prefixed register forms where a 32-bit form gives the same result | SSDG p.16 (2-cycle decode); [S8-08](../work/tickets/S8-08.md) |
| Functions start on a 64-byte line; loops keep the generic alignment | M2 A/A pairs; [S8-08](../work/tickets/S8-08.md) |
| No tight-loop alignment pass (its nops ran on every outer trip) | m2_mat8 1.105x; [S8-19](../work/tickets/S8-19.md) |

Code shape, not a flag: vector add, sub, mul and FMA read aligned memory and `{1to16}`/`{1to8}`
broadcasts directly ([S8-06](../work/tickets/S8-06.md)); integer multiply-add is `vpmadd231d`
([S8-07](../work/tickets/S8-07.md)). [S8-04](../work/tickets/S8-04.md) and
[S8-05](../work/tickets/S8-05.md) changed no default. C10 (branch mispredict) has not changed the
branch cost yet.

## ICC `-mmic` equivalents

| ICC | GCC-KNC |
|---|---|
| `-mmic` | `k1om-mpss-linux-gcc -march=knc` |
| `-O2` (vectorizes) | `-O2 -march=knc` (cheap model, S8-09); `-O3` for the dynamic model |
| `-qopt-prefetch`, prefetch distances | on by default; `--param knc-prefetch-l2-distance=`, `knc-prefetch-l1-distance=` |
| `-qopt-streaming-stores auto` | automatic beyond L2 (S8-13); off with `-fno-prefetch-loop-arrays` |
| `-qopt-threads-per-core=N` | `--param knc-threads-per-core=N` |
| `-align array64byte` (Fortran) | default (`-malign-data=cacheline`, S8-14) |
| `-unroll=N` | `-funroll-loops`, `#pragma GCC unroll N` |
| `-qopenmp` | `-fopenmp` |
| `-qopt-assume-safe-padding` | not provided (masked tails use aligned masks or gather/scatter) |

**Where GCC-KNC deliberately differs: floating point** (ADR-0003, ADR-0009 point 7). ICC defaults
to `-fp-model fast=1`, which reassociates, contracts and approximates. GCC-KNC keeps IEEE
semantics at every `-O` level: vector FP32 and FP64 division and square root are correctly rounded
in every rounding mode (FP64 since [S10-09](../work/tickets/S10-09.md)). The expansions use FMA
internally, which `-ffp-contract` does not affect because the result equals the IEEE operation. No
approximation is used without an opt-in. `-ffast-math` is the
nearest match to ICC's default; it also links `crtfastmath`, which flushes subnormals. ICC's
`-no-prec-div` / `-fimf-precision=low` approximate forms are not built yet (ADR-0003 point 5).
`-ffp-contract` is GCC's default (`fast` in GNU C modes, `off` with `-std=c11`).

## `-mphinix`

One flag for the measured best set ([S8-16](../work/tickets/S8-16.md)): Phi plus phoenix.
Direction ([ADR-0021](adr/0021-phinix-intelligent-accelerator-mode.md)): `-mphinix` is GCC-KNC's intelligent accelerator mode. Each
automatic optimization (many-core parallelization, adaptive worker choice, prefetching, loop-nest restructuring) joins it only
after its own gate, numerical semantics are preserved, and running serially where parallel would be slower is part of the mode.
This section describes what it does today.
The driver expands it before `cc1` runs, so `-###` shows exactly what it means:

Expansion: `-O3 -march=knc -mtune=knc -fprefetch-loop-arrays -munroll-only-small-loops -malign-data=cacheline -ftree-parallelize-loops -mknc-adaptive-autopar`

`-mphinix` uses the same numerical rules as `-O2`. It preserves the language's math `errno`
default and implies neither fast-math nor reassociation. Last-bit differences from x87
excess precision remain possible, as at any `-O3`. The `-O3` loop optimizations can also
enable vector math calls for functions eligible under the default `errno` rules.

- `-mphinix` uses the bare `-ftree-parallelize-loops` form with adaptive worker selection
  ([S16-238](../work/tickets/S16-238.md)). Compile and link with `-mphinix` to get the loop
  parallelizer and its runtime. Use `-ftree-parallelize-loops=N` to request a fixed team, or
  `-fno-tree-parallelize-loops` to turn automatic loop parallelization off. The experimental
  `-mno-knc-adaptive-autopar` also suppresses the PHINIX default. `OMP_NUM_THREADS` and
  `OMP_THREAD_LIMIT` still apply at run time.
- Pass `-fopenmp` explicitly to enable OpenMP directives and the C++17 `std::execution::par` OpenMP
  backend ([ADR-0023](adr/0023-gcc-compatibility-zero-additional-learning.md)).
  Explicit `-fopenmp` also has these effects.
  - It implies `-pthread`, which defines `_REENTRANT` and links `libpthread.so.0`. This makes
    libstdc++ reference counts (`shared_ptr`, locales) atomic in C++ programs.
  - `_OPENMP` is defined, so code under `#ifdef _OPENMP` is compiled.
  - `#pragma omp simd` and `declare simd` take effect ([S15-05](../work/tickets/S15-05.md)).
  - gfortran implies `-frecursive`: local arrays larger than 64 KiB live on the stack, not in static
    storage, unless `-fmax-stack-var-size=` is given.
- `-O3` adds the dynamic vectorizer cost model and predictive commoning to the `-march=knc`
  defaults above; the next three flags are those defaults, written out.
- C and C++ keep the same `-fmath-errno` default as at `-O2`, so calls such as `expf` stay scalar.
  Pass `-fno-math-errno` or `-ffast-math` explicitly to allow vector forms of these calls.
  Fortran keeps its `-fno-math-errno` default.
- Each part yields to an explicit user setting of the same option, given before or after
  `-mphinix` (`-O2`, `-mtune=`, `-fno-prefetch-loop-arrays`, `-funroll-loops`, `-malign-data=`).
- KNC only: with another `-march=` it is an error, and an x86 compiler does not accept it.

Set `GCC_KNC_PHINIX_REPORT=1` at run time to print per-region outcome counts,
worker counts and elapsed TSC ticks at exit. For a region with a live row
guard, the elapsed ticks include the inspection in the outcome that follows
it, including a launch that uses only one worker. The inspection contributes
time to that outcome and leaves its call and worker counts unchanged.

When `-mphinix` still enabled `-fopenmp` by default, [S15-87](../work/tickets/S15-87.md) measured
clox, Bullet, SQLite, HPCG and Q2 on the card. Those serial programs ran as fast as before, with a
1–2 ms launch cost to load the library. S16-82 removed the OpenMP default under ADR-0023.

What "best" means (owner, 2026-11-10): the one flag most people should use for speed on ordinary
programs, so they need not combine flags themselves. It is not "every optimization on", and it need not
beat `-O2` on every kernel. The bar is the best median across a set of ordinary programs, with no
program more than 5% slower than `-O2 -march=knc` unless the cause is known. Its contents are chosen by
that measurement on the M4 corpus (backlog E7-14); if `-O2` plus chosen extras beats `-O3`, the
expansion changes to that. Until then it is `-O3` plus the KNC defaults, with S8-22's fix for the two
`-O3` transforms that put x87 code on KNC hot paths.

On a terminal, `-mphinix` also prints the rising-phoenix banner once, and draws an apt-style
progress bar, one step per driver job (`[####......] 40%  compiling foo.c (2/5)`). The bar
sits on the terminal's last line, below a scroll region, so warnings and errors scroll above it
unchanged, and it is cleared on exit.

After compiling, the driver prints one PHINIX summary for the invocation. It reports IMCI main
loops, outlined and guarded autopar regions, prefetch streams and indexed-prefetch loops, worker
selection, and the effective numerical policy across the functions compiled. The numerical policy
lists `-fno-math-errno` when it applies to a C or C++ function. When `-flto` is active the summary
says counts are unavailable. Link-only commands have no compile summary.

| Switch | Effect |
|---|---|
| `-mno-phinix-banner` | Suppress the banner and compile summary. |
| `-mprogress` | The progress bar without `-mphinix`. |
| `-mno-progress` | No progress bar. |

Terminal output is suppressed when stderr is not a terminal, under `-E` or `-o -`, with `-###`, `-v` or
`--version`, or under make's `-j` or jobserver (`MAKEFLAGS`). The banner and summary stay off in nested
LTO drivers. Terminal output goes to stderr and preserves the exit status, diagnostics and output files.

`-mphinix` without `-mknc-card=` also detects the card (`-mknc-card=native`, next section).

## `-mknc-card=`

Every KNC card has the same core (ISA, L1, L2, TLB), so a card model changes tuning, never the
instruction set ([S9-13](../work/tickets/S9-13.md)). `-mknc-card=MODEL` sets the model's values
for the parameters that follow the memory system; each yields to an explicit `--param`, given
before or after it. The driver expands it, so `-###` shows the `--param`s. KNC only: with another
`-march=` it is an error, and an x86 compiler does not accept it.

| Model | Cards (accepted as names, `-mknc-card=7120` is `7100`) | Cores | Clock | GB/s per core | `knc-prefetch-l2-distance` | `knc-prefetch-l1-distance` |
|---|---|---|---|---|---|---|
| `generic` (default) | any | | | | 32 | 16 |
| `3100` | 3110P, 3115A, 3120A, 3120P | 57 | 1.1 GHz | 4.2 | 23, derived, not measured | 16 |
| `5100` | 5110P, 5120D | 60 | 1.053 GHz | 5.3 | 29, derived, not measured | 16 |
| `7100` | 7110P, 7110X, 7120P, 7120X, 7120A, 7120D | 61 | 1.238 GHz | 5.8 | 32, measured on a 7120P ([S8-03](../work/tickets/S8-03.md)) | 16 |

- The model: the L2 prefetch distance (lines) must cover memory latency x bandwidth per core.
  Latency in ns is about the same on the three (GDDR5 on the same ring), and a stream that waits
  on memory consumes lines at the bandwidth, not the clock, so the distance scales with bandwidth
  per core: 32 x 4.2 / 5.8 = 23 and 32 x 5.3 / 5.8 = 29.
- The L1 distance covers an L2 hit, which costs the same core cycles on every model: 16 for all.
- `generic` is the longest distance, 32: a distance too short stalls on every line, one too
  long only keeps a few more lines in the 512 KB L2. So plain `-march=knc` (no `-mknc-card=`)
  adds no `--param` and gives the same code on every machine.
- Not card-dependent, so unchanged by the model: `knc-threads-per-core`, the S8-13
  streaming-store threshold (cache size), the cache parameters, unrolling and vector costs.

`-mknc-card=native` picks the model before `cc1` runs:

- On a card (a native compiler, `cpu family` 11 in `/proc/cpuinfo`): the number of distinct
  `core id` values, which includes the core MPSS keeps for the OS: 61 is `7100`, 59-60 `5100`,
  56-57 `3100`. A `MemTotal` in `/proc/meminfo` over 12 GiB is a `7100` (the only 16 GB model)
  even if a kernel hides the OS core.
- On a Linux host with MPSS 3.x: each `/sys/class/mic/micN` whose `family` is `x100`, by the
  first digit after the dash in its `sku` (`C0-7120 P/A/X/D`, `B1PRQ-5110P/5120D`; the names are
  from mpss-modules `host/linsysfs.c`). One model: that model. Different models: an error that
  names them and asks for `-mknc-card=MODEL`.
- Nothing found (a Windows host, a host without MPSS): `generic`, with a one-line note on stderr.

## Writing fast code for KNC

Guidance for programs on the Intel® Xeon Phi™ x100 coprocessor, in our own words. Sources are
named per claim; none of this is Intel text (ADR-0013).

**Threads per core.**
- Use 4 per core for compute-bound loops: one thread cannot issue back to back on this in-order
  core, so the compiler assumes 4 (`knc-threads-per-core`, [best-practice review](research/knc-best-practice-review.md) item 3).
- Pure streaming code may run faster at 1-2 per core: McCalpin's STREAM loses about 10% at 4
  (review item 10); our own prefetch and unroll measurements are C5 and S8-15 ([knc-costs.md](research/knc-costs.md)).
- Tell the compiler what you run: `--param knc-threads-per-core=N` (ICC `-qopt-threads-per-core=N`).
  At 1-3 it uses two reduction chains and a longer L1 prefetch distance (C7, C5).
- libgomp's default team, when you set neither `OMP_NUM_THREADS` nor `OMP_PLACES`, is 4 threads per
  core (240 on a 61-core card). `GOMP_KNC_THREADS_PER_CORE=1..4` changes it. Try 2 (or 1 for
  streaming code) for short programs and many small regions: on the card they ran 16-33% faster at
  2 than at 4, while long compute-bound runs were up to about 10% slower at 2 (S13-02,
  [s13-02-phase2.md](research/s13-02-phase2.md)). `OMP_NUM_THREADS`, `num_threads` and
  `omp_set_num_threads` always win.
- An outer OpenMP region that pins the initial thread to one CPU leaves that binding in effect
  after the join, so threads and processes created from serial code inherit the mask, and a new
  pthread can use an explicit mask set with `pthread_attr_setaffinity_np`.

**First touch and parallel regions.**
- Initialize data in the thread that will use it (the same `schedule(static)` loop shape), so
  pages are first written, and cached, where they are used (PRACE §13.2.2-13.2.8, review item 10).
- Prefer fewer, larger `parallel` regions over many small ones: each fork and join costs a barrier
  across up to 240 threads. Use `nowait` on a worksharing loop when the next loop does not read
  what it wrote. libgomp's static-schedule and spin choices are in S9-08 and S9-10.

**Heap.**
- Allocate large blocks once and reuse them across time steps. Each `malloc` above glibc's mmap
  threshold is an `mmap` plus page zeroing, and freeing it is an `munmap` (review item 4).
- glibc knobs, set in the environment (ICC's `-qopt-malloc-options` did this at link time):
  `MALLOC_MMAP_THRESHOLD_=<bytes>` (large, for example 1073741824, keeps big blocks on the heap)
  with `MALLOC_TRIM_THRESHOLD_=<bytes>` (large, so freed memory is not returned each step).
  Not adopted as a compiler or libgomp default; measure on your program.
- Arenas and stacks: libgomp sets `MALLOC_ARENA_MAX` from the card's memory unless you set it
  (ADR-0012, S9-12; WRF runs at 64). Thread stacks reserve address space too: set
  `OMP_STACKSIZE` for 240 threads ([knc-libgomp.md](research/knc-libgomp.md) section 6).

**Differences from ICC `-mmic` defaults.**
- ICC flushed subnormals to zero (`-ftz`) and used faster, less accurate divide and
  transcendentals by default. GCC-KNC keeps IEEE at every `-O` level (ADR-0003): subnormals are
  kept, divide and square root are correctly rounded.
- Opt in with `-ffast-math`, which links `crtfastmath` and flushes subnormals, and also
  reassociates and approximates. There is no separate ICC-style `-no-prec-div` yet (ADR-0003
  point 5). The VPU cost of subnormal operands is the subject of
  [S9-16](../work/tickets/S9-16.md); do not assume flushing is needed for speed until it reports.

Intel and Xeon Phi are trademarks of Intel Corporation or its subsidiaries.
