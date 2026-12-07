# S16-268: serial speed for C5 (dlib), G4 (acados) and C1 (Ceres)

Status: complete after review round 1 (four card jobs, boot 36cc7bae, Turbo on, TSC 1.333 ticks/ns). Staging,
scripts, logs and profiles (`prof1.txt`, `prof3.txt`): `.work/_shared/S16-268/`. Inputs: S16-247 serial arms and
profile; rebuilds with the knc head (`.work/_shared/S16-247/gcc-build` through `-B`); `knc-machine.yaml`.

## Machine terms used

- One context issues one bundle every 2 ticks (`thread_issue_interval` [V]). x87 and vector instructions take the
  U slot, so one per bundle; two simple integer instructions can share a bundle.
- x87 add and multiply latency 3.02 [R]; vector arithmetic 4 [R]; in-order core, so a chain's latencies add.
  Gather 15.1 ticks for one line, about 11 more per extra line [R].
- `T_lb = 2 ticks x U-instructions on the best exact path`. `T_pred` adds loop control and tails.

## Finding 0: the language mode decides whether FP arithmetic may leave x87

| Program | Mode in the build | Effect with GCC-KNC today |
|---|---|---|
| C5 dlib, C1 Ceres | GNU C++ (no `-std`) | FP loops vectorize; contraction to `vfmadd` allowed (ADR-0003) |
| G4 BLASFEO, HPIPM, acados | `-std=c99`, `-O3` (the trailing flag wins) | ISO mode: `-fexcess-precision=standard`, `-ffp-contract=off`; no vector FP arithmetic (zmm moves remain) |

`kernel_dgemm_nn_4x4_lib4`, head compiler: `-O3 -std=c99` has 0 zmm and 1861 x87 instructions (`-O2`: 0 and
1709); `-std=c99 -fexcess-precision=fast` has 128 zmm (`vmulpd` plus `vaddpd`, contraction still off) and 712 x87;
`-std=gnu99`, or adding `-ffp-contract=fast`, has 114 zmm. The pin comes from the user's own standard option
(ADR-0003, ADR-0024 point 8), not from a missed optimization.

## C5 dlib: 9.09 s at `-O2` (S16-247's serial arm, 8.45 s, was `-O3`)

Workload: 16384 images 16x16, `con<8,3,3>`, `relu`, `fc<4>`; hot code is dlib's portable matrix multiply and
`img2col`. Region seconds are from the `-O3` profile; `cpu::add` adds 0.5 s at `-O2` (0.72 against 0.21 s).

| Region | Share | Work | Measured | Code today | Best exact form | T_lb | T_pred |
|---|---|---|---|---|---|---|---|
| fc: `dest(r,i) += rhs(c,i)*lhs(r,c)`, inner trip 4 | 3.60 s, 43% | 134 M MAC | 35.8 ticks/MAC, 143 per inner loop | about 60 scalar instructions per 4-trip loop, mask and broadcast bounced through the stack, masked tail made of two gather retry loops and one scatter | keep the 4-float dest row in one zmm across the c loop: 2 load halves + 1 `vfmadd231ps {1to16}` per c | 0.15 s | 0.25 s |
| conv: same loop, rhs is `trans(M)`, stride 9 floats | 3.30 s, 39% | 302 M MAC | 14.6 ticks/MAC | scalar x87: `flds, fmul, fadds, fstps` plus 4 integer; not vectorized (strided load) | pack each rhs block once (it does not depend on r), then the contiguous 16-lane loop | 0.31 s | 0.5 s |
| `img2col` 3x3 window copy | 1.20 s, 14% | 37.7 M floats | 42 ticks/float | 16 instructions and 3 taken branches per float; 4 bounds compares per element; float moved through x87 | test the window once (77% of windows are interior), copy rows as integer moves | 0.10 s | 0.45 s |
| `cpu::add`, `main`, `relu`, rest | 0.35 s (`-O2`: 0.86 s) | | | | not modelled | measured | measured |

- At `-O2`: `T_lb` 1.4 s, `T_pred` 2.1 s, `T_meas` 9.09 s. `T_lb/T_meas` = 0.15. C5 is far from its bound.
- Dominant term: instructions per element in loops shorter than one vector or strided; not memory, not latency.

## G4 acados: 1.32 s (`-O2` base arm; 2238 samples)

Flat profile: 282 symbols, the largest 11%. Classes: BLASFEO `kernel_*` arithmetic 32%, BLASFEO driver
arithmetic 21%, copy/convert/pack/set 25%, acados glue 15%, libc/libm/model/HPIPM 7%. Job 3 counted calls and
trip counts of eight entries with a preload interposer (output exact); the first three classes (78%) share the
shape these entries show.

| Entry (ms in profile) | Calls | Units | Mean trip | Measured ticks/unit | T_lb/unit | Ticks/call |
|---|---|---|---|---|---|---|
| `kernel_dgemm_nn_4x4_lib4` (148.1) | 167201 | 6.76 M MAC | 2.5 (at least 58401 calls with k = 0) | 29.2 | 8 | 1181 |
| `kernel_dgemv_n_4_lib4` (52.1) | 161625 | 2.40 M MAC | 3.7 | 28.9 | 8 | 430 |
| `blasfeo_hp_daxpy` (53.9) | 507244 | 1.34 M MAC | 2.6 | 53.7 | 8 | 142 |
| `kernel_dgetrf_pivot_4_lib4` (36.1) | 28800 | m = 8 each | 8 | | | 1671 |
| `blasfeo_dveccp` + `kernel_dveccp_inc1` (31.4) | 198492 | 0.49 M doubles | 2.5 | 85.5 | 2 | 211 |
| `blasfeo_dgecp` + `kernel_dgecp_4_0_lib4` (22.5) | 52805 | 0.49 M doubles | 9.2 | 61.7 | 2 | 568 |

- `T_lb` is the x87 form with memory accumulators (`fldl, fmul, faddl, fstpl`: 4 U-instructions per MAC) and
  one load-store pair per copied double. The three arithmetic entries: `T_lb` 63 ms against 254 ms measured; the
  two copies: 1.5 ms against 54 ms.
- Dominant term: fixed cost per call on operands of 2 to 4 elements. Sample split inside the entries: 53% of
  `hp_daxpy`, 69% of `dgetrf_pivot_4` and 21% of `dgemm_nn_4x4` samples lie outside every loop (prologue, size
  dispatch, the 16-element scale-and-store epilogue). The counted entries alone are 1.3 M calls per run.
- Why leaving x87 gained only 10% (job 3 profile of `-fexcess-precision=fast`, 1.208 s): `dgemm_nn_4x4` 148 -> 68
  ms and `dgemv_n_4` 52 -> 34 ms; `hp_daxpy` 54 -> 58 ms although it now holds 129 zmm instructions (trip 2.6
  never reaches them); everything else is unchanged. The earlier wording "53% x87 arithmetic near its bound" was
  wrong: the arithmetic is 3 to 7 times above the x87 bound, and the excess is call shape, not x87.
- Known-state items: `calculate_butcher_tableau` (28 to 37 ms) is set-up, below the gate; the 28 ms DSO copy is
  harness time outside the solver, equal in every arm; `acados_toc` through the vdso is 2.6%.
- Verdict: G4 is not near an arithmetic bound, but no single exact lever was found: O3 1.01x, PLT and
  interposition 1.06x. Inlining kernels into their drivers (`-flto` inside each DSO) was not tested.

## C1 Ceres: 12.14 s (base arm, job 3; the profiled run was 12.60 s, 6995 samples)

| Region (profile shares) | Share | Dominant term |
|---|---|---|
| Per-block chain: `ResidualBlock::Evaluate` 15.2, `ProgramEvaluator::Evaluate` 14.6, `Prepare` 5.1, `InvalidateArray` 4.5, `IsArrayValid` 3.6, `InvalidateEvaluation` 3.2, cost-function `Evaluate` 3.0, `IsEvaluationValid` 2.4, autodiff 2.0, other 1.8 | 55% | instruction count: about 1100 ticks per block visit (274432 blocks, about 30 passes) |
| libm (`exp`, `finite`, unresolved) | 11% | not modelled |
| `Program::NumResiduals` 9.5 and the `Max*` walks | 11% | memory latency: of 662 `NumResiduals` samples, 369 follow the load of `b->cost_function_` and 290 the load of `->num_residuals_` |
| libc (unresolved), `malloc`, problem set-up and tear-down | 12% | not modelled |
| Dense QR, column scaling and norms (the numerical work) | 5% | not the problem |

Bound versus measured (job 3 medians; exact arms print the base result):

| Arm | s | Speed-up | Meaning |
|---|---|---|---|
| base | 12.139 | 1.000 | measured |
| `res`: same objects, 1072 blocks solved 256 times (same 274432 block total) | 11.213 | 1.083 | reference with DRAM misses removed; another workload, not a strict bound |
| `l1`: prefetch the object of `blocks[i+8]`, next line only if it straddles | 11.275 | 1.077 | one level, compiler-derivable |
| `pf1`: `l1` with the second line always, plus `cost_function()` of `blocks[i+8]` in `NumResiduals` | 11.014 | 1.102 | one level plus a field chain in one loop |
| `pf2` / `pf3` (batch 2, base 12.146) | 11.246 / 10.505 | 1.080 / 1.156 | second level everywhere is slower; `pf3` relies on allocation order |

- `res` is L2-resident (about 370 bytes per block, 0.4 MB of the 512 KB L2), not L1-resident, so each object
  line still costs an L2 hit; the prefetch arms bring lines into L1 ahead of use. That is why `pf1` beats it.
- Reading: removing DRAM misses is worth 8%; the best exact arm saves 13.5% (1.156x). The floor found is 10.5 s.
  The remaining 86% is instructions: the per-block chain, libm (11%), libc and set-up (12%), QR (5%).
- Not tested: devirtualization, `-flto`, profile feedback. The compiler's share of the chain is open, not zero.

## Card results for the hand arms (medians)

| Arm | s | Speed-up | Predicted s (rebased to the `-O2` base) | Remark |
|---|---|---|---|---|
| C5 base / o3 | 9.09 / 8.52 | 1.00 / 1.07 | | `-O3` is already in `-mphinix`; the gap is `cpu::add` |
| C5 fc | 5.79 | 1.57 | 5.75 | region 3.70 -> 0.42 s; 16.7 ticks per c against 10 predicted |
| C5 conv | 6.75 | 1.35 | 6.25 | region 3.06 -> 0.97 s: three masked gather/scatter tails per row and the packing |
| C5 img | 8.82 | 1.03 | 8.35 | mechanism rejected as modelled: 3-trip loop control, not the range test, is the cost |
| C5 all | 3.23 | 2.81 | 2.25 | left: conv 0.97, `img2col` 0.91, `add` 0.68, fc 0.42, rest 0.24 |
| G4 base / o3 (batch 1) | 1.315 / 1.301 | 1.00 / 1.01 | | |
| G4 fast / fastc / o3fastc | 1.195 / 1.184 / 1.201 | 1.10 / 1.11 / 1.10 | | output DIFFERENT (6975 of 8012 fields, max abs 2.6e-9): not exact |
| G4 noplt / nosionly / both / both at O3 (batch 2, base 1.318) | 1.260 / 1.276 / 1.246 / 1.237 | 1.046 / 1.034 / 1.059 / 1.066 | under 5% | sub-additive: 0.058 + 0.042 s alone, 0.072 s together |

C5 exactness (job 3): every arm was rebuilt to print a bytewise FNV-1a of the convolution output and of the
`tt::gemm` output at each call. All 128 + 128 checksums and all 16384 labels equal the base in `o3`, `fc`,
`conv`, `img` and `all`. Timings of those builds are not used.
- fc is exact by construction: the base already computes each element with `vfmadd231ps` in the same order.
- conv replaces x87 `flds, fmul, fadds, fstps` by `vfmadd231ps`. The x87 product of two floats is exact in the
  64-bit significand, so the base rounds the exact sum to 64 bits and then to float; the two forms differ only
  when the first rounding lands on a float midpoint (about 2^-40 per operation, 302 M operations). Equality is
  structural here, but the general licence for this change is GNU-mode contraction (ADR-0003), not bit identity.
- The fc arm is inline assembly: it proves the hand form and its speed, not what D1 and D1a will emit. The three
  rewrites (fc, conv, `img2col`) together give 2.81x.

## Ranked opportunities (key: exact seconds recovered in the three programs, then programs sharing the pattern)

| # | Lever | Gain | Seconds | Gate (ADR-0024 point 3) | Corpus programs showing the pattern (existing data) |
|---|---|---|---|---|---|
| 1 | Short-row register promotion | C5 1.57x | 3.3 | passes | S16-184 census (a), short inner loop under an outer loop: 268 sites in 24 of 60 programs; sites per stratum N 50, S 182, H 2, C 17, G 15, B 2. Upper bound: the census does not record FP row updates |
| 2 | Pack an outer-invariant strided operand | C5 1.35x | 2.3 | passes | a subset of the same 268 sites; no existing data set records load strides, so the confirmed count is 1 (C5) |
| 3 | Pointee prefetch on pointer-array walks | C1 1.077x | 0.86 | passes | no data set classifies pointer walks. Proxy from S16-149 `regions.tsv`, programs with at least 3% of time in `malloc`: 8 of 45 (B6, B9, C6, C8, G6, G8, H2, S4: B 2, C 2, G 2, H 1, S 1) |
| 4 | `-fno-plt` with `-fno-semantic-interposition` | G4 1.059x | 0.07 | pair passes on one program; `-fno-plt` alone (4.6%) does not | S16-149 `regions.tsv`, application time inside the program's own DSOs: 3 of 45 (G4, G8, S4: G 2, S 1) |
| 5 | `img2col` range-check hoisting | C5 1.03x | 0.27 | fails | not counted |
| - | Leave x87 in ISO mode | G4 1.10x, output changes | 0.12 | not exact; `-std=c99` forbids it | ISO-mode C numerics |

Honest answers: C5 is far from its bound (1.4 against 9.09 s); three source rewrites recover 2.8x with bytewise
equal tensors. G4 is 3 to 7 times above its arithmetic bound through per-call cost on tiny operands; exact
options give 6%. C1 is instruction-bound in its per-block chain; a derivable prefetch gives 7.7%, the best 13.5%.

## Draft tickets

**D1. Short-row promotion (C5 fc).** When an inner loop runs at most one vector of iterations (run-time check)
and its `dest` address is invariant in the enclosing loop, emit one masked vector body and keep the row in a
register across the enclosing loop: masked load before, masked store after.
- Pass: `tree-vect-loop.cc` (single-iteration fully-masked inner loop), then store motion of the masked row in
  `tree-ssa-loop-im.cc` under the vectorizer's run-time alias check. Needs D1a.
- Legality: per-element order unchanged; same `vfmadd231ps` as today's masked tail; the scalar version stays for
  overlap. Expected: C5 1.5x (hand, inline assembly: 1.57x).
- Acceptance: T1 scan of `dest(r,i) += rhs(c,i)*lhs(r,c)`, n = 4: one `vfmadd231ps`, no gather in the c loop;
  card kernel n = 1..16 against today; C5 tensors bytewise equal. About 450 lines. Deep.

**D1a. Masked prefix load/store and splat on KNC (backend).**
- Masked tails are two gather retry loops and a scatter; a `vloadunpackl/h` pair under the prefix mask does it.
  S14-54 proposed this pair with the same line guard (`s14_54_tails.py guard()`) and closed without card proof,
  the twin disagreeing (77-79 against 66.3 cycles). This ticket is that card proof. Guard: n = 0 skips both
  halves; the low half touches only the first element's line; the high half runs only when
  `(addr & 63) + n*size > 64`; elements must be naturally aligned. ADR-0008 point 7 does not apply: it governs
  byte and word transport modes, and this is 32- and 64-bit element data.
- Also: a scalar float splat goes `fstps`, `vbroadcastss`, `vpermf32x4`, `vmovaps{aaaa}` instead of one
  `vbroadcastss` or a `{1to16}` operand; an unaligned 64-byte vector load becomes eight integer store-reload pairs.
- Pass: `i386-knc.cc` expanders and `knc.md`. Expected: fc inner path 143 to about 40 ticks (estimate).
- Acceptance: card kernel `rot.pair` against `rot.gather`, tails 4 to 15, aligned and line-crossing, with a
  guard page. Kill criterion: stop unless the pair wins by more than 5%. About 250 lines. Standard.

**D2. Pack an outer-invariant strided operand (C5 conv).** An innermost load with a run-time non-unit stride
whose address is invariant in an enclosing bounded loop is copied once into a contiguous temporary before that
loop; the inner loop then vectorizes with unit stride.
- Pass: a step in `tree-loop-distribution.cc` before the vectorizer. Legality: loads only; run-time no-overlap
  test against the stored row; temporary bounded by the loop bounds (here 90 x 90 floats) or skipped. FP: the
  vector body contracts as GNU mode allows (ADR-0003); in ISO mode the transformation must not contract.
- Cheaper first step: a gather for run-time strides (predicted 7.5 against 14.6 ticks, about 1.2x; not measured).
- Acceptance: T1 scan; dlib kernel with bytewise equal output; C5 1.3x on the card. About 500 lines. Deep.

**D3. One-level pointee prefetch (C1).** In a loop that reads `p = a[i]` from a unit-stride pointer array and
dereferences `p` or passes it to a call, emit `prefetch(a[i+d])`, and its next line only when the pointee type
can straddle a line, guarded by `i + d < n`.
- Pass: `tree-ssa-loop-prefetch.cc`, next to S16-49's indexed prefetch. Legality: the extra load of `a[i+d]` is
  inside the array because of the guard; a prefetch never faults. Distance from
  `--param=knc-prefetch-l2-distance` scaled by body size (8 iterations here).
- Expected: C1 1.077x (arm `l1`). A field chain (`a[i+d]->f`) added 2.5% in one loop and lost elsewhere; it
  needs a dereference of a possibly dead object and is not proposed.
- Acceptance: T1 scan; C1 exact and at least 1.05x; pointer-walk card kernel with objects beyond L2; no
  program in the M4 gate more than 5% slower (ADR-0021 point 3). About 250 lines. Standard.

**D5. Investigate `cpu::add` at `-O2` (C5).** 0.72 s against 0.21 s at `-O3`: find the pass that differs.
Overlaps S16-265 (same function, frame size under `-mphinix`); do them together. Light.

**D6. Card experiment (light):** `-flto` on C1 and in each G4 DSO, profile feedback on C1; upstream options only.

Withdrawn: D4 (`-fno-plt` in `-mphinix`). "Changes only lazy binding" was wrong: in the non-PIC executables
`-mphinix` builds with MPSS binutils 2.22, cross-TU calls become `call *f@GOTPCREL`, `f` enters `.dynsym` and
binding becomes eager (lead's host check). The G4 gain is on PIC DSOs only; an `-fpic`-only version would need
the M4 corpus gate (ADR-0021 point 3), and 4.6% on one program does not justify it. Also not proposed:
`img2col` hoisting, x87 relaxation in ISO mode, a second prefetch level.

## How the arms were built

- All arms use the knc head through `-B` on the installed 16.2.0-6 driver. C5: `c5/proto/dlib`, dlib 20.1 with
  guarded rewrites (`S268_FC`, `S268_CONV`, `S268_IMG`, `S268_SUM`), linked ahead of the corpus `libdlib.a`.
- G4: `tools/devcorpus/build.sh G4` per flag set (`g4/build-arms.sh`); counts from `g4/s268cnt.c`.
- C1: three sources rebuilt with `-DS268_L1` or `-DS268_PF=n`, linked ahead of S16-215's `libceres.a`; `res`
  uses `c1/curve_res.cc`. Loop-versus-call sample split: `iploop.py`.
