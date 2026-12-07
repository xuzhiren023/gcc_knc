# S15-83: serial code into a KNC shape (card 2026-11-22 EST, 7120, ECC off, Turbo off)

Which loops of ordinary serial programs does GCC-KNC's automatic parallelization take, why does it refuse the
rest, and what would each compiler change unlock with exact results? Tool `tools/s15_83.py`. Tables, class rules,
per-program shares, seconds per arm and hot loops: `.work/_shared/S15-83/` (`detail.md`, `report.md`, `census.md`).

**Failures first (4 arms).** NPB-MG with Graphite (`-floop-parallelize-all`, all three N) prints
"Error is 0.2008485979250E-12" where serial prints 0.1977157775067E-12: an exact-results bug of that flag (the
program's own check still passes). NPB-CG at 120 threads: one launch was cut at 90 s and showed no output (its
other two took 29.5 and 28.7 s; serial launches in that job ran 27.9 to 60.8 s), cause not established. All
other arms equal serial byte for byte, arrays identical; no arm is unverified.

**Method.** 25 programs (S15-63 whole programs, M5 development units; no held-out unit), no `-fopenmp`, no
fast-math flag. Arms: `-O3 -march=knc`; plus `-ftree-parallelize-loops=N`; plus Graphite; N = 60, 120, 240.
`-ftree-loop-distribution` is already on at `-O3`, so "forced" is not an arm. Refusal classes come from the
parloops dump of a build with the cost model at its minimum; `indirect` is the dump's proxy for indirect access
("not affine"), of which the ticket's mixed loop is one kind. Run time: one SIGPROF-sampled serial launch per
workload, each sample given to the smallest loop holding its line. Shares are means with each program counted
once (23 profiled; Q1 and Q6 run under 25 ms). A loop's class is its first refusal, so each share is an upper
bound for the change that removes it; a line in a taken loop and in its serial copy counts as taken.

**Where the time is (class at N=60).** alias 20.9%, exit 13.9%, libraries and kernel 13.2%, other 13.1% (carried
scalars and real dependences: nbody 96%, NPB-EP 54%, NPB-MG 59%), already parallelized 12.3%, fp_reduction 11.5%,
code outside loops 8.3%, indirect 3.7%, cost 2.0%, call 1.2%.

**What autopar gains today.** spectral-norm 14.5x at 60 threads (2.138 s to 0.147 s), STREAM 1.95x, PB-atax
1.34x (its initialization), Q2 1.32x. At 60 threads the rest are within 2% of serial, except PB-cholesky,
PB-ludcmp and NPB-CG (+5 to +8% with no hot loop taken: their run-to-run noise). Losses: every binary linked for
autopar pays 24 to 34 ms at start, taken loop or not (Q1 23 to 51 ms, Q4 46 to 77 ms; the cause is inferred to
be libgomp start-up, not profiled); zlib 0.85 and PB-gemm 0.87 at 240 threads. bullet and tramp3d-v4 spend 17%
and 13% in loops the build parallelized and gain nothing, as the run-time guard (N x 100 iterations) would
give for short loops (not checked per loop). Graphite takes more loops (282 messages against 132) and is never better: spectral-norm falls to 0.90
of serial, PB-heat-3d 0.93, and NPB-MG is wrong.

**Recommendation, ranked by run-time share.**
1. Run-time alias check with a serial fallback: up to 20.9% (PB-cholesky 96%, gemm 83%, jacobi-2d 79%, heat-3d
   67%, ludcmp 64%, fannkuch 37%, tramp3d 23%). No risk to results. Medium; the vectorizer already versions.
2. Outer-loop parallelism that keeps the inner ordered sum serial (S15-91): up to 11.5% plus part of `other`.
   NPB-CG 97% and HPCG's SpMV 28% sit in a row loop refused as `indirect` although only its reads are indirect;
   NPB-MG and NPB-EP in loops refused for a carried scalar. Exact while each row's sum keeps its order. Large.
3. KNC cost model and start cost: 2.0% legal and not taken, plus the losses above (guard by work, not
   iterations; no 30 ms for a program that never forks). Small to medium. Needed before default-on in `-mphinix`.
4. Privatized integer histograms for `indirect` updates: up to 3.7% (NPB-IS's key counts, 48% of it). Integers only.
5. Purity inference for calls: 1.2% here (the knc-boinc loop needs it, and then a map and ordered-step split).
Out of reach with exact results: `exit` (clox 83%, SQLite 53%, zlib 46%), real dependences, library time.

**Thread count.** One fixed N = 60 (one thread per core) for `-mphinix`: it is the best or tied arm in every
program with a taken hot loop. Compute-bound: spectral-norm 14.5x / 9.9x / 9.3x at 60 / 120 / 240. Memory-bound:
STREAM 1.95 / 1.91 / 1.85, PB-atax 1.34 / 1.11 / 0.96. Regions here are short, so region entry cost and threads
per core are not separated; a run-time choice (S15-88) has no case in this corpus that 120 or 240 wins, and
`OMP_NUM_THREADS` does not apply: autopar passes N to the runtime at compile time.
