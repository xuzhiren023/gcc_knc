# Consultation: two-core execution of one invocation ("virtual big core") — GPT-6.2 Astra, 2026-12-04

Provided by the owner on 2026-12-04 (23:1x EST) with this request: "To tackle the performance compare with x64, please spin a Fable 5.2 subagent with max thinking to review the following consultation from gpt 6 astra. Then, create handwriting prototype to do quick on card validation on what may work, then add to the next sprint."

The text below is the consultation as given. It is external advice and has not been verified. The review is in `consult-astra-2026-12-04-two-core-review-fable.md`.

---

I would build a two-core prototype for S19. GCC-KNC can make one invocation of unchanged sequential source finish sooner by assigning independent parts of that invocation to different KNC cores. Binding cores alone cannot give an arbitrary instruction stream Haswell-EP single-core performance. The best first target is a pair of substantial computations that the current compiler executes one after the other, whose results are both needed later. The calling thread executes one computation, a persistent worker executes the other, and they synchronize only when the results meet.

Your findings support this experiment for a specific reason. The 19% figure measures what your current loop parallelizer can reach. It leaves open how much work GCC could overlap across calls, how much straight-line arithmetic it could pack into vector instructions, and how much time it could remove from the serial path itself. Those are three different opportunities. I would make xcost distinguish them before committing to a four-core runtime.

I'm treating your GCC-KNC figures as project measurements. The projections below are conditional on those figures. Haswell-EP parity remains an open release question under S16-92.

## What your numbers establish

If f is the fraction of the starting build's elapsed time spent in eligible regions, and those regions become s times faster, whole-program speedup is 1/(1-f+f/s). Applying that directly to your census gives the following.

| Eligible fraction of starting wall time | Eligible regions run 4× faster | Eligible regions run 10× faster | Eligible regions take zero time |
|---|---|---|---|
| 19% on typical inputs | 1.17× | 1.21× | 1.23× |
| 26% on large inputs | 1.24× | 1.31× | 1.35× |

At 19% coverage, improving the eligible regions from 4× to 10× moves the whole program from 1.17× to 1.21×. This is why I would spend S19 effort finding substantial work outside the existing set. It also explains why the 2.19× M4 median and 1.76× population-B result can coexist with the census. Those measurements cover different populations or compiler changes. They do not isolate the contribution of threading on the same 19%.

The reverse calculation tells you what it would take to close a large serial gap. With four equal-speed workers, fixed work, perfect balance, and free communication, 2× whole-program speed requires 66.7% of elapsed time to scale perfectly across all four. Reaching 3× requires 88.9%. Even with eight equal-speed workers, reaching 5× requires 91.4% coverage. A four-core implementation can exceed 4× relative to an old single-thread build if it also eliminates work, uses more vector lanes, or avoids expensive memory stalls. Those additional mechanisms would account for the excess. This is particularly relevant to your x87 and libm findings.

I would revise three interpretations in the report.

- "Outside any loop" needs a call-context definition. A leaf routine can contain only straight-line code and still execute thousands of times inside its caller's loop. Two expensive calls can also be independent with no loop anywhere around them. The 24% deserves a caller-by-caller audit. GCC already has basic-block vectorization for independent straight-line operations.
- Library CPU time and parallelizable wall time can overlap. A log called from a parallelizable loop can appear in both accounts. Aggregate worker CPU time can also exceed elapsed time. For each program, attribute elapsed time to the executing path and record library, loop, and caller information as separate properties. Use the current deployed build as the denominator when estimating the next gain.
- The 5–15× serial slowdown and "70% of the gap" have different evidentiary requirements. The former can describe particular measured workloads. The latter requires a decomposition of the time difference across matched builds and regions. The information here does not establish that attribution. It is unnecessary for S19. You can identify the KNC critical path and measure how much of it you remove entirely on-card.

## What a virtual big core can do on Knights Corner

A physical KNC core has four hardware thread contexts. Intel's decoder can issue instructions from only one context in a given cycle, and it cannot issue from that same context on the following cycle. A lone thread therefore leaves issue opportunities unused even when it is ready to run. A second context can occupy some of those opportunities if GCC gives it independent instructions. Both contexts share the core's caches and execution resources. Each retains its own program counter and registers.

A second physical core adds execution resources and its own vector unit. It also has a private L2 cache. To pass a computed result, software generally writes shared memory and the consumer obtains the value through the coherent cache hierarchy. Fang and colleagues measured about 3 cycles for a local L1 access, 24 for a local L2 access, and 250 for a read of a modified cache line on another core in their Xeon Phi 5110 experiments. The 250-cycle figure is one type of remote read. A complete dispatch, payload transfer, and completion notification has its own cost, which you should measure on the 7120P. Independent measurements also found that the control variable's address can affect communication latency through KNC's distributed cache directory.

That gives you a practical placement rule.

| Work available within one invocation | Placement I would test first | What can reduce elapsed time |
|---|---|---|
| Several independent arithmetic operations on the same data type | One hardware thread using the vector unit | Keep the intermediate values in vector registers and avoid communication |
| An expensive memory access whose address can be computed early | Main thread with inline prefetch, then a sibling hardware context | A lightweight helper may put data into the physical core's shared cache before the main thread needs it |
| Two substantial independent calls or blocks | Caller and worker on separate physical cores | Both get execution resources and exchange results once |
| Many records with an ordered traversal and expensive independent processing | Persistent producer and consumer on separate cores | Traversal of later records overlaps processing of earlier ones |
| A single unpredictable pointer chain with almost no work per node | One thread | The address of the next load becomes available only when the current load completes |

The hardware literature makes the distinction clear. The Core Fusion research architecture added collective instruction handling, register renaming, a dedicated path for forwarding operands, and coordinated retirement. KNC has no equivalent path for sending a register result to another core's next instruction. Emulating that mechanism with shared-memory messages would put the most expensive communication exactly where a tight dependence chain can least afford it. The useful unit to distribute on your card is a region that can run for a while on its own.

## The S19 design I would implement

Start with one caller and one persistent worker. Keep the caller doing useful work. For a concrete example, suppose a solver evaluates two contributions from the same immutable state, writes them into separate buffers, and combines them later. Both calls belong to one solve. One core evaluates the first contribution while the other evaluates the second. The solver obtains its answer sooner. That meets your single-invocation latency goal even if neither callee contains a parallelizable loop.

For calls taking A and B alone, the serial cost is A+B. The best two-core cost is approximately max(A,B)+H, where H includes dispatch, result publication, the join, and any extra time caused by contention. The most time you can save before overhead is the duration of the shorter call. A 100-microsecond call paired with a 1-microsecond call has only 1 microsecond to spend on overhead. A pair of 20-microsecond calls has 20 microseconds. Total region size alone would rank these examples incorrectly.

I would implement this in four steps.

1. Find the pair in GCC's intermediate representation, while calls and memory effects are still visible. Reuse GCC's interprocedural modification/reference analysis to identify what each call reads and writes. Shared immutable inputs are fine. Prove that writes cannot affect the other call's reads or writes, or generate a cheap range check when the relevant bounds are known. Check observable effects too. Two disjoint output buffers do not settle ordering of exceptions, I/O, atomics, thread-local state, or floating-point environment changes. GCC already exposes the memory-effect analysis through -fipa-modref.
2. Dispatch once and join at the first genuine dependence. The caller publishes the worker's arguments, executes its own call, and continues through other independent work. It waits when it first needs the worker's result, or before an observable operation whose ordering requires completion. Joining immediately after dispatch would throw away the overlap the transformation exists to create.
3. Reuse workers across qualifying regions and coordinate with existing autopar. The runtime should know whether a worker is already available, whether the caller is inside an active team, and how long the independent work is likely to last. Your S16-67 measurements already distinguish a roughly 10-microsecond parked 15-thread team fork/join from a roughly 0.69-millisecond sleeping one. Neither value is the cost of messaging one ready worker. Measure that smaller operation directly. Reuse the existing threading policy so a program that already owns the card does not acquire another team underneath it.
4. Make xcost report the reason for each decision. For each candidate, report the independent work on each side, the available overlap, the estimated communication cost, and the first required join. For rejected regions, distinguish true dependence, insufficient proof, too little overlap, and no worker available. These point to different engineering fixes. A trip-count adjustment cannot fix missing alias information, and a more powerful alias analysis cannot make two microseconds of work cover five microseconds of overhead.

There is useful evidence for both the promise and the limits of this design. The TaskMiner researchers found extractable tasks in 63 of 219 C programs in the LLVM test suite. Of those 63, 19 sped up by more than 5%, 27 showed little change, and 17 slowed down. Some regions were too small to move total runtime. In other cases, data interactions forced the runtime to serialize tasks after paying for their creation. For GCC-KNC, this argues for implementing the cost decision alongside the first transformation.

I would expand to four physical cores only after real programs show one of two patterns: four substantial pieces with independent inputs, or a second stage heavy enough to benefit from multiple workers. A fixed four-core reservation would consume resources during all the phases where your adaptive runtime already has evidence to stay serial.

## Which of your hard cases can actually benefit?

### NPB-EP is a better candidate than the report suggests

The NAS Parallel Benchmarks' Embarrassingly Parallel benchmark, or EP, contains a random-number recurrence, but the sequence has an exact jump-ahead operation. If its state is x_n and its multiplier is a, then x_{n+d} = a^d x_n (mod 2^46). NASA's specification explicitly describes computing block starting seeds independently, generating separate segments on separate processors, and generating vector-length batches. The dependence is real within a naïve step-by-step implementation. It does not require the entire sequence to be generated by one worker. Inspect your exact EP version first. It may already jump between outer batches while GCC still sees a serial inner generator. In that case the engineering question is which existing independence the compiler fails to exploit.

I would split EP into three measured experiments.

| Experiment | What it answers |
|---|---|
| Generate the same random sequence using independently initialized blocks | How much time is attributable to serialized generation? Verify the sequence element by element. |
| Evaluate independent accepted pairs using a compatible vector log path | How much of the 35 seconds is recoverable on one core before adding workers? |
| Retain the original per-term accumulation order while overlapping generation and pair evaluation | How much end-to-end gain survives your default numerical contract? |

The final sum matters. Generating identical random values does not guarantee identical floating-point sums. Combining block partial sums in block order can still change the rounding, because it changes the grouping of additions. Independent workers can instead produce per-term contributions, followed by an ordered fold when exact serial results are required. Measure the cost of storing those contributions and performing the fold.

Your log figure already provides a way to judge the investment. If the 35 seconds are exclusive elapsed time within the 93-second run, making only log twice as fast gives 1.23× overall. Making it four times as fast gives 1.39×. Eliminating its full cost gives 1.60×. The KNC extended math unit provides a single-precision base-two logarithm operation. A compatible double-precision natural logarithm still needs a software implementation. A vector routine must satisfy your contract for results, rounding, exceptional inputs, and observable math-library behavior.

A hand-written jump-ahead or vector-math variant is valuable as a feasibility test. Credit it as a GCC-KNC compiler result when unchanged source obtains the benefit through a general transformation or supported library lowering. This keeps EP from becoming another case where a benchmark improves for a different reason than the one the sprint set out to validate.

### Short loops and straight-line floating point belong on one core first

I disagree with the blanket claim that vectorization needs long loops. Eight independent double-precision operations fill one KNC vector. Sixteen fill two. For acados, a trip count of eight can be a good candidate if the operands are accessible and the compiler avoids an expensive prologue, pack sequence, or scalar cleanup. A trip count of two can also be useful if several equations or calls inside the same solve perform compatible independent operations. GCC's superword-level parallelism, or SLP, is designed to group independent scalar operations found in straight-line code.

Likewise, "every non-vectorized double goes through x87" can describe your current generated code, but it is too strong as a hardware conclusion. KNC's Intel Initial Many Core Instructions (IMCI) support masked double-precision vector arithmetic. It is possible to keep a short chain in vector registers with only some lanes active. Profitability depends on how values enter and leave those registers, how many instructions reuse them, and whether the result satisfies the required floating-point semantics. Moving one scalar into a vector register for one add and immediately moving it back is a poor candidate. A run of operations that remains in registers, especially across several independent values, is worth testing.

Your own S16-56 result is a reason to pursue this under ADR-0024. On the seven-tap double-precision convolution, changing the short-loop cost decision moved execution from 108.5 to 82.6 nanoseconds, about 1.31×. It also caused regressions elsewhere. That points to a specific improvement for xcost—estimate useful lanes, packing, shuffles, and register reuse for each candidate. A second physical core is unlikely to help a single invocation that already takes roughly 100 nanoseconds. Optimizing thousands of those invocations together at the caller is a different, more promising proposition.

### Pointer chasing, parsers, and interpreters require different treatments

For a loop whose entire job is p = p->next, a helper starting at the same head faces the same unknown address at every step. It has no natural lead. If the main thread spends substantial time processing each node, however, a helper that omits that processing may be able to walk ahead. Start with an inline prefetch in the main thread, then compare a helper on a sibling hardware context sharing the cache. A helper on another physical core can bring a line into its own cache and leave the main core paying much of the remote-access cost. The 2025 Ghost Threading study demonstrated useful sibling-context prefetching on a modern processor and found that the best choice varied by workload. KNC needs its own measurements.

A database operation offers a second opportunity. One query can contain thousands of independent hash probes, even though each probe follows a dependent chain. Interleaving the probes lets a core work on one while another waits for memory. Asynchronous Memory Access Chaining demonstrated this technique for pointer-intensive lookups. For your goal, count the benefit when the same query finishes sooner. Running unrelated queries together answers a throughput question.

For parsers and interpreters, inspect what determines the next step. A parser with separately identifiable records may let one core locate boundaries while another performs expensive per-record work. A bytecode interpreter in which each instruction determines the next program counter and mutates common state offers much less cross-instruction overlap. In that case I would look inside expensive opcodes for independent operations, or improve dispatch and code generation on the lead core. Assigning successive opcodes to different physical cores would repeatedly transmit the very state on which execution depends.

For loops with a short ordered section and a substantial independent remainder, there is a credible later extension. HELIX kept dependent sections in iteration order while overlapping the rest of successive iterations. On a physical six-core processor it achieved a 2.25× geometric mean across 13 C benchmarks from SPEC CPU2000. Its evaluation identified synchronization as the main source of inefficiency. That makes it a good reference for S19 once xcost can identify loops with enough work between signals. It provides no transferable KNC speedup estimate.

I would rank general speculative execution below those options. Researchers actually tested software thread-level speculation on a Xeon Phi 3120A, your minimum supported card. In their convex-hull workload, changing the input distribution changed how often one worker invalidated another's work. Their timings covered the parallelized loops. That is a good reason to reserve speculation for a demonstrated hot region with inexpensive validation and rare conflicts. A general runtime that guesses dependencies throughout a parser or interpreter would incur bookkeeping on the scalar path you are already trying to shorten.

## What I would measure before expanding the prototype

| On-card test | Comparison | Decision it supports |
|---|---|---|
| Persistent-worker handoff | Two sibling contexts versus two physical cores. Measure dispatch through completion, with an empty task and with a realistic payload. Sample several control-cache-line addresses, warm workers, and sleeping workers. | Establish the minimum profitable overlap for each placement on the 7120P and 3120A. |
| One invocation with two independent calls | Current compiler, best single-thread build, manually partitioned pair, then compiler-generated pair on unchanged source. Include balanced and highly unbalanced calls. | Determine whether the hardware can deliver the gain and how much the compiler captures. |
| One irregular traversal | Bare dependent chain, the same chain with substantial per-node work, inline prefetch, sibling helper, and a batched two-core producer/consumer implementation. | Distinguish faster completion of one traversal from higher worker utilization. |
| One short-loop application and EP | Best single-thread scalar path, best legal single-thread vector path, then two and four physical cores. Verify outputs before timing. | Attribute gains to code generation, math libraries, and multicore execution separately. |
| Existing population B | Candidate against the current deployed compiler and previous compiler, with the same inputs and ordinary flags. Include the six programs already near 1.0×. | Check whole-program latency and whether declining unprofitable work remains cheap. |

For each result, report elapsed time for one complete input, worker placement, and whether the worker was already warm. Report setup and verification separately so they cannot masquerade as kernel gains, while retaining the end-to-end time. Compare the best manual partition with compiler-generated code as a diagnostic. If the manual two-core version cannot beat the best current build, more compiler analysis will not rescue that partition. If the manual version wins materially and the compiler misses it, you have a concrete S19 compiler problem.

My priority order is S16-247's serial overhead removal first, two-core execution of independent calls as the first S19 multicore experiment, and short-vector math as the parallel ADR-0024 effort. The decisive milestone is an unchanged, ordinary program from your census whose single-input wall time falls because two KNC cores overlap work the current compiler executes serially. That result would establish exactly which part of the virtual-big-core idea works on your hardware. The release benchmark can then answer how close the combined improvements come to one Haswell-EP core.
