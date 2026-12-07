# S17C-05: library and front-end array copies stay vector on KNC

GCC `s17c/S17C-05` head b7b8dad13e7: pass `kncmemcopy` (tree-loop-distribution.cc, before `pass_fix_loops`), `--param=knc-copy-loop-min` (KNC default 64, 0 = off).

**What it does.** A `memcpy`/`memmove` call or an aggregate copy becomes a loop over 64-bit words with a dependence clique, so the -O2 vectorizer emits the same vector copy as a hand-written loop. Known size: only whole 64-byte multiples (no epilogue), alignment proven or checked at run time. Run-time size: guard `n >= 64`, 8-byte alignment, and for memmove disjoint regions (an overlapping memmove keeps the call). The last word is loaded before the loop and stored after it.

**Skipped, with reason.** Functions with `__builtin_eh_return` (the vector epilogue realigns the stack: libgcc ICE); known sizes that are not a multiple of 64 (masked gather/scatter epilogue loses); addresses of constants or sub-objects (alias oracle base); aggregates without proven 8-byte alignment (no call to fall back to).

**T1.** `--copy-expand`: `knc-copy-expand.cc` (std::copy, std::array assign, vector copy, small array), `knc-copy-expand.f90` (c = a, c(1:n) = a(1:n), small), C cases in `knc-ldist-copy-loop.c` (memcpy, struct assign, run-time memmove, small struct). Red on installed head `ce1f78844d1`, green on the new compiler. Full T1 on the final build: only the six known base failures.

**Probe m11 rerun** (`tests/lang/run_probe.py m11`, new compiler): fires: m11_c, m11_copy, m11_arraycopy, m11_ptr, m11_rangefor, m11_stdarray, m11_vecidx, Fortran m11_expl, m11_arr, m11_sect. `m11_assign` (vector assign, run-time size) shows the loop but keeps the guarded call for small and overlapping copies, so its "no memcpy/memmove" regex cannot pass by design.

**Card** (LEAD-REQUEST-2, LEAD-ANSWER-2; `.work/_shared/S17C-05/card.out`; one core, run-time size, time on/off; exact, EXACT bad=0 both arms): 16-48 B 1.04-1.05, 64 B 0.58, 128 B 0.67, 256 B 0.63, 512 B 0.60, 1 KiB 0.57, 4 KiB 0.55, 32 KiB 0.29, 256 KiB 0.34, 1 MiB 0.39, 8-128 MiB 0.37. Predicted 1.0/0.8/0.6/0.45/0.35/0.27/0.27/0.40/0.5 for 64 B..8 MiB: misses at 512 B-4 KiB are the fixed guard, loop setup and masked epilogue. The size test is already the first branch; the 3 ns below the limit is the extra register move and jump to the call.

**Corpus programs** (devcorpus-build-report.md; by language, sources not scanned because they are archives; no timing claims): C++ containers in OpenLB, MFEM, AMGCL, TheAlgorithms/C-Plus-Plus; Fortran whole-array assignment in MODFLOW, Phantom, RAMSES, BGK2D.
