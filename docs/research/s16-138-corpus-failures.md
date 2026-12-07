# S16-138 corpus correctness triage

## S3 Phantom, Sedov

S16-129 reported different non-comment rows in `sedov01.ev`. Its log
preserved the comparison verdict only. In Phantom v2026.0.1,
`src/main/evolve_utils.F90:213` passes simulation time and timestep to
`write_evfile`. The fields registered in `src/main/evwrite.f90:109` and
written at line 403 are simulation diagnostics, including energies,
momentum, density and centre of mass. CPU and wall times go to the run log
in `evolve_utils.F90:421`.

With each setup's inputs held fixed, the two solvers produced identical
event files on the card. Swapping just the par60 `setup_sedov.o` into the
serial setup reproduced the fully parallel build's output. The setup used
`npartx = 20`, a close-packed lattice and no shuffling. At simulation time
0.00125 the printed total momentum changed from 1.5949956736e-18 to
9.4392513363e-19, and angular momentum from 1.0218897622e-20 to
4.5399761448e-21. Only total momentum differed on the two later rows.
The printed energy and density columns were identical at every sampled
time. The physics columns agreed to round-off in this run.

GCC-KNC 16.2.0-5 at `-O2 -march=knc -ftree-parallelize-loops=60`
outlined five loops in `setpart`. The build used eight-byte default real
and double with no associative-math flag. All five loops have zero reductions.

| Fortran line | parloops loop | Operation |
| --- | --- | --- |
| 104 | 1 | Zero the particle counts by type. |
| 108 | 2, 8 | Fill the mass array with one computed mass (general stride and unit stride, respectively). |
| 121 | 5 | Zero the components of one particle inside the outer particle loop. |
| 135 | 6 | Multiply each particle's internal energy, `vxyzu(4,i)`, by the common reciprocal. |

The pass rejected the live-out `toten` of outer loop 4 (lines 120–132).
The optimized tree retains the ordered multiply and add on one thread.
The normalization loop at line 135 instead has an invariant scalar input,
`1/toten`. When there are at least 6000 particles, par60 stores that
reciprocal to a binary64 field before calling `GOMP_parallel`. The worker
loads it with `fldl`. The serial assembly goes straight from the x87
divide to the strided multiply loop, keeping the reciprocal in a register
until after the products have been stored.

The card dump comparison found a one-ULP difference in initial internal
energy (`u`) on 40 of 10,560 particles. Positions, velocities and every
other compared particle field were bitwise identical. The first difference
was at particle 2851, from `3FA76C1A7705F2E7` to `3FA76C1A7705F2E6`.
Adding just a binary64 store and reload immediately after the reciprocal
division in the serial setup made every compared field match the outlined
setup bit for bit.

The owner confirmed mechanism (b) on 2026-12-01. The extra rounding is
IEEE-valid under ADR-0003 point 6. The ordered sum and particle updates
are correct, so this result requires no compiler fix. ADR-0022 category A
and the exact-x87 default retained by S16-70 still require bitwise
self-equivalence. For the corpus, add an S3-specific known-deviation rule
that permits at most one ULP in the setup dump's `u` field, or have the
reach harness report S3 as “IEEE-valid differs”. The one-ULP bound applies
to this setup comparison.

Build the standalone Fortran reproducer `s16-138/normalize.f90` with
GCC-KNC at `-O2 -march=knc`, with and without
`-ftree-parallelize-loops=60`. Supply `4 6000 10 3` on stdin. The last
particle's binary64 bits were `3FD3333333333333` for serial and
`3FD3333333333334` for par60 on the card. Both x86-64 GFortran 14.4.0
builds printed the par60 value at `-O2`. The host parallel build also
outlined the scaling loop. Upstream GCC 16 Fortran was unavailable on
this host.

## N5 TheAlgorithms C++, Floyd–Warshall

The serial KNC run aborted with exit 134. The same unmodified source
(`3700c8209162cc4f6ff1bf47c5601e63675f5448`) and original `graph.in`
(144 vertices, 576 edges) also aborted with exit 134 on x86-64 Cygwin
G++ 14.4.0 at `-O2 -std=gnu++17`. The bundled compiler has no libasan.

In `dynamic_programming/floyd_warshall.cpp`, `main` passes its graph by
value to `FloydWarshall`. The implicit copy shares the row pointers and
the pointer array. On return the parameter's destructor frees both. The
caller's destructor then reads freed row pointers and tries to free the
storage again. This is an ownership bug in the pinned program.

The N5 build recipe changes the parameter to `const Graph&` in the build
copy. The routine reads the graph and updates its own distance matrix.
On the same host and input the patched program exited 0. All output bytes,
including the 144-by-144 matrix, matched the original output before abort.
The rebuilt KNC programs passed lint, exited 0 on the card and produced
byte-identical `distances.out`.

The original card evidence is in `.work/_shared/S16-129/card-results/{S3,N5}.log`.
The crossed S3 and patched N5 card runs are in `.work/_shared/S16-138/{S3,N5}.log`.
The reduced and full-dump S3 comparisons are in `.work/_shared/S16-138/S3-factor.log`.
The compiler dumps and assembly are in the worktree's `.scratch/sedov/`.
Host and staging logs are under `.work/_shared/S16-138/run-state/logs/`.

- `n5_host_original-20261201-200852.log`
- `n5_host_fixed-20261201-201123.log`
- `n5_stage-20261201-201046.log`
- `s3_link-20261201-201200.log` (includes the parallel object selection)
- `s3_lint-20261201-201323.log`
- `sedov_dumps-20261201-202126.log`
- `sedov_factor_lint-20261201-202539.log`
- `normalize_host-20261201-202415.log`
