# S16-95 worker-count exactness for KNC floating-point loops

GCC `3869f5c0652` produced the serial result at every tested team size for the reduced addition and MG residual. Class A MG also produced byte-identical benchmark output with fixed 15 workers and with the bare parallelization option using all 240 workers.

## Root cause and reproduction

GCC outlined the loop before vectorization. OpenMP expansion split its scalar iteration space into static chunks. The vectorizer then generated a packed body and a scalar tail for each worker. Changing the team size could move an element across that boundary in either direction.

In the failing MG residual row, 15 workers shared 256 interior cells. Worker zero owned 18 cells. Cell (17,1,1) was its first scalar tail element. The captured inputs gave binary64 bits `bbe6a2de00d73ae0` in the serial packed path, which used fused arithmetic, and `3bf0000000000000` in the worker's x87 tail. The isolated row reproduced both values with read-only neighbors and a distinct output per iteration. The smaller addition case also failed with contraction disabled. The card diagnostic and scalar replay are in `.work/_shared/S15-88/card/out/NPB-MG-large-diagnosis.txt` and `.work/_shared/S15-88/mg-cell.py`.

Stock GCC 14.4.0 and slot 4 GCC `429de8b2411` targeting x86 both reproduced the discrepancy with x87 scalar arithmetic. GCC permits excess precision here. GCC-KNC's ADR-0020 requires exact agreement across worker counts. To reproduce the generic behavior with stock GCC on an FMA-capable x86-64 host, set `src` to the absolute path of `.work/_shared/S15-88/mg-resid-repro.c` and run in scratch. The recorded one-worker run exited 0 and the 15-worker run exited 1 with the two values above. The host capture is `.work/_shared/S15-88/run-state/logs/s15_88_resid_handoff_x86-20261129-231157.log`.

```sh
flags='-O3 -march=x86-64 -mfma -mfpmath=387 -mprefer-vector-width=128 -ffp-contract=fast'
gcc $flags -DROW=serial -c "$src" -o serial.o
gcc $flags -DROW=parallel -ftree-parallelize-loops=15 -c "$src" -o parallel.o
gcc -O2 "$src" serial.o parallel.o -fopenmp -o mg-repro
OMP_DYNAMIC=FALSE OMP_THREAD_LIMIT=1 ./mg-repro
OMP_DYNAMIC=FALSE OMP_THREAD_LIMIT=15 ./mg-repro
```

## Compiler design and review changes

GCC commit `06b5eb1ed2b` defers eligible KNC floating-point loops to a second invocation of parloops after vectorization. The caller vectorizes the full iteration range and owns any peeled prefix and global epilogue. The late pass distributes complete iterations of the resulting main loop, scaling the profitability threshold by the vectorization factor. Every element therefore keeps its serial arithmetic path regardless of team size.

Review commit `3869f5c0652` addressed four cases.

- The early pass selects operations that can round, including narrowing conversions. Reductions and inductions used as lane data stay on the early path. For a rounding loop outlined early, GCC disables chunk vectorization after creating the serial clone.
- If-conversion and alias versioning transfer the deferred request to the full scalar fallback. Its scheduling unit is one scalar iteration. Peels and epilogues stay in the caller.
- A proven outer loop carries its unconditional independence proof through vectorization. The late pass checks the outer header's induction values and exits. An inner accumulator stays within its row, and each worker owns whole rows.
- The deferred worker clears forced loop vectorization for its chunk and nested loops. The late pass emits a missed-optimization record when a candidate fails its checks.

## Regression and native results

The regression is `tests/regress/knc-parloops-fp-tail.c`. It compares all 1,561 elements with a separately compiled serial function and observes the team inside each outlined worker.

| Native run | Observed result |
| --- | --- |
| Original red, project commit `c3604d00` | Exact at 1 worker. At 2, 8, 15 and 60 workers the first differences were at indices 1560, 388, 104 and 24 respectively. |
| Review red, project commit `2e1bfef2`, GCC `06b5eb1ed2b` | Addition and residual were exact at 2 workers. The outer row and conditional scalar cases requested 2 and observed 1. Exit 2. |
| Reviewed GCC, bare option | Addition, residual, outer row and conditional scalar case were exact at 1, 2, 8, 15 and 60 workers. Each observed the requested team. |
| Reviewed GCC, fixed-15 option | All four cases were exact at 1, 2, 8 and 15 actual workers. |

The captures under `.work/_shared/S16-95/card/` are `fp-tail-red.txt`, `fp-tail-review-red.txt`, `fp-tail-green.txt` and `fp-tail-fixed15-green.txt`.

| Class A MG build | Workers | Wall time | NPB verification | Filtered benchmark output |
| --- | ---: | ---: | --- | --- |
| Serial | 1 | 21.23 s | Successful | Reference |
| Fixed 15 | 15 | 20.95 s | Successful | Byte-identical to serial |
| Bare | 240 | 21.83 s | Successful | Byte-identical to serial |

All three runs exited 0. The comparison used the existing S15-88 benchmark filter and included the printed verification error. Raw and filtered outputs are in `.work/_shared/S16-95/card/mg-green.txt`. The lead selected fixed 15 and bare for this branch. Validation of S15-88's adaptive selector belongs to its subsequent rebase.

## Fixed-60 census and option checks

| Workload | S16-64 archive | Reviewed GCC |
| --- | ---: | ---: |
| NPB CG Class A | 14 | 14 |
| NPB MG Class A | 15 | 15 |
| NPB IS Class A | 2 | 2 |
| NPB EP Class A | 1 | 1 |
| HPCG | 22 | 25 |

Every archived parallel loop remained parallel. In HPCG, alias versioning produced two guarded parallel paths for each of the three loops at `ComputeWAXPBY_ref.cpp` lines 56, 61 and 66. The counts include both outlined copies. Seven MG interpolation forks carried their source location on the vector body. Each matched one archived loop and retained its outlined child name. The accepted S16-64 baseline predates S16-12 and S16-77. The census logs under `.work/_shared/S16-95/run-state/logs/` are `s16_95_fixed60_census-20261130-011038.log` for CG and `s16_95_fixed60_census-20261130-011429.log` for the remaining workloads.

The S16-81 T1 option matrix exited 0 with 321 passes and 13 recorded expected failures. Both reduced binaries and all three MG binaries passed instruction lint and the mask-branch audit. The matrix log is `.work/_shared/S16-95/run-state/logs/s16_95_t1_option_matrix-20261130-010942.log`.

## Reviewed revision and S16-76 merge

The native results and census above used the reviewed revision `3869f5c0652`. The lead's x86 identity batch on that revision produced the following counts. The log is `.work/_state/logs/s16_95_lead_x86-20261130-010850.log`.

| x86 options | Byte-identical | Different | Both compilers failed | Batch errors |
| --- | ---: | ---: | ---: | ---: |
| `-O2` | 1,962 | 0 | 41 | 0 |
| `-O2 -mavx512f` | 1,962 | 0 | 41 | 0 |

Merge `ceb04e29d48` incorporates S16-76 from `knc` at `cd0697f737a`. The merged `gen_parallel_loop` receives both the scalar-chunk decision and the number of alias pairs. The early pass skips reporting a deferred region. The late pass counts it when outlining succeeds.

On the clean merged build, S16-81 T1 again recorded 321 passes and 13 expected failures. A single `-mphinix -ftree-parallelize-loops` compilation of the reduced test reported four parallel regions. Its assembly contained exactly one `GOMP_parallel` call in each of `parallel_add`, `parallel_resid`, `parallel_add_rows` and `parallel_add_selected`. The logs under `.work/_shared/S16-95/run-state/logs/` are `s16_95_merged_t1-20261130-023449.log` and `s16_95_merged_fp_summary-20261130-023812.log`.

The S16-76 compile-summary tests passed on the merge, including counts across two compiler jobs, effective numerical semantics, link-only and LTO behavior. In the same suite, two autopar link checks initially failed to locate `libgomp-knc.ld`. Both passed when given slot 4's `libgomp/config/linux/knc/guard.ld` under its installed name in scratch. The checks exercised fixed and bare libgomp linking and retention of region records under `--gc-sections`. The logs are `s16_95_merged_phinix-20261130-023812.log` and `s16_95_merged_phinix_links-20261130-024133.log` in the same directory.

On the card, binaries built with the merged slot-4 compiler `ceb04e29d48` passed both native checks. All four reduced cases matched serial for all 1,561 elements at 1, 2, 8, 15 and 60 workers (`.work/_shared/S16-95/card/fp-tail-merged.txt`). MG Class A verified for serial, fixed 15 and bare 240, and both parallel arms reported benchmark output byte-identical to serial (`.work/_shared/S16-95/card/mg-merged.txt`; walls 21.2, 21.0 and 21.8 seconds; this ticket changes exactness, not MG speed).

S16-72's private arrays and forwarded values and S16-73's row guards must stay on the early path when those tickets rebase. S15-88 then rebases its selector and recalibrates it in vector iterations.

## Additional native regressions on the merge

Project commit `7756bafc` extended the reduced test with four cases. The card run on GCC `ceb04e29d48` exited 3. The capture is `.work/_shared/S16-95/card/fp-tail-rounding-review-red.txt`.

| Case | Observed failure |
| --- | --- |
| Exponential | At 2 workers, index 780 changed from `0x1.c9006c7d0387p+163` to `0x1.c9006c7d03871p+163`. The vector library body and scalar libm tail also disagreed at 8 and 60 workers. |
| Global-array triad | The outputs agreed, but the loop ran serially at 2, 8, 15 and 60 requested workers. Parloops rejected the vector pointer's initial array address in a PHI. |
| Floating-point use of the induction variable | At every tested team size the 32-element call and the 1,561-element call disagreed at index 4. The short call produced `0x1.0000000000001p+2` and the long call produced `0x1p+2`. |
| Basic-block SLP | At every tested team size the serial function produced `0x1.0000000000001p+0` at index 1 and the worker produced `0x1p+0`. The serial function packed the independent multiply-adds within each iteration. |

## Host checks on GCC `9f53c8bdb9a`

Commit `c5adf92975c` extended deferral to scalar floating-point calls, admitted invariant shared variable addresses in deferred PHIs, and applied the same early scalar-chunk restriction to both dispatch paths. Its late workers permit basic-block SLP. Commit `9f53c8bdb9a` also considers complex floating-point results and direct callees with SIMD clones. On this build, the early dump contains the complex `cexpi` call and the late pass outlines both its loop and the integer-returning SIMD-clone loop. On `ceb04e29d48`, the early pass outlined both.

S16-81 T1 exited 0 with 321 passes and 13 expected failures. All ten PHINIX checks passed. The expanded regression reported eight regions, with one `GOMP_parallel` call in each function, including the global-array triad. The fixed-60 census again retained every archived source loop. The NPB counts were CG 14, MG 15, IS 2 and EP 1. HPCG had 25 sites against the archive's 22, with one extra guarded copy at each of the same three WAXPBY locations.

**Remaining SLP discrepancy.** The pass runs on the outlined worker. In `parallel_add_slp._loopfn.7` it drops the eight-lane store group because it cannot resolve the dependence between `*_25` (output) and `*_30` (input). The serial path uses packed FMA and the worker still uses x87 multiply and add. On the card, element 1 was `0x1.0000000000001p+0` in the separately compiled serial function and `0x1p+0` in the worker at every tested team size.

The other seven cases matched at 1, 2, 8, 15 and 60 workers with the bare option and at 1, 2, 8 and 15 actual workers with fixed 15. MG Class A verified in 21.2 s serial, 21.1 s at fixed 15 and 21.8 s at bare 240. Both parallel arms had byte-identical filtered output to serial. The captures under `.work/_shared/S16-95/card/` are `fp-tail-9f53c8b.txt`, `fp-tail-fixed15-9f53c8b.txt` and `mg-9f53c8b.txt`.

The host logs under `.work/_shared/S16-95/run-state/logs/` are `s16_95_final_call_shapes-20261130-034112.log`, `s16_95_final_t1-20261130-034111.log`, `s16_95_final_phinix-20261130-034113.log`, `s16_95_final_fp_summary-20261130-034112.log`, `s16_95_final_census-20261130-034110.log` and `s16_95_final_slp_diagnosis-20261130-034233.log`.

The caller's alias dump shows input loads labeled `clique 1 base 0` and stores through its restricted output parameter labeled `clique 1 base 1`. GCC uses these different base IDs within one clique to prove independence. Points-to analysis clears clique 1 on entry to the outlined worker and cannot reconstruct those bases from the capture record. A host GIMPLE probe on the existing compiler varied only the clique number on eight loads and stores. With the caller-local number 1 it emitted x87 multiply-adds. With the same bases under number 2 it emitted packed FMA. The probe log is `.work/_shared/S16-95/run-state/logs/s16_95_imported_clique-20261130-035743.log`.

## Worker alias fix on GCC `ca8f597abb8`

The late pass assigns the caller's proven alias relationships a fresh clique number when outlining. In the actual worker, the input load retains base 0 and the output store retains base 1 in clique 2. Basic-block SLP vectorizes the multiply-adds across eight doubles. The assembly now contains `vfmadd231pd` in both `parallel_add_slp` and `parallel_add_slp._loopfn.7`. The regression retains its separately compiled serial reference.

On the clean slot 4 build, S16-81 T1 passed with 321 passes and 13 expected failures. All ten PHINIX checks passed. The summary counted eight regions and the assembly contained one fork in each regression function. The early and late pass dumps confirm that both the complex `cexpi` loop and the integer-returning SIMD-clone loop were outlined after vectorization.

The assembly, option, PHINIX, region-count and call-shape logs under `.work/_shared/S16-95/run-state/logs/` are `s16_95_alias_slp-20261130-041046.log`, `s16_95_alias_matrix-20261130-041048.log`, `s16_95_alias_summary-20261130-041048.log`, `s16_95_alias_eight_regions-20261130-041051.log` and `s16_95_alias_call_shapes-20261130-041050.log`.

The fixed-60 replay retained every archived loop. The Class A counts remained 14 for CG, 15 for MG, 2 for IS and 1 for EP. HPCG had 25 outlined sites against the archive's 22, including the extra guarded copies at `ComputeWAXPBY_ref.cpp` lines 56, 61 and 66. The log is `.work/_shared/S16-95/run-state/logs/s16_95_alias_census-20261130-041047.log`.

On the card, binaries from `ca8f597abb8` passed every native check. All eight reduced cases matched the separately
compiled serial reference with the requested team at 1, 2, 8, 15 and 60 workers
(`.work/_shared/S16-95/card/fp-tail-ca8f597.txt`) and in the fixed-15 build at 1, 2, 8 and 15
(`fp-tail-fixed15-ca8f597.txt`). MG Class A verified for serial, fixed 15 and bare 240, and both parallel arms were
byte-identical to serial (`mg-ca8f597.txt`; walls 21.24, 20.95 and 21.73 seconds). The lead's x86 identity batch on
`ca8f597abb8` gave 1,962 byte-identical outputs, zero differences, 41 cases where both compilers failed and zero
batch errors at both `-O2` and `-O2 -mavx512f` (log `.work/_state/logs/s16_95c_lead_x86-20261130-041145.log`).
