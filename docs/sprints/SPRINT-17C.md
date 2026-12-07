# Sprint 17C: every optimization reaches C++ and Fortran

Adopted 2026-12-06 00:4x EST by the owner: "If we have never considered cross-language optimization checking, then we need a dedicated sprint just for that." Earlier: "GCC not only compiles C code, so I want any optimization we did can spread across all kind of code that GCC-KNC will accept."

**Order:** directly after S17B and before S19. The lead proposed this order; the owner may move it. S17C-01 is research, compiles only and runs on no GCC slot, so it starts now in parallel with S17B's tail.

## Why

Every pass we added sits in the middle end or the back end, so it is language-neutral in principle. Its matchers, though, recognize the GIMPLE that our C tests produce, and every T1 positive is C. Lead probe of S16-253's scan lowering, 2026-12-06:
- fires: C, and a C++ raw-pointer loop;
- misses: a C++ string-like class, a C++ iterator pair, and Fortran DO loops over `integer(1)` and `character` data.

The other passes have not been checked.

## Goal

For every landed S16/S17B optimization, the C++ and Fortran forms a normal user writes get the same transformation as the C form, or the note says why they cannot. The suite then keeps it that way.

## Stories

1. **S17C-01, audit (research).** One row per mechanism, with C++ and Fortran versions of its positives. Record which forms fire, and the GIMPLE cause of each miss, grouped and ranked by corpus reach.
2. **Matcher widening, one ticket per cause** from story 1. Likely candidates:
   - pointer induction (iterators, `for (; b != e; ++b)`) where we expect an integer index;
   - bounds or bases reloaded through `this` or a reference;
   - Fortran 1-based signed DO indices and array descriptors;
   - `character` lengths;
   - EH edges in C++.
   Each fix makes the existing pass accept the other form, with no new pass.
3. **Suite rule.** T1 gains `tests/lang/` positives in C++ and Fortran for each mechanism. From now on, every new transformation ticket's acceptance includes one C++ and one Fortran positive (AGENTS.md).
4. **Card check.** The C++ and Fortran corpus programs the widened matchers now reach are timed against S17B, exact, with predictions.

## Exit

Every mechanism fires on its C++ and Fortran forms, or has a written reason why not. The six-strata C++ and Fortran programs keep their S17B results or improve. Full T1 and x86 are clean.
