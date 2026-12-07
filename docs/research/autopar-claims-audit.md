# Historical autopar claims audit

S16-66, ADR-0020 Milestone A3. The historical results below retain their original
timing scope and denominators. The follow-up compiler is frozen GCC-KNC
`7fabe5e308c` (`gcc-knc-16.2.0-s16base`), which postdates the S15-90 head build.

| Claim | Old wording | Condition found | Corrected wording | Evidence |
|---|---|---|---|---|
| Rodinia LUD | 119x with automatic parallelization | 2048² with `-v`. Wall time 872.524 s for GCC 5.1.1 `-O3` at one worker vs 7.308 s for GCC-KNC `-mphinix -ftree-parallelize-loops=60` with source OpenMP. On the frozen compiler, adding autopar to `-mphinix` saves 302.53 s at 60 workers, of which 99.98% is outside the LU kernel timer. The dump outlines `lud_verify` and matrix initialization. | Historical 119.39x is a whole-invocation ratio that includes verification and changes the compiler, flags and worker count. The matched control attributes the large gain to autopar in verification and setup, chiefly the cubic verifier loop by source and timing evidence. Source OpenMP separately accelerates factorization. | `.work/_shared/S15-90/card/out/rodinia.lud-large-head.txt`, `.work/_shared/S16-66/card/out/rodinia.lud-large.txt`, `.work/_shared/S16-66/build/rodinia.lud/par60/*.parloops2` |
| Rodinia NW | `phinix_par60/fixed60` = 1.41x | 2048², penalty 10, 60 workers in both historical arms. `-O2 -march=knc -fopenmp` ran in 197.534 ms and `-mphinix -march=knc -mknc-card=7120 -ftree-parallelize-loops=60` in 140.042 ms. On the frozen compiler, those arms and the intermediate `-mphinix` arm took 164.920, 99.511 and 166.305 ms, respectively. | The original 1.41x comparison changed flags and enabled autopar. In the matched follow-up the flag bundle alone saves no elapsed time, and adding autopar gives 1.67x. The compiler outlines four setup loops and the wavefront kernel uses source OpenMP throughout. | `.work/_shared/S15-90/card/out/rodinia.nw-large-head.txt`, `.work/_shared/S15-90/build/rodinia.nw-small/{fixed60,phinix_par60}/build.log`, `.work/_shared/S16-66/card/out/rodinia.nw-large.txt`, `.work/_shared/S16-66/build/rodinia.nw/par60/*.parloops2` |
| MilkyWay-Nbody | Pragma-free application | `nbody_grav.c` has `_OPENMP`-guarded directives. The historical large `choice` and `phinix_par60` arms had 240 and 60 workers respectively, while `fixed60` had one. In the follow-up without autopar, disabling OpenMP takes observed workers from 240 to one at both sizes and preserves the formatted likelihood byte for byte. | Source OpenMP application. Disabling source OpenMP changes wall time from 16.217 to 15.454 s small and 153.539 to 153.122 s large. Source OpenMP adds 4.93% and 0.27% in the respective single launches. | `.work/_shared/corpus-build/milkyway-nbody/nbody/src/nbody_grav.c`, `.work/_shared/S15-90/card/out/MilkyWay-Nbody-large-head.txt`, `.work/_shared/S16-66/card/out/MilkyWay-Nbody-{small,large}.txt` |
| NPB-CG class A | Compiler 7.1x, hand team 7.3x | S15-96 combined head `ffd6e888b40`, NPB 3.4.2 unchanged source with generated class A parameters. One-worker `-O3 -march=knc` vs the same flags plus `-ftree-parallelize-loops=60 -fopt-info-loop-optimized-missed`, with source OpenMP off. Three-launch medians 30.65 → 4.30 s (7.12x). Compared filtered output on the first launch of each arm, including 17 numerical lines and NPB verification. S15-91 `93ac3be0504` used `-O3 -march=knc` on both sides, with a final-vector dump hook in the serial reference and a hand-edited 60-worker row team compiled with `-fopenmp -D_GNU_SOURCE` in the matvec unit only. Three-launch medians 31.14 → 4.28 s (7.3x). Filtered results matched on every launch and the precheck's 560,000 final-vector bytes matched serial and the hand serial clone. | Both are whole-program ratios against their own one-worker GCC-KNC build. 7.12x is autopar on unchanged CG source. 7.3x is a hand-written team on instrumented and changed CG source. | [S15-96](../../work/tickets/S15-96.md), [S15-91](s15-91-outer-parallel.md), `.work/_shared/S15-96/card/out/NPB-CG.txt`, `.work/_shared/S15-91/card/out/cg.txt`, [S15-91 build](../../tools/s15_91.py#L172) |
| llama.cpp | GGML's threads are 51–55x faster | Qwen3.5-0.8B Q4_0 GGUF, 256-token prefill, batch and microbatch 256, FP16 KV, CPU-only generic backend, runtime repacking and llamafile disabled. Unmodified llama.cpp `1094646c1fb706b0bc7cf3569c707a173032a01d`, GCC-KNC `810360d0522`. One sample at 0.118541 tok/s with one GGML pthread worker and `-mphinix -ftree-parallelize-loops=60` (60 libgomp places); three samples each at 6.0904 tok/s with 60 GGML pthread workers (`-O3 -march=knc`) and 6.4950 tok/s with 120 GGML OpenMP workers (`-mphinix`). | 51.4x and 54.8x are prefill throughput ratios for GGML's existing worker teams against the one-GGML-worker autopar build. Native checks covered model load and execution. No logits were compared, and the one-worker no-autopar control and autopar decode were unmeasured. | `.work/_shared/llm-codex/REPORT.md` (Card 6), `card-6.md`, `card-6-out/{arms,autopar}.txt` under the same directory |
| S15-90 headline | Compiler-against-compiler gains | Best exact GCC-KNC mode can use the whole card, with a single launch per arm. The denominator is the faster exact one-worker GCC 5.1.1 setting (`-O2` or `-O3`), with both required to verify. | Whole-card GCC-KNC mode vs one-worker GCC 5.1.1. The matched `-O2` and `-O3` one-worker columns give the equal-worker compiler comparisons. | [Whole-card panel](whole-card-panel.md), `.work/_shared/S15-90/head-results.md` |

## Model

This is an attribution experiment on fixed work, with no optimization candidate.
The card uses the full profile (60 compute cores, `runner_compute_cores.full`
in [knc-machine.yaml](knc-machine.yaml)). At 60 requested threads the natural
matched comparison is the same flag bundle and requested team size with autopar
off and on. The historical panel did not record per-region time shares.

| Term | Formula | Input and source | Prediction for the control |
|---|---|---|---|
| LUD invocation | Kernel time + remaining wall time | `lud.c:119–129` times only factorization. `common.c:144` reconstructs the matrix in cubic work and `:232` initializes it in quadratic work. | The autopar effect should concentrate in wall time outside the kernel timer. Disabling source OpenMP should primarily affect the kernel. |
| NW invocation | Setup + wavefront kernel + traceback and I/O | `needle.cpp:272–297` sets up the matrices before the kernel. The dump outlines setup only. | A matched autopar effect can come from setup. Source OpenMP wavefront work runs in all three arms. |
| MilkyWay invocation | Time with source directives on divided by time with them off | Same checkpoint-free inputs and `-mphinix` flags. `_OPENMP` is present only in the enabled build. | The disabled build should use one worker. |

For otherwise identical work and code generation, the serial fraction `1-p`
gives a lower bound `T_serial × (1-p)` and a speedup cap `1/(1-p)`. The original
LUD arm changed compiler flags and code generation, and no region share was
measured, so that bound cannot assign part of the 119.39x to parallelism.
Absolute resource-time predictions and utilization are unknown without
matching operation, traffic and latency costs.

## Matched card controls

All four exclusive card jobs exited 0, with one timed launch per arm after
passing preflight on the frozen inputs. LUD preflight compares all 16,777,216
bytes of the factorized matrix and checks the benchmark verifier. Only the
preflight binary adds a dump in `main` after verification. The timed binary
uses the original source and runs with `-v`. NW compares the traceback
`result.txt`, and MilkyWay compares the formatted likelihood. All timed arms
also passed their respective panel comparison. The plans, build logs, dumps
and captures are under `.work/_shared/S16-66/`.

When a successful LUD launch prints a kernel time, the panel stores it as
`kernel_ms` and displays it alongside wall time and the output verdict. The
timer and verify banner are excluded from the compared bytes. The banner
remains required for verification.

| LUD 2048², 60 observed workers | Launch to exit (s) | LU kernel (s) | Outside LU kernel (s) |
|---|---:|---:|---:|
| `-mphinix`, source OpenMP | 310.420 | 0.199859 | 310.220 |
| Add `-ftree-parallelize-loops=60` | 7.891 | 0.135561 | 7.756 |
| Same autopar, add `-fno-openmp` | 11.050 | 3.160054 | 7.890 |

Holding all work outside factorization constant gives a 310.220 s lower bound
for a kernel-only change, or a 1.00064x cap against the matched baseline.
Adding autopar instead gives 39.34x. Almost the entire elapsed saving is
outside factorization. The dump outlines the cubic matrix reconstruction at
`common.c:144` and the quadratic matrix fill at `:232` on the invoked path.
That points to `lud_verify` as the dominant source of the gain. The residual
also includes setup, launch and teardown, with no separate verifier timer.
Disabling source OpenMP while retaining autopar adds 3.158 s to the invocation,
3.024 s of it in factorization. The 60 workers still observed in that arm come
from compiler-generated teams outside the kernel. These controls explain the
mechanisms behind the historical 119.39x without assigning an exact share of
that cross-compiler ratio to either one.

In NW, the matched `-mphinix` arm without autopar is 0.992x of the
`-O2 -march=knc -fopenmp` arm. Adding autopar gives 1.67x against the
matched `-mphinix` control and 1.66x against `-O2`. The wavefront timer also
falls from 61 to 23 ms when autopar is added. All four parloops outlines are
in setup (`needle.cpp:272,288,294,296`), outside that timer, so the timer
change cannot be read as evidence that autopar parallelized the wavefront.
Setup runs before the same source OpenMP kernel and can affect its starting
conditions. One timed sample per arm does not identify which conditions caused
the kernel timer difference.

