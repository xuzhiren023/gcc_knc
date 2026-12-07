# ADR-0017: A whole-card metric for unmodified programs, published next to M5

**Status:** Accepted 2026-11-22 (owner, after the external review: "Yes add it").
**Does not change:** ADR-0016. M5 stays frozen as written: serial, one pinned worker, scored against GCC 5.1.1.
**Source:** `docs/research/external-review-2026-11-22.md`, finding 1 and open decision 1.

## Why

M5 measures code quality per worker. A compiler that safely spreads one unmodified program over the card gets no
credit there, although that is the largest gain available for ordinary code: S15-83's capture shows unmodified,
pragma-free spectral-norm at n = 1000 taking 2.138 s at `-O3` with one worker and 0.147 s with automatic
parallelization at 60 threads (14.5x), and losing at n = 100 (26.1 ms against 53.6 ms). The project's goal for
`-mphinix` (owner, 2026-11-21/22) is that ordinary code uses both the vector unit and the card's parallelism, so the
product needs a number that can see it.

## Decision

A second published metric, the **whole-card panel**, reported alongside M5 and never folded into its score.

1. **Unit.** One unmodified program source (no pragmas or source edits for KNC), one fixed input, one invocation,
   launch to exit, on the whole card within a declared affinity and memory budget. Programs that already contain
   OpenMP directives are reported in a separate column from pragma-free ones.
2. **Arms, same compiler build, flags, runtimes and data:** one worker (the M5 arm); the compiler's own choice
   (`-mphinix`, including automatic parallelization and its thread choice once S15-88 lands); fixed teams of 60,
   120 and 240; and a hand-parallel reference where one exists (attribution only). GCC 5.1.1 with one worker stays
   visible as the donor comparison.
3. **Columns:** wall time, speedup over one worker and over the donor, total CPU seconds (efficiency), worker count
   chosen, peak memory, and whether output equals the one-worker output byte for byte (exact-results rule; a
   program whose output differs is a failure, not a speedup).
4. **Honesty rules:** report the eligible-program count, fallbacks to serial and every regression; include small
   inputs where parallel loses (the compiler's choice must not lose more than 5% to one worker there); concurrent
   independent invocations count only as throughput, never as a speedup of one program.
5. **Inputs:** each unit has at least one small and one large frozen input. The next sealed set of programs and
   inputs is frozen before any tuning of the selector looks at results (review decision 4).

## Consequences

S15-83 (census and gains), S15-87 (`-mphinix` turns on OpenMP) and S15-88 (automatic thread choice) report into this
panel. A ticket builds the panel runner and its first report on the M5 development units and the S15-57 OpenMP
programs. M6's release notes show both M5 and the panel.

## Amendment 1 (owner, 2026-11-23): the headline is program speed against GCC 5.1.1

Owner: "For a good business case our benchmark goal should always be the same program speed with gcc 5.1.1. New
optimization that we have but gcc 5.1.1 dont have is fair game."

- **Headline metric:** wall time of the same unmodified program and input, GCC-KNC in its best mode (any exact
  optimization it has, including OpenMP from `-mphinix`, automatic parallelization and the whole card) against
  GCC 5.1.1 `-O2` (one worker: the donor has no KNC OpenMP runtime and no vectorizer for IMCI). Exactness is unchanged:
  output must equal the GCC-KNC one-worker output byte for byte (or the program's own verification where its output
  is defined only to a tolerance), else the row is a failure.
- **M5 (ADR-0016)** stays as the engineering control (strict matched `-O2`, serial against serial); it is no longer
  the business number.
- Why today's published numbers (1.36x at `-O2`, 1.51x at `-mphinix`, medians over 314 programs) miss the large wins:
  they are one-worker medians, automatic parallelization (`-ftree-parallelize-loops`, S15-93/S15-96) is not in
  `-mphinix`, several wins are hand references not yet built into the compiler (S15-92, S15-112, S15-113), and a
  15x win on a few programs does not move a median of 314.
- Consequences: S15-90's first report leads with this metric (median and geomean, with the per-program list); the
  guarded automatic parallelization joins `-mphinix` once S15-96 merges and S15-88 chooses thread counts without a
  user N and loses at most 5% on small inputs (rule 4 above).

**Amendment 1a (owner, 2026-11-26, "Agreed for o3 comparison").** The donor denominator for the headline is GCC 5.1.1's faster exact setting of `-O2` and `-O3` per program and input; matched `-O2`/`-O2` and `-O3`/`-O3` columns are reported beside it.

**Pointer (2026-11-28).** ADR-0021 points 4 and 5 amend amendment 1. Autopar's join condition is part of the S16-69 gate, and joining `-mphinix` is the owner's decision after it. The headline row is measured at `-mphinix` once a mechanism has joined, against GCC 5.1.1's faster of `-O2`/`-O3` and GCC-KNC `-O2`, both on one worker.

**Pointer (2026-11-28, ADR-0023).** Autopar's production authorization is the upstream option: bare `-ftree-parallelize-loops` for a run-time worker choice, `=N` for a fixed count.
