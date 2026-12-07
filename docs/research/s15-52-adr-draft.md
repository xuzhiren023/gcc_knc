# ADR draft (S15-52, for the lead; not an accepted ADR): a prefetch helper thread only where the compiler finds a loop that fits

**Status:** Draft 2026-11-19, engineer, revised after the lead's card run of the phase 1 probe (14:35-14:38
EST). Owner requirement (2026-11-19): "Add helper thread in, but only if the compiler detected the input program
fits." Evidence, model, card results and rule: `docs/research/s15-52-helper-prefetch.md`. Open: the owner's two
rulings at the end, and the whole-program gain on NPB-IS (phase 2 step 0).

## Context

On KNC the four contexts of a core share its L1, L2, miss slots and TLB, and each context is in-order. A second
context can run a loop's address computation ahead and prefetch. The phase 1 probe measured on one core, with
the in-thread prefetch swept over distance and form:

- Indexed store through a pointer table (the scatter pass of NPB-IS `rank`): helper 1.18x over the best
  in-thread prefetch and 1.34x over today's code with one worker on the core; 0.97x with two workers.
- One-load indexed updates (histograms, 64 KiB to 64 MiB): helper 0.84-1.07x of the best in-thread prefetch.
- Indirect loads over 16 MiB: helper 0.91x once the in-thread form has a near and a far hint.
- S15-27 before it: no gain on CG-sized indirect loads or pointer chains.

A census of the development units found one fitting loop, that scatter. Its share of the NPB-IS run is not
measured (the probe did not reproduce the benchmark's rank time); the estimate is 7% of the serial run.

A helper thread changes what a compiled program is: a serial program gains a thread, uses a second hardware
context, and its result on a serial score row is no longer a one-context result.

## Decision

1. GCC-KNC may attach a prefetch helper to a loop only when the loop passes a compile-time rule (counted
   innermost loop, short body, an indexed store or read-modify-write whose address is a stream element run
   through simple arithmetic and a table load, no loop-carried address dependence, every helper load inside a
   known object by a clamp) and a run-time rule at loop entry (enough trips, a wide target footprint by
   sampling, a sibling context inside the process's own affinity mask with no other program thread on that
   core, not disabled by the environment). When either rule says no, the code that runs is today's.
2. One-load indexed updates, indirect loads, pointer chases and cores running two or more program threads are
   outside the rule, on the measurements above.
3. The helper only loads (clamped) and prefetches. It never stores to program memory, and it stops before the
   loop's exit code returns. Program results are bit-identical with and without it; this is a correctness
   requirement tested with guard pages and concurrent changes of the index data, not a tuning goal.
4. Option `-mknc-helper-prefetch=off|auto|force`. Default `off`, so plain `-O2 -march=knc` (the M4 build) is
   unchanged. `-mphinix` selects `auto`. `force` keeps the legality tests and drops the profitability tests.
   `KNC_HELPER_PREFETCH=0` disables it at run time.
5. First form (lead, 2026-11-19): the compiler emits a descriptor of the address computation and the helper's
   loop is a fixed routine in the runtime. An outlined slice function, built the way OpenMP regions are, is
   added only when a second fitting shape appears.
6. The runtime owns thread creation, pinning to a sibling, parking, the bounded lead and the position line. It
   lives in libgomp for OpenMP programs and in a small static archive otherwise, referenced weakly, so an
   object linked without it runs today's loop.
7. Other targets: the hook is absent, output identical (ADR-0006).
8. The rule's numbers (lead 32, minimum trips, minimum footprint) are recorded in the research note, each with
   its run; a change to them needs a card measurement.

## Consequences

- A program built with `-mphinix` can have one extra thread per thread that enters a fitting loop. It is
  visible in thread counts, takes a second context of the core, and is never placed outside the affinity mask.
  On a one-CPU mask nothing changes except a compare and a call at the loop's entry.
- An OpenMP program that can use two threads per core on such a loop is better served by the second worker
  than by a helper; the helper is for serial code and for teams at one thread per core.
- On loops that do not fit there is no helper and no slowdown beyond the entry test; controls in the phase 2
  A/B must show it.
- New code that can be wrong in new ways: a versioned loop, a descriptor, a runtime with threads. It needs its
  own T1 tests, ICE sweeps and a fork/exit/failure test set.
- With one fitting program, the feature's value rests on NPB-IS; phase 2 measures that program first and stops
  below 5%.

## For the owner

1. Does a serial row measured with a helper (two contexts of one core) count as serial for M5? Yes: `auto`
   applies in serial code and such rows are labelled. No: `auto` applies only inside OpenMP regions at one
   thread per core, and serial code gets a helper only with `force`.
2. One development program fits. Is one enough to build this, given a 5% gate and an estimated 7% on that
   program?
