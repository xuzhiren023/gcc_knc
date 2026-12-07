# ADR-0014: The KNC vector argument ABI, and how loops call vector math

**Status:** Accepted 2026-11-11 by the lead under the owner's blanket approval for Sprint 10
("tonight ... s10 work for almost half; you have my blanket approval for recommended action").
**Input:** ADR-0005 point 6 (vector arguments are an error today), ADR-0011 (names
`__knc_vmath_<name>_<lanes>`, never `_ZGV`), backlog E6-07, E7-01, E7-02; S2-02 (scalar float and
double arguments travel in `zmm` lane 0).

## Context

Sprint 10's goal is vector math v0 and a documented vector function ABI. The copied vector math
(`contrib/knc-vecmath`, ADR-0011) has by-value entry points that GCC-KNC cannot compile, because a
512-bit vector argument or result is an error under `-march=knc`. Loops that call `expf`, `logf` or
`pow` therefore stay scalar x87. The intrinsics work (E6-05) needs the same by-value convention for
any intrinsic that is not inlined.

## Decision

1. **512-bit vectors pass in registers, like the x86-64 psABI's `__m512` rule, on KNC's `zmm`.**
   - Arguments of 64-byte vector type (`__m512`, `__m512d`, `__m512i`, GCC `vector_size (64)`) go in
     `zmm0`-`zmm7` in order, sharing that sequence with the scalar float and double arguments that
     already travel in `zmm` lane 0 (S2-02). Further vector arguments go on the stack, 64-byte
     aligned. A 64-byte vector result returns in `zmm0`.
   - All `zmm` and `k` registers stay caller-saved, as today.
   - Masks (`__mmask16`) are 16-bit integers under the ordinary integer rules.
   - Vector arguments to a variadic function go in memory; `va_arg` of a vector type keeps its
     current error (ADR-0005 point 6) until a ticket needs it.
   - Before implementing, check this against Intel's K1OM psABI supplement if a copy is obtainable,
     and record agreement or differences in the ticket (facts only, ADR-0013).
2. **Loops reach vector math through an i386-style vector library hook, `-mveclibabi=knc`.**
   - The vectorizer replaces a vectorizable call of `expf`, `logf`, `powf`, `exp`, `log`, `pow` (v0
     set) by a call of `__knc_vmath_expf_16` and kin, the way i386 does for SVML. No simd clones and
     no `_ZGV` names (ADR-0011).
   - `-march=knc` turns the hook on by default. It only fires where GCC may vectorize the call, which
     needs `-fno-math-errno` (the default for Fortran, an explicit choice for C and C++), except for
     the side-effect-free functions GCC may vectorize anyway. Since S16-223 (ADR-0021 correction of
     2026-12-03), `-mphinix` no longer adds `-fno-math-errno`; `docs/gcc-knc-flags.md` says so.
3. **The library is ours and links automatically.** `libknc_vmath.a` (and `.so`) installs in the
   prefix; the KNC link spec names the static archive after `-lm`, so only programs that reference it
   pull members in. Entry points are the copied algorithms' pointer-form cores behind by-value
   wrappers that use point 1's convention.
4. **Accuracy and IEEE behaviour are the default.** v0 functions must be within the receipts'
   targets (about 1 ulp or better, round to nearest, all lanes) and handle NaN, infinities,
   subnormals, overflow and underflow as the scalar libm does, checked on the card against a host
   high-precision reference. Relaxed variants get their own suffix (ADR-0011) and are never the
   default. Masked variants (`_m`) take the mask as their last, integer argument.

## Consequences

- ADR-0005 point 6 is amended: 64-byte vector arguments and results are legal under `-march=knc`
  (variadic vectors excepted).
- Sprint 10 runs as: the ABI (S10-01), the library and its requalification (S10-02, can start in
  parallel on the pointer-form cores), the vectorizer binding and link spec (S10-03, after S10-01),
  the speed measurement (S10-04), then the batch check (S10-05).

## Amendment 1: 16- and 32-byte generic vectors (S14-01)

**Status:** Accepted 2026-11-18 by the lead under the owner's standing approval for that night
("preapproval on all requests to pick the recommended one"); the owner may revise it before S14-01
merges. **Input:** S14-01; CURRENT_STATE "Generic vector types" (lead test 2026-11-15: `vector_size
(32)` and `(16)` lower element by element to x87; a 16-byte vector by value is a hard error, a
32-byte one warns); ADR-0007 (S3-03: masks never suppress a fault; masked-off FP lanes are not yet
shown to raise no flags); ADR-0008 point 7 (V16QI/V16HI transport-only homes, line-contained
memory forms).

**Problem.** GCC generic vectors of 16 and 32 bytes (FFTW's generic-simd128/256 codelets, portable
SIMD code) get no IMCI on KNC, and passing a 16-byte one by value does not compile.

**Decision.**

1. **Modes.** V4SF, V2DF, V8SF, V4DF and the integer modes of the same sizes (V4SI, V2DI, V8SI,
   V4DI) become legal KNC vector modes through a separate predicate (not `ix86_knc_packed_mode_p`).
   Byte and word generic vectors stay as they are (ADR-0008 point 7). Any operation without a
   correct lane-wise IMCI form (integer division, unsupported shuffles) keeps today's element-wise
   lowering: slower, never wrong.
2. **Register home: the value replicated across the whole `zmm`.** A 16-byte value occupies each
   128-bit lane (4 copies), a 32-byte value each 256-bit half (2 copies). Lane-wise IMCI operations
   on all 16 or 8 lanes then compute the same values in every copy, so they raise exactly the IEEE
   flags the live lanes raise, with no write-masks and no reliance on unproven masked-lane flag
   behaviour (ADR-0007 point 5) — including the division and square-root sequences (ADR-0003).
   Operations that move data across 128-bit lanes (permutes, extracts, inserts, reductions)
   restore the replication before the value is used lane-wise (for example `vpermf32x4`).
3. **Memory: exactly the object, never past it.** At natural alignment (16 or 32 bytes, the
   default for these types) the object lies in one 64-byte line, so:
   - loads use a line-contained broadcast that also builds the home of point 2
     (`vbroadcastf32x4` for 16 bytes, `vbroadcastf64x4` for 32 bytes, and the integer forms);
   - stores use `vpackstorel*` (or a masked aligned store) under a mask of exactly the object's
     elements, within its line.
   An under-aligned object (packed members, `aligned (1)` typedefs, unknown-alignment pointers
   where GCC cannot prove natural alignment) goes through an aligned stack slot with scalar or
   integer moves, as S12-32/S12-34 do for byte vectors. The unaligned unpack/pack pair is never
   used (it faults at a page end).
4. **Passing by value.** A 16- or 32-byte vector argument takes the next register of the
   `zmm0`-`zmm7` sequence of point 1 above; a result returns in `zmm0`. The value is in the low 16
   or 32 bytes and the rest of the register is unspecified at the call boundary; the callee or the
   caller re-establishes point 2. Further arguments go on the stack at the vector's own size and
   alignment. Variadic arguments go in memory, like 64-byte vectors. The hard error and the
   `-Wpsabi` warning for these sizes go away under `-march=knc`. This is GCC-KNC's own convention;
   no interoperability with ICC is claimed (record any K1OM psABI facts on the ticket, ADR-0013).
5. **The auto-vectorizer does not choose these sizes.** `autovectorize_vector_modes` stays
   64-byte only, so compiled loops, M4 and the M5 scores do not change. Offering 16/32-byte modes
   to the vectorizer (short loops, SLP) needs its own measured ticket.
6. **Where the code goes.** KNC files and ADR-0006 hooks only; x86 output identical.

**Proof required by S14-01.** A card probe first, before the backend work relies on it: an operation
that raises a flag in a live lane raises it exactly once in MXCSR and the replicated copies add
nothing (divide by zero, invalid, overflow, inexact on V4SF and V2DF); a 16- and a 32-byte load and
store at the last bytes before an unmapped page complete without a fault. Then T1 red-then-green
(zmm arithmetic and no x87 for `vector_size (16)` and `(32)` kernels, a by-value call round trip),
FFTW 3.3.x `--enable-generic-simd128` and `--enable-generic-simd256` passing its own `make check` on
the card, the knc-twin model of one codelet (lead note 2026-11-15) against the measured speed, and
x86 identity.

**Consequences.** ADR-0005 point 6 and point 1 of this ADR are extended to 16- and 32-byte vectors.
If the card probe shows replicated copies do change the flags, S14-01 stops and the lead amends
point 2 (masked forms or a zeroed home with masked division).

## Amendment 2: OpenMP `declare simd` clones for KNC (S15-05)

Accepted by the lead 2026-11-19 under the owner's overnight preapproval (S15-05, merged). Decisions: ISA letter `k`, private to GCC-KNC and not ICC-compatible (no verified Intel Vector Function ABI page; revisit only if the owner supplies the document); mask `unsigned int`; no clone for 1- and 2-byte vector types or simdlen other than 8/16; ADR-0011 point 2 narrowed as below; the libknc_vmath header attributes are S15-18. Known limits recorded as S15-19 (inbranch bodies not re-vectorized; two-zmm clones not called). Card check: bit-exact against the scalar functions (S15-05). x86 identical (1962 files).

**Problem.** `#pragma omp declare simd` / `!$omp declare simd` under `-fopenmp` or `-fopenmp-simd`
does not compile for `-march=knc`: the i386 simd-clone hooks only know the SSE/AVX/AVX2/AVX-512
families.

**Decision.**

1. **One family.** Under `-march=knc` a `declare simd` function gets exactly one clone family,
   ISA letter `k`, whether or not the function is public: `vecsize_int = vecsize_float = 512`.
   No `b`, `c`, `d` or `e` clone is created, declared or called, and a `k` clone is never usable
   outside `-march=knc`. The clone gets no target attribute (it is compiled with the options of
   its translation unit).
2. **Name.** GCC's generic mangling, unchanged: `_ZGVk<M|N><simdlen><parameter kinds>_<name>`,
   `N` for notinbranch, `M` for inbranch; parameter kinds as `omp-simd-clone.cc` writes them
   (`v` vector, `u` uniform, `l`/`R`/`L`/`U` linear with optional step, `s<n>` variable step,
   `a<n>` alignment). Examples: `float f(float)` gives `_ZGVkN16v_f` and `_ZGVkM16v_f`;
   `double g(double, int)` with `uniform` on the second gives `_ZGVkN8vu_g`.
   ADR-0011 point 2 is narrowed accordingly: `_ZGV` names with letter `k` exist for user
   `declare simd` functions only; libknc_vmath keeps `__knc_vmath_*` and defines no `_ZGV` name;
   the x86 letters `b`-`e` are still never defined or referenced for KNC code.
3. **Vector length.** Default `simdlen` = 512 / bits of the characteristic type: 16 for `float`,
   `int` (and other 4-byte types), 8 for `double`, 8-byte integers and pointers. An explicit
   `simdlen` is accepted when it is 8 or 16; any other value gets the existing "unsupported
   simdlen" warning and no clone.
4. **Types.** Vector (non-uniform, non-linear) parameters and the return value may be 4- or 8-byte
   integers, pointers, `float` and `double`. A function with a 1- or 2-byte vector parameter or
   return value gets no clone, with the existing "unsupported argument/return type for simd"
   warning: KNC byte and word vectors are transport-only (ADR-0008 point 7). Calls then stay
   scalar, which is slower and never wrong. Uniform and linear parameters stay scalar and may be
   any type the scalar ABI passes, as on x86.
5. **Calling convention: points 1 and 4 of this ADR, nothing new.**
   - Each vector parameter is passed as GCC's generic clone code builds it: `simdlen` elements in
     one vector when that is at most 64 bytes, otherwise as consecutive 64-byte vectors, lowest
     lanes first. A 64-byte piece follows point 1 (next of `zmm0`-`zmm7`, then the stack, 64-byte
     aligned). A 32-byte piece (4-byte elements in an 8-lane clone, for example the `int` of
     `double g(double, int)`) follows Amendment 1 point 4: low 32 bytes of the next `zmm`, rest
     unspecified. The register sequence is shared with scalar `float`/`double` uniform arguments
     (S2-02); integer uniform and linear arguments use the integer registers as usual.
   - The result returns in `zmm0` when it is one vector of at most 64 bytes. **Amended by S15-19
     (2026-11-19):** a clone whose result would exceed one zmm (for example `simdlen(16)` on a `double`
     function) is not created; the compiler warns ("unsupported simdlen ... for return type") and calls
     stay scalar. The earlier text (return the array of vectors in memory) was never implemented and is
     withdrawn. Parameters wider than one zmm are unchanged (consecutive zmm pieces).
   - **Mask (inbranch).** The last argument(s): one `unsigned int` per group of
     512 / bits(characteristic type) lanes (so one for the default `simdlen`, two for
     `simdlen(16)` on a `double` function), passed under the ordinary integer rules. Bit *i* set
     means lane *i* of that group is active. The caller passes zero in the bits at and above the
     lane count and the callee ignores them. This is `mask_mode = SImode`, the path GCC's generic
     code already uses for AVX-512, and it is the same register picture as libknc_vmath's `_m`
     entry points (point 4 of this ADR: mask last, integer). In the caller the vectorizer's IMCI
     mask (`k` register, HImode or QImode per ADR-0007) is moved to the integer register; in the
     callee it goes back to a `k` register when the body vectorizes.
   - Result lanes whose mask bit is clear are unspecified, and the callee does not evaluate the
     scalar body for them (GCC's generic clone body guards each lane). All `zmm` and `k` registers
     stay caller-saved.
   - This is GCC-KNC's own convention. No link compatibility with ICC-built vector functions is
     claimed or tested (as in Amendment 1 point 4).
6. **Where the code goes (ADR-0006).** The three hooks get one KNC line each, in front of the x86
   ISA choice, calling into `i386-knc.cc`: `ix86_simd_clone_compute_vecsize_and_simdlen` (after the
   shared type checks, which are not copied), `ix86_simd_clone_usable`, `ix86_simd_clone_adjust`.
   Prototypes go in `i386-knc.h` in one edit. No shared `.md` change. x86 output identical.
7. **libknc_vmath: a declaration the compiler can hoist.** The clone convention of point 5 is the
   by-value convention the library's `__knc_vmath_<name>_<lanes>` entry points already use, so no
   new entry points are needed. What is missing is in the declarations and in the contract:
   - `knc_vmath.h` declares every by-value entry point, unmasked and `_m`, with
     `__attribute__ ((const, nothrow, leaf))`. `const` is what lets GCC move a call with
     loop-invariant vector arguments out of a loop and merge equal calls in hand-written
     vector-extension code; the compiler-generated declaration (`-mveclibabi=knc`) already has it.
     It is honest because the entry points read only their arguments, never set `errno`, and are
     qualified for round-to-nearest only (the veclib hook already declines under
     `-frounding-math`; the header says so too). As for any `const` function, GCC may then call it
     fewer times, so exception flags are raised at least once per distinct evaluation, not once
     per source-level call.
   - The header states lane independence as a contract (and the library tests check it for each
     function): lane *i* of the result depends only on lane *i* of the arguments, and an active
     lane of `f_m (x, mask)` is bit-identical to lane *i* of `f (x)`. That is the missing fact the
     knc-boinc note asks for: a hand kernel may evaluate invariant inputs once with all lanes
     active and select lanes afterwards.
   - The pointer-form cores (`__knc_vmath_core_*`: arguments, merge source and result through
     memory) stay as internal building blocks and are documented as not for hot loops. They write
     through a pointer, so they cannot be `const`, and `pure` would not let GCC hoist them across
     the stores of a typical kernel either.
   - *Why not more.* GCC has no attribute that says "lane-independent", so the compiler itself
     cannot turn a masked call with a varying mask into a hoisted unmasked call plus a select;
     only the scalar function plus `declare simd` carries that meaning, and loops over scalar
     `pow`/`exp` already get it through the veclib hook. An inline `_m` wrapper in the header
     (unmasked call, then select) would give it to hand code, but it evaluates the inactive
     lanes, which breaks the `_m` promise that inactive lanes raise no exception (ADR-0007 point
     5 is still unproven); it is not proposed. Giving libm names `_ZGVk` aliases plus a
     `declare simd` math header would add nothing over the veclib hook and is excluded by
     ADR-0011.
   - The header change and its test are library work: ticket S15-18.

**Proof required by S15-05.** T1 red-then-green: C and Fortran `declare simd` (uniform, linear,
notinbranch, inbranch) compile under `-fopenmp` and `-fopenmp-simd`; the object defines exactly the
`k` `N` and `M` symbols and no `b`-`e` symbol; an `omp simd` loop in another function calls the
16-lane clone (scan for the call, no scalar call left in the vector body), with a negative twin (a
loop with a carried dependence still calls the scalar function); a two-file case (declaration only
in the caller) links at T2. The `-O2 -ftree-vectorize` and `-O3` ICE sweeps unchanged. A staged
card binary whose clone results (unmasked, and masked with every mask of a small set) are compared
bit for bit with the scalar function, inputs read at run time, clone in a separate translation
unit. x86 identity by the lead's batch check.

**Consequences and known limits.**
- Inside the clone the scalar body becomes a `simdlen`-iteration loop that the vectorizer must
  vectorize again; where it cannot (calls, unsupported operations) the clone is correct but runs
  lane by lane.
- Mixed element sizes rely on S14-01's 32-byte modes at the call boundary (8-lane clone with `int`
  or `float` parameters) or on two `zmm` per parameter (16-lane clone with `double` parameters).
  The vectorizer does not choose 32-byte modes by itself (Amendment 1 point 5), so whether a loop
  actually calls such a mixed clone is something T1 will show; if it does not, the call stays
  scalar and that is recorded as a follow-up, not forced in this ticket.
- Fortran passes by reference unless `value` is given: non-`value` arguments must be `uniform` or
  `linear(ref(...))` to be useful; a by-reference vector argument becomes a vector of pointers
  (two `zmm` for 16 lanes), as on x86.

## Amendment 3: by-value aggregates that hold 512-bit vectors (S16-211)

**Status:** Accepted 2026-12-03 by the lead. **Input:** the S16-195 review, which confirmed with two adversarial votes that `struct { __m512 v; }` passed or returned by value is a hard error ("unsupported KNC register ABI mode") under `-march=knc`. Point 1 lifted only bare vectors. `gimplify_parameters` queries `pass_by_reference` for every function body, always_inline helpers included. So wrapper-struct intrinsics code fails to compile, among it ISPC 1.8.2 `knc.h`, on which S16-197 accepts.

**Decision.** Aggregates follow the x86-64 psABI classification, the same way point 1 follows it for bare vectors:
- An aggregate (struct, union, C++ class or closure, nested or not) whose only data is a single 64-byte vector (size 64, alignment 64) is classified like that vector. It passes in the next free `zmm` and returns in `zmm0`.
- Any other aggregate that contains a 64-byte vector is MEMORY class: larger than 64 bytes (`std::pair<__m512, __m512>`) or mixed (`{ __m512 v; int n; }`). It passes on the stack, 64-byte aligned, and returns through the hidden pointer.
- Aggregates of 16- and 32-byte generic vectors follow Amendment 1's rule unchanged. Variadic aggregates holding a 64-byte vector are passed in memory.
- No `-mavx512f` dependence. The KNC hook decides the class.
- Before implementing, compare with Intel's K1OM psABI supplement if a copy is obtainable, and record agreement or differences in the ticket (facts only, ADR-0013).

**Consequences.** ADR-0005 point 6 narrows again: only `va_arg` of a vector type stays an error. S16-197 depends on S16-211.
