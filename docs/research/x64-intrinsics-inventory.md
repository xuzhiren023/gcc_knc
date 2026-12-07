# x64 SIMD intrinsics on KNC

[Machine-readable inventory](x64-intrinsics-inventory.tsv) for S16-114 and [ADR-0025](../adr/0025-x64-simd-intrinsics-on-knc.md). The first tranche covers all 159 callable entries declared in GCC's `xmmintrin.h` and all 238 in `emmintrin.h`, including aliases, callable macros and MMX-operand extensions declared in those headers. The family column identifies the declaring header. The standalone MMX, SSE3 through SSE4.2, AVX, AVX2 and FMA entries require further tranches.

## Reading the inventory

- Prototypes give the return and argument types in declaration order. Macro signatures describe the inputs and result. `x86_instruction` gives the corresponding legacy opcode or a sequence, with `-` for compiler expressions with no fixed opcode. Integer and bit operations leave MXCSR unchanged unless a row says otherwise.
- R27 is the early September 2012 KNC specification. A page in `imci_reference` is a verified source locator. Each mapping class is an inference from the specified instructions. **Single masked IMCI instruction** assumes inputs and results already occupy the low lanes, including the merge input for scalar operations. **Short sequence** includes register reshaping, byte packing or state checks as needed. **Scalar fallback** can require explicit FP or memory semantics. **No equivalent** includes compiler-only expressions and operations whose full hardware effect has no direct counterpart. [R27](https://www.intel.com/content/dam/develop/external/us/en/documents/327364001en.pdf)
- The `rs6000` column refers to the same-named header under `gcc/config/rs6000` in the slot 3 source tree. It lists source line and primitives used. POWER generation and endian conditionals still apply. Interfaces and mappings follow [ADR-0013](../adr/0013-knc-intrinsics-clean-room.md), the December 2024 [SDM volume 2](https://cdrdv2-public.intel.com/843829/325383-sdm-vol-2abcd-dec-24.pdf) and R27.
- RC means MXCSR rounding control. DAZ treats subnormal inputs as signed zero where supported. FTZ flushes tiny results under the instruction's specified conditions. For ordinary x86 arithmetic, a single NaN supplies the result and two NaNs select the first source, quieting a signaling result. The invalid-operation rules apply even when the selected result is already quiet. For the legacy COMI/UCOMI builtins GCC checks unordered explicitly for equality and inequality and reverses operands for less-than and less-or-equal (`i386-expand.cc`, `ix86_expand_sse_comi`). [SDM volume 1](https://cdrdv2-public.intel.com/929351/253665-093-sdm-vol-1.pdf), §4.8.3.5 p.4-17, §10.2.3 pp.10-3–10-6 and §11.5 pp.11-13–11-16.
- KNC arithmetic candidates have the early specification's NaN and signed-zero rules (R27 §§4.6.1.2–4.6.1.3 pp.63–64, verified). Raw MXCSR passthrough would fail to preserve x86 state: KNC reserves bits 7–12 and requires bit 21 set, so x86 exception enables need emulation or a documented limitation (R27 §§4.1, B.3, B.7 pp.55–57, 660, 670, verified early specification).
- The x86 estimate bound is relative error at most `1.5*2^-12` (SDM 2B §4.3 pp.4-536, 4-538, 4-591, 4-593). R27 describes the KNC reciprocal and reciprocal-square-root estimates in ULP and documents invalid and zero exceptions (Ch.6 pp.577–578, 588–589, verified early specification). Suppressing those exceptions and matching the special-value encodings are requirements in addition to the error bound.
- An x86 aligned 16-byte access can be 16-byte aligned without satisfying the IMCI aligned memory form. Any unaligned-load or partial-store candidate must preserve the original byte range at page boundaries. R27 Ch.6 pp.349–385 and 405–428 (verified early specification). The inventory provides mapping candidates and contains no performance measurements.

## Dispatch on the current compiler

Slot 3 `xgcc -march=knc -dM` defined `__KNC__`, `__k1om__`, `__k1om`, `__x86_64__`, `__x86_64`, `__amd64__`, `__amd64` and `__LP64__`. The MMX, SSE through SSE4.2, AVX, AVX2, AVX-512 and FMA feature macros were absent. Probe log `.work/_shared/S16-114/run-state/logs/s16_114_baseline-20261201-093942.log`.

R27 Appendix B §B.8 pp.671–676 and 680–682 (verified early specification) lists `GenuineIntel` at leaf 0 and leaf 1 `ECX=0x00000000`, `EDX=0x110193ff`. MMX, SSE and SSE2 bits in EDX are clear. SSE3, SSSE3, SSE4.1, SSE4.2, FMA, OSXSAVE and AVX bits in ECX are clear. Table B.4 lists a maximum basic leaf of 1 and Table B.5 describes leaf 4 when enabled. The specification gives no leaf 7 AVX2 capability. Extended leaf `0x80000001` reports long mode in EDX bit 29. R12 §2.1 p.8 (verified production x100) corroborates family `0xb`, model `1`, with stepping `1` for B0, `3` for B1 and `2` for C0. These are documented values. The card was unrun.

| Dispatch idiom | Result on `-march=knc` |
| --- | --- |
| `__x86_64__` alone | The branch is taken. The existing `x05_x86_64_implies_sse2` compile failed on x86 target options and register ABI restrictions. |
| `__SSE2__` or later feature macro | Portable branch selected if present. The existing `x04_ifdef_ladder` probe compiled. |
| Raw CPUID or `<cpuid.h>` | The raw SSE2 selector compiled to CPUID and a leaf-1 EDX bit-26 test. A selector using the documented feature bits takes its portable path if present. |
| `__builtin_cpu_supports("sse2")` / `("avx2")` | Both compiled to reads of libgcc's `__cpu_model` feature bits. GCC's `cpuinfo.h` derives these from CPUID and checks OS support for AVX, so both are expected to return false on KNC. |
| Runtime selector with `target("sse2")` or `target("avx2")` bodies | The existing `x06_runtime_dispatch` compile failed at the target-specific definitions even though runtime detection is possible. |

The new dispatch probe compiled with `-march=knc -O2 -S`. Its log is `.work/_shared/S16-114/run-state/logs/s16_114_dispatch-20261201-094910.log`, and the source and assembly are `.scratch/dispatch.c` and `.scratch/dispatch.s`. Existing compile evidence is under `.work/_shared/audit-strata/X64/evidence/` (`x04`, `x05`, `x06`). The candidate report flags a mixed-gate case in minimp3. Its browsed upstream header defines `MINIMP3_ONLY_SIMD` from `__x86_64__`, keys GCC SSE code on `__SSE2__`, then diagnoses the combination with neither SSE nor NEON. [minimp3.h](https://github.com/lieff/minimp3/blob/master/minimp3.h)

## Observed usage

The [candidate report](dev-corpus-candidates-2026-12-01.md) identifies 30 of 60 recommended projects with hand SIMD, assembly or CPU dispatch, a broader category than intrinsic use. The following sample counts lexical `_mm_*` mentions in four bounded upstream browser views, including aliases in macro definitions and excluding comments and project-local wrapper names. Macro expansion, repeated execution and unsampled files are outside the count. The views are upstream branch snapshots and may differ from the proposed pins.

| Candidate and source region | Mentions |
| --- | ---: |
| minimp3, x86 macro definitions `VSTORE` through `VREV`. [Source](https://github.com/lieff/minimp3/blob/master/minimp3.h) | 13 |
| BLAKE3, `_mm_shuffle_ps2` definition through `blend_epi16`. [Source](https://github.com/BLAKE3-team/BLAKE3/blob/master/c/blake3_sse2.c) | 31 |
| SFMT, `mm_recursion` body. [Source](https://github.com/MersenneTwister-Lab/SFMT/blob/master/SFMT-sse2.h) | 9 |
| picohttpparser, SSE4.2 branch of `findchar_fast`. [Source](https://github.com/h2o/picohttpparser/blob/master/picohttpparser.c) | 3 |

Sample family order by declaring header is **SSE2 (41)**, **SSE (14)**, **SSE4.2 (1)**. The 29 names with observations rank by descending count, with ties grouped.

| Mentions each | Intrinsics |
| ---: | --- |
| 6 | `_mm_shuffle_epi32` |
| 5 | `_mm_xor_si128` |
| 4 | `_mm_mul_ps`, `_mm_slli_epi32`, `_mm_srli_epi32` |
| 3 | `_mm_and_si128`, `_mm_loadu_si128` |
| 2 | `_mm_add_ps`, `_mm_castsi128_ps`, `_mm_set1_ps`, `_mm_shuffle_ps`, `_mm_sub_ps` |
| 1 | `_mm_add_epi32`, `_mm_andnot_si128`, `_mm_castps_si128`, `_mm_cmpeq_epi16`, `_mm_cmpestri`, `_mm_loadu_ps`, `_mm_or_si128`, `_mm_set1_epi16`, `_mm_set1_epi32`, `_mm_set_epi16`, `_mm_setr_epi32`, `_mm_shufflehi_epi16`, `_mm_shufflelo_epi16`, `_mm_slli_si128`, `_mm_srli_si128`, `_mm_storeu_ps`, `_mm_storeu_si128` |

VectorCamp's 56,224-repository study reports 8,385 repositories using intrinsics. Its x86 buckets rank **SSE through SSE4.2** (5,045,066 occurrences), **AVX/AVX2** (1,594,770), then **AVX-512** (1,529,284, outside this inventory). It reports `_mm_mul_ps` and `_mm_shuffle_ps` at about 350,000 occurrences each. Fine-grained results are behind sign-in. [Article](https://simd.info/blog/intrinsic_statistics_repositories_insights_and_patterns_v2/), [statistics page](https://simd.info/statistics/).

The Conan library study found x86 intrinsics in 260 of 1,600 libraries and counted over 652,000 occurrences in 8,701 files. It reports strong concentration in a few projects, so counting sites and counting projects answer different questions. The public results do not provide a 150-name table. [Code Rejuvenation, §2.4](https://doi.org/10.1007/s10766-025-00797-0).

The corpus-wide family ranks and top 150 remain open. A full static count needs approved, pinned sources and counts by both lexical site and project. Keep the independent published aggregates as a cross-check for sampling bias.

Intel and Xeon Phi are trademarks of Intel Corporation or its subsidiaries.
