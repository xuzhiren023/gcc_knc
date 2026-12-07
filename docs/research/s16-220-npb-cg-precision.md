# S16-220 — NPB-CG class E precision difference

The serial class S and A panel runs passed NPB verification on both GCC `55e5302746c` and `16ddee07219`. Their default-precision captures differed in warmup. The captured native values were not retained. The host replay isolated the two sparse row products in `conj_grad`, using the frozen NPB inputs and identical surrounding Fortran code. The parent uses x87 multiplication. The head uses binary64 IMCI multiplication followed by x87 additions in source order. The lead classified this as class E under the 2026-12-03 ADR-0021 correction.

The first differing printed field in the default host replay was the iteration-one residual. Both arms reported `VERIFICATION SUCCESSFUL`. ULP counts below are distances between the parsed binary64 values of the printed fields, across all 15 iterations. The final verification error is reported separately. These are observed bounds for these inputs.

| NPB class | First residual, parent → head | Head minus parent | Max residual ULP | Max zeta ULP, including final | Final error ULP |
| --- | --- | ---: | ---: | ---: | ---: |
| S, 1,400 rows | 0.13195153611882E-12 → 0.13258001478312E-12 | +6.2847866430E-16 | 730,803,418,590,104 | 0 | 1,047,692,599,871,517 |
| A, 14,000 rows | 0.14728115873787E-12 → 0.15138476168028E-12 | +4.10360294241E-15 | 473,154,523,513,657 | 0 | 0 |

The maximum absolute residual differences equal the first-iteration differences above. The class S final error changed by 2.06620933182E-16 in absolute value. The small magnitudes of these fields account for the large ULP distances.

At `-mpc64`, both host paths produced identical bytes for every row result (582,400 for S and 5,824,000 for A) and all five final vectors (7,000 and 70,000 doubles). All printed fields matched at 0 ULP and both arms passed verification. The host link explicitly included GCC's `libgcc/config/i386/crtprec.c` compiled with `__PREC=64`, the startup selected by the KNC driver for `-mpc64`. The Cygwin driver requires that object explicitly. The replay read control word `0x027f` at row entry in all four runs, confirming 53-bit precision and round-to-nearest.

Evidence under `.work/_shared/S16-220/`: `panel/serial-N8.log` (native default), `run-state/logs/s16_220_cg_fp_replay-20261204-141250.log` (default host replay) and `run-state/logs/s16_220_cg_pc64_identity-20261204-142341.log` (host precision control, byte comparisons and printed-field bounds).
