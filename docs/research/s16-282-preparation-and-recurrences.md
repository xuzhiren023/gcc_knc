# S16-282: independent preparation around ordered updates (R6) and composable recurrences (R5)

Consultant round 3, items 5 and 6 (`docs/research/s17b-cpa-consultant-memo.md`, "Round 3"). Coverage first; a prototype only for a survivor.

**Result: both mechanisms are killed at the gate, so no prototype was run and no card time was requested.**
- R6 reaches the gate on two programs: N1 (26.7%, at most 40.7%) and N2 (24.6%, 23.7%). Both are stratum N, so the rule of 3 programs from at least 2 strata fails.
- The only possible third program is G7. Its 20.5% is an upper bound, and its preparation is not reachable as a loop.
- Both reachers have prior evidence against an easy win:
  - N2's time is the same `countm` time that S16-279's P4 arm already recovered 1.26x from.
  - S16-276 measured a scalar split of N1's index stage at 0.91x (issue-bound).
- No hot loop has an integer max-plus, min-plus or mask-xor recurrence, so R5 has no candidates.

## Method

- **Base.** S16-273 `census.tsv` T1 seconds (one core, `-mphinix`) and the S16-149 serial confirmation: `loop-seconds.tsv` for loops, `regions.tsv` for lines and functions.
- **Candidates.** Every loop whose exclusive or inclusive time is at least 1% of its program's T1: 294 loops in 44 programs. B9 has no loop at or above 1%.
  - N2's shared code (`stb_image_write.h`, `pngwriter.c`) is divided by the combined N2 T1 (77.78 s). Per-workload rows use `regions.tsv` lines.
  - H4's `loop-seconds.tsv` value (12.65 s) comes from the screen phase and exceeds its confirmation T1 (10.88 s). H4 is therefore stated on the T1 basis: `regions.tsv` confirm gives 10.88 of 10.88 s.
  - Scripts and tables: `.work/_shared/S16-282/{hot.py,src.py,hot.tsv,hotsrc.tsv}`.
- **Classification.** I read the source of each integer or byte loop and sorted each by its carried state. I used S16-279 step 1, S16-253 LEAD-REQUEST-1, S16-266 (stage split) and S16-276 (structural CPA) rather than redo them.
  - S6 (mfem) and S7 (sundials) sources are not readable to this account. They are classified from function names and the cited tickets only.
  - In the S16-148 ledger, every row below is serial (no vectorized or parallel arm), and P60 equals T1 for each of their programs.
  - I did not use S16-269's advisor records.
- **Gate (memo).** S = 1/(1 - 0.6 f (1 - 1/4)) = 1/(1 - 0.45 f). Reaching 1.10x needs f >= 20.2%, where f is the **preparation** share, because only that stage moves into lanes. A mechanism is killed if fewer than 3 programs from at least 2 strata reach the threshold.

## Exactness rule that shapes the R6 census

The base computes scalar `double` in x87 at the Linux default 64-bit significand (`docs/research/knc-div-sqrt.md`). A product or sum moved into IMCI double lanes is rounded to 53 bits, so it can change the output. Under the binding exact-output rule, the preparation in an FP loop can only include integer work, addresses, loads, copies and comparisons. Where that is all the preparation is, as in N1, the loop is credited. Where the preparation is FP arithmetic, R6 reduces to batched loads, which is S16-281's prefetch mechanism; those loops are listed as a sensitivity row and are not credited.

## R6 census: separable preparation, ordered update

Definition used: the loop carries mutable state U (a table, list, bit stream or ordered FP accumulation). A stage P in each iteration reads nothing that U writes in any iteration, and only U consumes P's results. P is computed for 4-16 iterations in lanes, then U runs in the original order.

| Program (stratum) | Loop | Stage P | P share of loop | What U reads / writes | Why P does not read U's state; legality | Seconds, f_P on T1 | Gate S |
|---|---|---|---|---|---|---|---|
| N1 (N) | `site_neighbour_list` neighbour-cell loop `force.c:657` (scalar branch: `VECTOR` is undefined on KNC, `defs.h:430-455`) | For each `jnab`: `jx/jy/jz = ix/iy/iz + nabor[jnab].i/j/k`; the `ifl[]` lookups (`ri = ifl[jx].x`, `jx -= ifl[jx].i`, and so on); `jcell = NCELL(jx,jy,jz)`; the `cell[jcell]` head load. With S16-266's cut, also the `cmol->next` walk | 65/35 P/C (S16-266 row 3; P includes the walk `:674`) | U = `nab[nnab] = cmol->isite + jsite`, `reloc[nnab] = (ri,rj,rk)`, `nnab++`, the overflow `message(FATAL)` | P reads `nabor`, `ifl`, `cell` and the molecule list; U writes only `nab`, `reloc` and `nnab`, which P never reads. The only FP in P is copying `ifl[].x/y/z`, which is exact in any register. The trip count (`n_nabors`, `n_frame_types`) does not depend on U. No new faults: all indexes come from the same tables over the same `jnab` range, so the reads are the original's. No side effects: the `FATAL` check stays in U, in order. Caution: S16-276 counts about 30 instructions per empty cell, and its scalar split of the index stage measured **0.91x** (issue-bound: 33 against 30 instructions per cell). A lane form is unmeasured | 0.65 x 10.67 s = 6.94 s, **26.7%** (at most 10.58 s regions = 40.7%) | 1.137x (at most 1.224x) |
| N2-cpp (N) | candidate loop `stb_image_write.h:928` in `stbi_zlib_compress` (inner `countm` `:862`); lazy loop `:946` | match evaluation `countm(hlist[j], data+i, limit)` for up to 2*quality = 16 bucket entries | 97% of the function (11.24 countm + 0.09 loops of 11.69 s) | U = ordered selection `if (d >= best)` (last maximum wins); then the bucket trim `memmove` (`:936`) and `sbpush` (`:939`) of `data+i` into `hash_table[h]`; then the lazy loop `e > best` with break; bit-stream output | **Legal scope: each candidate loop on its own, within one outer iteration.** During `:928` the bucket is fixed, and `countm` reads only `data`, which neither U nor `out` writes (`out` comes from realloc). The trim and push run **between** `:928` and the lazy loop. The lazy loop rereads `hash_table[h(i+1)]` after that update, so when `h(i+1) == h(i)` it sees `data+i` and the trimmed bucket. Batching the lazy candidates together with `:928`'s, or across outer iterations, needs that case handled (re-read the bucket when the hashes match). No new faults: every byte read is below `hlist[j]+limit <= data+data_len`, because `hlist[j] < data+i`, so reading past the first mismatch stays in bounds. Lanes are masked by `j < n` and the window test. `countm` is pure. Commits: index of last maximum, and find-first for the lazy test | 11.33 s, **24.6%** | 1.124x |
| N2-fortran (N) | same code | same | 97% (7.47 + 0.06 of 7.79 s) | same | same | 7.53 s, **23.7%** | 1.120x |
| N7 (N) | same code (`:922`, `:928`, `:946`) | same | 80% (2.45 + 0.62 of 3.82 s) | same | same | 3.07 s, 15.4% | 1.074x |
| N2, N7 | outer loop `:922` | `zhash(data+i)` and `zhash(data+i+1)` for the next 16 positions | at most the `:922` line time (N7 0.35 s, N2-cpp 0.08 s) | U = bucket trim/push, `i += best` | Reads only `data`. Positions are speculative (`i += best` skips some), masked to `p < data_len-3`. No side effects | <= 1.7% | <= 1.008x |
| B1 (B) | LZ4 forward search `lz4.c:1134/1172` and next-position probe `:1388` | hash of upcoming positions (`LZ4_read_ARCH`, shift, 64-bit `imul`, shift) and `read32(ip)` | about 5 of 14 operations per probe (36%), by instruction count | U = `hashTable[h]` load and store, `read32(match)` compare, exit on match | The forward positions follow only `searchMatchNb` (`step = searchMatchNb++ >> 6`), not table contents. The hash reads only input. A table lookup is U, because a position earlier in the batch with the same `h` changes it. Lanes are bounded by `forwardIp <= mflimitPlusOne`. The 64-bit multiply in lanes is S16-280's multiword form | loop 0.32 s (17.9%); P about 6.4% | 1.03x |
| C6 (C) | `DenseBin::ConstructHistogram` `dense_bin.hpp:112,131` | `data_indices[i]`, byte bin `data_[idx]` (gather), gradient/hessian loads | about half (the rest is two x87 read-add-writes to `hist[bin]`) | U = `grad[ti] += g`, `hess[ti] += h` (FP, order and bin conflicts) | P reads only indices, bins and gradients; only U writes `hist`. Loads only, at the original indexes | loop 0.76 s (7.3%); P <= 3.6% | <= 1.02x |
| C6 (C) | `DenseBin::Split` `dense_bin.hpp:348` | index, bin gather, class compares | most of the loop | U = appends `idx` to 3-4 output lists in order | P reads bins only. The ordered appends are themselves lane-shaped with masked compress-stores (`vpackstoreld`), so this is ordinary multi-output compaction | 0.42 s, <= 4.0% | <= 1.02x |
| C6 (C) | `Tree::GetLeaf` walk `tree.h:709` | per-row traversal (integer node walk, FP compares, which are exact) | whole loop | U = score accumulation per row, in the callers | P reads the tree arrays and the row's feature values; U writes only scores, which no traversal reads. A lane runs only rows the caller would run, so the node indexes are the original's: no new faults, no side effects. The row loop is in the prediction callers, across calls | <= 0.81 s, <= 7.8% | <= 1.04x |
| H7 (H) | `encode_one_block` (`jchuff.c:716` caller) | coefficient load in zigzag order, absolute value, `nbits` | about half | U = zero-run count and Huffman bit-buffer emission | the coefficients are read-only input of the block | function 0.221 s (5.5%); P <= 2.8% | <= 1.01x |
| G7 (G) | `apply_forward` skip scan `hb-ot-layout.cc:1986`; coverage `bsearch` `hb-array.hh:441`; rule loops `hb-ot-layout-gsubgpos.hh:5235,5277` | digest/property predicate and coverage search for upcoming glyphs | upper bound: all of these loops | U = `accel.apply` (substitution, buffer movement) | The apply at `idx` does not write positions past the consumed range (nested context lookups act inside the matched range), so speculation plus a codepoint recheck is legal. But the coverage search runs inside `apply`, through per-subtable function pointers, so a loop transform in `apply_forward` cannot reach it. The skip scan alone is a find-first (P4 shape) | <= 2.40 s, <= 20.5% (upper bound) | <= 1.102x |
| G8, B8, B5 | flex DFA `scanner.c:1241`, `wc.c:671`, simdjson scan | byte class (`yy_ec[c]`, ctype) | 1 of about 6 loads per transition | U = finite-state transition | P reads only the input bytes and constant class tables; U writes only the state, counters and token buffer. It reads bytes up to the original loop's own limit (the buffer end or sentinel), so there are no new faults and no side effects. This is S16-253's finite-state mechanism; R6 adds only the class lookup | G8 <= 3% | - |

**Not credited to R6, and why:**

| Program | Why it looks like R6 | Why it is excluded | f |
|---|---|---|---|
| H4 (H) | the whole threefry body is preparation for `hits++` | It has no ordered state: the iterations are independent apart from an exact integer sum. That makes it a parallel loop blocked by 64-bit lane arithmetic (S16-280; S16-253 item 4), not loop distribution | 100% (T1 basis) |
| B1 (B) | `XXH32_update` stripe loop `xxhash.c:497` | No ordered U, and four independent accumulators `v = rotl(v + in*P2, 13) * P1` (not R5: rotate plus multiply does not compose). It is S16-279/S16-280's P3 case (measured 1.168x) | 20.9% |
| B2 (B) | the 4 chunks of each 4096-byte update are independent, and the CV-stack merge is the ordered update | There is no loop. `blake3_simd_degree()` returns 1 without SSE, so the chunks are reached by recursion in `compress_subtree_wide`, one chunk per `hash_many` call. S16-279 step 2 already found that packing them needs a source change | 97.5% |
| S3, N6 (S, N) | SPH neighbour sums (`dens.F90:646`, `force.F90:1223`); pamscale weight folds (`pamscale.c:1330,1427`) | The preparation is FP arithmetic (distances, kernels, weights x samples) and would round differently in lanes. Under exact output it reduces to loads, which is S16-281's mechanism | loop upper bounds 77.7%; 97.4% |
| S6 (S) | Gauss-Seidel sweeps `sparsemat.cpp:2503,2586` (function names only) | Fails the definition whatever the FP rule: the row products read `x` values that earlier rows wrote in the same sweep, so P reads what U writes. Only the other triangle's products read old values, and those are FP terms in an ordered x87 sum | 56.0% |

## R5 census: fixed-size composable integer recurrences

None of the 294 hot loops carries an integer max-plus, min-plus or mask-xor state.

| Site | Form | Carried state? | f | Verdict |
|---|---|---|---|---|
| N5 `floyd_warshall.cpp:72` | `d[i][j] = min(d[i][j], d[i][k]+d[k][j])`, guarded by `!= INT_MAX` | none along `j`; each element is independent (the matrix is carried along `k`) | 93.7% | not a recurrence: an ordinary guarded min-plus vectorization miss (S16-273) |
| N7 `fast_gaussian_blur_template.h:497` | `acc[ch] += in[ri] - in[li]` (int sliding sum) | yes, additive | 15.9% | an additive prefix scan (composable trivially), below the gate |
| H8 `mathops.h:91` `celt_maxabs16`; S10 `godunov_utils.f90` `max(...)` | max reduction; element-wise max | commutative reduction / none | 2.2%; 4.6% | plain reduction or element-wise |
| N2/N7 `stbiw__zhash` | xor-shift | none (hash of each position) | - | not carried |
| H3 SFMT `gen_rand_array` `SFMT.c:112,251,257` | GF(2)-affine in the previous two 128-bit outputs (shifts, masks, xor) | yes, 256 bits | 74.6% | Composable, but a k-step block is a dense 256x256 bit matrix, and every output in the block needs its own matrix, so it costs more than the k steps. Not the per-lane (M, C) form. Lanes here mean 4-lane SLP of one 128-bit word |
| B1 `xxhash.c:497` | `rotl(v + in*P2, 13) * P1` | yes | 20.9% | does not compose (rotate plus multiply) |
| B7 `crc32c::Extend` | GF(2)-linear 32-bit table chain | yes | 1.8% | composable (slicing tables), below 1% at loop level |
| N8 `pcg32_random_r` (+ `rndFloatRange`) | affine mod 2^64 | yes, but calls are scattered through `pathTrace` | 1.8% | below the threshold; no loop to block |
| stb `stbiw__zlib_add`, H7 `jchuff`, H8 `ec_enc` bit writers; stb Adler-32 `:1007` | bit concatenation with byte flush; linear prefix sums | yes | each <= 0.7% | composable via prefix sums of lengths; negligible |
| G8 flex, B8 `wc`, B5 scan | finite-state map | yes | 18%, 4.2%, 33% | function composition of state maps: S16-253's mechanism, not R5's small fixed form |

## Gate

| Mechanism | Programs at f_P >= 20.2% | Strata | Verdict |
|---|---|---|---|
| R6 | N1 (26.7%, at most 40.7%); N2 (cpp 24.6%, fortran 23.7%) | N only | **killed** (2 programs, 1 stratum) |
| R5 | none (H3 is the only composable site over 20.2%, and its block form is not cheaper) | - | **killed** |

**Third program.** No program outside stratum N reaches the gate. The nearest is G7 at an upper bound of 20.5% (1.102x).
- **If G7 were credited,** R6 would pass: N1, N2 and G7 give 3 programs in 2 strata.
- **Why it is not credited:**
  - Its share is an upper bound: it counts every apply-path loop as preparation.
  - It sits 0.3 points above the threshold.
  - Its coverage search runs behind per-subtable function pointers, so a loop transform cannot reach it.
- **Other exclusions:** H4, B1 XXH32 and B2 are excluded by definition (no ordered U, or no loop). Their mechanisms are S16-280/S16-279's.
- **FP rows:** S3 and N6 would add stratum S and N only if the owner relaxed exact output for x87 code. That is the owner's decision.

**Both reachers already have evidence against them:**
- **N2:** the preparation time is `countm`. S16-279's P4 8-byte arm already measured 1.26x on N2-cpp, 1.25x on N2-fortran and 1.29x on N7, recovering 84-85% of that region on N2. R6's lane form (16 candidates x 1 byte per step) would need a gather per byte step, which is weaker than P4's contiguous compare when matches are long.
- **N1:** the region is issue-bound (S16-276: about 30 instructions per empty cell, 0.91x for the scalar split). A lane form pays only if 16 cells' index arithmetic plus 6 `ifl[]` gathers and the `cell[]` gather cost less than about 30 scalar instructions per cell. That is unmodelled and unmeasured.

## Prototype

None. No mechanism survived the gate (ticket step 4).

## Compiler work it implies (if revisited)

| Piece | GCC basis | Estimate |
|---|---|---|
| Strip-mined loop distribution: hoist a pure, in-bounds preparation stage over k iterations into a lane buffer (N1's index stage, N2's candidates); keep U serial; speculate only on reads proven in bounds by a dominating limit | `tree-loop-distribution.cc` has partitions, but not strip-mined producer buffers or speculative iteration spaces | 450-650 lines |
| Outer-loop vectorization with an early-exit inner loop per lane (the `countm` candidate loop) and masked lanes | the vectorizer has outer-loop vectorization for simple inner loops, and early break for innermost loops only | 800-1,200 lines |
| Ordered commits: index of last maximum (`d >= best`), find-first-true break, in-order append (N1) | conditional reductions exist in part | 150-250 lines |
| Total | | about 1,400-2,100 lines, for two stratum-N programs whose regions have prior results (1.26x by P4 on N2; 0.91x for the scalar split on N1) |

Whole-function or cross-call batching (B2 chunks, G7 coverage, C6 prediction rows) would add interprocedural work on top.
