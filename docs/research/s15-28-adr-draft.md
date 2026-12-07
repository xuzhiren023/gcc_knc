# ADR draft (S15-28): what `-mphinix` promises, and per-program tuning by a training run

**Status:** draft by the S15-28 engineer; not an ADR until the lead files it in `docs/adr/`. The owner
answered choices A-D on 2026-11-19 11:05 EST (recorded on S15-43 to S15-50): A yes; B yes, automatically,
unless shown to slow the program down; C only if results are not affected, otherwise behind a separate
flag; D yes. Evidence and the design comparison: [s15-28-autotune.md](s15-28-autotune.md).

## Context

Owner, 2026-11-19: one flag that analyzes the user's program and sets the best combination of KNC
settings. Today `-mphinix` is a fixed expansion (`-O3` plus the KNC defaults and `-fno-math-errno`).

Measured on the 18 development units, serial, geometric mean (S15-28 card batch, 2026-11-19):

| | Ratio to `-O2 -march=knc` |
| --- | ---: |
| `-mphinix` today | 0.974 |
| best measured combination per unit | 0.951 (0.976 of `-mphinix`) |

- No unit is more than 3% slower with `-mphinix` than with `-O2`; heat-3d (0.762) and Q1/Q2 (0.899) gain
  most.
- The per-program winners are whole-program settings: LTO (MilkyWay 0.913 of `-mphinix`),
  `--param=knc-threads-per-core=1` (ludcmp 0.876, atax 0.962, but STREAM 1.082 and NPB-MG 1.086), 2 MiB
  pages at link time (cholesky 0.933, ludcmp 0.912 of `-O2`).
- The largest lever is at run time: threads per core, 0.56-0.83 of the default on short OpenMP runs, with
  four per core best on long ones (S13-02).
- None of the quantities that decide these (run length, number of parallel regions, array sizes, which
  way the density setting cuts) is visible to a compiler that only reads the source.
- `-mphinix` output equals `-O2` output on all 18 units, so today's expansion keeps the results contract
  on the development corpus.

## Proposed decision

1. **`-mphinix` alone stays a fixed expansion with no analysis of the program.** Its contents are set
   by corpus measurement (owner rule of 2026-11-10: best median, no program more than 5% slower than
   `-O2 -march=knc` without a known cause). What the compiler can decide per loop from the source goes into
   the KNC heuristics, where `-O2` users get it too, not into a per-program tuner.
2. **Per-program tuning uses one training run, as PGO does.**
   - `-mphinix=train` builds an instrumented program. Its run on the card records edge counts, the number
     and time of parallel regions, the run time and the sizes of large allocations.
   - `-mphinix`, when such a record is present, uses the profile and stores the chosen run-time settings
     (threads per core, 2 MiB pages) in the program, where the runtimes read them.
   - This is the owner's one-flag PGO (2026-11-13) and this user story in one mechanism.
3. **Contract of every automatic choice.**
   - Results stay what `-O2 -march=knc` gives: no fast-math, no reassociation, no approximation. The one
     existing exception stays: math functions do not set `errno`.
   - A setting the user gives explicitly always wins, whether an option, a `--param` or an environment
     variable.
   - With no record, a record that does not match the source, or a failed training run, the result is
     plain `-mphinix` and one warning.
   - No tuned choice may make a development or held-out unit more than 3% slower than plain `-mphinix`.
   - `-###` and `OMP_DISPLAY_ENV=verbose` show what was chosen and why.
4. **The empirical tuner (`knc-autotune`, BACKLOG E7-18) is a host tool, not a compiler flag.** It runs the
   user's command on the card over the candidate settings and compares outputs. The project uses it to
   judge the choices of point 2; shipping it to users is optional.

## Choices for the owner

| # | Question | Options | Engineer's recommendation |
| --- | --- | --- | --- |
| A | May the flag need a training run? | yes, as PGO / no, one compile only | yes: without a run only the fixed expansion is possible |
| B | May a tuned build link 2 MiB pages (`-mknc-huge-alloc`, which replaces `malloc` in the program)? | only when the record shows large allocations / always with `-mphinix` / never implicitly (today's ruling) | only when the record shows them |
| C | May a tuned program change its own default thread count (1-4 per core)? FP reductions can differ in the last bits, as with any change of thread count | yes, when the user sets nothing / no, print the advice only | yes, when the user sets nothing |
| D | Ship `knc-autotune` to users? | yes / internal only | internal first |

## Consequences

- Users who only add `-mphinix` get what they get today, kept current by measurement.
- Users who can run their program once get the link and run-time settings chosen for it: up to 7-9% from
  2 MiB pages on programs with large arrays, and 17-44% on short OpenMP programs if the density rule
  holds. The serial compile-side oracle beyond `-mphinix` is 2.4% on the geometric mean, and the
  measuring tool is what reaches it.
- New code: a driver option, a recorder in the runtimes, a note the runtimes read, and the choice rule.
  The rule for threads per core rests on seven programs (S13-02) and must be checked on held-out units
  before it is on by default.
- No per-function flag selection is built: the batch found gains only from whole-program settings, and
  their sign changes from unit to unit.

## Rejected

- **Static per-function flag selection:** S15-09 found almost nothing for it to select, S15-28 found no
  source-visible pattern in what wins, and rules justified by one unit each would tune the compiler to
  single programs.
- **ML flag prediction** (Milepost GCC and similar): predicts instead of measuring; out since E7-18.
- **Automatic `-ffast-math` or auto-parallelized FP reductions:** change results.
