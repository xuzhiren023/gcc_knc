# S16-61 — One-worker occupancy tuning at -O3

**Keep `--param=knc-threads-per-core` at its default of 4.** On 17 development programs with exact GCC-KNC outputs, the median program took 1.0021 times as long with the parameter set to 1. Six program medians favored 1. Only PB-gemm and PB-atax improved by more than 2% (3.42% and 3.59%). SQLite was 2.31% slower, with separated ranges. NPB-MG was effectively tied. Serial variability prevents a reliable conclusion for NPB-CG.

## Native measurements

The November 28–29, 2026 card jobs used the S15-90 large serial inputs. Each exclusive job pinned one worker to the first allowed CPU. All jobs retained their boot ID and reported no overlap or foreign process. Both slot arms used GCC-KNC `443b2c322f7` at `-O3 -march=knc`, changing only the occupancy parameter. The references were frozen GCC-KNC `7fabe5e308c` and GCC 5.1.1 at `-O3`. The correctness pass preceded five rounds with rotating arm order. Every timed slot and frozen launch matched the frozen result.

Each cell gives median launch-to-exit wall seconds [minimum, maximum]. The last column divides the density-1 median by the density-4 median. The headline weights each program equally. A dagger marks GCC 5.1.1 output that differed from frozen, including cases where the program passed its own verifier.

| Program | Density 4, s | Density 1, s | Frozen, s | GCC 5.1.1, s | 1 / 4 |
| --- | ---: | ---: | ---: | ---: | ---: |
| PB-gemm | 0.8949 [0.8901, 0.9034] | 0.8643 [0.8627, 0.8765] | 0.8994 [0.8927, 0.9061] | 2.4045 [2.4017, 2.4181] | 0.9658 |
| PB-atax | 0.4736 [0.4677, 0.4760] | 0.4566 [0.4552, 0.4616] | 0.4790 [0.4782, 0.4834] | 1.5035 [1.5018, 1.5119] † | 0.9641 |
| PB-cholesky | 4.3518 [4.3250, 4.3644] | 4.4159 [4.3907, 4.4850] | 4.4442 [4.4022, 4.4879] | no timed samples | 1.0147 |
| PB-ludcmp | 11.2998 [10.6797, 11.6437] | 11.6381 [10.5152, 12.2449] | 11.3896 [9.4020, 11.7266] | 53.2394 [53.2394, 53.2394] † (1/5) | 1.0299 |
| PB-jacobi-2d | 0.6915 [0.6878, 0.6931] | 0.6926 [0.6888, 0.6938] | 0.6958 [0.6913, 0.6971] | 1.5395 [1.5369, 1.5438] † | 1.0016 |
| PB-heat-3d | 0.3827 [0.3814, 0.3829] | 0.3841 [0.3836, 0.3873] | 0.3857 [0.3843, 0.3869] | 1.1305 [1.1289, 1.1354] | 1.0036 |
| NPB-IS | 11.5077 [11.5035, 11.5078] | 11.5466 [11.5447, 11.5525] | 11.5556 [11.5536, 11.5568] | 13.0872 [13.0840, 13.0901] | 1.0034 |
| SQLite | 3.5033 [3.4594, 3.5099] | 3.5840 [3.5299, 3.6401] | 3.5659 [3.5550, 3.6365] | 3.7422 [3.6967, 3.7558] | 1.0231 |
| Q1 | 0.1733 [0.1723, 0.1757] | 0.1731 [0.1727, 0.1738] | 0.1743 [0.1734, 0.1746] | 0.1639 [0.1624, 0.1680] † | 0.9986 |
| Q2 | 9.8692 [9.8669, 9.9192] | 9.8903 [9.7845, 9.8941] | 9.9210 [9.8281, 9.9223] | 17.4233 [17.4212, 17.4399] | 1.0021 |
| Q4 | 0.5464 [0.5461, 0.5491] | 0.5443 [0.5418, 0.5486] | 0.5454 [0.5431, 0.5497] | 0.5454 [0.5406, 0.5480] | 0.9962 |
| Q6 | 0.9241 [0.9063, 0.9340] | 0.9221 [0.9056, 0.9448] | 0.9254 [0.9077, 0.9276] | 0.9273 [0.9009, 0.9431] | 0.9978 |
| STREAM | 7.4194 [7.4043, 7.4227] | 7.5202 [7.5181, 7.5228] | 7.4151 [7.4128, 7.4291] | 24.4037 [24.3891, 24.4087] | 1.0136 |
| zlib | 1.2264 [1.2228, 1.2355] | 1.2377 [1.2358, 1.2400] | 1.2266 [1.2245, 1.2313] | 1.3221 [1.3204, 1.3275] | 1.0092 |
| MilkyWay-Nbody | 148.6569 [148.6439, 148.8077] | 148.6962 [148.6539, 148.8407] | 153.3143 [153.3044, 154.8964] | 152.7335 [152.7265, 152.8414] | 1.0003 |
| NPB-CG | 44.6860 [28.0004, 77.5958] | 50.3604 [37.7277, 70.4183] | 28.9833 [27.9250, 64.7570] | 29.7815 [29.5514, 32.5231] † | 1.1270 |
| NPB-MG | 21.2539 [21.2378, 21.2728] | 21.2500 [21.2247, 21.2573] | 21.2703 [21.2447, 21.2914] | 34.4009 [34.3889, 34.4280] † | 0.9998 |

The GCC 5.1.1 cholesky launch exceeded 36 s in the correctness pass. On ludcmp its first timed launch completed with different output and the second exceeded 54 s. The single completed time is shown. NPB-EP and HPCG had no completed captures at this decision. The aggregate covers 17 of the 19 staged one-worker programs.

## Interpreting the differences

**NPB-CG.** Compare both slot arms within each round. Density 1 was slower in rounds 1, 2 and 4 and faster in rounds 3 and 5. The median paired ratio was 1.127, with a range of 0.486–2.354. In round 5, density 1 took 44.65 s, density 4 took 50.27 s and frozen took 30.98 s. Comparing density 1 with frozen in that round would reverse the direction of the density-1 versus density-4 comparison. The frozen compiler itself ranged from 27.93 to 64.76 s. S16-65 also observed two serial timing modes, and S16-84 is investigating them. These five rounds cannot isolate the cause of the 12.70% median difference.

| CG round | Density 4, s | Density 1, s | Frozen, s | Paired 1 / 4 |
| ---: | ---: | ---: | ---: | ---: |
| 1 | 29.9173 | 70.4183 | 27.9250 | 2.3538 |
| 2 | 28.0004 | 59.4119 | 28.9833 | 2.1218 |
| 3 | 77.5958 | 37.7277 | 28.1088 | 0.4862 |
| 4 | 44.6860 | 50.3604 | 64.7570 | 1.1270 |
| 5 | 50.2658 | 44.6462 | 30.9822 | 0.8882 |

**NPB-MG.** The ratio of medians was 0.9998. The paired ratios ranged from 0.9979 to 1.0009, with a median of 0.9989. The five rounds provide no material gain from changing the default.

**Other losses above 2%.** SQLite was slower at density 1 in all five rounds, with paired ratios of 1.006–1.052. Its linked interpreter function, `sqlite3VdbeExec`, grew by 309 bytes and contained eight static `vpaddsetcd` instructions versus four and thirteen `vprefetch0` instructions versus eleven. The run did not isolate which instructions cost time. PB-ludcmp's 2.99% median loss fell inside overlapping ranges. Its paired ratios were 0.931–1.131, with two rounds favoring density 1 and three favoring density 4.

## Model and schedule

For PB-gemm the pre-run model used the linked inner loop at fixed row and reduction indices, with 512 double-precision column updates and one active context. The density-4 loop executes one vector FMA per back edge. The density-1 loop executes two and halves the back-edge count. Both read 8 KiB and write 4 KiB of useful row data.

| knc-twin 0.4.0, core cycles per row | Density 4 | Density 1 |
| --- | ---: | ---: |
| Conditional issue-spacing lower bound | 641 | 639 |
| Predicted completion | 1,345 | 1,217 |

The `card-7120-measured` simulation returned `ok` with exact functional output and no unsupported forms. It assumes fixed L1 hits, aligned rows and resident instructions. Spacing and dependencies limited both schedules. The density-1 trace also incurred store interlocks. Its predicted time ratio of 0.905 is an unvalidated regional estimate within the model's decision band. The whole-program time ratio was 0.9658. The card measurement includes work outside the modeled loop, and the loop's time share is unknown.

In `row_products` from the existing `tests/t1/knc-scheduler-cmp-jump.c`, ordinary `-O3 -march=knc` ran sched2. The x87 addition, compare and jump (instruction IDs 95, 98, 99 in block 13) retained their order in final RTL and assembly. The emitted sequence was `faddp`, `cmpq %rax,%rcx`, `jne .L9`.

## Correctness and scope

The initial CG and MG gates stopped on a printed library-path fragment. Five check-only pairings per program covered each GCC-KNC binary with its own runtime plus both reciprocal swaps of the frozen and density-4 runtimes. All passed NPB verification. Removing exactly one loader-path record left 1,656 identical bytes for CG and 829 for MG in every pairing, including every reported numerical value. A host regression test used the launcher's filter and verified that numerical errors, failed verification messages and unrelated path text survive. Both corrected timing jobs exited 0. Their GCC 5.1.1 outputs differed from frozen and are marked in the table.

Card captures are under `.work/_shared/S16-61/card/out/`. CG and MG use `NPB-CG-timing.txt` and `NPB-MG-timing.txt`. The check-only captures are in the corresponding program subdirectories. The filter test log is `.work/_shared/S16-61/run-state/logs/s16_61_npb_timing_filter-20261129-142543.log`.

The lead's November 29 13:20 EST scope decision closes the default question on this negative result. The occupancy override remains available. No GCC change is proposed. Scheduler-table calibration, a measured-pair red test and a whole-card S15-90 comparison were not performed; this experiment establishes no new latency, pairing or whole-card performance result.
