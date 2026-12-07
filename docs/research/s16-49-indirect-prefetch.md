# S16-49 indexed prefetch on Knights Corner

**Keep indexed prefetch opt-in at ordinary `-O3`, outside Milestone C.** Frozen GCC `7fabe5e308c` emitted no indexed hint for the five kernels. None of 175 serial programs gained hints at `-O3`. At `-O2`, only `llvm.Misc.oourafft` gained hints. Its two affected functions grew by 1,904 and 2,007 bytes, linked text by 3,968 bytes and median compile time by 6.5%.

For 512 cold keys on one 7120 context with 4 KiB pages, outstanding misses limited the knc-twin 0.4.0 model. Conditional bounds were 6,396 and 22,304 cycles at 8 KiB and 8 MiB. Predicted explicit-lookahead speedups were 1.10× and 4.29×, measured after eviction at 1.56× and 2.20×. The twin reported `ok`, `unvalidated_scenario_estimate` and no unsupported instructions. Across eight placements the resident loss followed the enabled loop (on/off 1.0936, 1,019/1,020 enabled and 934/934 disabled PC samples in the loop). A private fallback recovered the loss. S16-53 tracks its unexplained cause.

At fixed GCC `07e5ebfa633`, all outlined sums were exact. Across 21 observations per arm, 8/32 KiB on/off was 0.996446/0.995427 (limit 1.02), and 8 MiB off/on was 5.149019× (minimum 5.12×, previously 5.152610×). At 8 KiB, 476/477 enabled samples hit the private loop. The original application matrix at `74db4ce9402` compared enabled, disabled, frozen and GCC 5.1.1 at `-O3`. All 30 cells matched the one-worker GCC 5.1.1 output. Each pair below gives enabled/disabled median time on verified **4 KiB / 2 MiB** pages over five rotating-order rounds.

| Workers on one core | NPB-IS | Hash join | Random updates | BFS | CSR |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | 0.99712 / 1.00113 | 1.00341 / 0.99995 | 0.19593 / 0.13437 | 1.01944 / 1.01902 | 0.99882 / 1.00629 |
| 2 | 0.99412 / 1.00033 | 1.00117 / 0.99913 | 0.31356 / 0.24419 | 0.94477 / 1.00374 | 0.99976 / 1.01109 |
| 4 | 0.99555 / 1.00055 | 0.99292 / 0.99926 | 0.61712 / 0.45207 | 1.04880 / 0.99686 | 0.99366 / 1.00097 |

Fixed random-update speedups at 1/2/4 workers were 5.153793×/3.191216×/1.608391× on 4 KiB pages and 7.490086×/4.096529×/2.205343× on 2 MiB pages, all exact and within 1% of the original. Only the one-worker 2 MiB paired ranges were disjoint (+0.65%). CSR retained its hint with at most 1.11% slowdown. The original four-worker BFS slowdown fell to 1.02% on confirmation. Native K&R exit changed from 1 to 0, and the prior-prototype variant exited 0. Against `b411cad524a`, x86 at both `-O2` and `-O2 -mavx512f` gave 1,962 identical outputs, zero differences, 41 known paired failures and zero runner errors per configuration. The model table, timings and disassembly are in `.work/_shared/S16-49/notes/s16-49-indirect-prefetch-full.md`, the card driver in `.work/_shared/S16-49/bench/probe.c`.
