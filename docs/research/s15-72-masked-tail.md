# S15-72: masked vector epilogues at small trip counts

Reproducer (written for this ticket, not an S15-62 or held-out unit): `tools/s15_72/kern.c`, one solver-like
step per call with N-length loops (error weights, copy, axpy, weighted max-norm, scale and unscale) and a
triangular NQ*N predictor and retract (NQ = 3), pointers not restrict, arrays one double off 64-byte alignment.
`tools/s15_72/main.c` times 7 blocks of 20000 calls per N and prints the median ns per call.
Builds: `tools/s15_72/stage.py` (reproducer) and `tools/s15_72/breadth.py` (S15-62 dlsoda-time, breadth only).

## Mechanism (host asm, knc head 7820a5f9320)

For N below 8 every N loop goes straight to the masked V8DF epilogue. Its entry costs: the WHILE_ULT mask
(about 16 GPR instructions, branch-free min, then a byte-to-word copy through the stack), the invariant
broadcast from x87 through the stack (`fstpl`, `vbroadcastsd`, then a redundant `vpermf32x4` and swizzle),
the alias-versioning test, and per access one `vgatherdpd`/`vscatterdpd` with its `jknzd` retry. Six of
the nine loops are also versioned for aliasing.

## Model (knc-twin 0.4.0, card-7120-measured, core scale, 1 context; from_binary on the card binaries)

Cycles per call of `step`, 21 calls with the first one cold included. Every number is
`unvalidated_scenario_estimate` (no validated shape covers this code); assumptions as printed: calls_table
without caller cost, fixed_level memory, code resident in L1I, gather/scatter one line per execution
(gather 7 cycles per line measured S6-03; scatter 11.2 cycles per line measured 2026-11-16).

| N | -O2 | -fno-tree-vectorize | -fno-tree-loop-vectorize | -fno-tree-slp-vectorize | gather replaced by unguarded unpack/pack (hand edit, lower bound) | this branch -O2 |
|---:|---:|---:|---:|---:|---:|---:|
| 1 | 1240 | 704 | 704 | 1275 | 1193 | 1477 |
| 2 | 1371 | 1044 | 1044 | 1406 | 1258 | 1542 |
| 3 | 1540 | 1360 | 1360 | 1575 | | 1683 |
| 4 | 1493 | 1595 | 1595 | 1528 | | 1636 |
| 5 | 1674 | 1939 | 1939 | 1709 | 1605 | 1889 |
| 8 | 1080 | 2815 | 2815 | 1078 | 1078 | 1101 |
| 15 | 2507 | 5056 | 5056 | 2511 | 2376 | 2647 |
| 24 | 1809 | 7725 | 7725 | 1807 | 1807 | 1830 |
| 64 | 3596 | 20000 | | | | 3617 |

(The hand-edit column used gcc-knc-16.2.0-5 asm; its -O2 numbers equal the knc head's.)

Reading: the loop vectorizer is the whole loss at N <= 3 (SLP off changes little); break-even is near N = 4.
Replacing gather/scatter even with no guard at all removes only about a third of the N = 2 gap (1371 to 1258
against 1044), because a one-line gather costs about what C6 measured (gather plus scatter about 6 ticks over
aligned masked moves). The safe forms need a guard: the per-lane test (8 GPR instructions) was predicted at
1473, the page test now on the branch at 1542 (its mask also lands on the stack, so each move reloads it).
So the model says the code fix cannot reach "within 5% of -fno-tree-vectorize at N = 2"; the remaining cost
is the vector-path entry, which only a scalar path for small N removes. The card decides between variants
closer than about 20%.

## Card job (staged, not run)

`.work/_shared/S15-72/card/`: reproducer builds base-{O2,novec,noloopvec,noslp} (knc head) and fix-O2 (this
branch), 5 launches each in alternating order; then dlsoda-time donor / knc head / this branch, 5 launches
each of dlsoda-vdp (`1 2 50`) and dlsoda-linear (`2 5 50`). About 5 minutes, serial, one core.

```text
python tools/card_run --benchmark --timeout 1200 --file-list .work/_shared/S15-72/card/s1572.list .work/_shared/S15-72/card/all.sh > .work/_state/s15-72-card/s1572.out
```

Output: `R <build> <launch> <N> <ns per call> <mean result> <checksum>` lines, then S15-62's `S62*` lines.

## Small-N scalar arm (lead's answer 2026-11-20 09:55: experiment behind a --param, default off)

The arm uses the existing `--param=vect-partial-vector-usage=0` (KNC's default is 1, set in i386-knc.cc), so
no compiler change: no masked epilogue, so N below 8 skips the vector loop and runs the scalar loop, and every
remainder is scalar too. A param that keeps masked remainders and only routes N below a threshold to the scalar
loop would need the shared vectorizer's versioning threshold (tree-vect-loop.cc, lowest epilogue threshold);
not built unless this arm wins.

knc-twin, same setup as above (branch compiler, `s1572-arm-scalar`), cycles per call:

| N | 1 | 2 | 3 | 4 | 8 | 15 | 24 | 64 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| scalar arm | 709 | 1047 | 1185 | 1325 | 1102 | 2681 | 1789 | 3576 |

Prediction: matches -fno-tree-vectorize at N <= 2, beats both -O2 and -fno-tree-vectorize at N = 3-4, and
loses about 7% to -O2 at N = 15 (7 scalar remainder iterations). Second card job (about 3 min, serial):

```text
python tools/card_run --benchmark --timeout 900 --file-list .work/_shared/S15-72/card/s1572b.list .work/_shared/S15-72/card/run.sh plan-s1572b > .work/_state/s15-72-card/s1572b.out
```

Builds arm-O2, arm-scalar, arm-novec (all on this branch's compiler), 5 launches each, alternating order.

## Card results (2026-11-20 11:24-11:29 EST, `.work/_state/s15-72-card/s1572.out`, `s1572b.out`)

Reproducer, median ns per call over 5 launches (each launch already the median of 7 blocks); jobs 1 and 2
ran back to back, base = knc head, fix and arm = this branch's compiler:

| N | base -O2 | base novec | base noloopvec | base noslp | fix -O2 | arm scalar (pvu=0) | arm novec |
|---:|---:|---:|---:|---:|---:|---:|---:|
| 1 | 900.7 | 565.9 | 566.0 | 924.4 | 1110.5 | 584.8 | 568.0 |
| 2 | 962.4 | 748.5 | 750.2 | 987.4 | 1163.2 | 810.9 | 748.4 |
| 3 | 1124.8 | 922.8 | 922.9 | 1148.2 | 1275.9 | 925.0 | 924.0 |
| 4 | 1108.2 | 1023.0 | 1028.5 | 1135.1 | 1268.9 | 1043.3 | 1027.8 |
| 8 | 917.7 | 1667.5 | 1668.0 | 920.1 | 917.6 | 949.7 | 1668.1 |
| 9 | 1467.3 | 1849.2 | 1850.3 | 1471.6 | 1663.1 | 1171.1 | 1847.2 |
| 12 | 1613.1 | 2303.0 | 2302.2 | 1616.5 | 1762.9 | 1572.4 | 2300.0 |
| 13 | 1742.8 | 2484.6 | 2484.3 | 1748.9 | 1916.9 | 1756.6 | 2484.0 |
| 15 | 1919.7 | 2839.2 | 2838.6 | 1924.1 | 2068.5 | 2028.8 | 2840.8 |
| 17 | 1801.8 | 3121.0 | 3121.6 | 1803.2 | 1996.2 | 1496.8 | 3123.0 |
| 23 | 2235.1 | 4115.3 | 4113.8 | 2237.6 | 2432.9 | 2332.6 | 4112.2 |
| 24 | 1534.7 | 4211.5 | 4213.7 | 1539.0 | 1538.2 | 1504.9 | 4214.4 |
| 64 | 2832.1 | 10574.8 | 10573.0 | 2837.2 | 2834.3 | 2802.7 | 10572.2 |

dlsoda-time, median ms per warm solve (245 each, counts identical in every build: vdp 695/1365/30, linear
105/225/3): vdp donor 2.245, knc head 2.863 (1.275x donor), fix 3.123 (1.091x head); linear donor 1.556, knc
head 1.025, fix 1.068 (1.042x head).

- The unpack change loses everywhere it applies (N=2 +21%, dlsoda-vdp +9.1%, dlsoda-linear +4.2%):
  drop it (lead's rule). The twin had the direction right.
- The loop vectorizer is the whole loss (noloopvec = novec; noslp = O2 within 3%).
- Scalar arm: wins at N <= 3 against -O2 (N=2 811 vs 962, N=3 925 vs 1125) but stays 8.3% over novec at N=2.
  Masked remainders win only for remainders 6-7 (N=15 +5.7%, N=23 +4.4% for scalar); scalar remainders win
  at remainders 1-4 (N=9 -20%, N=17 -17%). N=64 no loss (-1.0%).

## Threshold param (lead's answer 2026-11-20 11:33): card job 3, T in {4, 6, 8}

`--param=vect-masked-epilogue-min-niters=T` (GCC branch s15/S15-72; -march=knc default 6, other
targets 0): a masked epilogue loop with fewer than T leftover iterations (the whole loop when the vector loop is
skipped) runs the scalar copy instead. Built in GCC slot 2 and installed at `.work/_shared/gcc-knc-16.2.0-2`
(slot 1's checkout cannot be read by Cygwin git, owner matter). T1 `knc-masked-tail-threshold.c`: green at the
default, red at T=0 (no scalar `fmul` in either function), so the test pins the change.

Arms, all from the slot-2 prefix: T=0 (the masked-always code of the knc head), T=4, T=6 (default, no flag),
T=8, and -fno-tree-vectorize on the reproducer (5 launches each, alternating order); dlsoda-vdp and
dlsoda-linear with GCC 5.1.1, T=0, 4, 6, 8 (5 launches each, alternating). One job, about 8 min, serial:

```text
python tools/card_run --benchmark --timeout 1500 --file-list .work/_shared/S15-72/card/s1572t.list .work/_shared/S15-72/card/all-thr.sh > .work/_state/s15-72-card/s1572t.out
```

ICE sweep (slot 2 build at T=6, `tools/torture_compile.py --jobs 4`, 2026-11-22 11:15-12:51 EST, 96.6 min, 8012
measurements): no ICE and no hang at O0, O2, O2-g or O3. There are 20-21 compiler errors per level, all of them the
known target cases (inline asm, MIPS cop, dll and similar), plus 2 user inline asm rejections. The run stalled for
about an hour on a spinning Cygwin child (the S15-76 issue) and then finished. One O2-g entry, pr108688-1.c, is
counted as a compiler error with an empty log, which is the stalled child. It and pr108639.c compile cleanly by hand
at -O2 -g. The T=4 default changes only that one constant.

## Card job 3 results (2026-11-22 16:33-16:37 EST, `.work/_state/s15-72-card/s1572t.out`)

Reproducer, median ns per call over 5 launches. Spread between launches is below 1% (N=2 T=6: 1040-1049; N=5 T=6:
1505-1511), and checksums are identical in every build:

| N | novec | T=0 | T=4 | T=6 | T=8 |
|---:|---:|---:|---:|---:|---:|
| 1 | 609.0 | 972.5 | 825.5 | 824.0 | 791.0 |
| 2 | 805.7 | 1039.2 | 1038.2 | 1047.2 | 1049.6 |
| 3 | 1000.7 | 1212.4 | 1199.2 | 1199.2 | 1171.9 |
| 4 | 1106.3 | 1195.6 | 1279.8 | 1324.7 | 1278.8 |
| 5 | 1303.8 | 1358.5 | 1435.6 | 1509.9 | 1523.8 |
| 7 | 1681.5 | 1587.3 | 1676.2 | 1709.9 | 1861.2 |
| 9 | 1991.4 | 1580.4 | 1466.5 | 1467.0 | 1451.1 |
| 12 | 2476.6 | 1736.3 | 1850.5 | 1893.8 | 1871.3 |
| 13 | 2671.8 | 1876.5 | 1986.8 | 2061.6 | 2097.2 |
| 15 | 3057.1 | 2065.5 | 2189.4 | 2224.4 | 2400.5 |
| 21 | 4049.0 | 2217.8 | 2327.5 | 2399.5 | 2440.5 |
| 23 | 4423.5 | 2404.8 | 2526.7 | 2566.9 | 2741.8 |
| 64 | 11376.5 | 3050.8 | 3091.6 | 3093.7 | 3093.5 |

dlsoda-time, median ms per warm solve (245 each; counts are identical in every build: vdp 695/1365/30, linear
105/225/3):

| unit | GCC 5.1.1 | T=0 | T=4 | T=6 | T=8 |
|---|---:|---:|---:|---:|---:|
| vdp | 2.418 | 3.100 (1.282x) | 2.782 (1.151x) | 2.759 (1.141x) | 2.674 (1.106x) |
| linear | 1.675 | 1.107 | 1.026 | 1.024 | 1.030 |

- On dlsoda every T helps: at T=6, vdp is 0.890x of T=0 and linear 0.925x. T=8 is a further 3% better on vdp,
  but dlsoda is not the unit to tune on.
- On the reproducer, the scalar copy wins only at N=1 and at remainder 1 (N=9, N=17: -7%). At N=2 and N=3 nothing
  changes. At N=4-7 and at remainders 4-7 it loses to T=0 (T=6: N=5 +11%, N=13 +10%, N=15 +8%, N=21 +8%).
  N=64 is +1.4%.
- This does not match job 2, where the whole-loop scalar arm (vect-partial-vector-usage=0) gave N=2 at 1.08x
  novec and N=9 at -20%. Here N=2 stays at 1.30x novec for every T. So the acceptance "N=2 within 5% of novec" is
  not met by any T, and the scalar copy reached through the versioned epilogue is not the same code as the pvu=0
  scalar loop. For N=2 the entry path is short: alias distance test, n-1 <= 6, leftover-1 <= T-2, then the x87
  loop. The remaining cost is somewhere else in the vector build and has not been located.
- Choosing among 4, 6 and 8 by the reproducer: T=4 beats T=6 beyond noise at N=4, 5, 12, 13, 20 and 21 (2-5%), and
  is equal to it on dlsoda (within 1%). T=8 is the worst on the reproducer.

## Decision (lead, 2026-11-22): T=4

-march=knc now defaults to `--param=vect-masked-epilogue-min-niters=4`. On the card this is T=4 above: dlsoda-vdp
2.782 ms (1.151x GCC 5.1.1, 0.897x of T=0), dlsoda-linear 1.026 ms (0.927x of T=0), reproducer N=64 +1.3%.
The N=2 gap remains open: the reproducer at N=2 is 1038 ns against 806 for -fno-tree-vectorize (1.29x, where the
acceptance asks for 1.05x). The threshold leaves N=2 unchanged at every T. The cause is not this epilogue entry,
which is short at N=2, and goes to a separate ticket.
