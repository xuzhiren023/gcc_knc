# Compiler coverage: literature, second pass (2026-12-06)

> **Lead note (2026-12-06 18:2x EST).** The "Ours" figures in sections 1 and 4 are from an interim S16-292 run. The merged S16-292 figures (transformed share of run time) are: S 10.1%, N 36.6%, H 4.4%, C 4.3%, G 17.1%, B 0.8%; pooled 21.3%; per-program median 1.5%. Each gap moves by at most 0.7 point; no conclusion changes. Workflow wf_e8c90915-e6b: 82 candidate figures, each checked independently against its source.

This pass builds on `compiler-coverage-baseline-2026-12-06.md` (the "prior doc"). Every figure below passed an independent check against its source. Five candidate figures failed that check and are left out. Nothing was downloaded except PDFs opened for reading.

## 1. The point first
- **No paper measures our exact metric for today's compilers.** Our metric is the share of run time in loops the compiler actually transforms. No study gives it for GCC 13-16, LLVM 16-21 or ICX. The closest time-weighted figures come from older or research tools:
  - Classic ICC 10.1 on the NAS benchmarks (NPB): loops it could parallelize held 26% of serial time on average, 12% median [R25].
  - ICC 19, Polly and an idiom detector combined on NPB: 42% mean, 49% median [R41].
  - Polly (2013) on 51 real programs: 10% mean of run time modelable at compile time [R39].
- **Switching the vectorizer on makes whole programs only a few percent faster.**
  - GCC 13 at -O2: SPECint2017 +4%, SPECfp2017 +3% [R1].
  - Intel compiler on KNC: +6.7% geomean over six Trinity apps, and 2 of the 6 got slower [R4].
  - Intel compiler on KNL: median gain about 3.5% on production codes, and 3 of 8 runs got slower [R7].
  - The big wins come from a few regular codes: x264, wrf, stencils, and naive ML loops (2.4-3.2x) [R1, R2, R8, R10].
- **Shipping auto-parallelizers deliver little on real programs.**
  - ifort 17 `-parallel` on the Polyhedron Fortran suite, 8 cores: geomean 1.29x, median 1.01x, 6 of 17 programs slower [R28].
  - PGI auto-parallelization: 1.13x on 4 threads [R29].
  - ICC 10.1 on NPB: 0.98x [R26].
  - Intel's own April 2026 deck lists `-parallel` as unsupported in ICX and IFX [R36].
  - Polly reaches 14.6x on PolyBench but only 1.05x on loops taken from real code [R48].
- **Coverage is not benefit.**
  - PolyJIT: the selected programs had a median 54% of their time in polyhedral regions, yet median whole-program speedup was 0.9-1.0x [R40].
  - ICC 10.1 found 26% of NPB time parallelizable and still ran 2% slower [R25, R26].
- **Where we stand (S16-292).** Pooled coverage of 21% is above the comparable published means. N at 36.5% is close to the best NPB figure (42%). The gaps are B (0.8%), C (3.8%), S (9.4%) and the per-program median: 1.5% for us against 5-24% in the references.
- **Comparability caveat.** The published time shares count loops a tool *could* model or *detected* as parallel, often with profitability checks off. They do not count loops transformed and executed. So they flatter the reference, and matching them is at least parity. The programs, ISAs and years also differ from ours.

## 2. Best published figure per stratum
Metric codes:
- TIME: share of run time.
- APP: whole program (or its main timer) with the transformation on versus off.
- LOOPS: loop count.
- MIX: instruction mix.
- KERNEL: kernel-level speedup.

"Upper bound" means modelable or detected, not executed.

| Stratum | Vectorization | Auto-parallelization | Confidence |
|---|---|---|---|
| **H** tuned libraries, codecs | **APP:** x264 +55% with GCC 13's -O2 vectorizer on [R1], and 30-37% less time with GCC 9 [R2]. **KERNEL:** on video kernels, auto-vectorization by the best of GCC, LLVM and ICC reaches 28% of hand-SIMD speed [R49]. Hand NEON or SSE2 beats GCC 4.6 by 1.05-13.88x on OpenCV [R50]. **TIME upper bound:** Polly 2013 Multimedia 18% static, 35% with run-time information. x264 alone is 4.6% / 33% [R38]. | No credible figure. | vectorization low-medium; auto-par none |
| **S** scientific simulation | **TIME:** in MiniFALL3D the vector unit is busy 9.05% of cycles, a lower bound; the whole app gets 1.27x (research RVV compiler) [R12]. **APP:** Intel 14 on KNC, 6 apps: geomean 1.067, range 0.934-1.195 [R4]. Intel 17 on KNL, 8 runs: median time ratio 0.965 [R7]. ICC 18 on Skylake: LULESH 4-8%, XSBench 22%, SW4Lite 39-45% [R6]. Bifrost stencil 1.86x, LS-Dalton 1.004x [R8]. **MIX:** packed vector instructions are 51-77% in Fortran codes against 0-33% in C/C++ codes [R7]. **TIME upper bound:** LULESH 20%, LAMMPS 24% static [R38]. | **TIME (detected, threshold off):** ICC 10.1 on NPB: mean 26%, median 12% [R25]. ICC 19 + Polly + Idioms on NPB: mean 42%, median 49% [R41]. **APP:** ifort 17, Polyhedron: geomean 1.29x, median 1.01x [R28]. PGI: 1.13x [R29]. ICC 10.1 on NPB: 0.98x [R26]. Intel 11 / Sun 12 on SPEC2006 FP: about 1.2x on 4 cores [R27]. **LOOPS:** LULESH hot region (over 60% of time): icc 19 finds 0 parallel loops, Polly finds 2 trivial ones [R33]. | medium |
| **N** naive numeric | **LOOPS (TSVC, 151 loops):** KNC, ICC 17 vectorization report: 99 (65.6%) [R23]. KNC, Intel 15 by timing: 103 faster (68%), 8 slower [R5]. A64FX: GCC 14 56%, ACFL 54%, Clang 18 47%, 40% vectorized by none [R18]. Broadwell: PGI 66%, ICC 17 63%, GCC 6.3 52%, Clang 3.9 34% [R23]. **KERNEL:** Grace, GCC 11.4: naive ML apps 2.4-3.2x, 15 of 26 cases faster [R10]. RISC-V: GCC 15 SGEMM 1.85x vs Clang 21 2.4x; GCC wins 4 of 6 apps [R11]. | **KERNEL:** ICC 18 `-parallel` on PolyBench: median about 1.0x; 11-15 of 30 kernels more than 3% faster [R32]. GCC 15 Graphite 0.99x. Clang 20 Polly 14.6x, as a mean over extracted regions only [R48]. **TIME:** the NPB rows under S (NPB sits on the S/N boundary). | medium for loops, low for time |
| **C** abstraction-heavy C++ | **MIX:** KNL C/C++ codes 0-33% packed: LAMMPS 0, LULESH 21, miniAMR 33 [R7]. ICC 12.1 hot loops in namd, dealII, soplex and povray: 0-3.1% packed [R24]. **APP:** GCC 9 at -O2: parest 4-7% less time; xalancbmk mixed [R2]. On KNL, SPARC runs 14% slower when vectorized [R7]. **KERNEL:** SIERRA array-of-structures kernels on KNC: 1 of 3 helped [R5]. **TIME upper bound:** Compilation 6.8% / 21%, Verification 5.0% / 5.9% [R38]. | No credible figure. LULESH (light C++): 0 loops [R33]. | low |
| **G** generated code | **KERNEL only.** On FFC-generated finite-element kernels, a domain optimizer beats icc 13 by up to 4.4x (4.27x on KNC); icc left hoisted invariants scalar [R51]. Hand-synthesized SIMD cuts the time of Simulink-generated code by 38.9-92.9% against GCC 11 / Clang 12 [R52]. No TIME figure. | No credible figure. | low / none |
| **B** branch-heavy integer | **APP:** GCC 13 -O2 vectorizer: SPECint2017 +4%, mostly x264; mcf 2% slower [R1]. GCC 9: SPECint2017 +3.6-5.2%; xz mixed (-4.6% / +3.2%); exchange2 8-15% slower [R2]. LLVM on RISC-V: only x264 gains (+17.5%) of 16 benchmarks [R3]. **TIME upper bound:** Compression 9.3% static / 14% with run-time information (gzip 2.6, bzip2 5.1, xz 12, 7za 17) [R38]. **LOOPS:** only 14.8% of candidate regions in 9 SPEC2000 programs are polyhedral [R43]. | No gain reported for SPEC2006 INT [R27]. No credible figure. | medium for APP, low for TIME |

## 3. What changed since the prior doc
**New evidence**
- First time-weighted auto-parallel coverage for production compilers (ICC 10.1, and ICC 19 + Polly) [R25, R41]. The prior doc had only Cetus.
- Whole-program vectorization on-versus-off for current compilers: GCC 13 (x86), GCC 9 (x86), GCC 15 and LLVM 21 (RISC-V) [R1, R2, R3, R11].
- The primary KNC report [R4], KNL production codes [R7], PRACE KNL [R8] and NERSC KNL [R9].
- Shipping auto-parallelizer results on whole programs: ifort 17, PGI, Intel 11 / Sun 12, IBM XL (+10% on 2 CPUs) [R28, R29, R27, R30].
- Coverage-is-not-benefit evidence [R40, R25, R26]. Polly gains stay on kernels [R48, R16, R44].
- First figures for G, kernel-level only [R51, R52].
- Simbürger's "Extended" class: mean 39% of run time [R38]. Arm and RISC-V TSVC counts [R18, R19].

**Corrections**
1. **AMG on KNC got slower when vectorized (0.935x); it did not gain 6.5%.** The CUG 2015 paper flipped the sign. Corrected KNC row from the primary report [R4]:
   - miniFE +4.7%, AMG 7.0% slower;
   - UMT cumulative +14.7% (AngleLoop kernel 1.48x);
   - GTC +18%, SNAP +19.5%, BT-MZ 7% slower.

   These use each app's main timer, not total wall time. The compilers were icc 13.0.1 and 14.0.2, not 15.0.2.
2. **KNC TSVC: 68% of loops sped up, not 74%.** 73.5% changed speed; that includes 5% that slowed down [R5].
3. **The hot-loop data [V9] belongs partly to S.** milc (C) and gromacs (Fortran) move from C to S. Only namd, dealII, soplex and povray (0-3.1% packed) support C [R24].
4. **SPEC CPU2026 [V10] is not vector coverage.** It is a mix of operations on the SIMD unit; integer benchmarks show about 0% scalar. Use it only as instruction mix [R13].
5. **The Simbürger strata mapping was too generous for S.**
   - The old S minimum of 30% is a mean over only 4 "Simulation" programs. One is hand-written OpenMP (LULESH-OMP) and one is a chess engine (crafty).
   - "Scientific" (41%) is 13 LAPACK test drivers plus LINPACK, which is library code.
   - Plain LULESH is 20% static / 21% with run-time information; LAMMPS is 24% / 42% [R38].
   - The "4% to 41%" wording comes from the ASE introduction, not the abstract.
6. **LLM-Vectorizer:** 57 of 149 loops verified, which is 38.2% of all loops (45.6% of plausible outputs) [R20].
7. **VecTrans:** the paper does not show that its 50 loops resist *all* compilers [R21].
8. **ICX has no `-parallel`.** This now rests on Intel's own April 2026 deck, which covers ICX and IFX [R36].
9. **PGI/NVHPC `-Mconcur`:** one whole-program figure now exists (1.13x) [R29]. There is still no coverage figure.
10. **SAND2015-0454 text vs tables:** the GTC prose swaps the KNC and host results. Use the tables [R4].

## 4. Candidate targets per stratum (for the owner to choose)

> **Owner decision (2026-12-06 19:39 EST): the EXPECTED column is the target.** Per stratum, the share of serial run time in transformed loops: S 40%, N 42%, H 18%, C 21%, G 29%, B 14%; pooled 29%; per-program median 24%. The benefit guards below still apply, so coverage counts only when it pays. Today's S16-292 numbers are the baseline.
**Metric:** pooled share of the stratum's serial KNC run time in transformed loops.

**How the targets are built:**
- Each number is taken only from a verified TIME figure.
- The references count modelable or detected loops, not transformed and executed ones. Matching them is therefore at least parity with the reference compilers.
- "Ours" is the S16-292 transformed share.

| Stratum | Ours | MINIMUM (parity) | Derivation | EXPECTED (above) | Derivation | Gap to min / exp |
|---|---|---|---|---|---|---|
| S | 9.4% | **20%** | Polly static: LULESH 20%, LAMMPS 24% [R38]. ICC 10.1 detected NPB time: mean 26% [R25]. The low end is taken. (Weaker option: 9%, from the MiniFALL3D lower bound [R12].) | **40%** | ICC 19 + Polly + Idioms on NPB: mean 42% [R41]. LAMMPS with run-time information: 42% [R38]. | -10.6 / -30.6 |
| N | 36.5% | **26%** | ICC 10.1 detected NPB time, mean [R25] | **42%** | Combined static detection on NPB: mean 42%, median 49% [R41] | +10.5 / -5.5 |
| H | 4.3% | **5%** | Polly static: x264 4.6%, LAPACK drivers 4.2% [R38] | **18%** (stretch 35%) | Multimedia static mean 18%; with run-time information 35%, x264 33% [R38] | -0.7 / -13.7 |
| C | 3.8% | **5%** | Polly static: Verification 5.0%, Compilation 6.8% [R38]. ICC C++ hot loops 0-3.1% packed [R24]. | **21%** | Compilation with run-time information 21% [R38] | -1.2 / -17.2 |
| G | 16.9% | **10%**, or hold 16.9% | No G figure. The all-program static mean of 10% is used [R39]. | **29%** | All-program mean with run-time information [R39] | +6.9 / -12.1 |
| B | 0.8% | **5%** (option 9%) | Overall static median 5.1% [R39]; bzip2 5.1%, gzip 2.6%. Compression static mean 9.3% [R38]. | **14%** | Compression 14%, Database 13% with run-time information [R38] | -4.2 / -13.2 |
| All, pooled | 21% | 10% | Static mean over 51 programs [R39] | 29% | Run-time-information mean [R39] | +11 / -8 |
| All, per-program median | 1.5% (hot loops 0%) | 5.1% | Static median [R39] | 24% | Run-time-information median [R39] | -3.6 / -22.5 |

**Benefit guards, so coverage counts only when it pays:**
- **Vectorization on vs off, whole program:** geomean at least +4%, the level of GCC 13 -O2 on SPEC [R1] and Intel 14 on KNC (+6.7%) [R4]. No more than 1 program in 3 slower; the references show 2 of 6 on KNC and 3 of 8 on KNL [R4, R7].
- **Auto-parallelization on S-like Fortran codes:** geomean at least 1.29x and median at least 1.01x, with no more than 6 of 17 slower. This is ifort 17 `-parallel` on 8 cores [R28]; on 60 KNC cores the bar should be easy to clear if coverage is real.

**Reading the table:**
- At the MINIMUM column we already pass N, G and the pooled total.
- H and C are within about 1 point.
- S and B are clearly short, and so is the per-program median.
- At EXPECTED, every stratum except N is 12-31 points short.

## 5. Still open
- **No current-compiler time share exists in print.** The only honest parity check is a same-corpus run. Without downloads, that means x86 GCC built from our own tree (prior doc, section 4).
- **G has no time-share figure,** only kernel results.
- **Several sources are not peer-reviewed:** blogs, mailing lists, slides, a forum post, arXiv preprints. Their confidence is marked medium.
- **The strata mapping of the Simbürger domains is ours.** Simulation is n=4 and Multimedia is n=3.
- **Disk:** WebFetch cached two PDFs (about 4 MB) under the session tool-results folder; both can be deleted. Text extracts are in `C:/Users/user/AppData/Local/Temp/claude/232c48a02f0d4dab/caaa49ba-6559-4014-b110-bc07c12c8160/scratchpad/covlit2/`.

## 6. Sources (URL, locator)
- R1 Red Hat Developer (Jelinek), "Vectorization optimization in GCC", 2023. https://developers.redhat.com/articles/2023/12/08/vectorization-optimization-gcc. Auto-vectorization section.
- R2 Hubicka, gcc@ mailing list, 6 Jan 2019. https://gcc.gnu.org/ml/gcc/2019-01/msg00019.html. SPECrate list and per-benchmark lists.
- R3 Igalia, RISC-V LLVM, 2025. https://blogs.igalia.com/compilers/2025/05/05/boosting-risc-v-application-performance-an-8-month-llvm-journey/. Results section.
- R4 Rajan, Doerfler, Hammond, SAND2015-0454. https://www.osti.gov/servlets/purl/1504115. Tables 1-7, pp. 19-36.
- R5 Rajan et al., SAND2015-3238C (CUG 2015). https://www.osti.gov/servlets/purl/1249446. Tables 2, 3 and 6.
- R6 Hughes et al., SAND2018-7482C. https://www.osti.gov/servlets/purl/1570176. Slides 6 and 12-15.
- R7 Vaughan et al., CUG 2018. https://cug.org/proceedings/cug2018_proceedings/includes/files/pap162s2-file1.pdf. Tables I-IV.
- R8 PRACE Best Practice Guide, KNL, 2017. https://zenodo.org/records/4700634/files/Best-Practice-Guide_Knights-Landing.pdf. Tables 13 and 15.
- R9 Barnes et al., PMBS 2016. https://escholarship.org/uc/item/75c1571h. Fig. 12, Sec. VIII.
- R10 Shi et al., arXiv 2505.09462. https://arxiv.org/html/2505.09462v1. Sec. 4, Fig. 3; Fig. 8 table.
- R11 Shi et al., arXiv 2605.10860v2. https://arxiv.org/html/2605.10860v2. Sec. 3, Sec. 5, Fig. 5.
- R12 arXiv 2501.06175 (MiniFALL3D). https://arxiv.org/html/2501.06175. Sec. 2.4, Sec. 4.1, Table 2.
- R13 Kashyap et al., arXiv 2609.01527. https://arxiv.org/html/2609.01527v1. Tables 8-9.
- R16 Domke, arXiv 2107.07157. https://arxiv.org/abs/2107.07157. Sec. 3.1-3.3, Sec. 5.
- R18 Sakib et al., arXiv 2502.11906. https://arxiv.org/html/2502.11906v1. Abstract, Sec. III-B, Sec. IV, Figs. 15-16.
- R19 Adit and Sampson, IEEE Micro 2022. https://par.nsf.gov/servlets/purl/10426592. Synthetic Loop Study, p. 42.
- R20 Taneja et al., CGO 2025. https://arxiv.org/html/2406.04693v1. Tables 2-3.
- R21 VecTrans, arXiv 2503.19449v3. https://arxiv.org/html/2503.19449v3. Sec. IV-A, Sec. IV-F.
- R23 Moldovanova and Kurnosov, RuSCDays 2017. https://2017.russianscdays.org/files/pdf17/55.pdf. Sec. 4.2-4.3, Table 2, Fig. 5.
- R24 Holewinski et al., PLDI 2012. https://www.cs.colostate.edu/~pouchet/doc/pldi-article.12.pdf. Table 1.
- R25 Tournavitis et al., PLDI 2009. https://static.aminer.org/pdf/20170130/pdfs/pldi/9rvijyedsr2ehx5wgj3fmdc8zcp0akk4.pdf. Table 4; Sec. 5.3, Fig. 9.
- R26 Wang et al., TACO 2014. https://zwang4.github.io/publications/taco14.pdf. Sec. 8.1, Figs. 8-9.
- R27 Aldea et al., J. Supercomputing 2012, doi:10.1007/s11227-010-0449-4. https://uvadoc.uva.es/handle/10324/70437. Abstract only.
- R28 Polyhedron benchmarks, Linux64 on Intel. https://fortran.uk/fortran-compiler-comparisons-2015/polyhedron-benchmarks-linux64-on-intel/. Main table, Intel vs Intel (AP).
- R29 Colgrove (PGI), forum post, 24 Feb 2011. https://forums.developer.nvidia.com/t/polyhedron-benchmark/132114. Two tables.
- R30 Zhang et al. (IBM), CASCON 2004 slides. https://cdp-workshop.github.io/CDP/previous/CDP04/slides/zhang.pdf. Slides 19-24.
- R32 Sundlof, KTH MSc thesis 2018. https://www.diva-portal.org/smash/get/diva2:1256056/FULLTEXT02. Tables 5.4-5.6.
- R33 Calotoiu et al., ICS 2022. https://arxiv.org/abs/2112.11879. Sec. 5.2.1, Sec. 5.2.3.
- R36 Intel Compilers workshop deck, April 2026. https://doku.lrz.de/files/2603420323/2623735621/16/1776762906823/Intel+Developer+Workshop+-+Compilers.pdf. Slides 6, 8 and 17.
- R38 Simbürger et al., TR MIP-1301, 2013. https://www.se.cs.uni-saarland.de/publications/docs/SAGL13tr.pdf. Tables 2 and 4-6.
- R39 Simbürger et al., ASE 2013. https://www.se.cs.uni-saarland.de/publications/docs/SAG+13.pdf. Tables IV-VI, Sec. V-A.
- R40 Simbürger et al., PolyJIT, IJPP 2019. https://www.infosun.fim.uni-passau.de/publications/docs/SAGLijpp2018.pdf. Tables 4-5, Sec. 4.5.
- R41 Vasiladiotis, PhD thesis, Edinburgh 2022. https://era.ed.ac.uk/server/api/core/bitstreams/5bc28c25-22e9-4637-8d01-3cc6156e7c1a/content. Tables 5.3-5.4.
- R43 Doerfert et al., SPolly, IMPACT 2013. https://www.st.cs.uni-saarland.de/publications/files/doerfert-impact-2013.pdf. Sec. 3, Fig. 1.
- R44 Grosser and Hoefler, Polly-ACC, ICS 2016. https://htor.inf.ethz.ch/publications/img/pollyacc.pdf. Sec. 6.1.
- R48 LOOPRAG, arXiv 2512.15766. https://arxiv.org/html/2512.15766v1. Table 1.
- R49 Alvanos and Trancoso, DSD 2016, doi:10.1109/DSD.2016.90. https://ieeexplore.ieee.org/document/7723550/. Abstract.
- R50 Mitra et al., IPDPSW 2013. https://users.cecs.anu.edu.au/~Eric.McCreath/papers/Use_of_SIMD_Vector_Operations_To_Accelerate_Application_Code_Performance_on_Low_Power_ARM_and_Intel_Platforms.pdf. Abstract, Table II.
- R51 Luporini et al., COFFEE, TACO 2015. https://arxiv.org/abs/1407.0904. Introduction, Tables III-IV.
- R52 Su et al., HCG, DAC 2022. https://suzcpp.github.io/data/HCG%20Optimizing%20Embedded%20Code%20Generation%20of%20Simulink%20with%20SIMD%20Instruction%20Synthesis.pdf. Sec. 4, Table 2.

Also verified but used only as context:
- Hebbar and Milenkovic, ICPE 2019: ICC 18 beats GCC 5.5 by 75% on SPECspeed fp, single thread.
- FLASH on A64FX, arXiv 2309.04652: Fujitsu about 2x faster than GCC 12.
- NVIDIA Graviton3 blog: NVHPC 1.04-1.17x over GCC 12 (estimates).
- MD-Bench, arXiv 2302.14660: classic ICC 1.5-2.0x faster than GCC 12, Clang 15 and ICX.
- Flang/MLIR, arXiv 2409.18824: gfortran vectorizes 47-67% of FP operations; Flang vectorizes none.
- SUIF, DTJ 1998: 13 of 18 programs show good speedup.
- MCompiler, arXiv 1905.12755: 2.62x headroom over icc `-parallel`.
- AutoPar-Clava 2018: icc parallelizes 74 of 127 NPB loops.
- Cetus 2.0 (Bhosale et al. 2022): significant gain on 50% of NPB programs.
- Doerfert CGO 2017: 3.9x more modeled loop nests with run-time assumptions.
- Kruse, LLVM Developers' Meeting 2017: 54% of COSMO loops are static-control.
- Bastoul LCPC 2003: applu 84% of statements in static-control parts.
- Manilov CC 2018: iterator recognition 35-44% of loops versus 88%.
- Deo, CoDAIM 2026: LLM loop rewrites succeed in at most 7.8% of trials.
- Ookami PEARC 2021: GROMACS SIMD gains come from hand-written kernels.
