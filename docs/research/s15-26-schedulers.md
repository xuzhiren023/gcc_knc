# S15-26: modulo scheduling and the other GCC schedulers on KNC (closed: measured no-go)

Evidence date 2026-11-19. Card: two one-core jobs at 1 thread per core (lead run, 14:39 to 15:08 EST);
nothing has run at 4 threads per core. Compiler: GCC slot 2,
branch `s15/S15-26` on `knc` 3dca0ba83b2 (S12-30 merged). Tools: `tools/s15_26_stage.py`
(build, census, jobs), `tools/s15_26_quad.c` (card harness), `tools/s15_26_summary.py`.
Staged files: `.work/_shared/S15-26/`.

## Verdict (2026-11-19)

**No-go, measured.** At 1 thread per core no scheduler arm (SMS, selective scheduling with
pipelining, superblock scheduling, pre-RA pressure scheduling) pays on NPB-CG or HPCG: the 5% gate on
two programs fails, phase 2 does not start, and this replaces S14-26's static bound as the record.
4 threads per core was not run (lead decision on the ticket): these schedulers help a thread that
stalls on latency, and with four threads sharing a core the other threads already fill those stalls,
so the lead takes the 1-thread result as the upper limit for 4. That is reasoning, not a measurement.

**The GCC change is not merged** (lead decision). `-mknc-doloop` and the `modulo-sched.cc` fix are
kept as `docs/research/s15-26/knc-doloop-sms.patch` (against `knc` 3dca0ba83b2; also branch
`s15/S15-26` at 30ad7531d8c in the fork), with the reduced reproducer
`docs/research/s15-26/reproducer.c`, for a possible upstream report of the `doloop_register_get`
operand bug (the owner decides). The T1 tests were removed with it. T0, ICE sweeps and x86 identity
were not run and are not needed for a research close. `tools/s15_26_stage.py` needs a compiler with
the patch for its `doloop` and `sms` arms.

## Findings

1. **`-fmodulo-sched` did nothing for `-march=knc`.** Three separate blocks, found in this order:
   - no `doloop_end` pattern under `config/i386`, so the doloop pass never runs and
     `modulo-sched.cc` `doloop_register_get` gives up ("SMS doloop_register_get failed" on every loop);
   - with a pattern added, the same function still rejected every loop: for the two-instruction
     doloop forms `doloop_condition_get` returns `(ne (plus reg -1) 1)`, and the caller compared the
     right-hand side (1) with -1 instead of the addend. No target using forms 2 or 3 of
     `loop-doloop.cc` can reach SMS in GCC 16.2 as released. One-line fix, candidate for upstream;
   - with both fixed, SMS analyses loops but overlaps iterations (stage count 2 or more) only with
     `-fmodulo-sched-allow-regmoves`, and on loops whose addresses all hang off one in-place induction
     register it needs `-fno-ivopts` as well: the store's anti-dependence on the increment plus the
     increment's true dependence into the next load makes the recurrence bound the whole body
     (`rec_mii` = critical path, "SMS failed" or "SC already optimized").
2. **KNC now has a counted-loop end behind `-mknc-doloop` (default off, x86 unchanged):** a
   flag-setting subtract of one and a jump if not zero (form 3), built from existing i386 patterns, so
   no new instruction pattern reaches register allocation. With it SMS schedules: 14 loops in NPB-CG
   `cg.f90`, 2 in BLAS `dgemm`, 3 in HPCG `ComputeSPMV_ref` and 5 in `ComputeSYMGS_ref` (the last two
   only with `-fno-ivopts`).
3. **SMS cannot reach the loops that matter.** The executed sparse loops of NPB-CG and HPCG have had
   two basic blocks since S12-30 (the bounded indirect prefetch is a conditional inside the loop), and
   SMS only takes single-block loops ("SMS loop many BBs"). The loops SMS does schedule in those files
   are the fallback copies without prefetch and small setup loops.
4. **The static census leaves almost nothing to hide** (knc-twin 0.4, table below): the CG loop is
   now resource-bound (ResMII 16, critical path 14), HPCG's three sparse loops have a critical path one
   cycle above ResMII (13 against 12: a cap of 7.7% of the loop, inside the twin's error band), and
   `dgemm`'s vector loop is resource-bound (16 against 10).
5. **Measured at 1 thread per core: no arm pays** (section "Card result" below); 4 threads per core
   was not run. **Prediction before the card run:** no arm reaches 5% on either program at 1 or 4 threads per
   core. Selective scheduling adds an unconditional jump to CG's hot loop and is expected to be slower
   there. The card agreed at 1 thread per core.

## What blocks SMS, in detail

`-O2 -march=knc -fmodulo-sched -fdump-rtl-sms` on knc 3dca0ba83b2: every candidate loop prints
"SMS doloop_register_get failed" (4 of 4 single-block loops in the probe file).

GCC changes on `s15/S15-26` (head 30ad7531d8c; net of one `loop-doloop.cc` change that was tried,
found unnecessary and reverted):

| File | Change | Why x86 is unchanged |
|---|---|---|
| `config/i386/i386.opt` | `-mknc-doloop` (off) | one option entry |
| `config/i386/imci.md` | `doloop_end` expander, `TARGET_KNC && ix86_knc_doloop` | KNC only, behind the switch |
| `modulo-sched.cc` | ask `targetm.have_doloop_end ()`, not `code_for_doloop_end` | a disabled pattern leaves `-fmodulo-sched` exactly as before; without this, the mere existence of the expander would let x86 `-fmodulo-sched` start matching natural form-3 loop ends |
| `modulo-sched.cc` | test the PLUS addend, not the condition's right-hand side | reached only after `have_doloop_end ()` |

The doloop conversion alone (`-mknc-doloop`, no SMS) is not free: the count gets its own register, so
loops that still need their index carry two counters (arm `doloop` below is the control for that).

## Model

```text
Region / fixed work / share p: the CSR row loops of NPB-CG conj_grad (class A) and HPCG
  ComputeSPMV_ref / ComputeSYMGS_ref; one loop iteration (one nonzero). p: CG loop 84% of PC samples
  in the S11-15 profile (historical, before S12-30); HPCG SpMV + SymGS about a third of run time
  (S12-30 note). Plausible s from overlap: at most max(MII, CP) / MII.
Hardware / profile: card 7120, one core, one context (the twin's `card-7120-measured`,
  fixed_level/l1, all_predicted). Compiler: slot 2 s15/S15-26, -O2 -march=knc.
Accounting unit: modeled core cycles per iteration of the static body (both arms of the prefetch
  guard charged). Evidence 2026-11-19. Band: twin validated shapes 3.1% median, 17.9% worst.
```

| Loop (base build, label) | Body insns | ResMII | RecMII | MII | Critical path | SMS cap 1 - MII/max(MII, CP) |
|---|---:|---:|---:|---:|---:|---:|
| NPB-CG `conj_grad_` `.L24` | 15 | 16 | 10 | 16 | 14 | 0% |
| HPCG `ComputeSPMV_ref` `.L14` | 11 | 12 | 10 | 12 | 13 | 7.7% of the loop |
| HPCG `ComputeSYMGS_ref` `.L13` (forward) | 11 | 12 | 10 | 12 | 13 | 7.7% |
| HPCG `ComputeSYMGS_ref` `.L28` (backward) | 11 | 12 | 10 | 12 | 13 | 7.7% |
| BLAS `dgemm_` `.L50` (M5 Q4, vector) | 15 | 16 | 1 | 16 | 10 | 0% |

Twin output: `.work/_shared/S15-26/twin/*-bounds/result.json`, all `status=ok`,
`conditional_bound`, `unsupported=[]`. Assumption printed by the twin for the sparse loops: sign and
zero extensions cost a plain move or load plus `latency.scalar_extend_extra` (evidence E, inferred).
ResMII terms: per-context spacing (issue events x 2; machine key `thread_issue_interval`, V) 16 / 12 /
12 / 12 / 16; L1 port 4 / 4 / 4 / 4 / 6; x87 occupancy 3 on the sparse loops. RecMII 10 is the
x87 sum recurrence as the twin reports it. S14-26 had CG at MII 12 against a critical path of 16
(25%): S12-30's prefetch added four issue events, so that headroom is gone. The interior-label limit
of the twin's `schedule --method modulo` did not block this census (bounds only), so the twin was
not changed.

```text
T_lb: MII above, per iteration, conditional on the L1 scenario and the both-arms static body.
T_pred / T_meas: not available (no per-loop measurement; card runs staged below).
Diagnosis: resource-bound (issue slots) on CG and dgemm; one cycle of latency above ResMII on HPCG.
Candidate: overlap iterations (SMS). Candidate T_lb unchanged (MII). Predicted regional gain: 0% CG,
  at most 7.7% of the HPCG sparse loops if SMS could schedule them, which it cannot (two blocks).
Predicted whole-program gain, every arm: below 5% on both programs; `sel` slower on NPB-CG.
Rejected if: any arm's median time ratio to base is 0.95 or lower on a program.
```

## SMS census over the corpus units (GCC's own dump, `-mknc-doloop -fmodulo-sched -fmodulo-sched-allow-regmoves`)

Held-out programs were not compiled or read (bzip2, Q3, Q5, PolyBench adi and durbin).

| Unit | Loops seen | Counted (doloop) | Scheduled (stage count >= 2) | Rejected: many blocks / many exits / not single-set / no count / schedule failed |
|---|---:|---:|---:|---|
| NPB-CG `cg.f90` | 121 | 36 | 14 | 8 / 4 / 23 / 2 / 22 |
| HPCG `ComputeSPMV_ref` | 9 | 3 | 0 (3 with `-fno-ivopts`) | 1 / 0 / 0 / 0 / 3 |
| HPCG `ComputeSYMGS_ref` | 18 | 6 | 0 (5 with `-fno-ivopts`) | 2 / 0 / 0 / 0 / 6 |
| HPCG `CG`, `ComputeWAXPBY_ref`, `ComputeDotProduct_ref` | 17 / 24 / 8 | 6 / 9 / 3 | 4 / 4 / 2 | scalar remainder loops; the vector bodies are "not single-set" |
| M5 Q4 BLAS `dgemm.f` | 35 | 8 | 2 | 0 / 0 / 7 / 1 / 6 |
| M5 Q1, Q2 (ray tracer) | 19, 27 | 3, 2 | 0, 0 | 5 / 3 / 3 / 0 / 3 and 0 / 1 / 4 / 12 / 2 |
| M5 Q6 (re2c lexer) | 9 | 0 | 0 | 0 / 8 / 0 / 0 / 0 |
| M5 MilkyWay `nbody_grav.c` | 5 | 0 | 0 | 3 / 2 / 0 / 0 / 0 |
| M5 MilkyWay `nbody_orbit_integrator.c`, `nbody_potential.c`, `nbody_tree.c` | 12, 23, 13 | 1, 0, 0 | 0 | mostly no count or many blocks |

"Not single-set" is how SMS refuses IMCI vector loops (masked and two-output instructions), so SMS
never touches a vectorized body. WRF was not censused (no single-file build on this host).

## Register pressure and code size (d)

Text size of the linked program, and instructions / `(%rsp)` references in the hot units (`cg.s`;
`ComputeSPMV_ref.s` + `ComputeSYMGS_ref.s`). Arms are defined in `tools/s15_26_stage.py`.

| Arm | Flags added to `-O2 -march=knc` | CG text | CG insns / stack refs | HPCG text | HPCG insns / stack refs |
|---|---|---:|---:|---:|---:|
| base | none | 38226 | 4364 / 488 | 167600 | 580 / 63 |
| doloop | `-mknc-doloop` | 39706 | 4687 / 506 | 168852 | 594 / 71 |
| sms | doloop + `-fmodulo-sched -fmodulo-sched-allow-regmoves` | 40602 | 4944 / 508 | 170852 | 594 / 71 |
| noiv | `-fno-ivopts` | 37218 | 4642 / 425 | 167208 | 569 / 64 |
| smsnoiv | sms + `-fno-ivopts` | 39786 | 5236 / 433 | 172128 | 730 / 73 |
| sel | `-fselective-scheduling2 -fsel-sched-pipelining` | 39322 | 4578 / 488 | 169408 | 587 / 63 |
| sb | `-fsched2-use-superblocks` | 38226 | 4379 / 488 | 167792 | 585 / 63 |
| pre | `-fschedule-insns -fsched-pressure` | 39202 | 4425 / 479 | 168072 | 581 / 65 |
| tpc1 | `--param=knc-threads-per-core=1` | 37970 | 4341 / 280 | 167200 | 580 / 63 |
| sms1, noiv1, smsnoiv1, pre1 | the arm above + tpc1 | 41178, 37794, 41002, 38994 | 5130 / 327, 4805 / 281, 5599 / 304, 4455 / 282 | 170576, 166928, 172040, 167672 | 594 / 71, 569 / 64, 730 / 73, 581 / 65 |

SMS costs 6% (CG) and 2% (HPCG) of text for its prologue and epilogue copies; with `-fno-ivopts` the
HPCG sparse units grow by a quarter (580 to 730 instructions). All thirteen arms of both programs
compile, link and pass `knc_lint`; no internal compiler error (selective scheduling included).

The executed CG hot loop, per arm: `pre` and `sb` are instruction-for-instruction the base loop;
`doloop`/`sms` differ only in the loop end (`subl $1; jne` instead of `cmpl; jg`); `sel` duplicates
the index load on both paths and adds a `jmp` on the prefetch path.

## Card jobs (lead)

`.work/_shared/S15-26/lead.sh` holds the exact lines; `tools/s15_26_stage.py jobs` rewrites them.
One job runs every arm of one program on one core, in rotated order each round, with 1 copy
(1 thread per core: this is also the case of a serial stretch between OpenMP regions) or 4 copies
(one per hardware thread). `quad` times common start to last exit and prints every copy's output.
Programs: NPB-CG class A serial; HPCG serial, S11-28 fixed work on 48^3 (not 104^3: a tenth of the
time, still 110,592 rows of up to 27 nonzeros).

| Job | Arms x rounds | Expected card time |
|---|---|---|
| NPB-CG-t1-1tpc | 8 x 5 | 22 min |
| NPB-CG-t1-4tpc | 8 x 3 | 13 to 52 min |
| HPCG-t1-1tpc | 8 x 3 | 37 min (90 s per launch is scaled from 104^3, not measured) |
| HPCG-t1-4tpc | 8 x 2 | 25 to 97 min |
| NPB-CG-t2-*, HPCG-t2-* (optional: the `tpc1` family against base) | 6 arms | 17, 10 to 39, 28, 19 to 73 min |

Then `python tools/s15_26_summary.py` prints each arm's ratio to base per round.

Decision rule (set before the run). Exactness: every run must verify (NPB-CG `Verification =
SUCCESSFUL` with the same Zeta as base; HPCG `VALID`, no failed test). An arm pays on a program at a
density if its median ratio to base is 0.95 or lower and its worst round is below 1.00. Ratios from
0.98 to 1.02 are "no difference". SMS is judged against `doloop` and `smsnoiv` against `noiv` as well
as against base, so the scheduler is not credited with the control's effect. Phase 2 starts only if
one arm pays on both programs. Otherwise the ticket closes with the measured table, replacing
S14-26's static bound as the record.

## Card result at 1 thread per core (lead run 2026-11-19, 14:39 to 15:08 EST)

Captures `.work/_shared/S15-26/capture/{NPB-CG,HPCG}-r-1tpc.{out,json}`; both `.err` empty, card_run
exit 0, `QUAD_DONE ok`, 14.7 and 13.2 card minutes. One copy pinned on core 0 (CPUs 1 to 4 granted),
exclusive. Compiler slot 2 `30ad7531d8c`, `-O2 -march=knc` plus the arm's flags. Time is common start
to exit, seconds; ratio is arm / base in the same round (below 1 is faster).

| Program | Arm | Median ratio | Min to max ratio | Seconds per round | Verified |
|---|---|---:|---|---|---|
| HPCG 48^3 | base | 1 | | 64.36 64.33 64.81 | 3 of 3 |
| HPCG 48^3 | pre | 1.0005 | 0.9929 to 1.0013 | 64.39 64.42 64.35 | 3 of 3 |
| HPCG 48^3 | sel | 1.0026 | 0.9961 to 1.0039 | 64.52 64.59 64.56 | 3 of 3 |
| HPCG 48^3 | smsnoiv | 1.0073 | 1.0009 to 1.0095 | 64.83 64.95 64.87 | 3 of 3 |
| NPB-CG A | base | 1 | | 28.67 29.53 28.23 33.00 31.05 | 5 of 5 |
| NPB-CG A | sms | 0.9835 | 0.8741 to 2.9885 | 85.69 29.05 32.09 28.85 28.90 | 5 of 5 |
| NPB-CG A | pre | 1.0458 | 1.0327 to 1.2433 | 29.64 30.89 29.15 41.04 32.69 | 5 of 5 |
| NPB-CG A | sel | 1.0535 | 0.9571 to 1.1287 | 30.21 33.34 30.75 31.59 30.58 | 5 of 5 |
| NPB-CG A | sb | 1.0546 | 0.8813 to 1.5733 | 45.11 38.76 29.02 29.09 32.75 | 5 of 5 |

Exactness: all 25 NPB-CG runs print `Verification = SUCCESSFUL` and the same Zeta
(0.1713023505403E+02); all 12 HPCG runs are `VALID`, symmetry test passed, with equal operation
counts (2.02199e+09).

Reading, by the rule set before the run (pays at a median of 0.95 or lower with the worst round below 1):

- **No arm pays on either program.** HPCG: every arm is within 0.8% of base, inside the 0.98 to 1.02
  "no difference" band; `smsnoiv` is slower in all three rounds (0.1% to 0.95%). NPB-CG: the best
  median is `sms` at 0.9835, and its worst round is 2.99.
- **NPB-CG run-to-run noise is larger than any arm's effect.** Base alone spans 28.2 to 33.0 s (17%),
  and single runs of `sms`, `sb` and `pre` took 85.7, 45.1 and 41.0 s. `pre` and `sb` have the
  instruction-identical hot loop yet show medians of +4.6% and +5.5%, so that is the size of the noise
  floor here, not a loss. The fastest runs are 28.23 (base), 28.85 (sms), 29.02 (sb), 29.15 (pre) and
  30.21 s (sel): no arm's best run beats base's best. S12-30's CG pairs showed the same kind of
  outliers. Five rounds cannot resolve differences under about 5% on this program.
- **Prediction against measurement:** "no arm reaches 5%" holds on both programs. "`sel` slower on
  NPB-CG" is consistent with its fastest run (+7.0% over base's fastest) and median (+5.4%) but is not
  established given the noise.
- **Which scheduler hides most latency at 1 thread per core:** none measurably. On HPCG, the quiet
  program, the order is pre (+0.05%), sel (+0.26%), smsnoiv (+0.73%), all slower than or equal to today.
- By the ticket's gate (one arm paying on two programs) phase 2 does not start.

## Not done, and limits

- 4 threads per core was not measured: no 4-copy job has run and no such capture exists. By the
  lead's plan (ticket, 11:53) those jobs follow only if an arm pays at 1 thread per core.
- Arms `doloop`, `noiv` and the `tpc1` family were built but not run on the card.
- The reproducer passed as a T1 test on slot 2 with the patch (and failed on the build that had the
  pattern but not the `modulo-sched.cc` addend fix); T0, ICE sweeps and x86 identity were not run.
- The twin's cycle counts are bounds under its stated assumptions, not measurements.
- OpenMP builds were not staged; the 4-copy job is four serial processes on one core.
