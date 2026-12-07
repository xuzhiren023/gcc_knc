# Degree of auto-parallelization and auto-vectorization on today's head (S16-292, round 2, revised)

Date 2026-12-06 (EST). Static analysis on the host. No card, no GCC build. Round 2 replaces the round-1 join (a union per source line) with a join per loop and per function.

## Answer

Headline (all loops, share of run time of the 43 measured programs, 590.2 s): at the product setting (`-O2 -mphinix`, plus each program's own reach flags) the compiler has a transformed version of loops that hold
**21.3% of the run time**: 6.8% in loops both parallelized and vectorized, 3.7% parallelized only ("parallel version compiled, guard-serial"), 10.9% vectorized only.
44.9% sits in loops that stay untransformed, **16.3% is unlocated** (profile rows with no source line whose function has mixed loop fates, no loops, or is absent from the dumps: the compiler's reach on it is not known),
13.7% is library code the compiler cannot touch, 2.5% is libm, 1.2% is located code outside loops, and 0.0% each is mixed or undetermined (0.19 s and 0.1 s).
Per stratum (all loops, transformed %; unlocated %): B 0.8 (26.8), C 4.3 (6.6), G 17.1 (21.6), H 4.4 (3.1), N 36.6 (10.4), S 10.1 (39.8).

- 128.0 s of S16-149 application profile rows carry no file or line. They include loop kernels (S1 olb collide 21.9 s, B2 blake3 8.2 s, N8 intersect 5.7 s, vecDot 4.7 s, S2 movef 3.0 s). They are now judged by symbol: 31.5 s are resolved because the function's loops all share one fate (30.4 s neither, 0.5 par, 0.3 vec, 0.3 both); 96.5 s stay **unlocated**, which is neither a fate nor residual. The denominator stays 590.2 s. S1 and B2 are mostly unlocated, so their per-program shares are lower bounds on what is transformed.
- The pooled figure is dominated by one program: N2 holds 41.4% of all transformed seconds (N5 15.2%, N7 9.2%, N11 7.3%, S2 6.4%, G1 5.6%). **Without N2 the pooled share is 14.4%.**
  The **per-program median is 1.5%** and the mean 16.3%. Use the median for "typical program", the pool for "typical second".
- **Hot loops only** (loops and unlocated functions at or above 1% of a program's time, 446.6 s): pooled transformed 20.1%, per-program mean 15.1%, and the **per-program median is 0.0%**, because only 21 of the 43 programs have any hot transformed loop.
  Per stratum (pooled hot, transformed %): B 0.7, C 4.2, G 16.5, H 2.9, N 35.0, S 8.6. Of the hot seconds 84.9 s (19.0%) are undetermined or unlocated. The headline counts all loops, so it is the true share of run time; `degree-all.tsv` holds every fated row, `degree.tsv` the hot ones.
- 4 programs have at least 50% of their time in parallel-compiled loops, 6 in parallel-or-vector loops, 26 are **kernel-only** (under 10%), 7 sit between 10% and 50%, 4 have nothing transformed.
- "par" means a parallel version of the loop was compiled. Every PHINIX region carries guard, nesting and cost serial fallbacks, so the static data cannot say how many seconds run in parallel. Run-time fates need the card (S16-173).
- **Mixed** (own column): a loop line with several inlined copies where fewer than half of the copies have a parallel version (N11 run.c:222, 2 of 8 copies, 0.19 s) is not credited as par or both. The half cut decides no other material row: N7 flip_block is par because the screen input blur.pgm is P5 (1 channel), so flip_block<uchar,1> is the hot copy; the serial copies are C=3 and C=4 ('3 iterations' and '4 iterations' at 655:33) and the four parallel groups at 653:31 are C=1 and C=2.
- S2 col and movef: the two-index `do concurrent` gives two loop levels at one location, the outer parallel and the inner serial and vectorized, so the fate is both (these are loop levels, not copies).
- H1 bli_ddgemm_generic_ref (6.21 s) is neither: the six outlined parallel bodies (_loopfn.6 to .11) are the output loops into c, the hot k loop is "not vectorized: multiple nested loops / bad loop form", and no parallel group covers k. It is recorded as a hand-read fate (`MANUAL` in degree.py) because all its loops carry one macro use line.
- N13 minimp3.h:1641 is vectorized with masks using 4 of 16 lanes, so the vector gain is small.
- Not in the pool: S6 mfem (45.87 s) and S7 sundials (5.55 s) were measured in S16-149 but have no PROD ledger (the PROD build fails on source files unreadable by this account, DENY ACLs, LEAD-REQUEST-2), so their fates are unknown; G3 has no seconds (exits 139 in both compilers, S16-130). S6 alone is about 7% of the measured corpus time.
- Ceilings (bounds, not predictions) are in the table. C1 (parallel 60x, vector-only 8x) double-counts loops that were already vectorized in the timed binary (at least 23 s, lead's figure), so C1 overstates. C2 (every hot located loop covered at 60x) is a pure upper bound and ignores unlocated time.
- The largest untransformed hot seconds are refused for P5 (exit or trip count cannot be analyzed), P3, P4 (dependence not proved) and P8 (outlining would change x87 excess precision); the bucket table at the end has the seconds. N6 pamscale.c:1330 (35.6 s) and :1427 (25.0 s) are neither.

## Method

1. **Ledger.** `tools/devcorpus/reach.py --ledger --product-prefix` builds each program with its recipe flags plus `-O2 -march=knc -g -mphinix` (arm PROD). Compiler: S16-289 tree driver, knc 9b747f12b26, through the wrappers under `.work/_shared/S16-292/prodprefix/`.
   This build lacks S16-290 (callback speculation) and S16-288 (advisor text); the S16-269 "loop stays serial: why" lines are present.
2. **Seconds.** S16-149 `regions.tsv` (exclusive seconds per workload, file, line, column, symbol) and `programs.tsv` (target_cpu_s, library breakdown). The timed binaries are the S16-148 pre-entry S arm (4baa063d400), not the S17 final tree.
3. **Join per loop and per function.** Each region second is attributed to the innermost loop whose source extent (header to end) holds its line, in the region's own function (symbol). A loop's fate comes from that function's PROD dumps (`loops.vect.gz`, `loops.parloops2`); par is inherited from enclosing loops.
   Evidence by line: C/C++ header..header+2 or the end line; Fortran the first 4 or last 11 lines of the loop (array statements and body-reported diagnostics; limit: array-statement loops are matched by this window, not by statement).
   Body keys that "never loop" are credited to their enclosing loop. Parallel decisions are read from `loops.parloops2` and from `loops.opt` (loops parallelized after vectorization or inside a forwarding clone appear only there); in `loops.opt` each group of parallel lines ends at an "adaptive worker selection" line, which is matched by definition line and order to the function sections of `loops.vect.gz`.
   A `.knc_parallel.N` clone keeps its own identity; its decisions count for the parent only when the parent is a "knc forwarding entry" to it (cft1st yes, the C5 op_trans instance no). A function present in the dumps with no decision for a loop is neither; there is no per-line union fallback, and an unknown function in a dumped file is undetermined.
   Profile rows without a source line are judged by symbol over the dumps of every TU of the program: the function's loops (analyzed loop locations plus flagged lines) must all share one fate, otherwise the seconds are unlocated.
   An explicit "loop stays serial" line for the loop is labelled "stays serial (dump)"; no decision at all is "dumps (no decision)". An indented macro use is only treated as such in C and C++ files.
   Inlined copies: a loop line with parallel groups and "stays serial" lines in the same function is mixed when under half of the copies are parallel. A macro use inside a loop (an indented upper-case call line) is looked up at its own line in the dumps and falls back to its loop; a macro-generated function (line of the macro invocation) takes its single or uniform fate, or is undetermined when its fates are mixed.
   Function names are matched with a trailing Fortran underscore dropped and C1/C2, D1/D2 constructor variants merged; a TU without loops.vect.gz (S10 builds with -fno-tree-vectorize) names its functions from the source definition line; a profile path ('pkg/pkg/src/x.c') is matched to its build copy ('source/src/x.c') by suffix.
   Seconds by evidence (see the table below the strata):  dumps (no decision) 226.0, symbol 107.8, enclosing loop parallel 16.4, undetermined (mixed macro function) 6.2, ledger 2.2, function fate (macro-generated) 0.8, undetermined (function not in the dumps) 0.1.
4. **Line shifts.** Sources changed by build.sh patches after S16-148: difflib maps old to new lines per file; only N5 needed it (+3) among files over 0.05 s. Compiler-header paths (cygdrive, C:/ and relative forms) are normalized.
5. **Library split.** Library seconds are split into untouchable (string/memory, malloc, I/O, libc unexported, other) and libm; the rest is a non-loop residual of the program's own code. "reach cov %" is the share in compiler-reachable code that is transformed.
6. **Ceilings.** C1 = T/(T-par-vec+par/60+vec/8); C2 = T/(T-hot_neither-covered+(hot_neither+covered)/60).
7. **Reach delta** versus the S16-148 pre-entry ledger: loops newly covered and lost, with their seconds (columns "new" and "lost"); the pre-entry fate applies the same at-the-loop test as the new fate, so an array statement elsewhere in a loop does not mark the whole loop.

## Tables

The column "undetermined %" is the share whose fate the dumps cannot settle; "unlocated %" is time in functions profiled without a source line whose loops do not share one fate; "mixed %" is the inlined-copy case above.

| Program | S | T s | both % | par % | vec % | mixed % | neither % | undetermined % | unlocated % | lib untouch % | libm % | located code outside loops % | reach cov % | C1 x | C2 x | new loops/s | lost loops/s |
|---|---|--:|--:|--:|--:|--:|--:|--:|--:|--:|--:|--:|--:|--:|--:|--:|--:|
| B1 | B | 1.79 | 0.0 | 1.9 | 0.0 | 0.0 | 45.0 | 0.0 | 44.7 | 8.4 | 0.0 | 0.0 | 2.1 | 1.02 | 1.80 | 0/0.00 | 0/0.00 |
| B10 | B | 3.67 | 0.0 | 0.0 | 0.0 | 0.0 | 26.9 | 0.0 | 2.1 | 65.4 | 0.0 | 5.6 | 0.0 | 1.00 | 1.31 | 0/0.00 | 0/0.00 |
| B2 | B | 8.53 | 0.0 | 0.0 | 0.0 | 0.0 | 3.6 | 0.0 | 96.0 | 0.4 | 0.0 | 0.0 | 0.0 | 1.00 | 1.03 | 0/0.00 | 0/0.00 |
| B4 | B | 5.69 | 0.0 | 0.0 | 0.0 | 0.0 | 62.4 | 0.0 | 0.8 | 36.2 | 0.0 | 0.6 | 0.0 | 1.00 | 2.47 | 0/0.00 | 0/0.00 |
| B5 | B | 2.35 | 0.0 | 0.0 | 0.0 | 0.0 | 63.4 | 0.0 | 7.9 | 28.7 | 0.0 | 0.0 | 0.0 | 1.00 | 2.61 | 0/0.00 | 0/0.00 |
| B6 | B | 11.50 | 0.1 | 3.7 | 0.0 | 0.0 | 61.4 | 0.0 | 23.8 | 8.4 | 0.0 | 2.6 | 4.1 | 1.04 | 2.14 | 0/0.00 | 0/0.00 |
| B7 | B | 17.63 | 0.0 | 0.0 | 0.0 | 0.0 | 28.1 | 0.0 | 17.8 | 53.5 | 0.0 | 0.7 | 0.0 | 1.00 | 1.26 | 0/0.00 | 0/0.00 |
| B8 | B | 8.08 | 0.0 | 0.0 | 0.0 | 0.0 | 30.9 | 0.0 | 11.5 | 57.4 | 0.0 | 0.2 | 0.0 | 1.00 | 1.39 | 0/0.00 | 0/0.00 |
| B9 | B | 1.80 | 0.0 | 0.0 | 0.0 | 0.0 | 15.3 | 0.0 | 13.6 | 70.1 | 0.0 | 1.0 | 0.0 | 1.00 | 1.10 | 0/0.00 | 0/0.00 |
| C5 | C | 8.39 | 3.8 | 7.5 | 3.1 | 0.0 | 64.7 | 0.0 | 0.3 | 0.2 | 0.0 | 20.4 | 14.4 | 1.16 | 3.83 | 0/0.00 | 3/3.21 |
| C6 | C | 10.40 | 0.0 | 0.0 | 0.0 | 0.0 | 45.1 | 0.0 | 4.6 | 37.5 | 9.7 | 3.0 | 0.0 | 1.00 | 1.65 | 0/0.00 | 2/0.01 |
| C8 | C | 13.49 | 0.0 | 1.3 | 0.0 | 0.0 | 30.5 | 0.0 | 12.1 | 54.4 | 0.0 | 1.7 | 2.8 | 1.01 | 1.23 | 0/0.00 | 1/0.01 |
| G1 | G | 7.23 | 90.6 | 6.1 | 0.0 | 0.0 | 0.7 | 0.0 | 2.3 | 0.0 | 0.0 | 0.3 | 96.7 | 20.30 | 20.30 | 0/0.00 | 0/0.00 |
| G2 | G | 12.86 | 1.9 | 0.0 | 0.1 | 0.0 | 13.6 | 0.0 | 33.8 | 9.2 | 41.4 | 0.0 | 2.3 | 1.02 | 1.15 | 0/0.00 | 1/0.17 |
| G3 | G | - | - | - | - | - | - | - | - | - | - | - | - | - | - | - | unavailable: program exited 139 in xc_lda_exc with both compilers in S16-130 |
| G4 | G | 1.31 | 4.5 | 4.5 | 0.8 | 0.0 | 48.3 | 0.0 | 32.0 | 7.3 | 2.6 | 0.0 | 10.5 | 1.10 | 1.40 | 1/0.00 | 0/0.00 |
| G6 | G | 7.88 | 0.0 | 0.0 | 0.0 | 0.0 | 29.0 | 0.0 | 36.3 | 34.7 | 0.0 | 0.0 | 0.0 | 1.00 | 1.35 | 0/0.00 | 0/0.00 |
| G7 | G | 11.73 | 0.7 | 0.0 | 0.1 | 0.0 | 41.3 | 0.0 | 11.0 | 36.0 | 0.0 | 11.0 | 1.2 | 1.01 | 1.40 | 0/0.00 | 3/0.01 |
| G8 | G | 2.64 | 0.0 | 0.0 | 0.0 | 0.0 | 13.0 | 0.0 | 13.5 | 54.2 | 0.0 | 19.3 | 0.0 | 1.00 | 1.11 | 0/0.00 | 0/0.00 |
| H1 | H | 27.42 | 0.0 | 0.0 | 0.0 | 0.0 | 25.3 | 0.4 | 0.3 | 74.0 | 0.0 | 0.0 | 0.0 | 1.00 | 1.32 | 0/0.00 | 4/6.32 |
| H2 | H | 9.64 | 0.3 | 1.2 | 0.0 | 0.0 | 35.9 | 0.0 | 4.9 | 56.9 | 0.0 | 0.8 | 3.5 | 1.02 | 1.46 | 1/0.06 | 3/0.02 |
| H3 | H | 1.81 | 0.0 | 0.0 | 0.0 | 0.0 | 98.9 | 0.0 | 0.0 | 1.1 | 0.0 | 0.0 | 0.0 | 1.00 | 36.86 | 0/0.00 | 0/0.00 |
| H4 | H | 12.65 | 0.0 | 0.0 | 0.0 | 0.0 | 100.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 1.00 | 60.00 | 0/0.00 | 0/0.00 |
| H5 | H | 5.27 | 0.3 | 3.5 | 0.0 | 0.0 | 87.7 | 0.0 | 0.8 | 0.2 | 7.5 | 0.0 | 3.8 | 1.04 | 9.69 | 0/0.00 | 0/0.00 |
| H7 | H | 3.98 | 0.0 | 0.0 | 0.0 | 0.0 | 86.7 | 0.0 | 6.1 | 5.5 | 0.0 | 1.6 | 0.0 | 1.00 | 5.25 | 0/0.00 | 3/0.84 |
| H8 | H | 12.73 | 1.3 | 4.8 | 5.9 | 0.0 | 67.8 | 0.0 | 11.5 | 3.5 | 4.6 | 0.7 | 12.5 | 1.13 | 2.27 | 3/0.50 | 15/0.35 |
| H9 | H | 3.67 | 0.0 | 0.0 | 40.7 | 0.0 | 5.0 | 0.0 | 3.8 | 27.9 | 22.7 | 0.0 | 56.4 | 1.55 | 1.79 | 0/0.00 | 0/0.00 |
| N1 | N | 25.82 | 3.1 | 0.2 | 3.9 | 0.0 | 86.8 | 0.0 | 5.2 | 0.7 | 0.0 | 0.0 | 7.3 | 1.07 | 9.09 | 0/0.00 | 0/0.00 |
| N10 | N | 12.01 | 28.8 | 0.0 | 21.2 | 0.0 | 17.3 | 0.0 | 28.0 | 4.7 | 0.0 | 0.0 | 52.4 | 1.88 | 2.90 | 0/0.00 | 0/0.00 |
| N11 | N | 10.95 | 2.5 | 0.0 | 81.8 | 1.7 | 7.6 | 0.0 | 0.9 | 1.3 | 4.2 | 0.0 | 85.4 | 3.85 | 9.79 | 0/0.00 | 1/0.19 |
| N12 | N | 3.21 | 16.8 | 6.0 | 18.7 | 0.0 | 34.3 | 0.0 | 10.9 | 12.1 | 1.3 | 0.0 | 47.2 | 1.63 | 3.81 | 0/0.00 | 0/0.00 |
| N13 | N | 7.23 | 0.0 | 0.0 | 26.3 | 0.0 | 56.9 | 0.0 | 12.6 | 4.2 | 0.0 | 0.0 | 27.4 | 1.30 | 4.06 | 1/1.87 | 3/0.34 |
| N2 | N | 78.40 | 0.3 | 8.1 | 58.0 | 0.0 | 30.6 | 0.0 | 0.0 | 0.5 | 0.0 | 2.4 | 66.8 | 2.44 | 16.62 | 2/26.38 | 0/0.00 |
| N3 | N | 5.89 | 0.2 | 0.1 | 10.3 | 0.0 | 49.7 | 0.0 | 12.3 | 25.0 | 2.0 | 0.3 | 14.2 | 1.10 | 1.85 | 1/0.02 | 4/0.02 |
| N4 | N | 4.73 | 0.9 | 1.9 | 0.3 | 0.0 | 61.2 | 0.0 | 13.6 | 20.9 | 0.0 | 1.3 | 3.9 | 1.03 | 2.26 | 0/0.00 | 0/0.00 |
| N5 | N | 20.53 | 92.8 | 0.0 | 0.0 | 0.0 | 0.2 | 0.0 | 0.0 | 6.7 | 0.0 | 0.2 | 99.5 | 11.50 | 11.50 | 1/19.06 | 1/0.00 |
| N6 | N | 62.45 | 0.1 | 0.0 | 0.0 | 0.0 | 99.8 | 0.0 | 0.0 | 0.1 | 0.0 | 0.0 | 0.1 | 1.00 | 37.65 | 0/0.00 | 0/0.00 |
| N7 | N | 19.86 | 0.0 | 58.0 | 0.0 | 0.0 | 41.5 | 0.0 | 0.0 | 0.5 | 0.0 | 0.0 | 58.2 | 2.33 | 21.55 | 0/0.00 | 0/0.00 |
| N8 | N | 32.67 | 0.0 | 0.0 | 0.0 | 0.0 | 13.8 | 0.0 | 67.1 | 3.0 | 16.0 | 0.0 | 0.0 | 1.00 | 1.14 | 0/0.00 | 0/0.00 |
| S1 | S | 29.50 | 0.6 | 0.0 | 0.0 | 0.0 | 16.7 | 0.0 | 81.0 | 1.5 | 0.0 | 0.2 | 0.6 | 1.01 | 1.12 | 0/0.00 | 8/0.06 |
| S10 | S | 9.78 | 0.0 | 6.7 | 0.0 | 0.0 | 31.9 | 0.0 | 55.1 | 6.3 | 0.0 | 0.0 | 7.1 | 1.07 | 1.31 | 0/0.00 | 70/2.42 |
| S2 | S | 13.01 | 60.4 | 0.0 | 1.2 | 0.0 | 2.0 | 0.0 | 23.5 | 12.9 | 0.0 | 0.0 | 70.8 | 2.53 | 2.54 | 0/0.00 | 0/0.00 |
| S3 | S | 34.45 | 0.2 | 0.3 | 0.9 | 0.0 | 84.2 | 0.0 | 12.1 | 2.0 | 0.2 | 0.2 | 1.3 | 1.01 | 5.64 | 0/0.00 | 0/0.00 |
| S4 | S | 5.60 | 0.0 | 0.5 | 0.0 | 0.0 | 75.3 | 0.0 | 4.5 | 7.3 | 12.5 | 0.0 | 0.5 | 1.00 | 3.68 | 0/0.00 | 0/0.00 |
| S6 | S | - | - | - | - | - | - | - | - | - | - | - | - | - | - | - | no PROD ledger: build exit 1 (source files unreadable by this account, see LEAD-REQUEST-2) |
| S7 | S | - | - | - | - | - | - | - | - | - | - | - | - | - | - | - | no PROD ledger: build exit 1 (source files unreadable by this account, see LEAD-REQUEST-2) |

| Stratum | programs | par >=50% | par+vec >=50% | kernel-only (<10%) | 10-50% | nothing transformed |
|---|--:|--:|--:|--:|--:|--:|
| B | 9 | 0 | 0 | 7 | 0 | 2 |
| C | 3 | 0 | 0 | 2 | 1 | 0 |
| G | 6 | 1 | 1 | 5 | 0 | 0 |
| H | 8 | 0 | 0 | 4 | 2 | 2 |
| N | 12 | 2 | 4 | 4 | 4 | 0 |
| S | 5 | 1 | 1 | 4 | 0 | 0 |
| all | 43 | 4 | 6 | 26 | 7 | 4 |

| Stratum | total s | both % | par-compiled % | vec % | transformed % | mixed % | neither % | undetermined % | unlocated % | lib untouch % | libm % | located code outside loops % | per-program median transformed % | mean % | new loops/s | lost loops/s |
|---|--:|--:|--:|--:|--:|--:|--:|--:|--:|--:|--:|--:|--:|--:|--:|--:|
| B | 61.0 | 0.0 | 0.7 | 0.0 | 0.8 | 0.0 | 35.9 | 0.0 | 26.8 | 35.4 | 0.0 | 1.1 | 0.0 | 0.6 | 0/0.00 | 0/0.00 |
| C | 32.3 | 1.0 | 2.5 | 0.8 | 4.3 | 0.0 | 44.1 | 0.0 | 6.6 | 34.9 | 3.1 | 7.0 | 1.3 | 5.2 | 0/0.00 | 6/3.23 |
| G | 43.6 | 15.9 | 1.1 | 0.1 | 17.1 | 0.0 | 22.7 | 0.0 | 21.6 | 22.1 | 12.3 | 4.2 | 1.4 | 18.2 | 1/0.00 | 4/0.18 |
| H | 77.2 | 0.3 | 1.2 | 2.9 | 4.4 | 0.0 | 54.1 | 0.1 | 3.1 | 35.6 | 2.3 | 0.3 | 0.8 | 7.3 | 4/0.56 | 25/7.54 |
| N | 283.8 | 8.6 | 6.4 | 21.5 | 36.6 | 0.1 | 47.7 | 0.0 | 10.4 | 2.5 | 2.1 | 0.7 | 33.9 | 36.7 | 5/47.33 | 9/0.56 |
| S | 92.3 | 8.8 | 0.8 | 0.5 | 10.1 | 0.0 | 45.0 | 0.0 | 39.8 | 4.2 | 0.8 | 0.1 | 1.3 | 14.1 | 0/0.00 | 78/2.49 |
| all | 590.2 | 6.8 | 3.7 | 10.9 | 21.3 | 0.0 | 44.9 | 0.0 | 16.3 | 13.7 | 2.5 | 1.2 | 1.5 | 16.3 | 10/47.89 | 122/14.00 |

Share of all transformed seconds by program: N2 41.4%, N5 15.2%, N7 9.2%, N11 7.3%, S2 6.4%, G1 5.6%
Pooled transformed share without N2: 14.4%
Hot seconds (loops at or above 1% of program time): 446.64; undetermined or unlocated: 84.85 (19.0%).

Hot loops only (>= 1% of program time; the headline above counts all loops):

| Stratum | programs | with a hot transformed loop | pooled transformed % | per-program median % | mean % |
|---|--:|--:|--:|--:|--:|
| B | 9 | 2 | 0.7 | 0.0 | 0.6 |
| C | 3 | 2 | 4.2 | 1.2 | 5.2 |
| G | 6 | 3 | 16.5 | 0.7 | 16.9 |
| H | 8 | 3 | 2.9 | 0.0 | 6.1 |
| N | 12 | 9 | 35.0 | 32.6 | 34.7 |
| S | 5 | 2 | 8.6 | 0.0 | 12.2 |
| all | 43 | 21 | 20.1 | 0.0 | 15.1 |

Evidence behind the loop seconds: stays serial (dump) 225.2 s, symbol 107.9 s, unlocated: mixed, loopless or absent 96.5 s, function fate (no source line) 31.5 s, enclosing loop parallel 16.4 s, stays serial: hot k loop not vectorized (multiple nested loops), no parallel group covers k 6.2 s, ledger 2.0 s, dumps (no decision) 0.8 s, function fate (macro-generated) 0.8 s, undetermined: function not in the dumps 0.1 s

| Bucket | hot seconds |
|---|--:|
| P5 | 73.28 |
| P3 | 45.51 |
| P4 | 43.76 |
| P8 | 35.58 |
| none | 25.53 |
| optimized | 10.98 |
| V1 | 2.85 |
| V12 | 1.77 |
| U | 1.68 |
| V3 | 1.11 |
| V5 | 0.79 |
| V6 | 0.40 |

## Limits

- Static fate, not run-time speed. "par" is a compiled parallel version behind guards; the share actually run in parallel needs S16-173.
- Seconds come from the S16-148 pre-entry binaries, the fates from today's head; the join is by source extent and function, so a loop restructured by a later patch beyond the difflib map is matched by function only.
- Fates checked in LEAD-REQUEST-4 to 6: C5 matrix_default_mul.h:115 (op_trans instance) is neither; N10 genann 397/367/310, N1 force.c:1081, N12 rate.c:187 and fft4g.c:1064, S2 col.F90:87 are both; H8 mlp.c:65 is par (enclosing loop parallel); N11 run.c:224 vec, :222 mixed; N13 minimp3.h:1641 vec; N12 sox_write_sw_samples is neither (raw.c:118:1 stays serial).
- S6, S7, G3 have no fates (see the Answer). H1 holds no transformed kernel the compiler can locate (library 74.0%).
- C1 double counts already-vectorized loops in the timed binary; both ceilings ignore memory-bandwidth limits and Amdahl effects of the guards.
- Per-row data: `.work/_shared/S16-292/degree.tsv` (hot loops) and `degree-all.tsv` (every fated row, unlocated functions as file "(no source line)").
