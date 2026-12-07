# ADR-0009: Tune the whole optimizer around the KNC core, with `-march=knc` defaults that follow KNC best practice

**Status:** Accepted 2026-11-05 at the owner's direction: "our whole optimization approach needs
to tune around it so software and hardware are executed in pure harmony. We need to make sure
our gcc-knc flag is the best practice follower for knc besides ICC."
**Decider:** the owner (direction); Claude (lead) for the engineering below.

**Sources:**
- M. Klemm, *The Intel Xeon Phi Coprocessor*, Intel, 2014-12-11 (LMU seminar). The owner calls
  it the reference for KNC short of hardware design detail.
- Intel 330991-001 (x100 registers) and 327364-001 (ISA).
- The facts and slide numbers are collected in `docs/research/knc-microarch.md`.

## Context

So far the project has made KNC code *correct*: M1, then Sprints 4-5. Sprint 6 (Milestone M2)
makes it *fast*. A generic x86 cost model and scheduler would treat KNC as a narrow out-of-order
core, and it is not. Throughput on KNC is decided by a few hard rules, all stated in Klemm's
slides:
- a core issues from a thread at most every other cycle, so at least 2 threads are needed;
- most vector operations have 4-cycle latency and 1-cycle throughput, matching 4-thread round
  robin;
- only the U-pipe takes vector and x87 instructions, while scalar instructions pair on V;
- there is a 3-cycle address-generation interlock;
- L1 is 32 KB, 8-way, 64-byte lines, and has no hardware prefetcher;
- L2 is 512 KB, 8-way, with a streaming hardware prefetcher, and there is no L3;
- memory is reached across a ring with distributed tag directories, at about 275 ns;
- streaming (no-read) stores add more than 30% of bandwidth.

## Decision

1. **The KNC machine model is a first-class input to every optimization decision.** In Sprint 6 and
   after, the cost model, scheduler, unroller, prefetcher and vectorizer heuristics are designed
   from these rules and measured against them, not ported from an x86 tuning. Each optimization
   ticket states which rule it serves and how the card measurement shows the effect.
2. **Thread density is a parameter, not an afterthought.** Code is tuned for 2-4 threads per core,
   4 by default, as in production HPC use. Kernels are measured at 1, 2, 3 and 4 threads per core
   (E5-01). Where the best code depends on density, the default favours 4 threads per core, and a
   documented option targets fewer.
3. **Latency hiding:** recurrences and reductions get as many independent accumulators as the
   thread density leaves exposed. That is 4 / (threads per core) chains of 4-cycle latency, so one
   at 4 threads and up to four at one thread.
4. **Pipe and interlock awareness in the scheduler (E5-05):**
   - pair a scalar instruction (address, counter, branch) with each vector instruction;
   - keep x87 out of vector loop bodies;
   - separate a pointer update from its use as an address by at least 3 cycles.
5. **Memory hierarchy (E5-07, E7-06, and a new streaming-store item):**
   - software prefetch at two distances: `vprefetch0` for L1 and `vprefetch1` for L2, with
     `vprefetche*` ahead of stores;
   - no-read streaming stores for write-only output that covers whole lines;
   - 64-byte alignment of vector data the compiler controls (stack slots, statics, `malloc`
     guidance in the docs);
   - versioning a loop for alignment where the cost model shows a gain.
6. **`-march=knc` (with `-mtune=knc`) carries the best-practice defaults.** Like ICC's `-mmic`,
   it should give good KNC code without users knowing these rules. The defaults set:
   - a KNC `processor_costs` table;
   - the cache parameters (L1 32 KB/8-way/64 B, L2 512 KB/8-way);
   - the prefetch parameters;
   - the vector cost model;
   - unrolling;
   - code and loop alignment.

   Each default is chosen by card measurement in exclusive windows, with ICC-built references as
   the bar where available (the M2 kernels compare against hand-written IMCI and x87).
7. **Floating-point semantics stay as ADR-0003 defines them; this is the one place we deliberately
   differ from ICC.** ICC defaults to `-fp-model fast=1`. That reassociates and contracts, and
   approximates some operations.
   - GCC-KNC keeps IEEE semantics by default, as GCC does everywhere.
   - It documents the option set that matches ICC's fast default: `-ffast-math`, or a narrower
     set the M2 report names, together with the approximate division and square root of
     ADR-0003 point 5 once built.
   - The owner may overrule this point.
8. **Published guidance:** a short "GCC-KNC flags" page lists, with measured evidence:
   - the recommended flags;
   - what `-march=knc` already implies;
   - the ICC `-mmic` equivalents.

## Consequences

- E5-01 to E5-07 are written against points 1-6. The M2 review judges the kernels against this
  model and the M2 criterion.
- A new backlog item covers streaming stores (E5-08), and another covers the `-mtune=knc` cost and
  parameter tables (E5-09). Both measure on the card.
- Measurements need exclusive card windows, which the owner arranges with the WRF work.
- Correctness tickets in Sprint 5 are unaffected. Their output is the input to this tuning.

## Amendment 1 (2026-11-07): sources beyond Klemm

**Status:** Accepted by the lead under the owner's delegation for engineering decisions, after the
owner asked for these documents to be reviewed ("update our optimization approach if they provide
new insights"). Review by the lead's subagent. Every default below is chosen only after its card
check in `docs/research/knc-optimization-sources.md` section 4 (C1-C7); point 4's lane-use rule
waits for C6 and the mat8 diagnosis, point 5 for C7.

`docs/research/knc-optimization-sources.md`
adds the SSDG, the ISA manual, Tian et al. (ICC's KNC vectorizer) and PRACE. Changes:
1. Point 5, streaming stores: no-read stores help only on a miss, unmasked and unconverted. The
   candidate is the weakly ordered `vmovnrngoap*`, which requires a fence before the data is
   published (at the latest before any call, return or loop exit). Default off until E5-08 shows a
   gain at 60 cores.
2. Point 5, prefetch: the L2 hardware prefetcher tracks 16 streams per core within 4 KB pages, and
   L1 has none. The far (`vprefetch1`) distance must exceed the near (`vprefetch0`) one, because a
   prefetch that hits L1 is dropped. Prefetch latency and simultaneous prefetches are expressed per
   thread and derived from the thread density (about 38 outstanding requests per core).
3. Point 5, alignment: with 4 KB pages the L1 dTLB covers 256 KB, so blocking heuristics use the
   smaller of L2 and the TLB reach. Statics, globals and Fortran allocations get 64-byte alignment by
   default.
4. New point 9, short loops: below the vector length, and for every remainder, the preferred code is
   masked vector code. Use aligned masked accesses when alignment is known or peeled, and
   gather/scatter otherwise; never masked unpack/pack without the opt-in safe-padding assumption.
   Vectorization whose lane use is ≤ 25% is rejected in favour of full unroll and SLP.
5. Point 3, chains: two independent accumulators are the density-robust default, subject to C7.
6. Point 6: the `-mtune=knc` tune-flag set is chosen for an in-order U/V core, not inherited from
   generic x86 (I-10).

## Amendment 3 (lead, 2026-11-14, from S12-13/S12-14; sources in docs/research/knc-references.md)

1. Context, pairing: "only the U-pipe takes vector instructions" is our conservative scheduling model, not a
   complete hardware rule. R02 Table 3-1 p.34 lists some vector stores, packstores and mask operations as V-pipe
   candidates, and p.56 adds encoding limits (instructions over 8 bytes, displacement plus immediate, some prefixes
   with disp32 do not pair). The model stays until a production-card pairing experiment (S12-12/S12-21) says
   otherwise; knc.md and i386-knc.cc comments now say so (S12-22, N01).
2. Context, address interlock: the vendor 3-clock address setup (R01 p.19) is not an instruction-count recipe; our
   own probe measured about one extra tick for the adjacent case at one thread.
3. Context, latency: 4-cycle vector arithmetic does not mean four threads hide every latency. Permute, swizzle and
   reciprocal take 6, double-to-int 7, longer for memory chains. One thread issues at most every other cycle, so a
   4-cycle dependency needs two independent chains at 1-3 threads per core (amendment 2 point 5 stands).
4. The default --param=knc-threads-per-core=4 is a scheduling assumption, not a fact about the program's run;
   M4's serial programs run one thread per core and WRF runs two. S12-21 measures whether the default should
   change; S12-27 makes scalar loops hide latency without user flags. Until then the default stays 4.

## Amendment 4 (lead, 2026-11-22, from S15-72; docs/research/s15-72-masked-tail.md)

1. Amendment 1 point 9 changes for small leftovers. Masked vector code stays the rule for remainders of 4 or more
   iterations, but `-march=knc` now sets `--param=vect-masked-epilogue-min-niters=4`: when fewer than 4 iterations
   are left (the whole loop included, when the vector loop is skipped), the loop runs a scalar copy instead of the
   masked tail. Card (S15-72 job 3): masked entry built from gather/scatter retry loops costs more than 1-3 scalar
   iterations; dlsoda-vdp went from 1.282x to 1.151x of GCC 5.1.1's time, dlsoda-linear to 0.927x of T=0, and T=4
   beat T=6 by 2-5% at 4-5 leftovers. Other targets keep 0 (unchanged).
2. Open: a two-iteration loop still runs 1.29x slower than `-fno-tree-vectorize`; the versioned scalar copy is not
   the plain scalar loop (S15-95).
