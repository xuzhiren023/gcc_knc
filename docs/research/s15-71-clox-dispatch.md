# S15-71: clox switch-dispatch head (GCC-KNC loads the opcode byte twice)

Research ticket, no GCC change. Inputs: S15-63's clox (craftinginterpreters 4a840f70, NaN boxing) and its
card results (`docs/research/s15-63-whole-programs.md` on `s15/S15-63`): clox-equality 0.897 in every arm
over 3 timed runs, clox-fib 0.946 (-O2), 0.955 (-O3, -mphinix).

## Finding (host, verified by reading the compiler output)

The hot opcode handlers of `run()` match GCC 5.1.1 or are shorter (OP_CONSTANT is inlined instead of
jumping to a shared push tail; OP_LOOP uses one `movw`+`rolw`; `valuesEqual` is the same apart from
`not`+`test` for `and`+`cmp`). The difference is the shared dispatch head:

| | instruction sequence at the head of `run()` (vm.c, -O2) |
|---|---|
| GCC 5.1.1 | `leaq 1(%rcx),%rdx; movq %rdx,8(%rbx); movzbl -1(%rdx),%eax; cmpb $36,%al; ja; jmp *T(,%rax,8)` |
| GCC-KNC 16.2.0-5 (-O2, -O3, -mphinix) | `leaq 1(%rax),%rdx; movq %rdx,8(%rbx); cmpb $36,-1(%rdx); ja; movzbl -1(%rdx),%ecx; jmp *T(,%rcx,8)` |

GCC-KNC reads the opcode byte twice, and the jump-table index comes from the load issued immediately
before the indirect jump. `cmpb $imm,disp(mem)` also carries both a displacement and an immediate.

Reduced test: `tools/s15_71/dispatch.c` (11-case byte switch, ip kept in memory as in clox) reproduces
both forms exactly with the two installed compilers. Not KNC-specific: `-march=knc -mtune=generic` gives
the same, and host x86-64 GCC 14.4.0 (Cygwin) emits `cmpb $10,-1(%rax); ja; movzbl -1(%rax),%edx`.

## Where the second load comes from

It is already in the RTL at expand (`-fdump-rtl-expand` of the reducer: insn 41 `compare:CC (mem:QI ...)`,
insn 43 `zero_extend:DI (mem:QI ...)`, same address); no later pass adds or removes it.

- GIMPLE (`.optimized`): `_5 = MEM[(unsigned char *)_4 + -1B]; switch (_5) ...`; `_5` has one use, so
  TER (temporary expression replacement, tree-ssa-ter.cc) forwards the load into the switch at expand.
- `try_tablejump` (gcc/expr.cc, line 14214 in the shared checkout at 7820a5f9320) folds
  `index_expr - minval` (minval 0) back to the load and calls `expand_normal`, which returns a MEM.
- `do_tablejump` (gcc/expr.cc, line 14136) uses that rtx twice: `emit_cmp_and_jump_insns (index, range,
  GTU, ...)` (the `cmpb` with a memory operand) and `convert_to_mode (Pmode, index, 1)` (the `movzbl`
  after the branch). The only MEM guard there is for PIC (`copy_to_mode_reg` under `PIC_CASE_VECTOR_ADDRESS`).
- Check: `-fno-tree-ter` gives GCC 5.1.1's head exactly, on the reducer and on clox vm.c
  (`movzbl -1(%rsi),%eax; cmpb $36,%al; ja; jmp *T(,%rax,8)`).

## Model (standard tier; before any timed run)

Unit: one bytecode dispatch, one context on one core (clox is single-threaded), 7120.

| term | GCC 5.1.1 head | GCC-KNC head | source |
|---|---|---|---|
| instructions in head | 6 | 6 | counted above |
| L1 loads of the opcode byte | 1 | 2 | counted above |
| instructions between index load and `jmp *` | 2 (`cmpb`, `ja`) | 0 | counted above |
| issue interval, one context | 2 cycles | 2 cycles | `thread_issue_interval` (V) |
| address setup before a register is used as an address | 3 cycles: hidden by 2 instructions (>= 4 cycles) | 3 cycles against one 2-cycle slot: >= 1 cycle stall, up to the load latency (`l1_load_latency_idle` 3.03 ticks) if the setup counts from load data | `address_setup` (V, R01 p.19), `agi_adjacent_probe` (R) |
| `cmpb $imm,disp(mem)` pairing | `cmpb $imm,%reg` | imm+disp form, pairing unknown | no machine key (S12-08 owns pairing evidence) |

clox-equality, whole run: 2 x 10^7 loop iterations x 87 dispatches (each iteration: GET_GLOBAL, CONSTANT,
LESS, JUMP_IF_FALSE, POP, then `i = i + 1` = 5, 76 body ops, LOOP) = 1.74e9 dispatches. GCC 5.1.1 time
44.29 s = 5.48e10 core cycles at 1.238 GHz (`nominal_core_clock`) = 31.5 cycles per dispatch; GCC-KNC
49.38 s = 35.1 cycles. Measured gap 3.6 cycles per dispatch.

- Lower bound: none useful at this level (the head is a small part of a ~31-cycle dispatch dominated by
  the store/load of `frame->ip`, the stack pointer in memory and the handler; not modeled).
- Prediction: the GCC-KNC head costs 1 to 4 cycles more per dispatch. That is 3% to 11% on
  clox-equality (small handlers, all dispatch), less on clox-fib (calls, global hash lookups per dispatch).
  The GCC 5.1.1 head in the GCC-KNC binary should recover at least half of equality's gap
  (knc-O2-g5head / knc-O2 >= 1.05) if the head is the cause; if it recovers under 2%, the head is not
  the cause and the gap is elsewhere (layout, front end).
- knc-twin (0.4, `../knc-twin`): `capabilities` lists `jmp_table` (resolved read-only switch table), but
  `from_binary.py` on the linked probe returned `unsupported` for both forms: "conditional jump out of
  run_k to run_k.cold" and "indirect jump table needs one absolute rodata relocation". No twin number.

## Card measurement

`python tools/s15_71/stage.py` builds into `.work/_shared/S15-71/card` (lint passes):

- `s71-probe`: the reducer compiled twice by GCC-KNC -O2 -march=knc; `run_k` as emitted, `run_g` the same
  `.s` with only the head rewritten to GCC 5.1.1's order plus one never-executed `nop` after the jump
  (keeps every later address). Three bytecode programs (equality-like push/push/equal/pop, push/pop,
  constant/pop), 1,000,000 passes of ~77 dispatches, forms alternate, 7 reps each, TSC ticks per dispatch.
- `clox.kk`: S15-63's clox rebuilt (GCC-KNC -O2 -march=knc), stripped; byte-identical to S15-63's
  `clox.k`. `clox.kg`: the same with only the vm.c head rewritten as above; all 113 function and object
  symbols at the same addresses and sizes. `clox.d`: S15-63's GCC 5.1.1 -O2 binary.
- Plan `s71.plan` (LF): 3 rounds, each the probe then equality and fib with d, kk, kg (order reversed on
  odd rounds), through S15-63's driver and `s15tool`. Estimated 12 min; one core, `--benchmark`.

Run by the lead 2026-11-20 11:29-11:42 EST (`.work/_state/s15-71-card/s71.out`, 7120, 1 thread;
`python tools/s15_71/stage.py collect` on it). All runs exit 0; clox stdout (timings dropped) agrees across
the three binaries and rounds.

| probe program | GCC-KNC head, TSC ticks/dispatch | GCC 5.1.1 head | difference (n = 21 each) |
|---|---|---|---|
| eq (push, push, equal, pop) | 31.478 [31.460-31.505] | 27.449 [27.432-27.461] | 4.03 |
| pp (push, pop) | 29.242 [29.219-29.250] | 25.212 [25.193-25.240] | 4.03 |
| cp (constant, pop) | 34.710 [34.689-34.811] | 30.681 [30.660-30.970] | 4.03 |

| clox, 3 runs each | GCC 5.1.1 -O2 | GCC-KNC -O2 (`clox.kk`) | GCC-KNC -O2, GCC 5 head (`clox.kg`) | kg vs kk |
|---|---|---|---|---|
| equality | 44.29 s [44.29-44.30] | 49.40 s [49.39-49.45] (0.897) | 44.13 s [44.12-44.18] (1.004) | 1.119x |
| fib | 14.15 s [14.15-14.17] | 14.96 s [14.95-14.96] (0.946) | 13.87 s [13.87-13.88] (1.020) | 1.079x |

Measured against the model: the head costs a fixed 4.03 ticks per dispatch whatever the handler, at the
top of the predicted 1-4 cycle range. That is more than one issue slot of address-setup stall, so the jump
appears to wait for the full load data plus address setup (an inference; the probe does not separate the
second load, the pairing and the AGI terms). clox-equality's whole-run gap was 3.6 cycles per dispatch, and
the head alone closes it: 0.897 -> 1.004 of GCC 5.1.1. fib goes 0.946 -> 1.020. The head is the whole
clox loss in these two benchmarks.

## GCC ticket text (draft, for the lead)

**Switch index expanded as a MEM is loaded twice (range check and jump-table index).** When the
`gswitch` index is a single-use load that TER forwards into the switch, `try_tablejump` (gcc/expr.cc)
gets a MEM from `expand_normal`, and `do_tablejump` uses it both in the GTU range compare and in the
`convert_to_mode (Pmode, ...)` that forms the table index, so the byte is read twice and the index load
sits right before `jmp *`. Interpreter loops (clox `run()`) take this on every dispatch. Generic (x86-64
GCC 14.4 does the same); GCC 5.1.1 loaded once. Fix: force a non-register index into a register once
before the compare (in `try_tablejump` after `expand_normal`, or at the top of `do_tablejump`), a shared
`expr.cc` change in its own commit. Test: `tools/s15_71/dispatch.c` as a `gcc.target/i386` KNC compile
test: exactly one load of the opcode byte in `run`, and no `cmpb $10, -1(` memory compare. Acceptance:
clox-equality and clox-fib on the card against S15-63's GCC 5.1.1 binary, plus the probe; x86 identity
not expected (codegen changes on x86-64 too), so the x86 check needs a reviewed exception or an x86-neutral
guard. Card evidence (this ticket): with only the head changed, clox-equality runs 1.119x faster, fib
1.079x faster, and the reduced probe saves 4.03 ticks per dispatch; the other S15-63 clox benchmarks were not rerun.
