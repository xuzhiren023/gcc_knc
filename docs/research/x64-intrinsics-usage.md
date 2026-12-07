# x64 SIMD intrinsic usage in the development corpus

S16-117 supplies source counts for [ADR-0025](../adr/0025-x64-simd-intrinsics-on-knc.md). The pinned 60-program corpus contains **52,039 call sites** using **743 distinct names**. 30 programs contain a counted call.

## Census method

The scan streamed 71 manifest payloads and inspected 34,982 source files. It counted explicit intrinsic calls in shipped source and header files across all conditional arms. Counts include tests, generators and bundled dependencies. Companions and supplied submodules count under their parent program. The scope excludes external dependencies, model data, patch hunks and held-out units. Corpus scripts were read only as text.

The scan excludes PFFFT and minimap2 ARM-only `sse2neon` headers and BLIS directories named in `build/gen-make-frags/ignore_list`. It strips semicolon comments from libjpeg-turbo NASM sources. Across both simdjson amalgamations, each named `begin file` section contributes only its first instance. Nested sections are assigned their own names so duplicate parent sections cannot hide a distinct embedded source. Copies shipped by separate programs contribute to each program’s total.

One written call is one site, including nested calls and calls in macro bodies. Comments, string literals, declarations, implicit vector operators, calls produced only by macro expansion, project-local wrappers and assembly instructions do not add intrinsic sites. GCC slot 3 x86 headers identify API names and their declaring families, with separate labels for SSE4.1 and SSE4.2. Portable aliases use the x86 API spelling in the tables. Two shipped Eigen AVX-512ER reciprocal-square-root calls were classified from their source guards.

**Hot or SIMD-dispatched sites** are indicated by source structure. A non-test site qualifies when its source sits in a named SIMD, CPU-specific or kernel file/directory, or in a positive SIMD feature branch. Tests, examples, benchmarks and experimental files carry their ordinary weight. The score adds one extra point per qualifying site. Ranks sort by score, then raw count, then name. Program reach counts programs with at least one matching call.

BLIS and acados with its bundled dependencies contribute 59.2% of the sites. The figure reflects source size and manual unrolling. In particular, BLIS `bli_trsm_small.c` and BLASFEO `kernel_dgetrf_pivot_lib4.c` contribute large blocks of AVX/FMA calls. Program reach and the dispatch table help interpret the ranking alongside these concentrations.

SSE2 reaches 28 programs. AVX reaches 17 programs and has the highest raw and weighted totals.

## Family ranking

| Rank | Family | Sites | Hot or dispatched | Score | Programs |
| ---: | --- | ---: | ---: | ---: | ---: |
| 1 | AVX | 25,814 | 25,379 | 51,193 | 17 |
| 2 | SSE2 | 8,340 | 7,927 | 16,267 | 28 |
| 3 | FMA | 5,922 | 5,910 | 11,832 | 8 |
| 4 | AVX-512 | 4,506 | 4,506 | 9,012 | 12 |
| 5 | AVX2 | 4,248 | 4,168 | 8,416 | 12 |
| 6 | SSE | 1,634 | 1,615 | 3,249 | 14 |
| 7 | SSE4.1 | 685 | 682 | 1,367 | 12 |
| 8 | SSSE3 | 395 | 369 | 764 | 9 |
| 9 | SSE3 | 175 | 172 | 347 | 7 |
| 10 | x86 helpers | 135 | 72 | 207 | 9 |
| 11 | Other x86 | 101 | 51 | 152 | 6 |
| 12 | MMX | 30 | 30 | 60 | 1 |
| 13 | F16C | 23 | 19 | 42 | 2 |
| 14 | AES/PCLMUL | 20 | 20 | 40 | 1 |
| 15 | AVX-VNNI/IFMA | 5 | 5 | 10 | 1 |
| 16 | SSE4.2 | 3 | 3 | 6 | 3 |
| 17 | AVX10 | 2 | 2 | 4 | 1 |
| 18 | GFNI | 1 | 1 | 2 | 1 |

## Top 150 intrinsic names

| Rank | Name | Family | Sites | Hot or dispatched | Score | Programs |
| ---: | --- | --- | ---: | ---: | ---: | ---: |
| 1 | `_mm256_broadcast_sd` | AVX | 2,394 | 2,388 | 4,782 | 3 |
| 2 | `_mm256_loadu_pd` | AVX | 2,350 | 2,252 | 4,602 | 5 |
| 3 | `_mm256_broadcast_ss` | AVX | 1,967 | 1,967 | 3,934 | 5 |
| 4 | `_mm256_fmadd_pd` | FMA | 1,911 | 1,902 | 3,813 | 6 |
| 5 | `_mm256_fnmadd_ps` | FMA | 1,723 | 1,723 | 3,446 | 2 |
| 6 | `_mm256_mul_pd` | AVX | 1,524 | 1,506 | 3,030 | 6 |
| 7 | `_mm256_storeu_pd` | AVX | 1,401 | 1,369 | 2,770 | 4 |
| 8 | `_mm256_load_pd` | AVX | 1,176 | 1,164 | 2,340 | 4 |
| 9 | `_mm256_loadu_ps` | AVX | 1,076 | 1,070 | 2,146 | 9 |
| 10 | `_mm256_fmadd_ps` | FMA | 983 | 982 | 1,965 | 5 |
| 11 | `_mm256_store_pd` | AVX | 972 | 914 | 1,886 | 3 |
| 12 | `_mm256_blendv_pd` | AVX | 944 | 930 | 1,874 | 3 |
| 13 | `_mm256_fnmadd_pd` | FMA | 919 | 919 | 1,838 | 3 |
| 14 | `_mm256_setzero_pd` | AVX | 838 | 823 | 1,661 | 5 |
| 15 | `_mm256_mul_ps` | AVX | 770 | 767 | 1,537 | 10 |
| 16 | `_mm256_shuffle_epi32` | AVX2 | 691 | 691 | 1,382 | 4 |
| 17 | `_mm256_permute2f128_pd` | AVX | 684 | 672 | 1,356 | 5 |
| 18 | `_mm256_storeu_ps` | AVX | 651 | 648 | 1,299 | 8 |
| 19 | `_mm_loadu_si128` | SSE2 | 642 | 596 | 1,238 | 15 |
| 20 | `_mm256_shuffle_ps` | AVX | 584 | 584 | 1,168 | 5 |
| 21 | `_mm512_shuffle_epi32` | AVX-512 | 564 | 564 | 1,128 | 2 |
| 22 | `_mm256_permute2f128_ps` | AVX | 547 | 547 | 1,094 | 5 |
| 23 | `_mm256_maddubs_epi16` | AVX2 | 499 | 499 | 998 | 2 |
| 24 | `_mm256_loadu_si256` | AVX | 477 | 469 | 946 | 10 |
| 25 | `_mm256_add_pd` | AVX | 468 | 454 | 922 | 7 |
| 26 | `_mm256_cmp_pd` | AVX | 463 | 449 | 912 | 2 |
| 27 | `_MM_SHUFFLE` | SSE | 447 | 446 | 893 | 11 |
| 28 | `_mm256_blend_pd` | AVX | 430 | 430 | 860 | 2 |
| 29 | `_mm256_blend_ps` | AVX | 409 | 409 | 818 | 2 |
| 30 | `_mm_shuffle_epi32` | SSE2 | 410 | 396 | 806 | 11 |
| 31 | `_mm256_sub_pd` | AVX | 399 | 394 | 793 | 5 |
| 32 | `_mm512_maddubs_epi16` | AVX-512 | 385 | 385 | 770 | 1 |
| 33 | `_mm_add_epi32` | SSE2 | 398 | 366 | 764 | 12 |
| 34 | `_mm256_extractf128_pd` | AVX | 382 | 380 | 762 | 4 |
| 35 | `_mm256_add_epi16` | AVX2 | 371 | 371 | 742 | 1 |
| 36 | `_mm_and_si128` | SSE2 | 364 | 359 | 723 | 12 |
| 37 | `_mm_blendv_pd` | SSE4.1 | 358 | 358 | 716 | 3 |
| 38 | `_mm256_fmsub_pd` | FMA | 353 | 353 | 706 | 2 |
| 39 | `_mm_xor_si128` | SSE2 | 381 | 313 | 694 | 17 |
| 40 | `_mm256_setzero_ps` | AVX | 325 | 325 | 650 | 6 |
| 41 | `_mm512_add_epi16` | AVX-512 | 304 | 304 | 608 | 1 |
| 42 | `_mm256_andnot_pd` | AVX | 293 | 293 | 586 | 3 |
| 43 | `_mm_store_sd` | SSE2 | 291 | 289 | 580 | 1 |
| 44 | `_mm256_blend_epi32` | AVX2 | 278 | 278 | 556 | 2 |
| 45 | `_mm256_and_si256` | AVX2 | 273 | 273 | 546 | 6 |
| 46 | `_mm256_permute2f128_si256` | AVX | 261 | 261 | 522 | 1 |
| 47 | `_mm256_add_epi32` | AVX2 | 260 | 244 | 504 | 6 |
| 48 | `_mm256_castpd128_pd256` | AVX | 237 | 229 | 466 | 3 |
| 49 | `_mm_load_pd` | SSE2 | 229 | 213 | 442 | 4 |
| 50 | `_mm_set1_epi8` | SSE2 | 222 | 219 | 441 | 10 |
| 51 | `_mm256_madd_epi16` | AVX2 | 197 | 197 | 394 | 2 |
| 52 | `_mm256_castpd256_pd128` | AVX | 197 | 195 | 392 | 4 |
| 53 | `_mm_mul_pd` | SSE2 | 195 | 195 | 390 | 4 |
| 54 | `_mm256_unpacklo_ps` | AVX | 190 | 190 | 380 | 3 |
| 55 | `_mm_shuffle_epi8` | SSSE3 | 198 | 172 | 370 | 7 |
| 56 | `_mm256_unpacklo_pd` | AVX | 190 | 180 | 370 | 2 |
| 57 | `_mm_permute_pd` | AVX | 184 | 184 | 368 | 3 |
| 58 | `_mm256_unpackhi_ps` | AVX | 182 | 182 | 364 | 3 |
| 59 | `_mm_set_epi64x` | SSE2 | 184 | 178 | 362 | 7 |
| 60 | `_mm_cmp_pd` | SSE2 | 176 | 176 | 352 | 1 |
| 61 | `_mm512_and_si512` | AVX-512 | 175 | 175 | 350 | 4 |
| 62 | `_mm512_castsi256_si512` | AVX-512 | 175 | 175 | 350 | 2 |
| 63 | `_mm512_inserti32x8` | AVX-512 | 169 | 169 | 338 | 1 |
| 64 | `_mm_or_si128` | SSE2 | 170 | 167 | 337 | 12 |
| 65 | `_mm_add_epi64` | SSE2 | 165 | 152 | 317 | 5 |
| 66 | `_mm256_srli_epi16` | AVX2 | 158 | 158 | 316 | 2 |
| 67 | `_mm_setzero_si128` | SSE2 | 163 | 150 | 313 | 13 |
| 68 | `_mm_slli_epi32` | SSE2 | 157 | 148 | 305 | 9 |
| 69 | `_mm_load_sd` | SSE2 | 151 | 148 | 299 | 2 |
| 70 | `_mm_storeu_si128` | SSE2 | 164 | 133 | 297 | 15 |
| 71 | `_mm256_permute_pd` | AVX | 145 | 145 | 290 | 3 |
| 72 | `_mm_madd_epi16` | SSE2 | 145 | 145 | 290 | 7 |
| 73 | `_mm256_set_pd` | AVX | 147 | 139 | 286 | 4 |
| 74 | `_mm256_permutevar8x32_epi32` | AVX2 | 139 | 137 | 276 | 4 |
| 75 | `_mm256_xor_si256` | AVX2 | 143 | 127 | 270 | 9 |
| 76 | `_mm_add_ps` | SSE | 135 | 134 | 269 | 9 |
| 77 | `_mm256_permute_ps` | AVX | 134 | 134 | 268 | 2 |
| 78 | `_mm_set1_epi32` | SSE2 | 137 | 123 | 260 | 14 |
| 79 | `_mm256_unpackhi_pd` | AVX | 134 | 124 | 258 | 2 |
| 80 | `_mm256_set1_ps` | AVX | 128 | 125 | 253 | 8 |
| 81 | `_mm_loaddup_pd` | SSE3 | 126 | 126 | 252 | 3 |
| 82 | `_mm512_madd_epi16` | AVX-512 | 121 | 121 | 242 | 1 |
| 83 | `_mm_mul_ps` | SSE | 121 | 120 | 241 | 9 |
| 84 | `_mm256_add_ps` | AVX | 121 | 118 | 239 | 10 |
| 85 | `_mm512_add_epi32` | AVX-512 | 116 | 116 | 232 | 4 |
| 86 | `_mm256_shuffle_epi8` | AVX2 | 117 | 113 | 230 | 7 |
| 87 | `_mm_load_si128` | SSE2 | 117 | 113 | 230 | 12 |
| 88 | `_mm_unpacklo_epi64` | SSE2 | 110 | 108 | 218 | 6 |
| 89 | `_mm_set1_ps` | SSE | 108 | 105 | 213 | 9 |
| 90 | `_mm256_cvtepi32_ps` | AVX | 106 | 106 | 212 | 4 |
| 91 | `_mm_shuffle_ps` | SSE | 104 | 104 | 208 | 9 |
| 92 | `_mm_andnot_si128` | SSE2 | 104 | 103 | 207 | 9 |
| 93 | `_mm512_set1_pd` | AVX-512 | 101 | 101 | 202 | 4 |
| 94 | `_mm_srli_epi16` | SSE2 | 101 | 101 | 202 | 9 |
| 95 | `_mm_loadu_ps` | SSE | 101 | 100 | 201 | 7 |
| 96 | `_mm512_mul_ps` | AVX-512 | 99 | 99 | 198 | 4 |
| 97 | `_mm512_srli_epi16` | AVX-512 | 99 | 99 | 198 | 2 |
| 98 | `_mm_srli_epi32` | SSE2 | 103 | 94 | 197 | 6 |
| 99 | `_mm_prefetch` | x86 helpers | 122 | 72 | 194 | 8 |
| 100 | `_mm_div_pd` | SSE2 | 96 | 96 | 192 | 3 |
| 101 | `_mm_cmpeq_epi8` | SSE2 | 95 | 95 | 190 | 6 |
| 102 | `_mm_mul_epu32` | SSE2 | 94 | 94 | 188 | 4 |
| 103 | `_mm256_set1_epi32` | AVX | 99 | 85 | 184 | 8 |
| 104 | `_mm_unpackhi_epi64` | SSE2 | 93 | 91 | 184 | 5 |
| 105 | `_mm_set_epi32` | SSE2 | 97 | 86 | 183 | 8 |
| 106 | `_mm256_sub_ps` | AVX | 91 | 91 | 182 | 8 |
| 107 | `_mm256_shuffle_pd` | AVX | 89 | 89 | 178 | 4 |
| 108 | `_mm_set1_epi16` | SSE2 | 89 | 88 | 177 | 11 |
| 109 | `_mm_cvtsd_si32` | SSE2 | 88 | 88 | 176 | 1 |
| 110 | `_mm_add_epi16` | SSE2 | 91 | 84 | 175 | 9 |
| 111 | `_mm_maddubs_epi16` | SSSE3 | 86 | 86 | 172 | 3 |
| 112 | `_mm_unpacklo_epi32` | SSE2 | 84 | 80 | 164 | 6 |
| 113 | `_mm256_castsi128_si256` | AVX | 81 | 81 | 162 | 5 |
| 114 | `_mm256_hadd_ps` | AVX | 81 | 81 | 162 | 4 |
| 115 | `_mm256_set1_epi8` | AVX | 81 | 81 | 162 | 4 |
| 116 | `_mm_sub_epi8` | SSE2 | 82 | 79 | 161 | 4 |
| 117 | `_mm_cvtsi128_si32` | SSE2 | 83 | 77 | 160 | 10 |
| 118 | `_mm256_load_ps` | AVX | 80 | 80 | 160 | 6 |
| 119 | `_mm_unpackhi_epi32` | SSE2 | 81 | 77 | 158 | 4 |
| 120 | `_mm256_extractf128_si256` | AVX | 79 | 79 | 158 | 4 |
| 121 | `_mm_loadu_pd` | SSE2 | 78 | 78 | 156 | 4 |
| 122 | `_mm256_permute2x128_si256` | AVX2 | 80 | 72 | 152 | 6 |
| 123 | `_mm512_fmadd_ps` | AVX-512 | 76 | 76 | 152 | 2 |
| 124 | `_mm_cmpgt_epi8` | SSE2 | 75 | 75 | 150 | 3 |
| 125 | `_mm_storeu_pd` | SSE2 | 73 | 73 | 146 | 3 |
| 126 | `_mm256_setzero_si256` | AVX | 70 | 70 | 140 | 5 |
| 127 | `_mm512_extractf64x4_pd` | AVX-512 | 70 | 70 | 140 | 2 |
| 128 | `_mm_srai_epi32` | SSE2 | 69 | 69 | 138 | 8 |
| 129 | `_mm512_loadu_si512` | AVX-512 | 68 | 68 | 136 | 8 |
| 130 | `_mm256_unpackhi_epi64` | AVX2 | 67 | 63 | 130 | 3 |
| 131 | `_mm256_unpacklo_epi64` | AVX2 | 67 | 63 | 130 | 3 |
| 132 | `_mm256_div_pd` | AVX | 65 | 65 | 130 | 5 |
| 133 | `_mm512_shuffle_ps` | AVX-512 | 64 | 64 | 128 | 3 |
| 134 | `_mm_movemask_epi8` | SSE2 | 63 | 63 | 126 | 7 |
| 135 | `_mm512_cvtepi32_ps` | AVX-512 | 61 | 61 | 122 | 2 |
| 136 | `_mm_blend_epi16` | SSE4.1 | 60 | 60 | 120 | 3 |
| 137 | `_mm256_insertf128_pd` | AVX | 63 | 55 | 118 | 3 |
| 138 | `_mm_unpacklo_epi8` | SSE2 | 62 | 56 | 118 | 7 |
| 139 | `_mm_store_si128` | SSE2 | 60 | 58 | 118 | 6 |
| 140 | `_mm512_fmadd_pd` | AVX-512 | 58 | 58 | 116 | 3 |
| 141 | `_mm512_set1_ps` | AVX-512 | 57 | 57 | 114 | 4 |
| 142 | `_mm_cvtss_f32` | SSE | 56 | 55 | 111 | 5 |
| 143 | `_mm512_loadu_ps` | AVX-512 | 55 | 55 | 110 | 4 |
| 144 | `_mm_srli_epi64` | SSE2 | 55 | 54 | 109 | 5 |
| 145 | `_mm512_loadu_pd` | AVX-512 | 54 | 54 | 108 | 3 |
| 146 | `_mm_store_pd` | SSE2 | 54 | 54 | 108 | 3 |
| 147 | `_mm256_slli_epi32` | AVX2 | 54 | 53 | 107 | 6 |
| 148 | `_mm256_storeu_si256` | AVX | 57 | 49 | 106 | 8 |
| 149 | `_mm_slli_epi16` | SSE2 | 53 | 53 | 106 | 8 |
| 150 | `_mm_storeu_ps` | SSE | 52 | 51 | 103 | 6 |

## Per-program counts and k1om dispatch

**A** architecture macro alone enables an x86 branch. **B** build system or generated configuration selects a branch. **M** compiler or source feature macros. **T** ISA target attributes or pragmas. **R** CPUID, `__builtin_cpu_supports` or related runtime checks. **I** inline assembly, separate assembly, or JIT emission. A dash denotes no x86 SIMD dispatch found. Architecture checks for scalar operations appear in the notes where relevant.

Slot 3 `gcc-build-3/gcc/xgcc.exe` reported target `k1om-mpss-linux`. Its `-march=knc -E -dM -x c` output defines `__x86_64__`, `__k1om__` and `__KNC__`. SSE, AVX, MMX and FMA feature macros were absent.

Stock k1om rejects x86 SIMD intrinsic headers and ISA requests for SSE, AVX or MMX in target attributes or pragmas. In the probes that reached a target pragma, preprocessing exited 1 with the hard error `SSE, AVX and MMX options are not supported with '-march=knc'`.

**Nine of the 60 programs have a stock path confirmed to hit this hard error** (N2, N7, N8, S9, H5, H7, H11, B2 and B5). The other blockers include minimp3’s own `#error` and liquid-dsp’s inline assembly.

The compiler evaluated reduced dispatch guards with `-E -P`. Full source or header probes with `-E -dD` covered N2, N7, N8, N13, S9, H3, H5, H7, H9, H11, C5, B2, B5 and B10. The remaining rows apply the observed macro set to the shipped source and build logic. Where a path depends on generated configuration, the row names the choice and uses the [earlier corpus report](devcorpus-build-report.md) for the k1om recipe. Preprocessing shows branches and diagnostics. No program was built, assembled or run for this census.

Some source probes used scratch copies of the slot 3 GCC `limits.h` and its source `gsyslimits.h` because the build tree `syslimits.h` was unreadable in the sandbox. Probe logs are under `.work/_shared/S16-117/run-state/logs/` in `s16_117_preprocess-20261203-030838.log`, `s16_117_preprocess_headers-20261203-031041.log`, `s16_117_preprocess_overlay-20261203-031129.log` and `s16_117_review_probes-20261203-033246.log`.

| ID | Program | Sites | Hot or dispatched | Sites by family | Dispatch | k1om path |
| --- | --- | ---: | ---: | --- | --- | --- |
| N1 | moldy | 0 | 0 | — | — | Portable C. |
| N2 | summerschool | 121 | 121 | SSE2 121 | A, M, R | Stock heat examples using `pngwriter.c` hit the hard x86 target error through bundled `stb_image.h`. `STBI_NO_SIMD` gives portable image support alongside the portable heat kernels. |
| N3 | mopac7 | 0 | 0 | — | — | Portable legacy Fortran. |
| N4 | modflow2005 | 0 | 0 | — | — | Portable Fortran and C GMG. |
| N5 | thealgorithms-cpp | 0 | 0 | — | — | Portable algorithms, including `floyd_warshall`. |
| N6 | netpbm | 9 | 9 | SSE2 9 | B, M | Generic image code. `libpbm3.c` requires `WANT_SSE`, `__SSE2__` and byte-swap support. The k1om recipe sets `WANT_SSE=N` for this and `pamflip`. |
| N7 | fastgaussianblur | 121 | 121 | SSE2 121 | A, M, R | The stock blur build hits the hard x86 target error in bundled `stb_image.h` when x64 enables SSE2 JPEG decode. `STBI_NO_SIMD` selects portable JPEG. The MSVC arm has its own CPUID check. |
| N8 | c-ray | 121 | 121 | SSE2 121 | A, M, R | The stock texture loader hits the hard x86 target error in bundled `stb_image.h`. `STBI_NO_SIMD` selects portable JPEG for the renderer. |
| N9 | seq-align | 0 | 0 | — | — | Portable alignment and supplied companion sources. |
| N10 | genann | 0 | 0 | — | — | Portable C network. `-march=native` in the Makefile is a build flag, with no intrinsic dispatch. |
| N11 | llama2c | 0 | 0 | — | — | Portable `run.c` matrix multiplication and optional OpenMP. |
| N12 | sox | 0 | 0 | — | — | Portable audio kernels in the supplied source. Architecture checks in platform code do not select x86 SIMD. |
| N13 | minimp3 | 177 | 177 | SSE2 136, SSE 41 | A, M, R, I | `minimp3.h` sets `MINIMP3_ONLY_SIMD` from x64 alone and emits `#error` with `HAVE_SIMD=0`. With `MINIMP3_NO_SIMD`, the scalar decoder preprocesses successfully. The non-SIMD-only detection arm contains CPUID asm. |
| S1 | openlb | 91 | 91 | AVX 43, AVX-512 42, AVX2 4, SSE2 2 | B, M | OpenLB `CPU_SISD` selects portable code. `CPU_SIMD` reaches x86 SIMD headers and fails. `pack.h` switches width on `__AVX512F__`. |
| S2 | bgk2d | 0 | 0 | — | — | Portable Fortran host solver. GPU sources are separate. |
| S3 | phantom | 0 | 0 | — | — | Portable Fortran solver. System options set compiler and parallel runtime. |
| S4 | rebound | 0 | 0 | — | A, B, R, I | `rebound.c` selects GNU builtin CPU detection; the optional WHFast512 integrator has an assembly backend and an architecture guard independent of `__AVX512F__`. Ordinary integrators use portable code. Omission of the assembly body needs a matching guard change for the earlier build recipe. |
| S5 | ecrad | 0 | 0 | — | — | Portable Fortran with an external netCDF dependency. |
| S6 | mfem | 148 | 148 | AVX 50, SSE2 48, AVX-512 47, FMA 3 | A, M | MFEM `linalg/simd.hpp` includes x86 wrappers by architecture. The 128-, 256- and 512-bit bodies have their own feature guards. Portable `AutoSIMD` remains available. |
| S7 | sundials | 0 | 0 | — | — | Portable serial vectors for both supplied solvers. Other build backends depend on external libraries or hardware. |
| S8 | richdem | 17 | 17 | SSE2 16, SSE4.2 1 | M | Portable terrain kernels. Vendored RapidJSON SSE branches in `reader.h` need explicit RapidJSON defines. |
| S9 | minimap2 | 689 | 689 | SSE2 627, SSE4.1 62 | A, B, M, R, I | SSE2 is required. The Makefile always links `ksw2_ll_sse.o`, whose stock x86 source includes `emmintrin.h` without a feature guard and fails with the hard x86 target error. The stock recipe also requests `-msse2`. CPUID dispatch only chooses among extension kernels. There is no scalar path. |
| S10 | ramses | 0 | 0 | — | — | Portable Fortran source. `cpuid` identifiers denote process IDs. |
| H1 | blis | 17,626 | 17,626 | AVX 12,289, FMA 5,153, SSE2 110, x86 helpers 48, SSE3 16, SSE4.1 10 | B, R, I | BLIS `generic` selects reference C. Optimized x86 configs may use `bli_cpuid.c` dispatch and select intrinsic kernels or separate x86 assembly, which require the corresponding x86 ISA. |
| H2 | amgcl | 0 | 0 | — | — | Portable builtin AMGCL backend. Other backends bring external implementations. |
| H3 | sfmt | 36 | 36 | SSE2 36 | B | `SFMT.c` uses portable recursion with `HAVE_SSE2` unset. The explicit SSE2 target sets it and hits the hard x86 target error in the SSE2 header. |
| H4 | random123 | 114 | 33 | SSE2 76, Other x86 31, SSE4.1 4, SSE 3 | A, M | Portable Threefry. `gccfeatures.h` enables its x86 header flag by architecture, while `features/sse.h` requires `R123_USE_SSE`, which is off without `__SSE2__`. AES has a separate feature guard. |
| H5 | pffft | 145 | 145 | SSE 55, AVX 49, SSE2 34, FMA 7 | A, B, M | Stock SIMD-enabled PFFFT uses `pf_fma_x86.h` to enable SSE/SSE2 on x64 alone. Both float SSE and double SSE2 probes hit hard x86 target errors. The SIMD-off configuration selects scalar code. |
| H6 | dav1d | 0 | 0 | — | B, R, I | dav1d `enable_asm=false` builds the C dispatch tables. With x86 assembly enabled, `src/x86/cpu.c` and the per-DSP init headers use runtime feature checks and separate NASM kernels. |
| H7 | libjpeg-turbo | 73 | 2 | SSE2 71, SSSE3 1, SSE4.1 1 | A, B, M, T, R, I | Stock bundled spng takes an x64 SSE2 branch and hits the hard x86 target error. It also has GCC pragmas, `target("ssse3")` and `target_clones`. `SPNG_DISABLE_OPT` selects scalar spng. JPEG's separate `WITH_SIMD=OFF` option selects scalar JPEG without its NASM and runtime dispatch. |
| H8 | opus | 1,313 | 1,311 | SSE2 535, SSE 271, AVX 204, AVX2 146, SSE4.1 78, FMA 52, SSSE3 26, AVX-512 1 | B, M, R, I | Portable Opus when x86 RTCD and intrinsics are off. With x86 feature objects selected, `celt/x86` uses CPU detection and reaches x86 intrinsic headers or assembly. `dnn/vec.h` selects its generic arm without AVX/SSE2 defines. |
| H9 | liquid-dsp | 380 | 380 | AVX 130, SSE 125, AVX-512 116, SSE3 9 | A, B, M, T, R, I | Even with SIMD off, `src/core/src/runtime.c` retains `xgetbv` inline asm whenever `__x86_64__` is set, and assembly fails unless the source guard is patched. Nine `dotprod_*` files use ISA target attributes in the separately selected SSE/AVX paths. |
| H10 | llama-cpp | 10,856 | 10,836 | AVX2 3,159, AVX-512 3,113, AVX 1,860, SSE2 1,831, SSE 410, SSSE3 271, FMA 93, SSE4.1 58, SSE3 23, F16C 21, x86 helpers 9, AVX-VNNI/IFMA 5, AVX10 2, GFNI 1 | A, B, M, R, I | The k1om configuration with native tuning and x86 variants off uses generic kernels. Explicit x86 variants use AVX/AVX2/AVX-512 feature flags and reach x86 headers. Architecture-gated CPUID/xgetbv helpers are a separate path. |
| H11 | box2d | 352 | 349 | SSE 183, AVX 147, SSE2 16, AVX2 4, x86 helpers 2 | A, B, M, T, R, I | `core.h` picks SSE2 by default. The width-8 source can force AVX2 through a GCC target pragma. `simd.c` probes CPUID/xgetbv. `BOX2D_DISABLE_SIMD` picks generic contacts, but `platform.h` still includes `xmmintrin.h` and hits the hard x86 target error. |
| C1 | ceres | 0 | 0 | — | — | No external Eigen headers in the corpus. Ceres-owned sources have no x86 intrinsic SIMD path; Eigen packet selection depends on the dependency. |
| C2 | spectra | 0 | 0 | — | — | No Eigen headers in the corpus. Spectra-owned code has no x86 intrinsic SIMD path; the x86 gate in `test/catch.hpp` is test-platform code. |
| C3 | pbrt3 | 0 | 0 | — | — | Portable renderer source. Missing submodules can have independent feature selection. |
| C4 | nwgraph | 0 | 0 | — | — | Portable graph kernels with supplied sources; oneTBB SIMD selection depends on the external library. |
| C5 | dlib | 133 | 129 | AVX 47, SSE 34, SSE2 25, AVX2 14, SSE4.1 9, SSSE3 2, SSE3 2 | A, B, M | `dlib/simd/simd_check.h` uses GNU feature macros, so its generic SIMD abstraction supplies the fallback. Some architecture gates cover scalar helpers, and bundled PNG has separate SIMD level selection. |
| C6 | lightgbm | 2,184 | 2,169 | AVX 574, SSE2 546, AVX-512 533, SSE 235, AVX2 181, SSE4.1 33, MMX 30, x86 helpers 19, SSE3 18, SSSE3 8, FMA 4, F16C 2, Other x86 1 | B, M | CPU trainer uses portable code. Alignment detection can select `_mm_malloc`. Bundled Eigen enables GCC SSE/AVX packets only with feature macros; GPU and optional dependency paths are separate. |
| C7 | quantlib | 0 | 0 | — | — | Portable supplied QuantLib code. Boost dependency outside the census. |
| C8 | nlohmann-json | 0 | 0 | — | — | Portable nlohmann/json headers. |
| G1 | clapack | 0 | 0 | — | — | Portable reference C BLAS and LAPACK. |
| G2 | kpp | 0 | 0 | — | — | Portable generator and emitted solver templates. |
| G3 | libxc | 0 | 0 | — | — | Portable functionals and generated algebra. Configure selects compiler/offload options. |
| G4 | acados | 13,167 | 12,691 | AVX 10,264, SSE2 1,388, FMA 608, AVX-512 367, SSE4.1 358, SSE3 106, x86 helpers 44, SSE 31, AVX2 1 | B, M, R, I | acados with BLASFEO/HPIPM `GENERIC` selects reference kernels. `TARGET_X64_*` selects intrinsic or assembly kernels that require x86 SIMD, with processor checks in `blasfeo_processor_features.c`. |
| G5 | halide | 31 | 3 | SSE2 15, SSE 8, AVX 4, FMA 2, x86 helpers 1, SSE3 1 | A, M, R, I | Halide selects a backend through an explicit target or runtime CPU detection. Its host x86 detector uses CPUID/xgetbv. The optional `apps/gaussian_blur/filter.cpp` reaches `immintrin.h` through an architecture guard and fails. No frozen k1om Halide output was supplied. |
| G6 | flatcc | 89 | 88 | AVX2 26, SSE2 24, AVX-512 22, SSE 10, AVX 5, x86 helpers 1, SSE4.2 1 | M | `src/runtime/json_parser.c` takes the portable parser without `__SSE4_2__`. Bundled xxHash selects scalar when its x86 feature guards are false. |
| G7 | harfbuzz | 37 | 37 | SSE2 37 | M | `hb-raster-draw.cc` selects the scalar GNU raster path without `__SSE2__`. |
| G8 | libconfig | 0 | 0 | — | — | Portable supplied parsers and C/C++ library. |
| B1 | lz4 | 1 | 0 | Other x86 1 | A | Portable LZ4 compressor/decompressor. x86 conditions select scalar architecture details and prefetch helpers. |
| B2 | blake3 | 832 | 832 | SSE2 411, SSE 149, AVX-512 103, AVX2 101, SSE4.1 36, AVX 21, x86 helpers 9, SSSE3 2 | A, B, R, I, T | `__x86_64__` sets `IS_X86` in `blake3_impl.h`. Even `BLAKE3_SIMD_TYPE=none` reaches `immintrin.h` and retains `xgetbv` asm in C dispatch. The hard x86 target error blocks the build before runtime dispatch. The C source guard needs a patch. Rust also has `target_feature` variants. |
| B3 | libsodium | 2,296 | 1,947 | SSE2 1,424, AVX2 544, AVX 82, SSE 79, SSSE3 53, AVX-512 45, Other x86 39, SSE4.1 28, x86 helpers 2 | A, B, M, T, R, I | `crypto_verify/verify.c` takes the non-SSE2 arm. Configure checks gate x86 kernels that use target pragmas and assembly. An enabled x86 ISA kernel fails on k1om. The earlier build with assembly off still failed on inline `cmove`. |
| B4 | pcre2 | 0 | 0 | — | A, B, R, I | Portable interpreter with JIT off. With JIT enabled, bundled SLJIT detects x86-64 and has CPUID/xgetbv and x86 machine-code emitters. JIT feature selection requires runtime evidence. |
| B5 | simdjson | 621 | 621 | SSE2 464, AVX-512 67, AVX2 39, AVX 23, SSSE3 17, SSE4.1 8, Other x86 3 | A, B, M, T, R, I | Stock amalgamation enables Westmere, Haswell and the fallback. Icelake has an extra compiler support gate. All three x64 always-run macros evaluate to zero, but the x86 target pragmas are hard preprocessing errors. The architecture detector retains `xgetbv` and needs a guard change even for the fallback configuration. |
| B6 | quickjs | 0 | 0 | — | A | Portable QuickJS evaluator. The x86 check in `quickjs.c` serves scalar portability, without a SIMD variant. |
| B7 | leveldb | 0 | 0 | — | — | Portable LevelDB. Benchmarks and checks can depend on unavailable submodules. |
| B8 | coreutils | 256 | 199 | SSE2 94, AVX-512 50, AVX2 29, Other x86 26, AVX 22, AES/PCLMUL 20, SSSE3 15 | B, M, T, R | The k1om configure leaves `wc` and CRC portable. Enabled ISA objects use `lib/cpu-supports.h` runtime dispatch. The optional `crc-x86_64-pclmul.c` uses `target("pclmul,avx")`, which the k1om compiler rejects when selected. |
| B9 | tcpdump | 0 | 0 | — | A | Portable parser and packet capture. x86 checks in `extract.h` and related headers concern scalar loads or endian operations. |
| B10 | picohttpparser | 3 | 3 | SSE2 2, SSE4.2 1 | M | `picohttpparser.c` takes scalar `findchar_fast` without `__SSE4_2__`. |
