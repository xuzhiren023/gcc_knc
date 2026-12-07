# S16-75 KNC scheduler operand failure

The KNC `knc_sqrt_shift` pattern in `gcc/config/i386/imci.md:2178` has two register operands and a literal shift count. Its `sseishft` type made the generic `memory` attribute in `gcc/config/i386/i386.md:859` inspect `operands[2]`. The generated extractor for insn code 327 sets only slots 0 and 1. FP64 vector division also emits this pattern through `gcc/config/i386/i386-knc.cc:3399`.

During `sched2`, `insn_sched_cost` asks `insn_default_latency_knc` to classify the instruction. With checking enabled, extraction fills unused slots with `0xab` bytes and `memory_operand` dereferences the resulting invalid RTL pointer. With default checking, slot 2 can retain an operand from an earlier instruction. A stale memory operand can select the scheduler's latency of 12 in place of the register latency of 4. The defect is in the KNC pattern's type. It affects the ordinary latency query and was classified B during diagnosis.

GCC commit `31986dfc651` gives the pattern type `sseishft1`, which excludes slot 2 from the memory query and selects the existing register reservation for the two register operands. The KNC attribute audit found one reachable missing operand across 327 IMCI recognizers and 27 related shared recognizers. See `.work/_shared/S16-75/run-state/logs/S16_75_operand_audit-20261128-135728.log`.

## Reproduction

All five workload backends reproduced the failure with `-O3 -march=knc -ftree-parallelize-loops=60 -fchecking=2` on frozen `7fabe5e308c`, on `b411cad524a` plus S16-12 in slot 2, and on `b411cad524a` plus S16-49 in slot 4 with indexed prefetch off. For MilkyWay in slot 4, a header access error required frozen-preprocessed input to reach the backend. The commands, stack, and generated attribute evidence are in `.work/_shared/S16-75/REPORT.md`. The retained ATAX preprocessed source and RTL are `.work/_shared/S16-75/atax.i` and `.work/_shared/S16-75/atax-shift.rtl`.

The standalone reduction is `tests/t1/knc-div-f64-checking.c`. Compiling its FP64 vector division with `-O2 -march=knc -fchecking=2 -S` failed in `sched2` with the unfixed slot 4. The red test is commit `98460b3e`. See `.work/_shared/S16-75/run-state/logs/S16_75_red-20261128-134723.log`.

## Fixed compiler checks

The lead's full T1 run on `31986dfc651` passed all 454 checks, including the reduced test. See `.work/_state/logs/check_gcc16_t1-20261128-150302.log`.

The fixed slot 4 compiler produced assembly for all five original workloads with `-O3 -march=knc -ftree-parallelize-loops=60 -fchecking=2` and their workload-specific options. See `.work/_shared/S16-75/run-state/logs/S16_75_fixed_checking-20261128-151005.log`.

| Translation unit | Fixed slot 4 |
|---|---|
| PolyBench `atax.c` | Pass |
| `spectralnorm.gcc-8.gcc` | Pass |
| MilkyWay `nbody_isotropic.c` | Pass |
| Bullet `btCylinderShape.cpp` | Pass |
| `tramp3d-v4.cpp` | Pass |

## Default-checking assembly

The fixed slot 4 build was compared against 376 staged unfixed assembly files from the eligible `par60` corpus. The unfixed slot 4 stamp was `07e5ebfa633`, with the same source tree as `3a1c541f8d7`. The comparison used default checking on both sides and excluded the held-out workloads. Of the 376 assembly files, 375 were identical and one changed.

Only Bullet's `btCylinderShape.cpp` changed, in `btCylinderShapeZ::batchedUnitVectorGetSupportingVertexWithoutMargin(btVector3 const*, btVector3*, int) const`. The same instruction reorder occurs in two blocks of that function. The fixed schedule moves `vgetexpps` and `vcvtfxpntps2dq` later and schedules the `vfmadd231ps` writing `%zmm0` ahead of the conversion and exponent add. It places `vpsrad $1` after the `vfmadd231ps` writing `%zmm2` and the `vfnmadd231ps` writing `%zmm8`, ahead of the masked FMA and `vscaleps`. Both hunks preserve the instructions and operands. The diff is `.work/S16-75/.scratch/par60/bullet/39.diff`.

This result establishes a change in code generated under default checking, so the defect meets class A under ADR-0020 amendment 2. Timing and native behavior were outside these checks. Performance measurements made with the affected Bullet schedule are subject to the class A rule for affected measurements.

The main comparison log is `.work/_shared/S16-75/run-state/logs/S16_75_fixed_assembly-20261128-151141.log`. It covered 375 comparisons and recorded one header access failure for MilkyWay's `milkyway_boinc_util.cc`. A targeted retry used the same staged preprocessed C++ input as the unfixed run and found identical assembly. See `.work/_shared/S16-75/run-state/logs/S16_75_fixed_assembly_recovery-20261128-151407.log`. The replay used Cygwin Python because the Windows Python alias was inaccessible in the sandbox.

x86 identity is pending the lead's check.
