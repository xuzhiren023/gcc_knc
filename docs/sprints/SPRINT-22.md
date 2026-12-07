# Sprint 22 (backlog): operand delivery on KNC, recovering the modern core's load advantage in software

**Status:** backlog. Owner request 2026-12-03 00:4x EST. Not scheduled; it starts after S17B's census (S16-153) ranks loop time, and only where that census shows the patterns below in hot code (ADR-0024 gate).

**Goal (owner).** Show that GCC-KNC gets the same *efficiency per unit of hardware* as current 512-bit x64 cores (AMD Zen 6/6c "Venice", Intel Granite Rapids): the fraction of peak arithmetic and of peak bandwidth achieved on the same kinds of kernels. Absolute speed is out of reach: a 7120P core peaks at 16 DP flops/cycle at 1.238 GHz, about 20 GF/s, against 32 flops/cycle at roughly 3 GHz on the new cores. The comparison is therefore "percent of the machine's own peak", per core and per chip.

## Review of the consultant's proposal (lead, 2026-12-03)

| Claim | Check against our own data | Verdict |
| --- | --- | --- |
| KNC: 1 FMA of 512 bits per cycle, 16 DP flops/cycle per core; Zen 6 / Granite Rapids 2 per cycle, 32 flops | `knc-machine.yaml` (S6-03 characterization; vfmadd at full rate, one vector issue slot shared by int and FP MACs) | **Correct.** The other platforms' figures are the consultant's; we have not verified them. |
| One KNC hardware thread cannot issue in consecutive cycles | `knc-machine.yaml` `thread_issue_interval` = 2 | **Correct.** This is why static scheduling and a second runnable thread both matter. |
| Colfax: 7120P sequential Triad 177 GB/s, random 4 KB blocks 60 GB/s, 1 KB blocks 16 GB/s | Our own sweep: Triad 168 GB/s, best read 186 GB/s (S11-06) | Sequential figure **consistent** with ours. The random-block figures are unverified but plausible. |
| Intel KNC grouped gathers/scatters and overlapping stencil accesses, "up to 25%" | Audit row: Aleen et al., IJPP 46 (2016); the maximum over the paper's baselines is 25% on KNC | **Correct citation**, but it is a maximum, not a typical gain. The audit records an **open owner decision on the patent question** before any implementation of the grouping. |
| Point 1, stencil reuse: build shifted windows from registers, about one new load per 8 outputs | IMCI has `valignd` (pattern in `imci.md`, ISA p.124). On KNC an *unaligned* vector load costs a `vloadunpacklo/hi` **pair**, so x[i-1] and x[i+1] cost 4 loads plus 1 today. | **Stronger on KNC than he says.** This is our existing **S15-56** (research pool). |
| Point 2, cover load latency by interleaving independent outputs | GCC-KNC has a KNC scheduling automaton (`knc.md`, S14-03: pairing, bypasses, folded memory operands). What is missing is unroll-and-interleave across independent outputs, and load hoisting ahead of consumers. | **Worth an experiment.** It must be measured against simply running more hardware threads, which also hide latency. |
| Point 3, fix the access pattern before adding threads; AMD saturates memory with 80 of 512 cores | It matches our own **HPCG finding tonight**, but in the opposite direction: gather-bound SpMV is *slower* with 30/60 workers than with 120, because it needs 4 contexts per core to hide gather latency. Streaming saturates early; gathers do not. | **Correct and important.** The selector must model bandwidth saturation *and* latency hiding by access class. |

## Experiments (draft tickets)

- **S15-56** (moved in): stencil shifted-stream reuse with `valignd`. Do the consultant's version: an unchanged corpus stencil, inputs that fit L1, fit L2 and exceed the cache. Record vector loads, permutes, spills, cycles per output and whole-application time under the existing numerical contract; the FP order of each output is unchanged.
- **S16-208:** latency hiding by unroll-and-interleave of independent output blocks, with load hoisting and memory-operand folding. A/B against 1-4 hardware threads per core on the same kernels.
- **S16-209:** bandwidth saturation and latency hiding by access class (streaming, strided, gather, random 1-4 KB blocks). The measured curves feed the autopar selector's worker and placement choice. The HPCG SpMV 30/60-against-120 case is the first regression test.
- **S16-167** (moved in): the gather/scatter cost model A/B. Grouped gathers (Aleen et al.) **wait for the owner's patent decision**.
- **S16-210:** the efficiency scorecard: percent of peak flops and percent of peak bandwidth per kernel class, on KNC against an x64 reference run on the host (Z840, E5-2690 v3) and against published figures for Zen 6 / Granite Rapids. It also answers the open business-case question.

**Order:** S16-209 first, since it is cheap, measures, and fixes a live regression class. Then S15-56, S16-208 and S16-167, each gated on census time. S16-210 runs throughout.
