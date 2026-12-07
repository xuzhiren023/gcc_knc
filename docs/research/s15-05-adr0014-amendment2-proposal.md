# S15-05 proposal: ADR-0014 Amendment 2, OpenMP `declare simd` clones for KNC

**Status:** approved by the lead 2026-11-19 00:35 EST with the decisions below; the lead moves the
text into ADR-0014 and ADR-0011 at merge.

**Lead decisions.** (1) `<K>` is **`k`**, a letter private to GCC-KNC. It is not Intel's letter and
no ICC compatibility is claimed; no verified page of the Intel Vector Function ABI document exists
in the project, and the choice is revisited only if the owner supplies that document. (2) The mask
is `unsigned int`. (3) The narrow cases (1-/2-byte vector parameters or results, `simdlen` other
than 8 or 16) give no clone, a warning, and scalar calls. (4) ADR-0011 point 2 is narrowed for user
`declare simd` functions only; libknc_vmath keeps `__knc_vmath_*`. (5) The libknc_vmath header
attributes (point 7) are ticket S15-18, not S15-05.

Original proposal follows (written 2026-11-19 before approval).
Engineers do not edit `docs/adr/`; if the lead accepts this, the text under "Amendment text" is meant
to be moved into ADR-0014 by the lead (with a matching note on ADR-0011 point 2).

## What was read (all local)

- `gcc/config/i386/i386.cc` `ix86_simd_clone_compute_vecsize_and_simdlen`, `ix86_simd_clone_usable`;
  `i386-options.cc` `ix86_simd_clone_adjust`; `omp-simd-clone.cc` (mangling, argument and mask
  types); `tree-vect-stmts.cc` `vectorizable_simd_clone_call` (mask handling); `i386.cc`
  `ix86_get_mask_mode`; `i386-knc.cc` `ix86_knc_veclibabi` and `ix86_knc_option_override`
  (tree: knc 6c8122de9db).
- ADR-0006, 0007, 0011, 0013, 0014 with Amendment 1; `contrib/knc-vecmath/libknc_vmath/knc_vmath.h`;
  knc-boinc S13-07 note sections 4.1 and 5 (read-only).

**Cause of today's error (read in the source, not yet reproduced by a test).** Under `-march=knc`
the hook picks ISA letter `b`; `ix86_simd_clone_adjust` then sees no SSE2 and gives the clone the
target attribute `sse2`; parsing that attribute runs the KNC option check, which reports "SSE, AVX
and MMX options are not supported". The red test will confirm this.

## One fact I could not verify: the ISA letter

The ticket asks for the letter from the Intel Vector Function ABI document with a page reference.
**That document is not in the project** (not in `docs/research/knc-references.md`, and the
`.work/_shared/knc-refs` folder the index names does not exist on this machine). I did not download
it. What I have:

- *Verified locally:* GCC's own `omp-simd-clone.cc` (comment in
  `simd_clone_compute_base_data_type`, rule "e") records that the Intel Vector ABI has a rule
  specific to Intel Xeon Phi native compilation (8- and 16-bit characteristic types become `int`),
  and that GCC never implemented the Xeon Phi variant. GCC uses `b`, `c`, `d`, `e` for x86; `n` and
  `s` are taken by AArch64/GCN.
- *From memory, unverified, no page:* Intel's document lists its own ISA letters as `x` (SSE2),
  `y` (AVX), `Y` (AVX2), `z` (the 512-bit Xeon Phi coprocessor class) and `Z` (AVX-512), so ICC for
  MIC would have emitted `_ZGVz...` names. I do not remember how that document passes the mask for
  the coprocessor class (integer, mask register or vector), so I cannot say whether the convention
  below matches it.

So the letter is the lead's decision (see "Decisions needed"). The rest of the proposal does not
depend on which letter is chosen; it is written with a placeholder `<K>`.

## Amendment text (proposed)

### Amendment 2: OpenMP `declare simd` clones for KNC (S15-05)

**Problem.** `#pragma omp declare simd` / `!$omp declare simd` under `-fopenmp` or `-fopenmp-simd`
does not compile for `-march=knc`: the i386 simd-clone hooks only know the SSE/AVX/AVX2/AVX-512
families.

**Decision.**

1. **One family.** Under `-march=knc` a `declare simd` function gets exactly one clone family,
   ISA letter `<K>`, whether or not the function is public: `vecsize_int = vecsize_float = 512`.
   No `b`, `c`, `d` or `e` clone is created, declared or called, and a `<K>` clone is never usable
   outside `-march=knc`. The clone gets no target attribute (it is compiled with the options of
   its translation unit).
2. **Name.** GCC's generic mangling, unchanged: `_ZGV<K><M|N><simdlen><parameter kinds>_<name>`,
   `N` for notinbranch, `M` for inbranch; parameter kinds as `omp-simd-clone.cc` writes them
   (`v` vector, `u` uniform, `l`/`R`/`L`/`U` linear with optional step, `s<n>` variable step,
   `a<n>` alignment). Examples: `float f(float)` gives `_ZGV<K>N16v_f` and `_ZGV<K>M16v_f`;
   `double g(double, int)` with `uniform` on the second gives `_ZGV<K>N8vu_g`.
   ADR-0011 point 2 is narrowed accordingly: `_ZGV` names with letter `<K>` exist for user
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
   - The result returns in `zmm0` when it is one vector of at most 64 bytes. A wider result (16
     doubles) is the array of 64-byte vectors the generic code builds and returns under the
     ordinary aggregate rule (in memory, hidden pointer).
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
     5 is still unproven); it is not proposed. Giving libm names `_ZGV<K>` aliases plus a
     `declare simd` math header would add nothing over the veclib hook and is excluded by
     ADR-0011.
   - The header change and its test are library work, not i386 hook work. Proposed as a small
     follow-up ticket (library lane) unless the lead wants it inside S15-05.

**Proof required by S15-05.** T1 red-then-green: C and Fortran `declare simd` (uniform, linear,
notinbranch, inbranch) compile under `-fopenmp` and `-fopenmp-simd`; the object defines exactly the
`<K>` `N` and `M` symbols and no `b`-`e` symbol; an `omp simd` loop in another function calls the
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

## Decisions needed from the lead

1. **The ISA letter `<K>`.**
   - (a) Intel's letter for the coprocessor class, as the ticket intends. I believe it is `z` but
     cannot cite the page: the document is not in the project. This needs the lead to provide the
     document (or the page fact) so the letter and the page go into the ADR, and so the mask
     convention can be compared. Using Intel's letter while passing the mask differently would
     repeat the hazard ADR-0011 names (a symbol that claims an ABI it does not follow).
   - (b) A GCC-KNC private letter, `k`, used by no GCC target (`b c d e n s`) and, as far as I
     recall, by no Intel class (`x y Y z Z`). Claims nothing about ICC, needs no vendor document,
     and matches "no interoperability with ICC is claimed". **My recommendation if the document
     cannot be supplied or its mask convention differs from point 5.** If the document is supplied
     and agrees with point 5, (a) is better because it is what the ticket asked for.
2. **Mask argument type:** `unsigned int` (proposed: generic AVX-512 path, same as libknc_vmath
   `_m`) or a 16-bit `__mmask16`-style integer (ADR-0014 point 1's wording). Same register either
   way; only the declared type and the upper-bit rule differ.
3. **Narrow and odd cases:** accept "no clone, warning, scalar calls" for 1-/2-byte vector
   parameters and for `simdlen` other than 8 or 16 (proposed), or require more in this ticket.
4. **ADR-0011 point 2:** accept the narrowing in point 2 above (`_ZGV<K>` for user functions only).
5. **libknc_vmath declarations (point 7):** inside S15-05 or a separate library ticket (proposed:
   separate), and whether `const` on the public header is accepted with the round-to-nearest
   wording.

## What the implementation showed (2026-11-19, GCC a6bb14eefca, host only, nothing run on the card)

- An 8-lane clone with a 4-byte parameter (`double g (double, int)`) **is** called from an `omp simd`
  loop: the `int` vector travels as a 32-byte piece (amendment 1 point 4), loaded from the stack with a
  replicating broadcast. Not measured.
- Follow-up 1 (limitation): a clone whose parameter needs two `zmm` (`simdlen(16)` on a `double`
  function) is created and callable, but the vectorizer does not call it; such loops keep the scalar
  call.
- Follow-up 2 (speed, not correctness): the body of an **inbranch** clone is not vectorized again. It
  runs lane by lane on x87 under a bit test of the mask (`_ZGVkM16v_gate` in the T1 file). The
  notinbranch bodies are packed (`vmulps`/`vfmadd` on `zmm`).

## S15-19 correction (2026-11-19, GCC 90d08a6253e, host only)

- Follow-up 1 was only partly right. A two-zmm **parameter** clone is called when the loop has 16 lanes:
  `float wf (double)` with simdlen(16), called from a float loop, gives `call _ZGVkN16v_wf`. A loop over
  doubles has 8 lanes, so it never picks a 16-lane clone. That is the generic vectorizer, the same on x86.
- A 16-double **result** did not compile: "unsupported KNC register ABI mode", in the clone and in a
  vectorized caller. The clone's array-of-two-V8DF return type is rejected by ADR-0014 point 1.
  S15-19 now creates no clone for a result wider than one zmm, warns "unsupported simdlen 16 for return
  type 'double'", and the calls stay scalar (tests/t1/knc-declare-simd-wide.c).
- Follow-up 2: the inbranch body if-converts. Only `mask >> iter` blocks it: there is no V16SI
  variable-shift optab, although `vpsrlvd` exists as `knc_div_shift_right`. Not done: no corpus or
  knc-boinc code uses declare simd, so both speed gaps are closed as research.
