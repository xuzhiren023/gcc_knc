# Coverage baseline and sprint target per stratum: literature synthesis for the owner and the lead

## The point first
- **No published study measures our metric for any current compiler.** Our metric is the share of real-program serial run time in loops the compiler actually transforms. No source gives it for GCC 13-16, LLVM 16-21 or ICX, per stratum or otherwise. A target that holds up has to come from measuring those compilers on our own 43 programs (section 4).
- **The closest published figure** is Simbürger et al., ASE 2013 [P1]. It measured the share of run time inside regions Polly *could* model, across 51 real C/C++ programs:
  - compile-time analysis only: mean 10%, median 5.1%;
  - with run-time information: mean 29%, median 24%.
  This is an upper bound on what a polyhedral optimizer could handle, not what was actually transformed.
- **Our provisional numbers against that anchor:** 20% pooled is above the 10% compile-time mean. The per-program median of about 1.5% is below the 5.1% compile-time median. Most of the gap is in the median, meaning many programs have almost nothing transformed.
- **Thread-level auto-parallelization:** among shipping compilers the bar is close to zero. ICX has no `-parallel`, and ifx only parallelizes DO CONCURRENT [A9]. No coverage data has been published for GCC parloops, NVHPC `-Mconcur` or Cray autothread. The real benchmarks are research tools (Cetus) and the discontinued classic ICC.

Source keys: **V** = vectorization stream, **A** = auto-parallelization stream, **P** = the strata, state-of-the-art and method streams (all verified unless marked otherwise).

---

## 1. Per-stratum reference tables

Two warnings for every table below:
- **Loop shares are not time shares.** "Share of loops" figures are loop counts, mostly from synthetic suites. They are not shares of run time.
- **The domain mapping is ours.** We mapped Simbürger's domains onto H/S/N/C/G/B; the paper does not do this.

### Numbers that apply to all strata (synthetic suites)
| Metric | Value | Compiler, flags | Source | Confidence |
|---|---|---|---|---|
| TSVC-2 loops vectorized (compiler remarks), AVX-512 | GCC 54%, ICX 50%, Clang 46%; all three 35%; none 36% | GCC 14.1.1, ICX 2024.0.2, Clang 18.1.8; `-O3 -march=skylake-avx512 -mprefer-vector-width=512` | Sakib et al. 2025, arXiv 2502.11906 [V1] | high |
| TSVC-2 loop where each compiler gives the fastest code (x86) | ICX 40%, GCC 39%, Clang 21%. Being vectorized did not always mean being faster. | same | [V1] | high |
| TSVC functions no compiler vectorizes | 50-51 of 149 (about 1/3). Blockers: reduction not recognized 33, unsafe dependence 13, unknown trip count 5. | GCC 14.2, Clang 20, BiSheng 3.2 on ARM Neon; ICX 2023.2 on x86 AVX. `-O3 -ffast-math`. Not AVX-512. | VecTrans, arXiv 2503.19449v3 [V4] | medium (the paper's own counts are inconsistent) |
| Real-code C loop nests effectively vectorized (>1.15x over scalar), counted by loop not time | ICC 41.2%, GCC 28.5%, Clang 22.5%. After source rewrites: 47.8%, 36.5%, 32.7%. | ICC 17.0.1, GCC 6.2, Clang 4.0; AVX2 | LORE, IISWC 2017 [V7]. 959 loops, mostly from benchmark suites; only 297 of 2499 come from libraries or applications. | high |
| Landmark anchor | 45-71% of synthetic loops vectorized, "only a few" loops in real applications | GCC 4.7, ICC 12, XLC 11 | Maleki et al., PACT 2011 [V5] | high. The 18-30% figure for applications is unverifiable; do not cite it. |
| Intel compiler on KNC, timing-based | TSVC: 74% of loops sped up. LCALS: 17 of 30 (57%). Whole mini-app gain from vectorization: miniFE 4.7%, AMG 6.5%, UMT 18.0%, SNAP 19.5%. | Intel 15.0.2, `-O3` vs `-O3 -no-vec`, KNC native | Rajan et al., SAND2015-3238C [P-method] | medium. This is a direct KNC anchor. |

### H: tuned HPC libraries
| | Vectorization | Auto-parallelization |
|---|---|---|
| Loop share (synthetic) | no reliable number specific to H | no reliable number |
| Run-time share (real code) | Proxy: Simbürger "Multimedia" polyhedral coverage, 18% compile-time and 35% with run-time information [P1]. 2011 codecs: automatic vectorization gave a whole-program gain in only 2 of 24 compiler-codec cases, while hand vectorization gave 1.06-2.43x [V6, medium]. | Same Polly proxy (18/35) is the upper bound. |
| Best compiler | ICC classic historically [V6, V7]. No current comparison. | none current |
| Note | These libraries get their speed from hand SIMD (libjpeg-turbo 2-6x over libjpeg; FFTW limits auto-vectorization on Grace) [P-strata]. Our inference, not from these sources: KNC does not run SSE/AVX intrinsics, so on our target the compiler sees the portable C fallbacks. | |
| Confidence | low | low |

### S: scientific simulation
| | Vectorization | Auto-parallelization |
|---|---|---|
| Loop share (synthetic) | TSVC-2 about 46-54% (above) | NPB: ICC 18 `-parallel` parallelized 74 loops against 127 in the hand-written OpenMP versions (58%) [A6] |
| Hot loops / run time (real code) | **SPEC CFP2006 hot loops, ICC 12.1:** 24 of 61 are at least 50% packed FP and 35 of 61 are under 5% packed [V9; P recount]. Regular stencils and solvers run 53-100% packed (lbm, cactusADM, leslie3d, GemsFDTD, wrf); C++ and pointer-heavy loops run 0-4.4%.<br>**SPEC CPU 2026, GCC 15.2 `-O3 -march=znver5`:** roms_r 70.5% AVX-512, pot3d_s 54.1%, but lbm_r 0% (71.2% scalar) and tealeaf_s 0% [V10, medium; the denominator is not stated].<br>**LULESH, Intel 2023u2.1 for AVX-512:** 93.5-93.9% of DP instructions are scalar [P-strata].<br>**Polly coverage upper bound:** Scientific 4.2% compile-time / 41% with run-time information; Simulation 30% / 36% [P1]. | **Parallel coverage (Cetus, not ICC) on NPB:** above 90% of run time in CG and SP, about 50% in FT, LU and MG, low in IS. Cetus beat ICC 11.1 `-parallel` by 166% on average [A4].<br>**Speedup on 4 cores:** automatic 1.9x (class A) and 2.1x (class B) against 3.6x and 3.7x by hand [A2].<br>**Breadth:** "about half" of science and engineering applications benefit; this is a restated old claim [A3]. |
| Best compiler | Vectorization: LLVM 22 ahead of GCC 14 on palm, astcenc and femflow (GCC/LLVM time 1.21-1.51). GCC 16 narrows femflow to 1.23, and with `-march=native` GCC 16 beats LLVM 22 there [V11, medium, blog]. | Classic ICC was best among production compilers [A8, medium], but it is discontinued. Today: GCC parloops and Polly, with no published data. |
| Confidence | medium | medium on NPB; low on real applications |

### N: naive or untuned code
| | Vectorization | Auto-parallelization |
|---|---|---|
| Loop share (synthetic) | TSVC-2: GCC 54% is the best [V1]. Taking compile-time information away lowers vectorization efficiency for every compiler [V-Siso, medium]. | AutoParBench, 1,579 loops, mostly DataRaceBench micro-kernels: ICC 19 with its cost model finds 28% of the hand-written parallel loops (precision 0.91); with the cost model off, 83% [A7]. HeCBench: ICPC 19.1 recall 15-25% [A-OMPar]. |
| Run-time share (real code) | no reliable number | no reliable number |
| Context | "Ninja gap": naive serial code is on average 24x slower than best-optimized code. After light algorithmic changes plus the compiler, the gap is 1.3x (1.2x on KNC) [P-strata, medium]. | |
| Confidence | low (proxies only) | low |

### C: abstraction-heavy C++
| | Vectorization | Auto-parallelization |
|---|---|---|
| Loop share | no reliable number | no reliable number |
| Hot loops / run time | **ICC 12.1 hot loops:** namd, soplex and milc 0% packed; povray 0-1%; dealII 0-3.1%; gromacs 0-4.4% [V9].<br>**SPEC 2026 under GCC 15.2:** namd_s 0% AVX-512 (73.7% scalar); nest_r has no FP vector code; gmsh_r (kd-tree, std::map) not vectorizable [V10, V11].<br>**xalancbmk:** 20.8% of dynamic instructions are in loops that LLVM leaves scalar only because of unknown memory dependences [P-Sun].<br>**Polly proxies:** Compilation 6.8% / 21%, Verification 5.0% / 5.9% [P1]. | ICC and ROSE do not consider loops that contain calls [A6]. No coverage data. |
| Best compiler | unknown | none |
| Confidence | low | very low |

### G: generated code
| | Vectorization | Auto-parallelization |
|---|---|---|
| All metrics | **No reliable number.** Indirect only: goSLP (straight-line SLP vectorization) gives +7.58% on SPEC2017fp over LLVM's SLP vectorizer [P-goSLP]. Chemistry kinetics reach 4.7-4.9x on Xeon Phi only with explicit SIMD batched across cells, which compilers do not do automatically [P-strata]. | No reliable number. |
| Confidence | none | none |

### B: branch-heavy integer code
| | Vectorization | Auto-parallelization |
|---|---|---|
| Loop share | no reliable number | no reliable number |
| Run time / suite | **Turning on GCC's -O2 vectorizer:** SPEC CPU2017 +2.1% on AArch64, almost all from x264 [V12]. Intel credits vectorization with +5.9% on SPECrate2017 int (GCC 8.5 to 12.1, -O2) [V13, medium].<br>**Potential vs reality:** all inner loops vectorized would give 2.1x, but excluding loops with unknown dependences it is 1.02x [P-Sun].<br>**Polly proxies:** Compression 9.3% / 14%, Database 9.6% / 13%, Encryption 11% / 28% [P1].<br>**Early-exit vectorization:** LLVM 21's default early-exit vectorization added 114 vectorized loops in the LLVM test suite with no SPEC2017 change [P-sota]. | SPECspeed2017 int is not parallelized, except xz, whose OpenMP is in the source [P-strata]. EEMBC and MiBench under ICC (2006): DOALL loops are an upper bound of 24% and 22% of run time, and about 10% of loops were parallelized [P-Kejariwal, medium]. |
| Best compiler | unknown | none |
| Confidence | low | low |

---

## 2. The comparable baseline for our metric, and how far the literature compares

| Our figure | Nearest literature figure | Comparable? |
|---|---|---|
| Per-program median about 1.5% | Simbürger compile-time median 5.1%; with run-time information 24% [P1] | **Partly.** Same unit (share of a program's serial run time, median over programs). But theirs counts what Polly could model, not what was transformed. It covers only polyhedral regions (ours also counts non-affine vectorized loops), it is LLVM of 2013, and it is a different corpus. |
| Pooled 20% | Simbürger compile-time mean 10%; with run-time information 29% | **Weakly.** Their figure is an average of per-program shares; ours is weighted by time across programs. A pooled figure is driven by the programs with the most run time. |
| 9.5% vector-only + 8% parallel+vector | Hot-loop packed shares [V9]; SPEC 2026 vector-width mix [V10]; LORE loop shares [V7] | **No.** These measure instruction mix or loop counts, not time in transformed loops. |
| 2.5% parallel-only + 8% parallel+vector | Cetus NPB parallel coverage [A4] | Same unit, but a research tool on NAS only. Not a production compiler. |

**What must be measured instead:** the per-stratum coverage of GCC 16, Clang 21 and ICX on the same 43 programs, with the same serial-time denominator (section 4). Until then the per-stratum anchors in section 3 are placeholders.

---

## 3. Proposed sprint targets per stratum

**Metric.** Share of the stratum's serial KNC run time in loops whose main body gets_vectorized and/or parallelized in the product setting. Report it both pooled and as the per-program median. Count a loop only where we verify the transformed body actually runs (section 4e).

**Definition of "not significantly less" (our proposal).** Pooled share no more than 2 percentage points below the reference, and per-program median not below the reference median.

**Rule once the baseline exists.** MINIMUM = the best of x86 GCC 16, Clang 21 (with Polly) and ICX on the same programs, under the same FP contract. EXPECTED = above that, from the techniques in section 5. The provisional numbers below apply until then; each is derived from a cited figure.

| Stratum | MINIMUM, pooled / median (provisional) | Assumption | EXPECTED, pooled / median (provisional) | Assumption and evidence |
|---|---|---|---|---|
| S | 30% / 5% | Simbürger Simulation compile-time mean 30%. ICC 12.1 vectorized 24 of 61 hot loops at least 50% [V9]. Median taken from the overall compile-time median of 5.1%. | 40% / 24% | Run-time-informed coverage: Scientific 41%, Simulation 36%, overall median 24% [P1]. Assumes run-time alias and parameter versioning plus reductions and outer-loop parallelism. Speculative versioning raised optimizable SPEC2000 regions by 131% [P-SPolly]. |
| H | 18% / 5% | Multimedia compile-time mean 18% [P1] | 35% / 24% | Multimedia with run-time information 35% [P1]. SLP and control-flow vectorization [P-goSLP, P-SuperVec]. |
| N | 10% / 5% | No N-specific number. Uses the all-program compile-time mean of 10% and median of 5.1% [P1]. | 29% / 24% | All-program run-time-informed mean and median [P1]. Reduction recognition is the largest blocker in TSVC (33 of 50 failures) [V4]. **Likely too low for naive loop codes; replace with the measurement.** |
| C | 5% / 1% | Verification 5.0% and Compilation 6.8% compile-time [P1]. ICC hot loops 0-4.4% packed [V9]. | 20% / 5% | Compilation with run-time information 21% [P1]. xalancbmk has 20.8% of dynamic instructions blocked only by unknown dependences [P-Sun]. Assumes run-time alias checks recover those loops. |
| G | measure-only (placeholder 10% / 5%) | No literature number; uses the all-program anchor | measure-only (placeholder 29% / 24%) | No evidence. SLP is the only indirect support [P-goSLP]. |
| B | 10% / 5% | Compression 9.3% and Database 9.6% compile-time [P1] | 14% / 5% | Compression 14% and Database 13% with run-time information [P1]: B gains little from run-time information. Early-exit vectorization adds loops but showed no measured SPEC2017 gain [P-sota]. |

**Auto-parallelization part of the target.** No shipping compiler has a published coverage figure.
- MINIMUM: parallel coverage per stratum at least equal to what x86 GCC 16 `-ftree-parallelize-loops` reaches on the same programs.
- EXPECTED, on S: the Cetus pattern on NPB [A4]. At least half of S programs should have about 50% or more of serial time in parallelized loops.

Our provisional 20% pooled already exceeds every compile-time minimum above except S and H, by comparison with the anchors only, not by stratum. The gap shows in the medians.

---

## 4. Measurement plan for a same-corpus baseline

a. **Denominator.** Keep the existing KNC serial per-loop seconds fixed. Map every remark to a loop by the file:line of its loop header.

b. **Compilers and flags.** Run each compiler both at strict FP (our `-mphinix` contract) and at `-ffast-math`. Report them separately: LLVM vectorizes FP reductions only with reassociation flags [P-LLVM docs], and VecTrans used `-ffast-math`.

| Compiler | Settings | Needs a download? |
|---|---|---|
| x86 GCC 16 | Product-equivalent: `-O2 -ftree-parallelize-loops=N`. Aggressive: `-O3 -march=x86-64-v4 -mprefer-vector-width=512 -ftree-parallelize-loops=N`. Remarks: `-fsave-optimization-record`, or a single `-fopt-info-all=FILE`. | No, if built from our own tree (to check) |
| GCC 14 | Same settings | Only if not already installed |
| Clang/LLVM 21 + Polly | `-O3 -march=x86-64-v4 -fsave-optimization-record`, plus `-mllvm -polly -mllvm -polly-parallel` | **Yes, owner approval.** Also check that the binary actually has Polly built in. |
| Intel ICX / ifx 2025 | `-O3 -xCORE-AVX512 -qopt-zmm-usage=high -qopt-report=3 -qopt-report-phase=vec,loop,openmp -fsave-optimization-record`. Vectorization only: no general auto-parallelizer. | **Yes, owner approval** (oneAPI download and licence terms) |
| Optional: NVHPC (`-Mconcur -Minfo -Mneginfo`), AOCC | | **Yes, owner approval** |

c. **Counting rules.**
- Count only the transformed main body.
- An `epilogue` vectorization remark is the same loop, not extra coverage.
- Count a loop cloned by inlining once.
- A GCC "parallelizing ... loop" remark does not prove parallel execution. The serial path runs when the trip count is below `threads × parloops-min-per-thread` (default 100) [P-method, verified in GCC source].
- Versioned loops keep a scalar fallback.

d. **Dynamic check on x86.** For the loops covering about 80% of time, or every loop above 1% of a program's time, sample with a profiler on the x86 host (perf on Linux or WSL, or VTune/uProf on Windows; availability to be checked). Confirm the samples land in the vector or parallel body, not in the fallback, the serial branch or the epilogue.

e. **Apply the same check to gcc-knc on the card** before comparing.

f. **Report per stratum:**
- pooled share;
- per-program median;
- Amdahl-weighted expected speedup (coverage × measured loop speedup);
- library time (libm, glibc string functions, BLAS) tagged separately.

g. **The cost model is part of the gap.** GCC's `-O2` very-cheap cost model refuses any loop that needs a run-time alias or alignment check [P-GCC15 notes], and our product setting is `-O2`-based. Measure `-O2` and `-O3` separately so this part of the gap is visible.

---

## 5. Techniques most likely to close the gap, ranked by evidence

1. **Run-time versioning for aliasing and parameters (S, C, H, N).** This has the strongest real-code evidence:
   - Polly coverage rises from 10% to 29% mean, and Scientific from 4.2% to 41% [P1];
   - speculative versioning raised optimizable regions by 131% [P-SPolly];
   - xalancbmk has 20.8% of dynamic instructions blocked only by unknown dependences [P-Sun].

   For us this means relaxing the `-O2` very-cheap restriction where the cost model shows a profit.
2. **Reduction recognition under strict FP (N, S, C).** This is the largest TSVC blocker, 33 of 50 failures [V4]. Array and histogram reductions are also one of the gaps between automatic and hand parallelization [A2]. A constraint-based detector found 84 scalar reductions and 6 histograms in NAS, Parboil and Rodinia [P-Ginsbach, medium]. Under our exact-semantics contract this needs ordered or exactly reproducible reductions.
3. **Parallelizing outer loops, loops with calls, and merged loops (S, N).** These are the main reasons automatic NPB code reaches about half the hand speedup [A2]. ICC's 58% loop count is limited by skipping loops that contain calls [A6].
4. **Loop interchange and distribution before vectorization (N, S).** These explain the largest Clang-versus-GCC gaps on TSVC-2: s231 16.5x, and up to 35.7x with manual distribution [V-Meijer]. GCC already has these passes, so the work is enabling and ordering them in the product setting.
5. **Early-exit and uncounted-loop vectorization (B, C).** Shipping in GCC 14-16 and on by default in LLVM 21 (+114 loops in the LLVM test suite, no SPEC2017 change) [P-sota]. Coverage evidence is weak, but this is the only shipping mechanism aimed at B.
6. **SLP and control-flow vectorization (H, G, S).** goSLP gives +7.58% on SPEC2017fp [P-goSLP]; SuperVectorization 1.36x on PolyBench and 3.28x on a control-flow-heavy renderer [P-sota]. All research prototypes.
7. **Polyhedral scheduling (H and S kernels).** Polygeist reaches 9.47x parallel on PolyBench against Polly's 3.26x [P-sota, medium]. Polly's real-program median speedup is 1.0x [A10], so the benefit is mostly on kernels.
8. **Speculative DOALL and LLM-assisted rewriting (N, S).** Weakest evidence for our purpose:
   - Perspective's 23x comes from 12 pre-selected programs whose loops already cover 97.5-100% of run time;
   - VecTrans recovers 46% of the resistant TSVC loops, but outside the compiler;
   - LLM-Vectorizer had only 38% of its results formally verified;
   - LLM-written OpenMP was correct in 16.75% of attempts [P-sota, A-Romero].

## Unverified or missing
- No number at all for G.
- C and N have proxies only.
- The SPEC CPU 2026 vector-width denominator is not stated.
- Whether ICX lacks `-parallel` rests on CERN slides; ifx is confirmed by Intel.
- KNC IMCI's equivalent of conflict detection (for histogram loops) was not checked.
- The strata mapping of Simbürger's domains is ours.
- Every provisional target number in section 3 is a derived proposal, not a measured value.

Extracted source texts for audit are in C:/Users/user/AppData/Local/Temp/claude/232c48a02f0d4dab/caaa49ba-6559-4014-b110-bc07c12c8160/scratchpad/ (subfolders v/ and pdf/).
