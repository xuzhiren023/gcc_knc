# S15-54 masked alignment peel no-go

2026-11-29. Close under ADR-0019 and ADR-0024. The candidate remains off at
ordinary `-O3`. Fewer than two corpus programs confirmed the 3% whole-program
gain required by the ticket, and five LARGE workloads failed the exact-output
check. The lead canceled the exclusive confirmation runs.

## Exclusive card measurements

One pinned worker, six samples per arm. Percentages are reductions in median
wall time versus frozen GCC-KNC `7fabe5e308c`. The GCC-KNC arms matched exactly
in both runs.

| Workload | Frozen baseline | Peel off | Peel on | Time reduction |
|---|---:|---:|---:|---:|
| PolyBench Jacobi-2D, 512 × 512 | 0.6886 s | 0.6902 s | 0.6594 s | 4.2% |
| Synthetic L1-add witness | 0.2372 s | 0.2373 s | 0.1859 s | 21.6% |

L1-add is a synthetic witness outside the qualifying corpus. The model and
earlier native checks are in [the alignment census](s15-54-alignment-census.md).
Captures are `PB-jacobi-2d/card.txt` and `L1-add/card.txt` under
`.work/_shared/S15-54/`.

## Breadth screening

Across the serial and packed captures, 23 of 28 PolyBench programs matched
exactly. All 151 TSVC-2 cases matched on the recorded output fields. In the
packed run, LARGE Jacobi-2D, FDTD-2D, GEMM, GEMVER and ATAX produced different
`arrays.bin` contents with the peel on and off. Both arms exited successfully
for each workload, and the driver skipped timing after the output check
failed. A plausible class of cause is that peeling moves elements between
masked vector edges and other execution paths. The cause remains unresolved
and the lead closed the investigation without an exclusive replay. See
`breadth/pack/polybench-8.txt` and `breadth/screening-{1,2}.txt` under
`.work/_shared/S15-54/`.

Observed median slowdowns flagged for screening were correlation (+5.29%) and
ludcmp (+2.28%) in the serial runs, and covariance (+5.31%), Gram–Schmidt
(+5.61%), SYMM (+15.92%) and TRMM (+6.06%) in the packed runs. The Gram–Schmidt
and TRMM binaries were identical across arms. The packed Jacobi-1D time
decrease and the 38 flagged TSVC-2 cases also remain screening observations.
The TSVC-2 flags are in `breadth/confirm-cases.txt`. These timings did not
enter the gate as confirmed gains or regressions.

GCC commits `540231d9d60` and `bd9b52d9568` stay on `s16/S15-54` as a
reference. Approval of the research ticket merges only this note into `knc`.
