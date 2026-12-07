# S15-63 results: whole programs vs GCC 5.1.1 -O2 (card, serial one core, Turbo on)

Speedup = median(GCC 5.1.1 -O2 time) / median(config time); the interval is min/max extremes over the card repetitions (3 rounds for timed workloads). Above 1 means GCC-KNC is faster. All outputs verified in full (clox: 246 of 246 language tests plus benchmark output; n-body, fannkuch-redux, spectral-norm against published and host references; tramp3d-v4 via fpcmp 1e-7; Bullet frame lines). Output verification used one extra round (v1) because the first three rounds lost program stdout (card BusyBox head has no -c); timings of rounds 1 to 3 use the same binaries.

Weighting. 9 of the 14 timed workloads are the one clox binary, so the per-workload median is clox-heavy. Headline = median over the 6 programs, each program counted once (a program is the median of its workloads): -O2 0.993, -O3 1.055, -mphinix 1.059 (clox 0.965/0.988/0.988). Without clox (5 programs): 1.021, 1.067, 1.067. Per-workload median (clox weighted 9 times): 0.968, 0.992, 0.992; do not quote that alone. Per program (-O2 / -O3 / -mphinix): clox 0.965/0.988/0.988, nbody 1.026/1.067/1.067, fannkuch-redux 0.732/0.733/0.733, spectral-norm 1.084/1.170/1.174, tramp3d-v4 0.738/1.484/1.530, bullet 1.021/1.042/1.050.

-O3 -march=knc and -mphinix build byte-identical clox and fannkuch-redux binaries, so those two arms differ only by noise there.

Clox intervals. There are 9 clox benchmarks (string_equality and zoo_batch were dropped; not ten). Rounds 1 to 3 gave no clox timing: every clox run exited 74 because the plans had CRLF line endings, so clox could not open '../x.lox' plus a carriage return (found and fixed by the lead). Rounds v1, 4 and 5 ran clox with LF plans, so each clox arm now has 3 timed runs and a real interval (low-high over those 3). clox-equality is stable at 0.897 in all arms; the others move by under 2%. The other programs have 3 rounds plus v1.

Verification. A configuration counts as verified only if every run that kept its output verifies; rounds 1 to 3 lost program stdout (BusyBox head has no -c), so their runs give timings only. Tests plant a wrong output to prove this.

More than 5% slower than GCC 5.1.1 (-O2 arm adds clox-fib and tramp3d-v4; clox-method_call is 0.955, inside 5%): fannkuch-redux and clox-equality in every arm. Causes (lead analysis): fannkuch, tiny copy/rotate loops become memcpy/memmove calls (S15-69); tramp3d -O2, inline limits (S15-70); clox (S15-71).

| workload | config | speedup | low | high | GCC 5.1.1 s |
|---|---|---|---|---|---|
| fannkuch-redux | knc-O2 | 0.732 | 0.724 | 0.732 | 1.48 |
| fannkuch-redux | knc-O3-march=knc | 0.733 | 0.731 | 0.733 | 1.48 |
| fannkuch-redux | knc-mphinix | 0.733 | 0.731 | 0.734 | 1.48 |
| tramp3d-v4 | knc-O2 | 0.738 | 0.736 | 0.749 | 3.55 |
| clox-equality | knc-mphinix | 0.897 | 0.897 | 0.897 | 44.29 |
| clox-equality | knc-O3-march=knc | 0.897 | 0.897 | 0.897 | 44.29 |
| clox-equality | knc-O2 | 0.897 | 0.897 | 0.897 | 44.29 |
| clox-fib | knc-O2 | 0.946 | 0.945 | 0.946 | 14.15 |
| clox-fib | knc-O3-march=knc | 0.955 | 0.951 | 0.955 | 14.15 |
| clox-trees | knc-O2 | 0.955 | 0.950 | 0.957 | 36.61 |
| clox-fib | knc-mphinix | 0.955 | 0.954 | 0.955 | 14.15 |
| clox-method_call | knc-O2 | 0.955 | 0.936 | 0.956 | 2.75 |
| clox-trees | knc-mphinix | 0.964 | 0.962 | 0.965 | 36.61 |
| clox-trees | knc-O3-march=knc | 0.964 | 0.962 | 0.966 | 36.61 |
| clox-zoo | knc-O2 | 0.965 | 0.965 | 0.975 | 5.40 |
| clox-method_call | knc-O3-march=knc | 0.970 | 0.970 | 0.971 | 2.75 |
| clox-properties | knc-O2 | 0.971 | 0.965 | 0.971 | 6.56 |
| clox-method_call | knc-mphinix | 0.971 | 0.971 | 0.971 | 2.75 |
| clox-binary_trees | knc-mphinix | 0.988 | 0.986 | 0.995 | 27.27 |
| clox-binary_trees | knc-O3-march=knc | 0.988 | 0.965 | 0.993 | 27.27 |
| clox-zoo | knc-mphinix | 0.990 | 0.989 | 0.994 | 5.40 |
| clox-zoo | knc-O3-march=knc | 0.990 | 0.986 | 0.995 | 5.40 |
| clox-binary_trees | knc-O2 | 0.990 | 0.985 | 0.995 | 27.27 |
| clox-properties | knc-O3-march=knc | 0.994 | 0.992 | 0.994 | 6.56 |
| clox-properties | knc-mphinix | 0.994 | 0.990 | 0.994 | 6.56 |
| clox-invocation | knc-O2 | 1.008 | 1.003 | 1.009 | 4.93 |
| bullet | knc-O2 | 1.021 | 1.017 | 1.024 | 62.95 |
| nbody | knc-O2 | 1.026 | 1.026 | 1.028 | 2.07 |
| clox-invocation | knc-mphinix | 1.027 | 1.026 | 1.028 | 4.93 |
| clox-invocation | knc-O3-march=knc | 1.027 | 1.026 | 1.028 | 4.93 |
| clox-instantiation | knc-O2 | 1.030 | 1.026 | 1.031 | 10.53 |
| bullet | knc-O3-march=knc | 1.042 | 1.037 | 1.044 | 62.95 |
| clox-instantiation | knc-O3-march=knc | 1.048 | 1.044 | 1.048 | 10.53 |
| clox-instantiation | knc-mphinix | 1.048 | 1.044 | 1.049 | 10.53 |
| bullet | knc-mphinix | 1.050 | 1.047 | 1.056 | 62.95 |
| nbody | knc-O3-march=knc | 1.067 | 1.067 | 1.068 | 2.07 |
| nbody | knc-mphinix | 1.067 | 1.066 | 1.068 | 2.07 |
| spectral-norm | knc-O2 | 1.084 | 1.082 | 1.086 | 2.33 |
| spectral-norm | knc-O3-march=knc | 1.170 | 1.168 | 1.172 | 2.33 |
| spectral-norm | knc-mphinix | 1.174 | 1.173 | 1.176 | 2.33 |
| tramp3d-v4 | knc-O3-march=knc | 1.484 | 1.476 | 1.504 | 3.55 |
| tramp3d-v4 | knc-mphinix | 1.530 | 1.521 | 1.555 | 3.55 |
