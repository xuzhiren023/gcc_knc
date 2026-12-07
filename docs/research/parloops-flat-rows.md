# S16-118 flat-row dependence audit

The frozen S16-64 par60 census has 414 parloops dumps and 60 explicit outer-loop acceptances. Thirty accepted instances had a write involving equal, multivariate access functions in a single subscript and only zero distance vectors. The patched KNC compiler retained outer parallelization at all 12 source locations and in 29 of 30 instances at the original line and column.

| Workload | Source location | Frozen instances | Patched instances |
|---|---|---:|---:|
| HPCG | GenerateCoarseProblem.cpp 73:32 | 1 | 1 |
| NPB-MG | mg.f90 1240:16 | 2 | 2 |
| NPB-MG | mg.f90 1425:16 | 12 | 12 |
| Q4 | dgemm.f 277:23 | 1 | 1 |
| Q4 | dgemm.f 283:23 | 1 | 1 |
| Q4 | q4.cpp 8:19 | 3 | 2 |
| Q4 | q4.cpp 12:19 | 1 | 1 |
| Q4 | q4.cpp 23:22 | 2 | 2 |
| Q4 | q4.cpp 38:22 | 2 | 2 |
| Bullet | btSoftBodyHelpers.cpp 518:13 | 2 | 2 |
| Bullet | btSoftBodyHelpers.cpp 666:13 | 2 | 2 |
| tramp3d-v4 | tramp3d-v4.cpp 19569:24 | 1 | 1 |

The compile-only replay used the frozen workloads' optimization flags, size variants and 60-worker setting. Counts include clones. At q4.cpp line 8 the patched compiler also accepts the loop at column 41. The census includes generality units Q1, Q2, Q4 and Q6. Sealed M4 units were excluded.

The KNC private-row path (S16-72) already requires a positive row step greater than the final column index and separately bounds modular addressing. The indirect-row guard (S16-73/S16-101) and sweep matcher (S16-108) require their destination subscript to be the outer counter. Neither matcher can substitute its proof for an overlapping flattened destination.
