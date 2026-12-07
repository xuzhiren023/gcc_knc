# S14-17: compare recomputed after a not-equal test (second cause in m4-bzip2-diagnosis.md)

2026-11-18, host only, no card. Synthetic byte-compare loop written for this ticket (bzip2 source not
used). Compiler: slot 4 at knc 8c8cd85ee61, `-O2 -march=knc`.

## Finding: it is not tail merging

Synthetic code: `if (c1 != c2) return c1 > c2;` repeated for four byte steps, with a loop counter.
Today's output per step is `movzbl a; movzbl b; cmpb %cl,%dl; jne L`, and at `L` a shared
`xorl; cmpb %dl,%cl; setb; ret`. GCC 5.1.1 shape is `movzbl; cmpb mem,reg; jne L` and `L: seta`.

| switch | result |
|---|---|
| default | merged return block recomputes the compare (`cmpb %dl,%cl; setb`) |
| `-fno-tree-tail-merge`, `-fno-tree-sink`, `-fno-tree-pre`, `-fno-code-hoisting`, `-fno-tree-dominator-opts`, `-fno-ssa-phiopt`, `-fno-if-conversion(2)`, `-fno-tree-ch` | no change |
| `-fno-crossjumping` | four separate return blocks, each still `cmpb %dl,%cl; setb` |

So the merging (RTL cross-jumping) only shares the recomputation; it does not cause it. The gimple
is already `_4 = c1 > c2` in the not-equal arm (`-fdump-tree-optimized`). The RTL dump at `expand`
shows the cause:

```
14: flags:CCZ=cmp(r104,r105)     ; c1 != c2, branch
17: flags:CC=cmp(r105,r104)      ; c1 > c2 expanded as r105 < r104 (swapped)
18: r120:QI=ltu(flags:CC,0)
```

`ix86_expand_int_compare` (`i386-expand.cc`, "Swap operands to emit carry flag comparison") turns
every GTU/LEU compare with a non-immediate second operand into LTU/GEU with swapped operands, so the
carry flag form is reachable (adc/sbb, setb). `cse_cc_succs` (`cse.cc`) reuses a flags-setting compare
in a successor block only when both operands match in the same order (modes CCZ and CC are compatible,
`ix86_cc_modes_compatible`), so the first compare is not reused. With the flags not reusable, both
loaded values stay live for the later compare, so the load cannot fold into the first `cmp`. That
is the two extra instructions per step. Same on any i386 target (the swap is generic i386 code), not
KNC tuning; GCC 5.1.1 predates it.

## Prototype (not kept)

One term in that condition (`&& !TARGET_KNC`), built in slot 4 and reverted:

```
movzbl 1(%rsi,%rax),%r9d ; cmpb %r9b,1(%rdi,%rax) ; jne .L10      ...   .L10: seta %al ; movzbl %al,%eax
```

Loads fold, one `seta` is shared, the flags are reused. This is the GCC 5.1.1 shape.

## Model (knc-twin 0.4.0, `from_gcc_s.py`, one context, L1, branches predicted)

Kernel: the synthetic function, 4096 equal bytes (1024 iterations of four byte steps), result
`unvalidated_scenario_estimate`. Inputs and outputs under `.work/_state/s14-17`, not kept.

| variant | instr / iteration | predicted cycles / iteration | binding term |
|---|---|---|---|
| today | 20.0 | 32.0 | issue spacing (one context) |
| flags reused, loads folded | 16.0 | 24.0 | issue spacing |

Ratio 0.75. The saving is two cycles per byte step (one instruction at two-cycle single-context
spacing). mainGtU's 16 compare steps per iteration (8 bytes, 8 quadrant words) give about 32 cycles,
consistent with the "about 34 of 66" in m4-bzip2-diagnosis.md; that is a cross-check of the mechanism
from the held-out diagnosis, not new bzip2 data. Not validated for this loop shape (knc-twin integer
branch loops are outside its validated shapes); the direction and the instruction count are firm,
the magnitude is an estimate.

## Why not the blanket change

Without the swap, `x + (a > b)` loses the carry form. Compiled both ways:

| source | today | without the swap |
|---|---|---|
| `x + (a > b)` | `cmp; mov; adc $0` | `xor; cmp; seta; add` |
| `x - (a > b)` | `cmp; ...; sbb $0` | `xor; cmp; seta; sub` |
| `c + (a <= b)` (64 bit) | `cmp; mov; sbb $-1` | `xor; cmp; setbe; add` |

So a KNC fix must keep the swap unless the flags can be reused.

## Decision: a KNC-only fix exists, within ADR-0006

Keep the swap unless the previous flags-setting insn in the emitted stream is a compare of the same two
operands in the original order (the setcc or jump block directly follows the not-equal branch, as in
`expand` above). A helper in `i386-knc.cc` (declared in `i386-knc.h`), called from the existing
condition in `ix86_expand_int_compare` as `&& !(TARGET_KNC && ix86_knc_keep_cmp_order (op0, op1))`:
one term in an existing condition, early hook, nothing for x86 (rule 5), no `.md` change. Cost: an
`i386-knc.h` edit rebuilds most of cc1 (about 28 minutes).

Limits: it fires only when the second compare sits in the fall-through block right after the first
(single predecessor, which `cse_cc_succs` also needs); a setcc block reached by a jump from elsewhere
is not helped. A cheaper, wider alternative for the owner: teach `cse_cc_succs` the swapped form
(shared code, improves x86 too, so not allowed by ADR-0006 rule 5 without the owner).

## Implemented

`ix86_knc_keep_cmp_order (op0, op1)` in `i386-knc.cc` (prototype in `i386-knc.h`), called from the
swap condition in `ix86_expand_int_compare` (`i386-expand.cc`, the only shared file touched, one term:
`!(TARGET_KNC && ix86_knc_keep_cmp_order (op0, op1))`). It walks back at most six non-note insns
through the enclosing insn sequences (a statement expands in a nested sequence, so the previous
block's compare is in an outer one; the first version walked only the inner one and never fired).
It crosses conditional jumps only; a label, call, barrier, other flags setter, or an insn that
modifies either operand returns false, which keeps today's swap. The synthetic loop now compiles to
the prototype's code exactly; `x + (a > b)`, `x - (a > b)` and an unrelated compare are unchanged.

Results: see the ticket note (T0, T1, torture, vect sweep). Card: staged `cmp-before.mic` and
`cmp-after.mic` (same loop, same driver, correctness-checked at 128 first-difference positions) in
`.work/_shared/S14-17/`; run each with `card_run <bin> 2000 65536`, single thread, and compare
ns per byte step. Expected from the model: about 0.75 of today's time.

## Test

`tests/t1/knc-cmp-flags-reuse.c`: folded `cmpb reg,mem; jne`, `seta`, no `setb`, and `adc` kept for
`x + (a > b)`. Red on today's build, must pass with the fix.
