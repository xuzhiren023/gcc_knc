# GCC-KNC: the lead's answers to the independent consultant's questionnaire (corrected)

Prepared 2026-11-28 at about 01:40 EST. I gathered everything read-only. The compiler mainline is `knc` head `bc010429bf5` (S16-44 merged). The frozen S16 baseline is `gcc-knc-16.2.0-s16base` (knc `7fabe5e308c`). Main is at `1f82bc10`.

Card results that came in between 01:17 and 01:34 EST are included. They cover S16-59, S16-56 and the fourth S15-54 breadth job. None of them is on a ticket yet.

**Labels**
- **FACT**: verified in the repo, a ticket, a card log or git.
- **HYP**: an estimate, a model prediction, my own judgement, or a published number we have not reproduced.
- **UNKNOWN**: I found no evidence.

**Corrections to the questionnaire's premises.** These come first because several answers depend on them.

1. **"Exact output" does not have one meaning in this project.**
   - ADR-0019 item 4.2 says only "Exact outputs before any timing" and names no reference (`docs/adr/0019-s16-evidence-based-single-thread-work.md:30`, FACT).
   - In practice the reference has changed from context to context (FACT):
     - the same build with the optimization off (S15-54 `driver.sh`);
     - the frozen parent (S16-42);
     - **GCC 5.1.1 -O3 output.** The S16-42/43/44 tickets name "Baseline to beat: GCC 5.1.1 -O3 … exact output". The S16-44 driver "compares exact outputs to GCC 5.1.1 -O3" (`work/tickets/S16-44.md:36`). The S16-56 final driver copies the donor's `arrays.bin` to `reference.bin` (`.work/_shared/S16-56/final.sh:50-59`).
     - GCC-KNC's own one-worker output (the ADR-0017 whole-card panel);
     - the serial -O3 build of the same compiler (autopar work);
     - GCC 5.1.1 -O2 with per-pair tolerances (S15-57).
   - A difference from GCC 5.1.1 has never blocked an S16 merge (FACT).
   - It has stopped S16 timing jobs twice (FACT):
     - S15-54's Jacobi precheck;
     - S16-56's final job on 2026-11-28 at 01:17 EST. `check jacobi frozen` failed with "arrays.bin reference.bin differ" against the donor reference, and no timings were taken (`.work/_shared/S16-56/final.out`).
2. **ADR-0019 is an S16 acceptance procedure, not the project's whole numerical contract.**
   - The lasting results policy is ADR-0003 point 6, an owner decision of 2026-11-19 12:41 EST (`docs/adr/0003-fp-defaults-and-division.md:38`, FACT). It says:
     - anything that changes results beyond IEEE-valid rounding stays behind explicit flags;
     - GCC's default `-ffp-contract` (fast) is kept;
     - vector code computes in the source precision while scalar x87 code keeps excess precision, so the last bits may differ.
   - Point 6 does not name `-fexcess-precision=fast` (FACT).
   - Bitwise self-equivalence also reaches well beyond S16 (see §4.5). The project gates far more on byte equality than ADR-0003 requires.
3. **Tonight's summary of ludcmp needs a correction.**
   - Under `-fexcess-precision=standard`, GCC-KNC and GCC 5.1.1 match each other byte for byte (sha256 `4d33…`).
   - That shared output differs from GCC 5.1.1's *default* build by up to 5.55e-11 relative. GCC-KNC's default differs from it by only 2.25e-12.
   - The arm that is byte-equal to GCC 5.1.1's default build is GCC-KNC with vectorization off.
   - Source: `.work/_shared/S16-44/card/ludcmp-diagnosis.log:1029-1038` (FACT).
4. **The "2% rule" is not a resolution threshold.** ADR-0019 item 4.8 only requires listing every regression above 2% with its cause. It sets no confidence interval and no statistical test (FACT; see §9.6).
5. **Where the S16-59 figures come from.**
   - 4.99x and 12.81x are medians over 5 rounds in `.work/_shared/S16-59/card-probe.json`, a plain-text log despite the name (FACT):
     - single4f 198.07 vs 39.68 ns (198.83 ns is only the round-1 frozen value);
     - paired4f 781.48 vs 61.01 ns.
   - They compare a *hand-written* arm with the frozen compiler, which ADR-0019 item 4.12 excludes from credit.
   - The compiler candidate's own card result arrived at 01:17 EST and is in §3.2. It changes outputs on fractional data.

---

## 1. Current project maturity

### 1.1 How complete the port is

**Size of the fork** (FACT):
- `knc` against the GCC 16.2.0 release commit `78d4ac73dd3`: 119 files, +21,449/−344 lines, 506 commits, of which 349 are non-merge (`git diff --shortstat 78d4ac73dd3 knc`).
- Main KNC files: `i386-knc.cc` (3,357 lines) and `imci.md` (2,638 lines, 146 define_insn/define_expand).
- Other large pieces:
  - `tree-ssa-loop-prefetch.cc`: +1,469 lines;
  - `gimple-loop-colwalk.cc`: 506 lines;
  - `tree-parloops.cc`: +462 lines;
  - a KNC libgomp configuration: `libgomp/config/linux/knc/` adds 2,512 lines, and libgomp as a whole adds 2,988 (`git diff --numstat 78d4ac73dd3 knc -- libgomp`);
  - KNC files in libgcc and libgfortran;
  - a libstdc++ k1om ABI baseline.

**Milestones** (FACT; `work/milestones.json`, `STATUS.md`):
- M1–M4 are accepted.
- M5 is not accepted (140 of 145 tickets).
- M6 is at 6 of 113.
- M7, the release, has not started.

**Real programs build and run on the card** (FACT):
- WRF 4.8 in serial, OpenMP and dm+sm builds, with netCDF-4: 65 clean steps (CURRENT_STATE l.40-41).
- NPB, HPCG, SQLite, zlib, bzip2, PolyBench, TSVC-2, LLVM SingleSource, Rodinia, tramp3d-v4, Bullet, clox, MilkyWay and unmodified llama.cpp (S15-57, S15-63, S15-121, S11-28).
- knc-boinc ships release builds from `gcc-knc-16.2.0-4` (CURRENT_STATE l.7).

**x86 regression control.**
- Policy: x86 output must stay identical to stock GCC 16.2 over 1,962 files at -O2 and -O2 -mavx512f (for example the S15-118 approve note).
- It is not met on every merge. All three S16 compiler merges lack the full x86 check (FACT):
  - S16-42 ran only a focused x86 assembly check (`work/tickets/S16-42.md:46`);
  - S16-44 records "x86 not run" (`S16-44.md:52`);
  - S16-43 has no x86 record at all (UNKNOWN whether it ran).

### 1.2 Language support

**Configuration and tools** (FACT unless marked):
- Languages configured: `c,c++,fortran,lto` (`docs/BUILDING.md:82-89`).
- `-march=knc` is the default. It predefines `__KNC__`, `__k1om__` and `__k1om` (`i386-knc.cc:1343-1345`). It rejects SSE, AVX and MMX flags (`i386-knc.cc:1364-1367`; S1-04).
- The front ends are stock GCC 16.2.
- LTO works but is not a default (S14-07).
- PGO works end to end on the card (S11-17).
- AutoFDO is not available today. BACKLOG E7-16 (`docs/BACKLOG.md:154`) says it is possible only with IP-only samples: cycle sampling works, branch stacks return EINVAL, and the card has no `perf` binary. It would need the project's own sampler.

**C** (FACT):
- c-torture execute on the card: 1,681/1,681 at several sprint heads.
- -O3 execute set: 1,803/1,803 on 2026-11-17 (`docs/research/s14-58-o3-sweep.md:141-157`).
  - This combines windows 17 and 18. Window 18 was the corrected-harness rerun at 20:18Z.
  - Window 17 alone gave 1,797 PASS / 6 FAIL (:89).
  - It covers 1,803 of 1,820 cases; 17 were excluded because they did not compile (:43-44, :145-147).
- Csmith and YARPGen: 2,400 card runs on 2026-11-20, 0 mismatches (S15-61). Caveats from CURRENT_STATE "2026-11-20 overnight":
  - 1 timeout;
  - 11 Csmith seeds print a constant 0, which leaves 254 real Csmith comparisons;
  - integer code only.

**C++** (FACT):
- libstdc++, libsupc++ and libatomic keep every donor symbol (S9-03).
- A 56-program card slice passes: exceptions, RTTI, threads, futures, filesystem, 16-byte atomics, and cross-DSO calls to and from GCC 5 libraries (S9-05).
- The C++17 parallel-algorithms backend is a project add-on in `contrib/knc-pstl`, installed by a tool. It is not part of the GCC fork (S15-84, S15-89).

**Fortran** (FACT unless marked):
- Real kinds 4, 8 and 10. Six card programs pass (S7-08).
- `real(16)` is deliberately absent (`--disable-libquadmath`).
- GCC 5 `.mod` files and GCC 5's libgfortran cannot be reused (S7-09).
- Coarray libraries are installed but untested (UNKNOWN whether coarrays work).
- WRF `module_first_rk_step_part1.f90` needs more than 50 min and 4.4 GB to compile at -O2 (CURRENT_STATE l.7). I found no fix and no ticket.

**Conformance** (UNKNOWN): no C23 or C++20/23 conformance run on k1om, and no DejaGnu run of g++, gfortran or libstdc++.

### 1.3 Scalar and IMCI instruction coverage

**Absent by hardware design** (FACT): CMOV, FCOMI and MFENCE. The compiler emits branches, `fcompp`/`fnstsw` and `lock orq` instead (S1-04).

**Scalar FP** (FACT):
- Computed on x87. FP arguments travel in zmm lane 0 and are bridged through memory (ADR-0004).
- The Fable audit (G4) counts 4 memory bridges and 2 dead x87 stores per call on the scalar FP call path. S16-42 removed the dead stores, worth −1.0% on Q1.

**IMCI emitted today** (FACT, from `imci.md` templates):
- FP arithmetic including FMA;
- integer arithmetic including the carry forms;
- compares, min/max, logic, shifts;
- permutes and swizzles, blends, broadcasts;
- conversions, gathers and scatters, unpack/packstore, NGO stores, prefetches;
- `vrcp23ps`, `vrsqrt23ps`, `vgetexp`, `vgetmant`, `vscaleps`, `vfixupnan*`, `vpmadd231d`, and `jkzd`/`jknzd`.

**IMCI not emitted** (FACT for the KNC files; a grep at `knc` does not find them):
- `vexp223ps`, `vlog2ps`;
- `vfmadd233ps`, `vpmadd233d`, `vaddsetsps`, the `vsubr*` forms, `vpmulhd`/`vpmulhud`;
- `vgatherpf*`/`vscatterpf*`, `clevict`;
- `kortest`, `kmerge2l1*`, `kconcat`, `kextract`, `knot`, `kandn`, `kor`;
- the `{uint8}`, `{sint8}`, `{uint16}`, `{sint16}` and `{float16}` up/down-conversion operands.

HYP: some of these could come from generic `i386.md` or `sse.md` patterns. I searched only the KNC files.

**Weak areas from the external audit** (`docs/research/external-review-2026-11-27-fable-audit.md` table B1). The audit is static, so the gains it estimates are HYP.

| Gap | Description | Ticket |
|---|---|---|
| G1 | Alignment peel missing | S15-54, in progress |
| G2 | No load folding into compares, `vgmax` or `vpmadd231d`; mask tests go through a GPR; `imci.md` has 0 `define_peephole2` | S16-46, draft |
| G12 | No 8/16-bit vectorization at -O2 | S16-50, draft |
| G13 | Compress/expand absent | S16-51, draft |
| G10 | Indirect prefetch covers CSR nests only | S16-49, in progress |
| G19 | PMU counters unused | none named |

**Also not handled** (FACT):
- Aggregates that hold 64-byte vectors by value (BACKLOG E6-10).
- `simdlen(16)` double clones fall back to scalar calls (S15-19).

**Vectorized share of matched diagnostic sites at -O2** (FACT, `docs/research/vectorization-target-2026-11-27.md`, SQLite at :24):

| Set | IMCI | x86 SSE2 |
|---|---:|---:|
| TSVC-2 | 79/325 (24.3%) | 59/325 (18.2%) |
| Selected panel C, without SQLite | 28/129 | 17/129 |
| SQLite | 12/1,463 (0.8%) | 7/1,463 (0.5%) |
| llama.cpp quantization | 33/700 (4.7%) | 192/700 (27.4%) |

### 1.4 Intel intrinsics

**Missing, not started** (FACT):
- `knc` has no `imciintrin.h` and no `zmmintrin.h` (`git ls-tree knc gcc/config/i386`).
- `__MIC__` is not defined. Only `__KNC__`, `__k1om__` and `__k1om` are (`i386-knc.cc:1343-1345`).
- USING.md §9 says: "IMCI intrinsics (`_mm512_*`): no header yet."

**Process decided, no tickets** (FACT):
- ADR-0013 sets the clean-room process: an inventory first, implementation tickets that see only the inventory, then card known-answer tests.
- The E6-05a–e stories exist only in `docs/BACKLOG.md:125-130`. There is no ticket.

**What does work** (FACT): hand IMCI through GNU inline asm. The llama.cpp PR 6440 Q5_K kernel built and ran (`.work/_shared/llm-codex/REPORT.md:122-130`).

### 1.5 OpenMP

**libgomp** (FACT):
- Built for k1om with a KNC configuration and measured defaults (S9-06..S9-25).
- Card evidence: 8 OpenMP programs in C and Fortran at 60 and 240 threads, plus a 34-test libgomp slice (`docs/research/m3-result.md`).
- Fixes:
  - S15-20: parked threads;
  - S15-86: unsigned negation in `team.c`;
  - S15-94: start-up time cut from 26.3 ms to 0.86 ms.
- Automatic parallelization is extended but off by default (S15-96).

**Not supported** (FACT): offload. USING.md §9 (`:238`) names `#pragma offload` and `-fopenmp-targets`. HYP: Intel's LEO offload is therefore also unavailable; no document mentions LEO.

**Documentation inconsistency** (FACT): `-mphinix` now includes `-fopenmp` (S15-87), but USING.md §1 still shows the older expansion without it.

### 1.6 Atomics, TLS and exception handling

| Area | Status | Label |
|---|---|---|
| Atomics | All widths compile. 16-byte operations go through libatomic and are not falsely advertised as lock-free (S2-06). Card-run in S9-05. | FACT |
| TLS | Matches the donor's code sequences (S3-14). Alignment card-proven (S8-10). | FACT |
| EH | libgcc_s unwind and compatibility tests pass on the card (S7-06). C++ EH, including cross-DSO, passes the S9-05 slice. | FACT |
| EH at scale | No g++ or libstdc++ suite run. | UNKNOWN |

### 1.7 ABI compatibility

**With the MPSS GCC 5.1.1 donor** (FACT):
- Objects call each other correctly in both directions, including callbacks, varargs and register pressure (S2-02, S2-03, S2-10).
- libstdc++ keeps every donor symbol and size (S9-03).
- libgcc_s serves both old and new clients (S7-06).

**Not compatible** (FACT): GCC 5 libgfortran and `.mod` files, mixing libgomp with libiomp5, and substituting the card's old runtimes. Link guards refuse them (S7-09, S9-04, S9-06).

**With ICC, MKL, libiomp5, SVML or libimf objects** (UNKNOWN): I found no test, and no document states the interop status.

HYP: plain scalar C calls to ICC objects probably work, because the convention is SysV with zmm lane 0. Never verified.

### 1.8 Assembler and linker

All FACT:
- The assembler and linker are the external, unmodified MPSS binutils 2.22. Upstream binutils dropped K1OM in 2.39 (`docs/BUILDING.md` §1.2).
- Every T1 assembly and object, and every sweep binary, goes through `tools/knc_lint`. Sweeps show 0 assembler rejections.
- `-static` fails because the sysroot has no `libc.a`. `-static-libgcc`, `-static-libstdc++` and `-static-libgfortran` work.
- `gcc-ar` and `gcc-nm` have no plugin support.

### 1.9 Runtime libraries

| Library | Status | Evidence |
|---|---|---|
| libgcc, libstdc++, libsupc++, libatomic, libgfortran, libgomp | **FACT:** built and card-proven | S2-07, S7-06, S7-07..09, S9-03..25 |
| libknc_vmath | **FACT:** 45+ entry points, about 1 ULP; the contract ticket is still a draft | S10-02..13, S15-122; S12-20 |
| libquadmath, libsanitizer, libitm, libssp, libvtv | **FACT:** disabled at configure | `BUILDING.md:86-88` |
| Card libm | **FACT:** `cbrtl` faults (worked around); `powl` gives NaN for negative x with a huge integer y (worked around) | S10-13, S10-06 |

### 1.10 Known correctness defects

**Open defect tickets** (FACT): none. A scan of the non-done tickets finds no open wrong-code or ICE ticket.

**Unresolved correctness questions with no ticket or no conclusion** (FACT that each is open):
- **S16-59 candidate output change.** On fractional data the candidate `on` arm differs from `off` and from frozen in 6–8 of 16 values on paired4f AB/ABt and paired4d AB/ABt. Single products are identical (`.work/_shared/S16-59/card-candidate.txt`).
  - UNKNOWN whether this is legal FMA contraction (class B) or reassociation (class A).
  - Not on the ticket yet.
- **Panel.** 16 EP panel differences with no kept payload, and HPCG exactness never compared (`docs/research/whole-card-panel.md` §Output differences; S16-41).
- **Graphite.** S15-57 Graphite output differences on s126 and himeno, under an off-by-default option (`docs/research/s15-57-breadth.md`, about l.170).
- **WRF compile.** The WRF Fortran compile-time and memory problem has no ticket (CURRENT_STATE l.7).

**Past wrong code, all fixed with card proof** (FACT):
- S3-21: pr65369, SLP.
- S11-27: NPB-MG verification failure.
- S12-29: an unaligned `vbroadcastsd`.

**Legal FP differences, not defects** (FACT):
- ludcmp, 2.25e-12 relative to GCC 5.1.1 (see correction 3).
- Hotspot3D -O3: one binary32 ULP from an x87 spill (`docs/research/whole-card-panel.md:101`).
- gramschmidt, heartwall and cfd, analysed as ill-conditioned (`docs/research/s15-126.md`).

**Verification gaps** (FACT):
- The full execute suite last ran natively on 2026-11-17. It finished at 15:18 EST.
- Since then `knc` has taken about 140 commits and 56 merges on `knc` (`git rev-list --since=2026-11-17T15:18-05:00 knc`).
- The card was re-imaged to MPSS 3.8.6 (CURRENT_STATE l.7: "not yet rerun under 3.8.6").
- DejaGnu has never been used.

### 1.11 What stops an ordinary developer compiling an existing KNC application today

1. **FACT:** code that uses `_mm512_*` intrinsics does not compile. `#ifdef __MIC__` code compiles but silently takes the non-MIC path, because only `__KNC__`/`__k1om__` are defined (`i386-knc.cc:1343`). This is the largest gap for existing KNC code.
2. **FACT:** there is no offload model. Only native card executables are supported.
3. **FACT:** ICC-only flags and FP defaults have no equivalent: `-no-prec-div`, `-fimf-*`, `-qopt-assume-safe-padding`. A flag map exists (`docs/gcc-knc-flags.md:92-118`).
4. **UNKNOWN / FACT:** MKL, libiomp5 and ICC objects are untested (UNKNOWN). `real(16)` is unavailable and GCC 5 `.mod` files cannot be reused (FACT).
5. **FACT:** `-static` fails, so the shared runtimes have to ship next to the binary.
6. **FACT:** the user must supply MPSS binutils 2.22 and a card-derived glibc 2.21 sysroot.
7. **Compile time:** the one WRF file needs more than 50 min and 4.4 GB (FACT). That other large Fortran files behave the same way is HYP.

### 1.12 Independent installation and use

**Source** (FACT):
- Both GitHub repositories are public with `m4` tags (CURRENT_STATE l.9). The "Repositories" section at l.549-553 is stale.
- `tools/source_release.py` exports an audited bundle and a squashed diff (S13-04).
- A fresh clone builds on the Windows/Cygwin host (commit `64096cfc`).
- The Linux build is documented but "not yet run on Linux" (`docs/BUILD-LINUX.md:3`).

**Install** (FACT):
- The install path is project-internal: `tools/s7_09_checks.py install`.
- Cygwin installs carry DENY ACL entries that need a manual `icacls /reset`. CURRENT_STATE l.7 records that 162 DENY entries were removed and that the SHA-256 of all 1,126 files was unchanged. It does not give the number of affected files.

**Binary release** (FACT): none exists.
- The owner has not decided on sysroot redistribution.
- ADR-0013 point 11 (`:72-73`) separately requires a lawyer to check the trademark wording and the third-party notices before any public binary release.

**Independent use:**
- knc-boinc is a real external user, but it runs on the project host.
- Usable by someone able to reproduce the host setup (FACT).
- Not yet installable by an ordinary user (FACT).

### 1.13 Missing versus implemented but under-tested

| Missing | Implemented but under-tested |
|---|---|
| Intrinsics header, `zmmintrin.h`, `__MIC__` | GCC, g++, gfortran, libstdc++ and libgomp suites as suites (slices only) |
| Offload | Native execute suite at the current head and on MPSS 3.8.6 |
| `real(16)`, libquadmath, sanitizers | Coarrays |
| `-static` | ICC, MKL and libiomp5 interop |
| 64-byte vectors in aggregates passed by value | Linux-host build |
| Narrow-integer vectorization at -O2, compress/expand, load folding, `kortest`, gather prefetch | General MPI (only WRF with PhiWeather's MPICH) |
| ICC-style approximate div/sqrt (S15-53 ready, not built) | LTO, PSTL backend, autopar (all off by default) |
| Binary packaging (M7) | Scalar-FP differential testing (the random tests were integer-only) |

---

## 2. Original versus current objectives

### 2.1 The original definition of success

**Kickoff plan, 2026-11-01** (FACT, `git show 12f7b330:docs/PROJECT_PLAN.md`):
- Mission: a reproducible cross-toolchain that turns ordinary C, C++ and Fortran into native, correct and profitable KNC programs.
- Three outcomes reported separately: coverage, kernel efficiency, application results.
- Five gates. Gate E: if the application gain fails, "stop at a compiler-plus-library release".

**Commit `ab895dd3`, the same day** (FACT):
- Made the project general-purpose.
- M4 became "median whole-program speedup ≥1.25x over GCC 5.1.1, nothing more than 5% slower without a known cause".
- M4's fallback became "release with documented limits rather than chase M5".

**Forecast versus result** (FACT): the plan forecast 7–11 months to M4 (`PROJECT_PLAN.md` §7). M4 was accepted on day 16.

### 2.2 What has been achieved

All FACT (`work/milestones.json` and the tickets named):

| Item | Result |
|---|---|
| M1 | Execute suite 1,681/1,681, 0 ICE |
| M2 | IMCI kernels reach an L2 gain fraction of 0.73–0.82 (95% lower bound 0.733) |
| M3 | All runtimes run on the card |
| M4 | Median 2.194x over GCC 5.1.1, lower bound 2.162x, 17 programs |
| Differential testing | 2,400 runs, integer only, with the caveats in §1.2 |
| External user | knc-boinc |
| Source | Public repositories |

### 2.3 New requirements that appeared later

All FACT:
- **ADR-0015:** a frozen scorer.
- **Owner rule:** "never slower than GCC 5.1.1" (ADR-0016 rule 4).
- **ADR-0016 (M5):** at least 25 units across 6 code styles, a 1.25x lower bound, every unit above 1.00x, and a Linux build.
- **ADR-0017:** a whole-card business headline. The compiler's own choice may lose at most 5%.
- **An LLM edition:** ADR-0018, S17, and the 150 GB/s moonshot in S17-11.
- **ADR-0019:** the S16 ICC-technique programme, with its 14-point acceptance rule and the frozen baseline.

**The release slot moved three times** (FACT): four planned slots, so three moves.

| Date | Release slot |
|---|---|
| 2026-11-01 | S15+ |
| 2026-11-12 | S16 |
| 2026-11-15 | S16–17 |
| 2026-11-27 | M7/S19 |

HYP: each move put new optimization scope ahead of the release. No source records the reason for each move.

### 2.4 Essential for a first release versus long-term research

**Essential** (HYP, my reading):
- a frozen release definition;
- a current native correctness run;
- a Linux-host build;
- packaging that leaves out the sysroot, plus a binutils story;
- an updated README, known limits and release notes;
- the owner's sysroot decision and the ADR-0013 point 11 legal check.

None of this is optimization work. **None of it is ticketed** (FACT: no ticket matches package, release or known limits).

**Long-term research** (FACT that it is scoped this way): S16's ICC techniques and ideas I02–I112, the S17 LLM bandwidth gates, and the 264–299 GB/s bandwidth work.

### 2.5 Is there a finite release acceptance criterion?

**FACT: no.**
- M7's whole definition is "Owner 2026-11-27: the release moves from M6 to M7", with no tickets.
- `docs/PLAN-M5-M6.md` proposed a release pass rule, but it was never frozen.
- M6 has no exit rule. The draft S16-40 checkpoint has no count of mechanisms and no date.
- M5 has a frozen rule but has never been scored, and there is no scoring ticket.

### 2.6 Is optimization research delaying a usable compiler?

**HYP, but well supported: yes, structurally.**
- The release has moved three times.
- There are 0 release tickets against 107 open S16/S17 tickets (FACT).
- M7 sits behind two open-ended sprints (FACT).
- Meanwhile a pre-S16 build is already in production use (FACT).

Nothing in the repo records anyone weighing release against research explicitly (FACT). The delay comes from how the plan is structured, not from a recorded decision.

---

## 3. Actual performance

**No extrapolation.** The five result sets below differ in method, so do not pool them.

### 3.1 Against GCC 5.1.1

| Set | Method | Headline | Workload class | Source |
|---|---|---|---|---|
| M4 (2026-11-16) | Serial -O2 vs -O2; 17 programs; six AB/BA pairs | **Median 2.194x**, lower bound 2.162x | Mostly kernels; 3 applications | FACT: `docs/research/m4-result.md` |
| S15-57 breadth | 315 held-out serial pairs, 6 suites, -O2 | **Median 1.351x**, geomean 2.259x; 1.115x without TSVC-2; **1.088x with one vote per suite** | Mostly microbenchmarks (TSVC is 150 of 315) and kernels | FACT: `docs/research/s15-57-breadth.md`. CURRENT_STATE cites 1.364x over 312 and 1.075x per suite, a counting difference. |
| S15-62 hard cases | 19 units | 16 of 19 faster. dlsoda-vdp takes **1.334–1.336x the donor's time** (`s15-62-hard-cases.md` vs CURRENT_STATE "2026-11-20 late morning"). Median about 1.054x (derived). | Libraries and small applications | FACT: `docs/research/s15-62-hard-cases.md` |
| S15-63 whole programs | 6 programs | **-O2 0.993x**, -O3 1.055x, -mphinix 1.059x | Complete applications | FACT: `docs/research/s15-63-whole-programs.md` |
| S15-90 whole-card panel, original head capture | 44 cases × 2 inputs, **one launch per arm**. Best exact whole-card GCC-KNC mode vs one-worker GCC 5.1.1, faster of `-O2`/`-O3`. | Large inputs: median 1.201x, geomean 2.186x (29/44 verified). Small: median 0.996x, geomean 1.220x (33/44). | Kernels, mini-apps, 6 applications | FACT: `.work/_shared/S15-90/head-results.md`. See [panel report](whole-card-panel.md#head-matrix-results) for the S16-41 rejudging. |

**Equal -O level, one worker each** (FACT, S15-90 head matrix):

| Comparison | Small inputs | Large inputs |
|---|---|---|
| Matched -O2 | 0.960x | 1.026x |
| Matched -O3 | 0.971x | 1.013x |

ADR-0019 quotes 0.970x and 1.015x. Those are the first-matrix values.

**Complete applications at one worker** (FACT): GCC-KNC runs between 0.73x and 1.53x of GCC 5.1.1, with program medians of about 0.99–1.06x. The large factors appear only on vector loops, and on OpenMP programs running on the whole card against a one-worker donor.

**Measurement noise:**
- FACT: card state moves absolute times by about 7% between jobs (`docs/research/s15-74-switch-index.md`).
- HYP: a single S15-90 ratio within about ±5% is therefore not resolvable.

### 3.2 Against the frozen baseline (S16; one worker, 5–6 runs per arm)

| Ticket | Result | Class | Status |
|---|---|---|---|
| S15-54 alignment peel | Against s16base: L1-add −21.6% (model predicted −22.1%), PB-jacobi-2d −4.2% (LEAD-ANSWER-6). GEMM and STREAM about 0, measured against peel-off ("one") and the `-6` arm, **not against frozen** (LEAD-ANSWER-5). Breadth, peel on vs off, medians of 6, all exact: PB-ludcmp **+2.28% slower**, PB-lu +1.45%, PB-cholesky +0.01%. | Microbenchmark, kernels | Not merged. Breadth 3 of 11 jobs back; job 4 (floyd-warshall) running, first pair 213.87 vs 213.86 s at 01:34. |
| S16-42 dead x87 stores | Q1 −1.0% vs frozen. **GCC 5.1.1 is still faster on Q1** (see below). | Application | Merged |
| S16-43 integer costs | Probe 1.4–1.9x; corpus 0; SQLite 2.7% slower | Probe, application | Merged off by default |
| S16-44 x87 issue model | Cholesky −1.3%, spectral-norm −0.7%, others about 0 | Kernels | Merged |
| S16-56 masked short loops | Frozen already best on constant trip counts. Runtime-count conv-7 loses 1.35x (108.6 vs 80.2 ns). The final job stopped at 01:17 because frozen Jacobi output differs from the donor reference; no timings. | Microbenchmark | Candidate built; final card job blocked |
| S16-59 2D small-matrix SLP | Candidate `on` vs `off`, medians of 5: single4f 4.18x, paired4f 7.42x, single4d 3.14x, paired4d 6.07x. 3x3, 8x8 and rect 0.995–1.009x. BEM `algebra_short` about 0.4% faster. **Changes outputs on fractional data** (see below). | Microbenchmark | Card done 01:17–01:18; not on ticket |

**S15-54 breadth caveat** (FACT): both PB-ludcmp arms are bimodal. Off ranges 164.8–175.4 s and on 164.9–177.5 s, so the +2.28% is not an established regression. It is still an ADR-0019 item 4.8 ">2% with cause" item. PB-lu is bimodal in the same way.

**S16-42: GCC 5.1.1 is faster on Q1 after the fix** (FACT, `.work/_shared/S16-42/card/Q1-s16base-r1..5.out`):
- Wall time: donor 0.1636–0.1649 s against green 0.1721–0.1732 s, so the donor takes about 5% less time.
- Hot kernel `Q1-hit-recursion`: about 0.018 s against 0.027 s.
- The donor's output differs: 8,910 pixel components, max abs 1.25e-14.

**S16-59 output change** (FACT, `.work/_shared/S16-59/card-candidate.txt`):
- On fractional inputs, `on` differs from `off` and from frozen in 6–8 of 16 values on paired4f AB/ABt and paired4d AB/ABt.
- Single products are identical. The "exact pass" checks use non-fractional data.
- Frozen itself already differs from the donor on single4f and single8f fractional outputs.
- Whether the change is FMA contraction or reassociation is UNKNOWN. This is a live ADR-0019 4.2 / ADR-0003 question.
- On frozen against GCC 5.1.1 (FACT): frozen is already about 2.1x faster on single4f (198 vs 425 ns), and the two are equal on paired4f (783 vs 784 ns).

**Sources** (FACT):
- `.work/S15-54/LEAD-ANSWER-5.md`, `.work/S15-54/LEAD-ANSWER-6.md`, `.work/_shared/S15-54/breadth/polybench-{1,2,3,4}.txt` (medians computed tonight);
- `work/tickets/S16-42..44.md`, `.work/_shared/S16-44/card/frozen.log`;
- `work/tickets/S16-56.md:38`, `.work/_shared/S16-56/final.out`, `.work/_shared/S16-56/final.sh`;
- `.work/_shared/S16-59/card-probe.json`, `card-candidate.txt`, `card-bem.txt`.

**Net S16 gain on any complete application** (FACT): about 1%, on Q1. After that gain Q1 still trails GCC 5.1.1 by about 5%. No S16 change has run through the panel, so the panel effect is UNKNOWN.

Early S16 A/Bs used the `-6` prefix as the "before" arm, which confounded them. The "Cholesky 2.8x" figure belongs to S15-117 (FACT, CURRENT_STATE).

### 3.3 Single context, several contexts per core, whole card

**Single context** (FACT):
- Every serial set above is single-worker.
- The default `--param knc-threads-per-core=4` means one-worker code is tuned as if four contexts share the core.
- One context issues at most every other cycle (`docs/research/knc-characterization.md`).

**Several contexts per core:**
- S15-57 OpenMP at 240 threads requested: median 1.114x, n=20 (FACT).
- llama.cpp PR 6440 at 240 threads: +3.9% prefill and +4.2% decode, fixed run order (FACT).
  - The prefill ranges do not overlap: all three GCC-KNC samples beat the donor's best.
  - The decode ranges overlap (`.work/_shared/llm-codex/REPORT.md:130`).
- No serial comparison at exactly 2 or 4 contexts per core exists (UNKNOWN).

**Whole card** (FACT, derived from `head-results.md` by the fact-check pass):
- A 60-thread arm (fixed60 or phinix_par60) is the fastest GCC-KNC arm in 24 of 43 large cases over all arms, and in 19 of 42 over exact arms only.
- It wins 14 of 29 verified large headlines.
- The draft's "22 of 34" did not reproduce.
- The default `-mphinix` choice loses more than 5% to one worker on 23 of 28 small cases, which breaks ADR-0017 rule 4.

### 3.4 Results by code style (H, S, N, C, G, B)

**No official per-style report exists** (FACT; `tools/scoreboard.py` has never been run on results). The table below is derived from the S15-90 head matrix, matched -O2, medians (FACT, derived):

| Style | Small inputs | Large inputs | n |
|---|---|---|---|
| H (tuned HPC libraries) | 1.847 | 1.066 | 2 / 3 |
| S (domain science) | 1.055 | 1.701 | 6 / 4 |
| B (branch- and call-heavy) | 0.973 | 1.088 | 1 |
| C (abstraction-heavy C++) | 1.109 | 1.652 | 1 |
| G (generated code) | 0.858 | 0.986 | 1 |
| N (educational) | none; Q3 and Q5 are sealed | none | 0 |

- Several cells have n=1, so they are not statistically meaningful.
- M4 by style: S 2.225x (n=12), H 1.93x (n=2), B 1.05x (n=3).
- Neither M4 nor the panel has N or G coverage worth the name.

### 3.5 Distribution, largest wins and largest regressions

**Headline distribution** (FACT, derived from `head-results.md`):

| Input | <0.95 | 0.95–0.98 | 0.98–1.02 | 1.02–1.10 | 1.10–2 | >2 |
|---|---|---|---|---|---|---|
| Small | 11 | 4 | 6 | 1 | 8 | 3 |
| Large | 3 | 2 | 6 | 3 | 5 | 10 |

**Largest verified whole-card GCC-KNC results against one-worker GCC 5.1.1** (FACT):
- The three largest are source OpenMP programs: Rodinia LUD 119.39x, NPB-IS 36.08x, Heartwall 29.26x.
- LUD measures the full `-v` invocation, 7.308 s at 60 workers against 872.524 s at one worker with GCC 5.1.1 `-O3`. The matched S16-66 control attributes 99.98% of its autopar saving to time outside factorization. The dump points to the cubic verifier as the dominant source, with matrix setup also outlined. Source OpenMP separately reduces factorization time. [Claims audit](autopar-claims-audit.md)
- The largest pragma-free wins are PB-heat-3d 2.96x, PB-gemm 2.67x and Q2 2.37x.

**Largest regressions, by input size** (FACT):

| Input | Regressions |
|---|---|
| Large | BOTS floorplan 0.601x, fib 0.848x, nqueens 0.907x |
| Small | floorplan 0.733x; sparselu, fib and Rodinia nw at 0.785–0.797x |
| Pragma-free | Q4 0.944x, Q6 0.981x |

Also, Q1 against GCC 5.1.1 at one worker is about 0.95x even after S16-42 (§3.2).

**Elsewhere** (FACT): S15-57's worst rows are LLVM perlin 0.630x and floorplan 0.575x. S15-63's worst are fannkuch 0.732x and tramp3d -O2 0.738x.

### 3.6 Attribution of the gains

**No scored program has a full per-mechanism ablation** (FACT).

| Source of gain | Evidence | Label |
|---|---|---|
| Autovectorization | The donor has no IMCI vectorizer. M4 attributes 1.6–3.8x on regular numerical code and 5–15% on integer and branchy code. TSVC-2 median 2.875x. Vectorization also loses on dlsoda-vdp, where `-fno-tree-vectorize` recovers 77% of the gap. The vector share of M4's 2.19x was never isolated. | FACT; HYP that it is the main share |
| Loop-nest and memory transforms | S15-117 column walk: cholesky 2.78x, ludcmp 1.76x, byte-identical. Caveat: PolyBench data at N=512 is exactly representable, so any order gives the same bytes; that is a weak oracle. S15-54 as in §3.2. S8-03 two-level prefetch: L2-sized streams 11–21%. The share of prefetch in any scored program is UNKNOWN (no on/off ablation). | FACT; UNKNOWN as stated |
| Instruction selection | S15-74 clox switch index: 0.6–5.7% against the donor, and 2.6–13.6% against the param-0 control (`s15-74-switch-index.md:29-38`). S16-42 1%. | FACT |
| bzip2 mask pricing | The "about 75% of its M4 loss" is `m4-result.md`'s attribution of the gap to its cause. The recovery was never measured; S14-16's approve note defers it to the M5 gate. | HYP |
| Scheduling | S16-44 0–1.3%. S15-26 (SMS, selective, pressure): no-go. | FACT; small where measured |
| Branch optimization | S14-06: no setting changes a hot loop. The bound is about 1.4% of zlib. | FACT; bound is HYP |
| Newer GCC infrastructure | Gains: inlining (tramp3d -O3 1.484x). Losses: lower -O2 inline limits (tramp3d 0.738x), memcpy loop distribution (fannkuch). The split between the GCC 16 middle end and the KNC back end is UNKNOWN. | FACT; UNKNOWN as stated |
| Whole-card parallelism | The large-input headline wins come from libgomp or `-ftree-parallelize-loops` against a one-worker donor. Autopar of pragma-free code clearly wins only on Q2 large. | FACT |

---

## 4. Cost of the identical-result policy

### 4.1 What the rules actually say

**ADR-0003 point 6 is the lasting results policy** (FACT, `:38`, owner decision 2026-11-19):
- Anything that changes results beyond IEEE-valid rounding of the source types stays behind explicit flags. The named examples are fast-math and its parts, approximate div/sqrt (S15-53), and thread-density hints whose outputs differ (S15-46).
- GCC's default `-ffp-contract` (fast) is kept.
- Vector code computes in the source precision while scalar x87 keeps excess precision, so the last bits may differ. Both are called IEEE-valid.
- Users who need bit-identical results use `-ffp-contract=off`, as knc-boinc does.
- x87 output is "not a general oracle for vector FP" (ADR-0003 pt 2; `docs/DEVELOPMENT_CYCLE.md:119-135`).

**ADR-0019 item 4.2** says "exact outputs before timing" and names no reference (FACT). In practice the reference has been:
- byte equality between on and off arms (S15-54 `driver.sh:59-66`);
- or **GCC 5.1.1 -O3 output** (S16-42/43/44 tickets; S16-44 driver, `S16-44.md:36`; S16-56 `final.sh:50-59`).

A GCC 5.1.1 mismatch has been diagnosed rather than blocking a merge. It has stopped two timing jobs, S15-54 Jacobi and S16-56 final (FACT).

**ADR-0017, the panel** (FACT, `docs/adr/0017-whole-card-metric.md`):
- Requires byte equality with GCC-KNC's own one-worker output, or the program's own verification (:28-29, :49-51).
- Amendment 1a (:62) makes the headline denominator "GCC 5.1.1's faster exact setting" of -O2 and -O3. A headline therefore needs an exact donor run.
- The S15-90 runner excludes rows where the donor differs (`whole-card-panel.md:16`).

**ADR-0015 (M4)** used tolerances against independent references, not bytes (FACT, `:242-258`).

### 4.2 Classification of each restriction

Classes:
- A: language correctness.
- B: a selected numerical compiler option.
- C (self-equivalence): bitwise equality of the same compiler with and without a transformation.
- C (donor): bitwise equality with GCC 5.1.1.
- D: an application-specific numerical expectation.

| # | Restriction | Class | Evidence | Measured cost |
|---|---|---|---|---|
| 1 | In-order FP reductions; vector and autopar sums need `-fassociative-math` | A | S5-07, S9-19, S15-83, S16-48 | Upper bound only: the first refusal class for **autopar at N=60 (whole card)** covers 11.5% of corpus run time (`docs/research/s15-83-serial-shape.md:18-24`). That is not a serial or vectorization cost. No card A/B of `-fassociative-math` alone exists (UNKNOWN). |
| 2 | No implicit `-ffast-math`, including inside autotune | A (reassociation, NaN/Inf, FTZ); B (errno) | ADR-0003 pt 2/5/6 | S15-77, 22 valid programs: geomean **1.026 (-O3)**, median 1.005. Wins: NPB-EP 1.36x, atax 1.18x, tramp3d 1.12x. Breaks 3 of 25 programs (FACT). With 3 launches per arm, 1.026 sits inside the 7–10% run-to-run noise S15-77 itself cites (`docs/research/s15-77-fast-math.md`). |
| 3 | Correctly rounded vector div and sqrt by default; no reciprocal-estimate path even under fast-math yet | A by default; B for the missing opt-in | ADR-0003 pt 4-6; S15-53 ready, not built | About 0 on the S15-77 corpus. "None of the gains comes from a vector divide or square root" (`s15-77-fast-math.md:20`; FACT). The published Coulomb 527→764 GFLOP/s is HYP. |
| 4 | No FTZ/DAZ by default | A (flushing is non-conforming under IEEE/Annex F) | `docs/research/s15-51-icc-inference.md:113` | UNKNOWN |
| 5 | errno kept, so loop math calls do not use libknc_vmath without `-fno-math-errno` | B | `s15-51-icc-inference.md:108,116` | Applies only to plain -O2/-O3: `-mphinix` already adds `-fno-math-errno` (`docs/USING.md:23,179`). Otherwise part of row 2. |
| 6 | Vector math held to about 1 ULP; no `vexp223ps`/`vrsqrt23ps` variant | B | ADR-0011, ADR-0014 | UNKNOWN |
| 7 | Loop-nest transforms must keep each output's x87 rounding points and the 80-bit carry; vectorized row LU excluded | C (self-equivalence). Under the ADR-0003 pt 6 excess-precision rule, the rounding points are already the implementation's choice. | S15-117 l.3/19/21; `docs/research/s15-92-loop-nests.md:33-45` | **HYP.** S15-92 hand prototypes, not a compiler pass: ludcmp exact 2.287 s vs result-changing 1.309 s (1.75x); cholesky 2.064 vs 1.342 s (1.54x) (`s15-92-loop-nests.md:161-167,186`). The "naive" arm was byte-equal on the card's data, so this is not a measured cost of a rejected transformation. The gap between merged S15-117 (1.76x) and the exact S15-92 xt prototype (7.73x) is the unbuilt **exact** part B (S15-125, draft), not a cost of exactness. |
| 8 | Panel rows count only if byte-equal to GCC-KNC one-worker output; the headline also needs an exact donor setting | C (self-equivalence) by ADR-0017; C (donor) by amendment 1a and runner practice | ADR-0017 :28-29, :49-51, :62; `whole-card-panel.md:16,97,101` | Costs coverage, not speed: 18 of 27 missing first-matrix headlines involve a donor difference. Hotspot3D was excluded for one binary32 ULP. |
| 9 | Thread-density hint applied only if output is bit-identical, otherwise behind a separate flag | B (already a flag-gated option) | ADR-0003 pt 6; S15-46 | UNKNOWN |
| 10 | Parallel output must equal serial output | A where it means no reassociation; C (self-equivalence) where it means keeping x87 carries | S15-83, S15-88, S15-91, S15-84, S15-96 (refused the x87 fork rounding) | UNKNOWN |
| 11 | ADR-0019 per-ticket exactness check | C (self-equivalence) for on/off; C (donor) where the GCC 5.1.1 output is the reference | §4.1 | So far: diagnosis time and two stopped timing jobs (S15-54 Jacobi precheck, S16-56 final). No optimization has been rejected. |
| 12 | FMA contraction **not** restricted (`fast` kept; S15-16 fixed LTO ignoring `off`) | B, honoured | ADR-0003 pt 3/6 | `-ffp-contract=off` had no time effect on ludcmp/cholesky (one rep) |
| 13 | Excess precision **not** restricted (x87 keeps excess precision) | B | ADR-0003 pt 6 | Cost of `=standard`: UNKNOWN (not timed) |
| 14 | Scalar FP stays x87; lane-0 IMCI excluded | B/C (ADR-0003 pt 1 was "through M3" for donor compatibility) | ADR-0003:7-10; S14-44 | Model only: 1.09–1.21x, relabelled "not built, not measured" (HYP) |
| 15 | MilkyWay likelihood bit-identical to the x86-64 build | D | ADR-0016:27 (the rule); ADR-0003 pt 6, `:38` (knc-boinc uses `-ffp-contract=off`) | None measured |
| 16 | M4, NPB and HPCG tolerance oracles; S15-126 allowances; ADR-0018 per-op tolerances | D | as cited | None |
| 17 | Fast-math default rejected partly because it broke the clox NaN test, Q2 special values and MilkyWay | A + D | S15-77 l.40 | As in row 2 |

### 4.3 How many optimizations were rejected, disabled or restricted

**Not done on purpose for policy reasons** (FACT):
- 7 of 62 ICC behaviours are not done by policy (`s15-51-icc-inference.md:25-38`).
- Rows 1–3 and 5–6 are default-off rather than rejected. Users can opt in, except for the reciprocal-estimate path, which is not built.

**Restricted for bitwise reasons although legal under standard GCC FP semantics** (FACT; class C):
- Row 7: vectorized row LU and loop-nest transforms that move x87 rounding points.
- Row 10 (x87-carry part): S15-96's fork rounding.
- Rows 8 and 11: measurement exclusions and stopped timing jobs.

Row 14 is arguably C as well. Row 9 is already an opt-in flag (class B), not a class-C rule.

**Restrictions that genuinely follow from language or option requirements** (FACT): rows 1, 2 (reassociation, NaN/Inf, FTZ), 3 by default, 4, and 10 (reassociation part).

### 4.4 Is there evidence of a large performance cost?

**Class A/B semantics, corpus-wide: no.** Fast-math as a whole gives a geomean of 1.026, within noise at 3 launches per arm (FACT, S15-77). It does not touch div/sqrt.

**Class C self-equivalence, corpus-wide: UNKNOWN.** S15-77 did not measure it. These rules could be relaxed without fast-math, and no ablation exists.

**On specific kernels: suggestive, not established** (HYP):
- S15-92's hand prototypes show 1.75x (ludcmp) and 1.54x (cholesky) between exact and result-changing forms.
- But the result-changing ludcmp form was byte-equal on the card's data.

I do not assume that removing equivalence gives large gains, and the evidence does not show it either way.

### 4.5 Is ADR-0019 a permanent contract?

**ADR-0019 itself: no. It is an S16 experimental procedure.**
- FACT: its title and scope are S16, and it applies to "every ticket under this ADR". It does not mention ADR-0003.
- FACT: the lasting policy is ADR-0003 point 6.
  - It was renewed by the owner on 2026-11-19, after M3, although the header still reads "Accepted for M1–M3; revisit at Milestone M2".
  - ADR-0018 point 3 (`:28`) restates it: "The compiler stays exact: no change to the language's FP semantics by default (unchanged rule)".
  - AGENTS.md:131 adds the narrower rule "No implicit fast-math or precision change".

**Bitwise self-equivalence goes well beyond ADR-0019** (FACT):
- ADR-0017 (the permanent business metric) requires byte equality with the one-worker output.
- S15-117 required outputs "byte-identical to the unmodified program".
- S15-96 refused the x87 fork rounding.
- The owner's goal of 2026-11-21 is "exact results" (CURRENT_STATE l.157).

So byte-level self-equivalence is project-wide practice, not only an S16 experiment. Whether ADR-0019's per-ticket exactness check carries past S16 is UNKNOWN; nothing says so.

---

## 5. Optimization maturity per mechanism

The grades are my judgement (HYP); the evidence in each row is labelled. Scale:
- M0: absent.
- M1: inherited.
- M2: partial or experimental.
- M3: KNC-specific, effectiveness not shown on programs.
- M4: shown on representative workloads.
- M5: near a justified bound.

| Mechanism | Inherited | KNC-adapted | Demonstrated (FACT unless marked) | Grade |
|---|---|---|---|---|
| Latency and resource model | GCC DFA, `processor_costs` | `knc.md` 3-unit automaton; cost table tagged measured or estimated, many entries still estimates | S6-06 +4–7%/−10%; S14-03 no gain, not merged; S16-44 0–1.3%; S16-43 microbenchmark 1.4–1.9x but corpus 0 | **M3** |
| U/V pairing | – | Conservative: vectors U-only, x87 solo; V-eligible stores and masks not modelled | S12-31 compare/branch pairing: HPCG +8.8%, zlib −2–3% | **M3** (M4 for compare/branch) |
| Register-pressure-aware scheduling | sched1, `-fsched-pressure` | None; off by default | S9-20: x87 1.21–1.25x *slower*; vector 0.92–1.04 at 1 thread per core; flat at 4. S15-26 HPCG 1.0005. | **M1** |
| Global scheduling | interblock and speculative scheduling | None | S15-26 superblock and selective: no gain | **M1** (measured, closed) |
| Software pipelining (SMS) | `-fmodulo-sched` | Unmerged doloop patch only | Cannot run: no `doloop_end`, vector bodies not single-set. S14-26: five of six M4 hot loops resource-bound (S14-26:48-52). HPCG cap 7.7% (`docs/research/s15-26-schedulers.md:51,92-94`). | **M0 in product** (closure backed by model and measurement) |
| Cross-iteration scheduling | – | None beyond unrolling; S16-01/02/38/61 drafts | S12-27 closed: WRF RecMII 1,116 vs ResMII 412 | **M1** |
| Independent arithmetic chains | reassociation width | Chains from cost table: 1 at density 4, 2 below | S15-75 density 1: ludcmp 0.884, atax 0.960, gemm 0.972. Strict FP keeps one chain. | **M3** |
| Unrolling and register expansion | `-funroll-loops`; variable expansion and rename off | KNC small-loop unroll hook; prefetch unroll cap | S8-15 mat16 0.787, stencil1 0.906; S8-20 fixed a 3–7% loss; S16-48 draft | **M3** |
| Branch elimination and if-conversion | tree and RTL if-conversion | Vector masks for selects and conditional stores; no scalar CMOV | S14-06: no hot loop changes; bound about 1.4% of zlib. Vector uses blend+op, not merge-mask (Fable G2). | **Scalar M1** (bounded low), **vector M2** |
| PGO | full GCC PGO | Works on the card | S9-18 0.79–0.81 on skewed and call kernels; zlib about 0.8%; in no scored arm; excluded by ADR-0019 | **M2** |
| Alias analysis and guarded specialization | GCC versioning | -O2 cheap model with alias and stride versioning (17 to 64 loops); column-walk and parloops overlap guards | S15-117 cholesky 2.78x, ludcmp 1.76x (weak byte oracle, §3.6); S15-25 ipa-pta no gain | **M3** |
| L1/L2 prefetching | `-fprefetch-loop-arrays` | Two-level affine, masked rows, NGO stores, CSR indirect | S8-03 11–21% on L2 streams; S8-13 NGO about 30% beyond L2 (kernels); S12-30 CG +5%, HPCG 0; fired on 0 of 5 lone indirect loops; distances are fixed presets. No program-level on/off ablation. | **Affine M3 (kernel-proven); CSR M3; general indirect M0; distance policy M2** |
| Memory-level parallelism | – | Nothing beyond prefetch and NGO | Outstanding-miss capacity unknown; S16-22 (AMAC) draft | **M0** |
| Data locality and layout | – | 64-byte alignment and padding; opt-in huge-page allocator | S15-14 up to 2.2x, cholesky/ludcmp 7–10%; no AoS-to-SoA | **Alignment M3; structure layout M0** |
| Gather and scatter | – | 8- and 16-lane; cost by lines touched | Histograms and scatter-add no-go (S15-12); strided records no-go (S15-13) | **M3**, limited by hardware |
| Scalar x87 | `-mfpmath=387` | S16-42, S16-44; fldcw and x87-allocation no-gos | S16-42 −1.0% Q1 (donor still about 5% faster on Q1); S16-44 0–1.3%; lane-0 not built; S16-52 draft | **M2** |
| IMCI combining and selection | – | Memory operands and broadcasts on FP ops; `vpmadd231d`; compare-load fold; POPCNT/LZCNT/TZCNT | S8-06 mat16 2.1x, affine 7%; S14-17 byte loop 7.46 → 6.67 ns; no peephole2, no load-fold on compares/`vgmax`/conversions, no `kortest` | **FP arithmetic M3 (kernel-proven); general M2** |
| Spill and reload reduction | LRA | Costs only | S12-08 premise failed; no targeted pass shipped | **M1/M2** |

**What M4 shows** (FACT): M4's 2.19x is the compiler as a whole. The mechanisms with the strongest kernel-level evidence are:
- IMCI vectorization with KNC costs and versioning;
- FP operand folding and broadcasts;
- affine prefetch plus NGO stores;
- the S15-117 column walk.

No per-mechanism share of any program result has been measured.

**Most underdeveloped where headroom is plausible** (HYP):
- general selection and combining (G2);
- narrow-integer vectorization and compress/expand;
- general indirect prefetch and memory-level parallelism;
- the scalar FP call path;
- single-thread density defaults (S16-61);
- PGO in the default flow.

**Deliberately or justifiably low** (FACT): SMS, global scheduling, scalar if-conversion.

---

## 6. Why has the improvement been modest?

"Modest" holds for complete applications and non-loop code (FACT):
- one worker at matched -O3 is 0.971x on small inputs and 1.013x on large;
- S15-63 -O2 is 0.993x;
- Q1 still trails GCC 5.1.1 by about 5%.

It does not hold for vectorizable loop code: M4 2.19x, TSVC 2.875x (FACT).

| Explanation | Evidence for | Evidence against | Verdict |
|---|---|---|---|
| GCC 5.1.1 is near the limit | On scalar, branchy or strict-x87 code: no CMOV; branch work bounded at about 1.4% (S14-06); WRF x87 is RecMII-bound (S12-27); MilkyWay near the x87 divide limit (S14-48) | The donor has no IMCI vectorizer; vector loops gain 2–3x (M4, TSVC) | **Partly true**: for the code that dominates applications, not for loops |
| Single-context hardware constraint | One context issues every other cycle; FP64 ceiling 9.9 GFLOP/s (CURRENT_STATE:29); schedulers gain nothing at 4 contexts (S9-20); the density-4 default costs one-worker builds (S15-75 ludcmp 0.884) | Applies equally to the donor | **True as a cap and as a tuning mismatch.** The single-thread default is still open (S16-61). |
| Inaccurate scheduling model | Many cost entries are estimates; S9-20 missed a prediction; S16-44 fixed a pairing error | Fixing it gave 0–1.3% (S16-44); S14-03's refreshed model gave no gain; schedulers measured about 0 (S15-26) | **Minor** |
| Inefficiently scheduled vector code | Fable: cache-resident loops use 1.5–2.5x the U slots needed (static, HYP); S15-54 L1-add −21.6% | The same change is −4.2% on Jacobi, about 0 on GEMM/STREAM, and 0 to +2.3% on the first breadth units | **Real but local** to L1-resident loops |
| Register-pressure spills | x87 stack depth 8 against about 14 needed (S15-04); sched1 caused reloads (S9-20) | S12-08's spill premise failed; no measured spill-time share | **Weak evidence either way** (UNKNOWN share) |
| Memory latency or bandwidth dominates | Peel gives 0 on STREAM/GEMM; hand kernels reach 186 GB/s of 352 raw; many small panel inputs are millisecond-scale and dominated by startup | Many applications are not bandwidth-bound (clox, SQLite, zlib) | **True for large kernels**, not in general |
| Exact-output policy blocks transformations | S15-92 hand prototypes: 1.75x ludcmp, 1.54x cholesky (HYP, §4.2 row 7); two S16 timing jobs stopped by donor-reference mismatches | Fast-math (A/B rules) corpus geomean 1.026 (S15-77). The class-C corpus cost is UNKNOWN. | **Unmeasured corpus-wide; suggestive on specific kernels** |
| Overlapping bottlenecks (Amdahl) | S16-43 microbenchmark 1.4–1.9x became 0 on the corpus; S15-54 went −21.6%, then −4.2%, then about 0 to +2.3% | – | **Strong** |
| Benchmark coverage does not expose benefits | One launch per panel arm (±5% unresolvable); small inputs dominated by startup; style cells n=1; no N-style units | Microbenchmarks over-expose gains rather than hide them | **Partly**: the panel cannot resolve changes under 5% |
| Passes rarely activate | SQLite 12/1,463 vectorized sites; llama quantization 4.7% vs SSE2 27.4%; S12-30 fired on 0 of 5 lone indirect loops; S16-59 fires only on 4x4; S16-56 frozen already best on constant counts | Vector loops do activate well (TSVC 24.3% vs 18.2%) | **Strong** for application code |
| Low-impact work prioritized | S16 merges so far: −1.0%, 0–1.3%, off-by-default. The S16 list comes from published ICC techniques, not profiled hot spots: PMU unused (G19); S16-53 and S16-39 are drafts. S14-44 was closed on a model. | S15-54 and S15-117 were well chosen | **Partly true** |

**Top three reasons** (HYP, my ranking):
1. **Our transformations rarely activate on the code that dominates complete applications.** That code is scalar, branchy, call-heavy and strict-x87, where GCC 5.1.1 is already close to what the hardware allows under the same semantics.
2. **Overlapping bottlenecks dilute local wins.** These are memory-bound phases, startup, and the single-context issue cap. A 20–90% microbenchmark gain becomes 0–4% on programs.
3. **Work selection and measurement are not profile-driven or sensitive enough.**
   - There are no PMU counters and no measured vector share.
   - The work list is drawn from published ICC techniques.
   - The panel uses one launch per arm, so it cannot see the 1–5% effects that most S16 changes produce.

The exactness policy is not in my top three on the evidence. Its corpus-wide class-C cost is unmeasured (UNKNOWN), so it cannot be ruled out either.

---

## 7. Distance from hardware limits

**Overall: known only loop by loop and statically.** No whole-program measurement exists. In my own words in the single-core inventory §C, there is "no whole-program measurement of the achieved issue rate against the one-bundle-per-2-cycles limit" (FACT).

| Limit | What we know | Label |
|---|---|---|
| Critical-path latency | Measured latencies: vector 4, x87 add/mul 3.02, x87 divide 39.25, spill/reload 12.11. Per-loop RecMII for CG, HPCG and WRF. | FACT: `docs/research/knc-machine.yaml`; S12-27; `docs/research/s15-26-schedulers.md` |
| Issue efficiency | The bound is one bundle per 2 cycles per context. ResMII is the binding term on CG, dgemm, GEMM, Jacobi and heat. The achieved issue rate is unmeasured (no counters). Fable's 1.5–2.5x slot overuse is static. | FACT / UNKNOWN / HYP |
| Vector utilization | Static site counts only (§1.3). Dynamic vector share is unmeasured; S16-39 is a draft. llama.cpp: 0.16–0.78% of PCs on vector instructions. | FACT / UNKNOWN |
| U/V pairing | Rules measured: vector+scalar pairs, vector+vector does not, x87 issues alone (4.04 ticks per pair). Pairing efficiency in real programs is unmeasured. | FACT / UNKNOWN |
| Register pressure | The x87 depth of 8 is a hard limit. Static stack-reference counts exist; no time share. | FACT / UNKNOWN |
| Branch losses | Pattern delta 5.05 ticks per branch at 1 thread. The misprediction penalty is null and miss rates are unmeasured. | FACT / UNKNOWN |
| Cache and memory stalls | Idle latencies: L1 3.03, L2 24.42, memory 356.53 ticks. Loaded latency and the outstanding-miss limit are null, so stall fractions are modelled. | FACT / UNKNOWN |
| Bandwidth, hand kernels | Inline-asm read 186.14 and triad 168.23 GB/s against 352 raw (52.9%). No hardware ceiling isolated. | FACT |
| Bandwidth, compiled | Int8 dot: 84 GMAC/s, about 90% of the read limit (S15-67). Whole-card STREAM GB/s: unmeasured. One-worker STREAM copy about 5.9 GB/s (array size inferred). | FACT / UNKNOWN / HYP |
| SMS initiation interval | MII and critical path known per loop. Achieved II does not apply because SMS does not run. | FACT |
| Remaining headroom | Fable per-region bounds: dot product 1.7–3x in cache, conditional count 2–2.5x, strict x87 sum ≤1.65x, FP call path 2–4x, hash probe ≤8x, binary search ≤1.2x. Not timed. | HYP |

**Model against measurement** (FACT): one close hit, several misses.

| Case | Outcome |
|---|---|
| S15-54 L1-add | Hit: predicted −22.1%, measured −21.6% |
| S15-54 Jacobi | No prediction recorded for comparison |
| knc-twin, 105 held-out rows | Median error 3.1%, worst 17.9%; validated only on narrow x87 sparse-row shapes |
| S9-20 | Miss |
| S15-92 xt build | Above its predicted range (`s15-92-loop-nests.md` "Model against measurement") |
| S15-98 | Lead bound of about 3.1x against a measured no-go |
| S16-43 | The microbenchmark gain did not transfer to programs |

**What guides decisions** (FACT):
- A model-first rule: a lower bound and a prediction are required before coding.
- Card A/B for acceptance.
- Some closures rest on models alone: S14-26, S14-44, S15-04, S15-12, S15-13. S14-44 was reopened as "not built, not measured".
- Some defaults rest on few programs: inline limits were chosen from one C++ program, and more than 20 inherited tune flags were never measured (S16-47 draft).
- Published ICC numbers are treated as HYP (ADR-0019 decision 6).

**Workloads where more compiler work is unlikely to help** (FACT unless marked):
- bandwidth-bound streams beyond L2;
- latency-hiding schedulers on in-order code (S9-20, S15-26);
- strict-FP x87 recurrences such as WRF physics (S12-27);
- x87 divide-bound pointer walks (S14-48);
- histograms, scatter-add and scattered gathers (S15-12, S15-13);
- single dependent pointer chases (HYP);
- scalar branch removal (S14-06);
- CSR sparse code at the resource bound (HPCG cap 7.7%, S15-26);
- NPB-EP and NPB-IS scalar conversions (S12-06).

---

## 8. ICC replacement levels

**No ICC measurement exists** (FACT):
- `docs/research/s15-51-icc-inference.md:3`: "We have no KNC-capable ICC to run".
- ADR-0019's "Why" section: ICC binaries are not available.

Every ICC figure in the repo is a published number, and therefore HYP (ADR-0019 decision 6). The S15-51 comparison is static: ICC behaviour inferred from the guides, set against our emitted code (FACT).

**Comparability problems with the published numbers** (from `docs/research/icc-knc-inventory.md`; I did not recheck each condition):
- ICC releases 13 to 15;
- pre-production 1.0–1.1 GHz parts, against our 7120 at a fixed 1.238 GHz;
- 2–4 threads per core, against our one worker;
- baselines of "no vectorization" or "no hints", not GCC 5.1.1;
- hand-inserted hints in several papers;
- ICC's default `fp-model fast=1`.

| Level | State | Label |
|---|---|---|
| **L1** Modern GCC producing reliable native KNC executables | **Achieved at the 2026-11-17 head; evidence now stale.** M1–M4; 1,803/1,803 execute (11-17); 2,400 integer differential runs (11-20); WRF and llama.cpp running. Not re-verified since: about 140 commits and 56 merges on `knc`, the card re-image, and an S16-59 candidate output question. | FACT |
| **L2** Source-level replacement for icc/icpc/ifort on documented apps | **Incomplete.** The documented app set (M4, M5) is measured against GCC 5.1.1, not ICC builds. A flag map exists. There is no `icc` driver alias and no ICC loop-pragma spellings (E7-11 backlog); `!DIR$` handling is UNKNOWN. WRF builds but runs 1.21x slower per step than PhiWeather's production build, which is GCC 5.1.1 plus hand IMCI, not ICC (S14-30). | FACT / UNKNOWN |
| **L3** Broad performance competitiveness with the Intel MIC compiler | **UNKNOWN.** No ICC timing exists. The twin-estimated gaps G1–G4 suggest ICC is ahead on fast-math div/sqrt, 4x4 matrix products, peeling and stencils (HYP). | UNKNOWN / HYP |
| **L4** Intel intrinsics, directives, libraries, offload | **Missing**: no intrinsics header, no `__MIC__`, no offload, no MKL, no SVML; ICC FP defaults are not the default. OpenMP and `omp simd` are present. | FACT |
| **L5** Exceeding ICC | **UNKNOWN.** The only statically observed edge is one loop ICC declined to vectorize (I02), untimed. | FACT for I02; UNKNOWN overall |

**Achievable** (HYP):
- L1 now, once the native suite is refreshed.
- L2 for documented, intrinsics-free applications.
- L4 in part, through the intrinsics work under ADR-0013.
- L3 and L5 cannot be judged.

**How to evaluate competitiveness without overstating it** (HYP):
- Run a licensed KNC ICC on our card with the same source and the same thread placement.
- Match the FP models: ICC `-fp-model precise` against our default, and ICC's default against our `-ffast-math`.
- Use ADR-0015-style AB/BA pairs.
- Without ICC, state results only against GCC 5.1.1 and against published shapes we reproduced, never as multiplied speedups (ADR-0019 item 4.13).
- The parked BACKLOG item already says this needs an existing licence.

---

## 9. Testing and correctness confidence

### 9.1 How comprehensive the regression suite is

**Tests in the repo** (FACT; `tools/check.py:404-470`, `.work/_state/logs/check_gcc16_t1-20261127-004155.log`):

| Tier | Content | Notes |
|---|---|---|
| T0 | 58 regression tests plus 5 tool files | 13.4–15.3 min; mostly harness and tools |
| T1 | 446 checks | Code-generation scans, `as` 2.22, knc_lint |
| T2 | Link and ABI checks | Includes a cross-link with the donor |
| Acceptance | 9 card fixtures | – |

**Upstream suites** (FACT):
- Run through project harnesses, never DejaGnu, and without a `.sum` ratchet. `DEVELOPMENT_CYCLE.md` §5 describes one; none is implemented.
- gcc.dg/vect run programs: 777/777 natively on 2026-11-06.
- No gfortran.dg, g++.dg or libstdc++ pass rate exists.

### 9.2 Independent references versus baseline equivalence

**Independent oracles** (FACT):
- `s4_masks`: 1,589,070 checks with guard pages.
- `s5_ops`: 779,984 checks, with a negative control that must fail.
- Exhaustive FP32 sqrt over all 2^32 inputs.
- Vector division in all four rounding modes.
- Donor ABI cross-links.
- Host x86-64 -O0 as the oracle for the 2,400 random programs (integer only; 254 real Csmith comparisons; 1 timeout).

**Baseline equivalence, not oracles** (FACT):
- the S16 A/B "exact" checks, against on/off or GCC 5.1.1;
- the panel's byte check.
- PolyBench data at N=512 is exactly representable, so byte equality there is a weak oracle for reordering (`s15-92-loop-nests.md` Results).
- The S16-59 "exact pass" also used non-fractional data, and fractional data exposed differences.

HYP: equality with the frozen baseline cannot catch a defect that was already in s16base.

### 9.3 Untested behaviour

All FACT:
- The current head has had no native execute or vect run.
- There is no scalar-FP differential testing; the random-program runs were integer-only.
- The libknc_vmath rounding-mode and flags contract is still a draft (S12-20).
- Default-off flags are tested only on their own tickets.
- `-Os` and LTO breadth are thin.
- HPCG exactness on the panels is unverified.

### 9.4 FP edge cases

**Covered** (file counts not rechecked in this pass):
- NaN, Inf, signed zero and subnormals (16, 13 and 20 files);
- rounding modes in 5 files;
- exception flags in 5 files;
- FTZ/DAZ and erratum CD28 (S12-23).

**Gap** (HYP, supported by S16-59):
- There is no sweep across `-fexcess-precision` modes, rounding modes or fractional inputs over vectorized output.
- Excess-precision and contraction effects are found only when an A/B happens to use data that exposes them.

### 9.5 Concurrency and memory ordering

**Covered** (FACT): atomics code generation, the card counter, the streaming-store publish test with a control, the libgomp slice, and barrier stress.

**Missing** (FACT): litmus tests (store buffering, message passing, IRIW) and any race detector. Past concurrency bugs were found by review, not by tests: S15-89, S15-86, S15-96.

### 9.6 Measurement uncertainty under the "2% rule"

**What ADR-0019 requires** (FACT):
- At least 5 runs, with median and spread. No interval.
- ADR-0010 point 7 requires bootstrap intervals and reversed-order checks for effects under 2%. ADR-0019 does not say whether that still applies.

**What the S16 runs actually look like** (FACT):
- **S15-54 L1-add** (`.work/_shared/S15-54/L1-add/plan`, `card.txt`):
  - One card job, with prechecks, then 6 rounds of separate process launches per arm.
  - "one" and "peel" swap first and second place every round; "before" always runs third.
  - The ranges are far apart: peel 0.1856–0.1897 s against before 0.2368–0.2373 s.
  - First-round warm-up is about 1.7% on "one" (0.2412 vs about 0.2372) and about 2.1% on "peel" (0.1897 vs about 0.1858).
  - The real limitation is that it is a microbenchmark, not noise.
- **S16-42 Q1:** 5 launches with the arm order fixed. The ranges are separated by only 0.23%.
- **S15-54 breadth:** PB-ludcmp and PB-lu arms are bimodal, with about 6% spread within one arm. That is larger than the effects being judged.
- **Page placement:** it moved L2-sized kernels 18–21% between launches (ADR-0010:58-66).

HYP: with 5 vs 5 runs and fully separated ranges, the chance of separation by noise alone is about 0.8%, but order and code-layout effects remain uncontrolled. Effects under 2% from S16 are plausible, not established to ADR-0010's standard.

### 9.7 Negative interaction testing

- FACT: there is no combination matrix. Interactions are covered only implicitly, because each A/B runs on a build that already contains the earlier merges.
- FACT: ADR-0019 4.10 says panel rows "must not regress", but no panel rerun is recorded for S16-42/43/44.

### 9.8 Held-out workloads

**The set:**
- M4's held-out units (PB-adi, PB-durbin, bzip2) were unsealed and scored at the M4 gate: PB-durbin 2.82, PB-adi 2.19, bzip2 0.93 (`docs/research/m4-result.md:5,15-16`; FACT).
- M5 adds Q3, Q5 and FFTW, sealed until the M5 head (FACT).

**Exposure** (FACT):
- S14-16 diagnosed held-out bzip2 (0.927x) and built a compiler fix from it (`work/tickets/S14-16.md`). bzip2 is still listed as held out in S16 tickets, but it is no longer held-out evidence for M5.
- PB-adi and PB-durbin have been scored once.
- bzip2, Q3 and Q5 were compiled by a census engineer on 2026-11-18, and that was recorded as an exposure.

**Schedule** (FACT): no ticket and no date for the M5 measurement.

### 9.9 Confidence for unseen applications

HYP:
- **High** for integer and scalar control code at the 2026-11-17 head.
- **Moderate** for vectorized FP.
- **Low** for excess-precision and contraction effects on non-representable data, concurrency and memory ordering, and everything merged after 2026-11-17, until a native suite and differential run at the current head.

### 9.10 Are the testing requirements proportionate or a bottleneck?

**The per-ticket rules are cheap and useful** (FACT):
- Red-then-green is enforced mechanically; red approval took about 1 minute tonight.
- Negative controls are required.

**Effort is misallocated** (FACT):
- T0 takes about 15 minutes per approval, against its 1-minute budget, and says little about compiler correctness.
- Meanwhile the decisive checks have lapsed:
  - the native execute suite;
  - the `type: check` batch tickets after S12;
  - the full x86 identity check on all three S16 merges.

**The real bottleneck is serial card time, not test strictness** (FACT). The main risk is that the evidence is out of date (HYP).

---

## 10. Development efficiency

### 10.1 Work status

FACT, from `work/tickets/*.md`:

| State | Count |
|---|---|
| Done | 392 |
| Doing | 5 (S15-54, S16-49, S16-56, S16-59, S16-63) |
| Ready | 18 |
| Draft | 84 |
| Lead / deferred | 5 (S12-05, S15-46, S15-59, S15-121, S15-124) |
| Blocked | 0 |
| **Total** | **504** |

- No ticket is formally "rejected". 35 done tickets record a no-go (FACT).
- Open by sprint: S16 has 95 open (72 draft, 18 ready, 5 doing); S17 has 12 drafts (FACT).
- Release tickets: 0 (FACT).

### 10.2 Architectural dependencies

FACT:
- MPSS binutils 2.22 and glibc 2.21 are the only toolchain base.
- The ADR-0004 scalar ABI (lane 0 for arguments, x87 for compute) drives the FP call path work: S16-42, then S16-52.
- Policy ADRs: 0003, 0011, 0013, 0014, 0015–0019.
- Ticket chains:
  - S16-54 gates S16-56..62;
  - S15-54 gates S15-56 and S16-57, which gates S16-58;
  - S16-44 gates S16-48 and S16-61;
  - S12-18 gates S12-20.
- The frozen baseline is a dependency for every S16 credit claim.
- Shared resources: four GCC build slots, and one card shared with knc-boinc and PhiWeather.

### 10.3 Effort for remaining foundational capabilities

All HYP:
- **Intrinsics:** ADR-0013 requires an inventory ticket, then several implementation tickets, then known-answer tests. Weeks.
- **Release packaging:** about 5–10 light or standard tickets.
- **Linux build:** depends on whether a Linux host exists (UNKNOWN).

### 10.4 Time split

FACT:
- Main has 8,474 commits at `1f82bc10`, of which 5,622 start with `pm:`.
- `knc` has 349 non-merge commits.
- Codex engineer sandboxes cannot build GCC or commit in GCC worktrees, so the lead runs builds, commits and card jobs for them (CURRENT_STATE 2026-11-23 entry).

Not rechecked: the median ticket duration of 1.7 h overall, 0.4–1.0 h in S2–S5 and 4.7–6.6 h in S14–S15.

UNKNOWN: the split between implementation, review, testing and hardware investigation. Nothing measures it; the ledger has 12 rows.

HYP: the growth in ticket duration tracks card-measured acceptance.

### 10.5 Delay from exclusive card access

**Card use** (FACT, from receipts in `.work/_state/card/`): 187 jobs and 1,307 card-minutes in the 25 h ending at the last receipt, 01:18:40 EST. That is about 87% of the window. The figures depend on where the window ends.

**Not traced to a file** (unverified): about 136 min idle, including 20:59–21:38 EST waiting on engineers.

**Queue** (FACT):
- S15-54 breadth: 3 of 11 jobs are back and job 4 is running (01:34). Remaining-time estimates disagree:
  - about 6 h (S16-63);
  - about 10 h for all 11 jobs (lead answer, 22:20, `work/tickets/S15-54.md`);
  - capped at 20.1 h by timeouts.
- S15-54 cannot close until the breadth jobs finish.
- S16-56's final job is blocked by the donor-reference mismatch.
- S16-59's candidate results are back but not yet on the ticket.
- Packing memory-class jobs (S16-63) is unvalidated; width 3 is queued.

HYP: if width 3 validates, the remaining breadth jobs drop to about 2 h.

### 10.6 Can the KNC digital twin reduce it today?

**Only as a pre-screen.**
- FACT: it is validated only on narrow x87 sparse-row shapes and five characterization shapes. Its own breadth criterion (5 programs) is not met.
- FACT: pair and whole-card estimates are unvalidated by design.
- FACT: `DEVELOPMENT_CYCLE.md:218`: "knc-twin cycles are predictions; only card runs are measurements." ADR-0019 requires card runs.
- UNKNOWN: how much card time pre-screening has saved so far.

### 10.7 Independent workstreams

FACT:
1. S16 compiler work on 4 slots.
2. S16 measurement and tooling: S16-39, S16-41, S16-47, S16-53, S16-63.
3. The S17 GGML backend. ADR-0018 point 2 plans it under `contrib/knc-ggml`, which does not exist yet; `contrib/` holds only `knc-pstl` and `knc-vecmath`. It touches no GCC code.
4. knc-twin, in its own repository.
5. Intrinsics (E6-05) and ICC pragma spellings (E7-11). These are independent of S16 code generation but not ticketed.

The card is the shared choke point for streams 1–3.

### 10.8 Work that could be postponed without reducing initial usability

**Could be postponed** (HYP):
- S15-101..115 moonshot ideas;
- most of S16-01..33;
- the bandwidth P-series;
- S14-09;
- twin tickets S16-34/35;
- all of S17.

**Should not be postponed:**
- S16-41 (panel exactness);
- S16-63 (card packing);
- the refresh of the native suite;
- a ruling on the S16-59 output change before any merge;
- the known regressions: dlsoda-vdp, Q4 at 0.953–0.997x, and Q1, where the donor is about 5% faster.

---

## 11. Release readiness (all estimates conditional; HYP unless marked)

**A. Internal stable compiler**
- **Completed (FACT):**
  - M1–M4;
  - 0 open ICE or wrong-code tickets;
  - 1,803/1,803 execute (2026-11-17);
  - 2,400 integer differential runs (2026-11-20);
  - s16base frozen and smoke-tested;
  - knc-boinc in production.
- **Remaining (FACT):**
  - native execute and vect rerun on MPSS 3.8.6 at a tagged head;
  - S16-41;
  - the install ACL fix;
  - the full x86 identity check for S16-42/43/44.
- **Blocking defects:** no ticketed defect (FACT); the open questions are in §1.10. Status is unknown until the rerun.
- **Validation needed:** T0–T2, ICE sweep, x86 identity, native execute and vect, and a differential rerun on one tag.
- **Effort and confidence (HYP):** 1–3 days plus one card window, if the rerun is clean; medium confidence.

**B. Public developer preview**
- **Completed (FACT):** public repos with `m4` tags; BUILDING, USING and flags docs; a Linux recipe.
- **Remaining (FACT):** none of this is ticketed.
  - a frozen release rule;
  - the owner's decision on the sysroot;
  - the ADR-0013 pt 11 lawyer check;
  - a binutils plan;
  - the Linux build actually run;
  - packages;
  - a current README, known limits and release notes.
- **Blocking:** the owner's decisions (FACT); Linux host availability is UNKNOWN.
- **Validation needed:** a fresh Linux clone through to IMCI assembly and card binaries; T0; a card smoke test.
- **Effort and confidence (HYP):** about 1–2 weeks after the owner decides; low-to-medium confidence. The owner is away until 2026-12-01.

**C. Dependable general-purpose compiler (M5 + ADR-0017 rule 4)**
- **Completed (FACT):** corpus built; never-slower fixes; S15-57; S15-90.
- **Remaining (FACT):**
  - M5 scoring (no ticket);
  - parity units: Q4, Q1, and HPCG serial −1.8% at an old head;
  - the `-mphinix` small-input choice (S15-88 ready);
  - 5 M5 tickets in "lead";
  - the Linux build;
  - gfortran and g++ suite coverage;
  - FP differential testing.
- **Blocking:** rule-4 units at or below parity (FACT from current measurements).
- **Validation needed:** a full M5 run under ADR-0015 with the held-out units opened. bzip2 is already exposed.
- **Effort and confidence (HYP):** 2–6 weeks; low confidence, because the parity fixes are open-ended.

**D. Practical ICC replacement**
- **Completed (FACT):** IEEE defaults and flag map; libknc_vmath; OpenMP to 240 threads; ICC inventory (S16-54).
- **Remaining (FACT):** intrinsics header and `__MIC__`; fast-math reciprocal (S15-53); ICC pragma spellings; most ADR-0019 techniques; any ICC comparison.
- **Blocking (FACT):** no pass criterion exists, and ICC is unavailable.
- **Validation needed:** a licensed ICC and a defined criterion.
- **Effort and confidence:** UNKNOWN; at least several weeks for intrinsics alone (HYP).

**E. Near physical limits**
- **Completed (FACT):** int8 dot about 90% of the read roof; FMA 96% of SP peak in hand kernels; hand read 186–193 GB/s.
- **Remaining (FACT):** LLM rates 0.15–0.58% of roofs; Q5 about 3x over budget; ADR-0018 gates; the 264–299 GB/s target; no PMU.
- **Blocking (FACT):** the hardware ceiling is not isolated.
- **Validation needed:** counters and a roofline per program.
- **Effort and confidence (HYP):** open-ended, months; very low confidence; ungated by design.

---

## 12. Lead's judgment

**1. Three greatest technical achievements.**
- **A working IMCI back end on GCC 16.2.** The compiler as a whole reached 2.19x median over 17 programs (M4) and 2.875x on TSVC, with a card-verified execute suite at the 2026-11-17 head. The vectorizer's share of M4 was never isolated, and the cost tables still hold many estimated entries.
- **A complete, ABI-compatible runtime stack on the card:** libstdc++ with every donor symbol, libgfortran, KNC-tuned libgomp, libatomic, and a 1-ULP vector math library. Real programs run on it: WRF dm+sm, llama.cpp, SQLite.
- **A correctness and measurement discipline that has caught real problems:**
  - 2,400 clean integer differential runs;
  - frozen scorers;
  - independent oracles for masks, ops and sqrt.
  - The model record is one close hit (S15-54 L1-add within 0.5 points) and several misses (S9-20, S15-92 xt, S15-98, S16-43).
  - The `-6` baseline confound was an error in the S16 process itself, caught before credit was given. It is a lesson, not an achievement (CURRENT_STATE l.133).

**2. Three largest weaknesses.**
- **Our correctness evidence is stale.**
  - No native suite has run since 2026-11-17, through about 140 commits and 56 merges on `knc` and a card re-image.
  - There is no scalar-FP differential testing, and the DejaGnu suites have never run.
  - The S16-59 candidate has an open output question.
- **No intrinsics, no `__MIC__` and no offload.** `_mm512_*` code cannot compile, and `__MIC__` paths are silently skipped.
- **No finite release definition.** M7 is empty, M5 is unscored, M6 has no exit rule, and the release has moved three times.

A fourth I would name: work selection without hardware counters. After S16-42, GCC 5.1.1 is still about 5% faster on Q1.

**3. An architectural decision to reconsider.**
- **The default `knc-threads-per-core=4` for one-worker -O2/-O3 builds.**
  - It gives single-thread code one reduction chain and density-4 costs.
  - S15-75 measured 3–12% on some kernels at density 1. S16-61 is open.
- **Second, the scalar FP ABI bridge** (zmm lane 0 for arguments, x87 for compute).
  - It costs 4 memory bridges per call.
  - It deserves the built-and-measured experiment (S16-52) rather than the model-only closure of S14-44.

**4. Correctness requirements: retain, reconsider, make optional.** Recommendations are HYP.

**Retain:**
- ADR-0003 IEEE defaults: no implicit reassociation; NaN/Inf/FTZ semantics; correctly rounded div/sqrt by default.
- Independent oracles for vector FP, extended to fractional and non-representable data.
- In-thread on/off equality as a cheap bug detector.
  - Its detection value is UNKNOWN.
  - Cases where it surfaced real issues: S15-96 fork rounding, S15-57 Graphite differences, S16-59 tonight.

**Reconsider:**
- Class-C self-equivalence rules:
  - requiring loop-nest transforms to keep x87 rounding points. The S15-92 prototypes suggest about 1.5–1.75x on two kernels, unmeasured on programs.
  - on/off byte equality as a merge gate where ADR-0003 already allows the difference.
  - byte-exact panel exclusion for one-ULP differences.
- GCC 5.1.1 output as an S16 exactness reference, which has stopped two timing jobs.
- Replace these with a ULP-bounded or verification-based oracle, plus a documented `-fexcess-precision=standard` path for users who need bit stability.

**Make optional, clearly documented:**
- Approximate div/sqrt and `vexp223ps` under `-ffast-math`, by building S15-53. S15-77 suggests the corpus effect is about 0.
- Thread-density hints when outputs differ are already flag-gated under ADR-0003 pt 6 / S15-46. No change is needed.

**5. The area with the greatest remaining performance potential.** On evidence rather than hope, it is vector coverage of non-loop and narrow-integer code, plus single-thread tuning defaults:
- load folding and mask idioms (S16-46);
- narrow-integer vectorization (S16-50);
- the density-1 default for one worker (S16-61);
- the FP call path (S16-52).

For whole-card numbers, the `-mphinix` choice on small inputs (S15-88) matters most: it loses more than 5% on 23 of 28 cases today (FACT). All of this is HYP until measured.

**6. Diminishing returns?**
- Yes on single-thread scheduling, x87 scalar tweaks and branch work. Measured gains there are 0–1.3% (S16-44), 1% (S16-42), 0 on the corpus (S16-43) and about 1.4% bounded (S14-06).
- Not yet on coverage and selection, which are mostly unbuilt and unmeasured.

**7. What prevents releasing a useful compiler today?** Two things.
- **Current correctness evidence.** It is UNKNOWN whether the current head is as correct as the 2026-11-17 head: about 140 commits and 56 merges on `knc`, MPSS 3.8.6, no full x86 check on the S16 merges, and the S16-59 output question.
- **Missing release infrastructure:**
  - no release definition and no release tickets;
  - the open sysroot and legal decisions;
  - an unrun Linux build;
  - an out-of-date README.

HYP: an internal stable tag is days away if the native rerun is clean. A public preview is about two weeks of light work after the owner decides.

**8. One-month priorities** (HYP):

| Week | Work |
|---|---|
| 1 | Freeze an M7 release rule. Run native execute, vect, differential and full x86 identity at a tagged head on MPSS 3.8.6. S16-41. Rule on S16-59's output change. ACL fix. |
| 2 | Linux build; packaging without the sysroot; README, known limits and release notes. Owner's sysroot and legal decisions. Validate S16-63 packing. |
| 3 | Score M5 with the remaining held-out units. Fix S15-88. Add scalar-FP and fractional-data differential testing. |
| 4 | Ticket the ADR-0013 intrinsics inventory. S16-53 PMU counters. Limit S16 to the few items with measured or plausible program-level promise (S15-54 pending breadth, S16-46, S16-61). |

**9. With unlimited resources, the breakthrough** (HYP):
- **First:**
  - a licensed KNC ICC on our card, for real L3 evidence;
  - PMU-driven attribution across the corpus;
  - a clean-room intrinsics layer.

  With these, the project could target the vector-coverage gap on application code from real profiles instead of published shapes.
- **Second:** enough cards to parallelize A/Bs and run ADR-0010-grade statistics on every change.

**10. Is the project on the correct technical path?** (HYP)
- **For compiler engineering, mostly yes.** The vectorizer, runtimes and measurement discipline are sound, and the S16 rule against crediting published numbers is right.
- **For delivery, no.** The project keeps adding optimization scope ahead of a release that has no definition, and its correctness evidence has lapsed while it measures 1% effects.
- The path should turn now toward release, current correctness evidence and profile-driven selection, with research continuing behind a tagged release.

---

## Executive assessment

### Established achievements
- **GCC 16.2 port to k1om with C, C++ and Fortran.** M1–M4 accepted. M4 median 2.194x, lower bound 2.162x over GCC 5.1.1, for the compiler as a whole (`work/milestones.json`; `docs/research/m4-result.md`). FACT.
- **Correctness evidence, from two dates** (FACT):
  - 1,803/1,803 -O3 execute on the card at the 2026-11-17 head (S14-58);
  - 2,400 integer differential runs on 2026-11-20 with 0 mismatches (1 timeout, 254 real Csmith comparisons; S15-61);
  - x86 identity at 1,962 files as of the last full check;
  - 0 open wrong-code or ICE tickets.
- **Full runtime stack on the card, donor ABI kept** (S7-06, S9-03..05, S9-06..25). FACT.
- **Real programs run.** WRF, llama.cpp, SQLite and others build and run; knc-boinc is in production use. FACT.
- **Loop-nest transform.** S15-117 column walk: cholesky 2.78x, ludcmp 1.76x, byte-identical on exactly representable data (a weak oracle). FACT.
- **S16 microbenchmark gain, not yet shown on programs.** S15-54 gives −21.6% on L1-add (model predicted −22.1%) and −4.2% on Jacobi against frozen. Breadth so far shows 0 to +2.3% slower on PB-ludcmp/lu/cholesky, with bimodal arms. Not merged. FACT.

### Unresolved technical questions
- **Correctness of the current head:** no native suite since 2026-11-17, through about 140 commits and 56 merges on `knc` and the MPSS 3.8.6 re-image. UNKNOWN.
- **The S16-59 candidate's output change on fractional 4x4 paired products:** FMA contraction (legal) or reassociation (not allowed by default)? UNKNOWN.
- **Competitiveness with ICC:** no measurement exists. UNKNOWN.
- **Where time goes in programs:** no PMU data; issue rate, vector share and miss rates are unknown. UNKNOWN.
- **Corpus-wide cost of the class-C self-equivalence rules:** never ablated. UNKNOWN.
- **Single-thread density:** should one-worker builds assume 1 context per core instead of 4? (S16-61.)
- **Split of the gains** between the GCC 16 middle end and the KNC back end in M4 and S15-57. UNKNOWN.
- **Multi-context serial comparison:** none at 2 or 4 contexts per core. UNKNOWN.
- **M5 outcome:** unscored. HYP that it would fail rule 4 today. Q1, Q4 and dlsoda-vdp are below parity.
- **Linux-host build:** never run.

### Potentially unnecessary restrictions
- **Class-C self-equivalence rules** (§4.2 rows 7, 8, 10, 11):
  - x87 rounding points kept in loop-nest transforms (HYP: about 1.5–1.75x on two hand-prototype kernels, S15-92);
  - on/off byte equality as a merge gate where ADR-0003 already allows the difference;
  - byte-exact panel exclusion for one-ULP x87 spills.
- **GCC 5.1.1 output as an S16 exactness reference.** It has stopped S15-54 Jacobi and S16-56 final timing jobs (FACT). ADR-0003 calls such differences IEEE-valid.
- **T0 at about 15 minutes per approval.** It tests the harness rather than the compiler (FACT). Its cost is not proportionate (HYP).

### Essential release blockers
- **A frozen release (M7) definition and the tickets to meet it.** Neither exists (FACT).
- **The owner's decisions:** sysroot redistribution, the ADR-0013 point 11 lawyer check, and a binutils 2.22 plan.
- **A Linux-host build actually run** (ADR-0016 rule 5).
- **A rerun at a tagged head on the current card image:** native execute, vect, differential and full x86 identity.
- **Current README, known limits and release notes**, plus the install ACL fix.
- **Only for an ICC-replacement claim** (not a first release): the intrinsics header and `__MIC__`.

### High-value optimization opportunities (all HYP until card-measured on programs)
- **IMCI selection and combining:** load folding, `kortest`/`jkzd`, merge-masked ops (S16-46).
- **Narrow-integer vectorization** (S16-50) and **compress/expand** (S16-51). These address the low activation on application code.
- **Single-thread tuning defaults** (S16-61). S15-75 measured 3–12% on kernels.
- **Scalar FP call path:** a local convention, then a measured lane-0 experiment (S16-52). Q1 still trails GCC 5.1.1 by about 5%.
- **The `-mphinix` choice on small inputs** (S15-88). It loses more than 5% on 23 of 28 cases (FACT).
- **Finish S15-54 breadth before merging.** Then general indirect prefetch (S16-49) on programs with independent future indices.
- **Bring PGO into a documented default flow** (S15-47/48).

### Optional long-term research
- The S17 LLM edition and the 150 GB/s moonshot (ADR-0018).
- Bandwidth beyond 186 GB/s toward 264–299 GB/s.
- Memory-level parallelism, AMAC and helper-thread prefetch (S16-22, S15-52).
- Structure layout transforms.
- Lane-0 scalar FP as a default.
- SMS, selective and superblock scheduling: closed with evidence, so revisit only with new hardware data.
- knc-twin breadth validation and multi-core scaling.
- An ICC comparison campaign, if a licensed compiler becomes available.

**Key paths** (under `C:\Users\user\Documents\gcc_knc\`):
- `CURRENT_STATE.md`, `STATUS.md`, `AGENTS.md`, `work/milestones.json`, `work/tickets/`
- ADRs: `docs/adr/0003-fp-defaults-and-division.md`, `docs/adr/0013-*`, `docs/adr/0015-*` to `docs/adr/0017-whole-card-metric.md`, `docs/adr/0018-*`, `docs/adr/0019-s16-evidence-based-single-thread-work.md`
- Research (under `docs/research/`): `m4-result.md`, `s14-58-o3-sweep.md`, `s15-57-breadth.md`, `s15-62-hard-cases.md`, `s15-63-whole-programs.md`, `whole-card-panel.md`, `s15-74-switch-index.md`, `s15-77-fast-math.md`, `s15-83-serial-shape.md`, `s15-92-loop-nests.md`, `s15-51-icc-inference.md`, `icc-knc-inventory.md`, `external-review-2026-11-27-fable-audit.md`, `vectorization-target-2026-11-27.md`, `knc-machine.yaml`
- Card logs (under `.work/_shared/` unless noted):
  - `S15-90/head-results.md`
  - `S15-54/L1-add/card.txt`, `S15-54/breadth/polybench-{1,2,3,4}.txt`, and `.work/S15-54/LEAD-ANSWER-5.md`, `LEAD-ANSWER-6.md`
  - `S16-42/card/Q1-s16base-r{1..5}.out`
  - `S16-44/card/frozen.log`, `S16-44/card/ludcmp-diagnosis.log`
  - `S16-56/final.out`, `S16-56/final.sh`
  - `S16-59/card-probe.json`, `card-candidate.txt`, `card-bem.txt`
  - card receipts in `.work/_state/card/`
- GCC fork: `.work/_shared/gcc`, branch `knc` (`bc010429bf5`); frozen baseline `7fabe5e308c`
