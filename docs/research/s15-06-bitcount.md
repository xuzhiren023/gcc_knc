# S15-06: KNC scalar POPCNT, LZCNT, TZCNT and TZCNTI inventory

S15-06, 2026-11-19. The first version of this inventory was written without the ISA manual. R27 (327364-001) was
not on the build host at the time, so encodings came from the k1om assembler and semantics from a card probe. The
owner later supplied R27, now at `.work/_shared/intel-327364-001-xeon-phi-isa.pdf` with a text copy. Section 1a
gives its page references (printed pages, Appendix A, scalar instructions). The facts there were read in R27
(**verified**) and agree with the card measurements. R27 is an early (2012) specification; R12 errata were not
checked for these instructions. The facts are in our own words; no Intel text is used (ADR-0013).

## 1. Encodings (k1om binutils 2.22.52.20120302, `as --march=k1om`, `objdump -d`; verified on the host)

| Mnemonic | 32-bit form | 64-bit form | Example bytes (`%eax,%ecx` / `%rax,%rcx`) |
| --- | --- | --- | --- |
| popcnt | VEX.L0 F3 0F B8 /r, W0 | VEX F3 0F B8 /r, W1 | `c5 fa b8 c8` / `c4 e1 fa b8 c8` |
| lzcnt | VEX F3 0F BD /r, W0 | VEX F3 0F BD /r, W1 | `c5 fa bd c8` / `c4 e1 fa bd c8` |
| tzcnt | VEX F3 0F BC /r, W0 | VEX F3 0F BC /r, W1 | `c5 fa bc c8` / `c4 e1 fa bc c8` |
| tzcnti | VEX F2 0F BC /r, W0 | VEX F2 0F BC /r, W1 | `c5 fb bc c8` / `c4 e1 fb bc c8` |

r8-r15 are encoded through the VEX R/B bits (for example `popcnt %r9,%r10` is `c4 41 fa b8 d1`).

Facts that matter for GCC (assembler table; R27 confirms the architecture, section 1a):

- **Register source only.** The assembler rejects a memory source for all four (`popcnt (%rdi),%ecx`,
  with or without an `l`/`q` suffix: "operand size mismatch").
- **No 16-bit form.** `popcnt %ax,%cx`, `lzcnt %ax,%cx` and `tzcnt %ax,%cx` are rejected.
- The x86 legacy encodings are **not** these instructions on KNC. x86 encodes them as F3 0F B8/BD/BC. On KNC
  F3 0F BC/BD would be `rep bsf`/`rep bsr`. k1om objdump still shows legacy bytes as x86 `popcnt/lzcnt/tzcnt`,
  so a disassembly of opaque bytes proves nothing here.
- Today `-O2 -march=knc` emits `rep; bsf` for ctz (KNC's processor entry is PROCESSOR_GENERIC, so GCC takes the
  "tzcnt decodes as rep bsf" path). On KNC that is a plain BSF, which is correct only because ctz(0) is undefined.

## 1a. R27 page references (verified, read in R27 327364-001; card agreement noted)

| Instruction | R27 pages | Encoding and operands | Zero source | Flags | Memory source | Card (section 2) |
| --- | --- | --- | --- | --- | --- | --- |
| LZCNT | pp.630-631 | VEX.128 F3 0F BD /r; W0 r32,r32, W1 r64,r64 | result = operand size | CF = source zero; ZF = result zero; PF, OF, AF, SF cleared | #UD in 64-bit mode (p.631) | agrees |
| POPCNT | pp.632-633 | VEX.128 F3 0F B8 /r; W0 r32,r32, W1 r64,r64 | result 0 | ZF = source zero; OF, SF, AF, CF, PF cleared | #UD (p.633) | agrees |
| TZCNT | pp.637-638 | VEX.128 F3 0F BC /r; W0 r32,r32, W1 r64,r64 | result = operand size | CF = source zero; ZF = result zero; PF, OF, AF, SF cleared | #UD (p.638) | agrees |
| TZCNTI | pp.639-640 | VEX.128 F2 0F BC /r; W0 r32,r32, W1 r64,r64 | n/a | see note | #UD (p.640) | agrees |

- In each entry, any REX, F0, F2, F3 or 66 prefix before the VEX form is also #UD. So the register-only forms
  are architectural, not an assembler limit, and no 16-bit form exists (only W0/W1 are listed).
- TZCNTI (p.639): the destination's incoming value is a signed bit index. The search for the lowest set source
  bit starts at that index plus one, or at bit 0 when the index is negative. The result is the operand size, with
  CF set, when the index is at least operand size minus one or no set bit is found. Otherwise CF is clear. ZF
  follows the result; PF, OF, AF and SF are cleared. This is the reading the card probe confirmed (135/135 per
  width).
- R27 states that lzcnt/tzcnt clear PF, OF, AF and SF. The card showed the same. x86 leaves them undefined, and
  GCC does not use them.
- Whether the 32-bit forms clear bits 63:32 is not stated in these entries. The card measured that they do (all
  cases), and GCC's zero-extension patterns rely on it.

## 2. Semantics (card probe)

`tools/s15_06/bitcount_probe.c` is built into `.work/_shared/S15-06/bitcount.mic`. For POPCNT, LZCNT and TZCNT it
compares the value, CF, ZF and the other flags with the x86 definitions below. It runs 0, 1, all-ones, the top
bit, every single bit, ones runs from both ends, all-but-one-bit and 400k random values in each width. Each input
runs with incoming flags clear and set, with distinct and identical registers. For the 32-bit forms, it also
checks that the upper half of the destination is cleared. For TZCNTI it records a table over incoming
destinations and sources. The harness passes on the x86 host (Haswell, `-DHOST_SELFTEST`) and fails when tzcnt
is replaced by bsf.

x86 definitions GCC implements (from GCC's own patterns and macros in `.work/_shared/gcc`):

| Instruction | Value | Zero input | Flags GCC relies on | GCC users |
| --- | --- | --- | --- | --- |
| popcnt (-mpopcnt) | set bits | 0 | ZF = (src == 0); CF, OF, SF, AF, PF cleared | `popcount<mode>2`, `*popcount<mode>2_cmp`, `*popcountsi2_zext` |
| lzcnt (-mlzcnt) | leading zeros | width (`CLZ_DEFINED_VALUE_AT_ZERO` = 2) | CF = (src == 0), ZF = (result == 0) | `clz<mode>2_lzcnt`, zext forms |
| tzcnt (-mbmi) | trailing zeros | width (`CTZ_DEFINED_VALUE_AT_ZERO` = 2) | CF = (src == 0) (`*tzcnt<mode>_1`, `ffs`) | `ctz<mode>2`, `*tzcnt<mode>_1`, zext forms |

**Card results (measured on the card, 2026-11-19, lead run of `bitcount.mic`; stdout in
`.work/_shared/S15-06/card.stdout`, outside git): `S15_06_PROBE PASS`.** popcnt, lzcnt and tzcnt print MATCHES in
32 and 64 bits: zero bad values, CF, ZF or other-flag differences over 1.6M (32-bit) and 0.8M (64-bit) cases each.
That includes zero input giving 32/64 with CF=1, 32-bit forms clearing bits 63:32, and identical source and
destination registers. lzcnt and tzcnt also left OF, SF, AF and PF clear in every case, whatever the incoming flags
(undefined on x86; GCC does not use them). The card's stepping is whatever the lead's card is (see
docs/research/knc-references.md for hardware status; not established here).

TZCNTI (measured on the card, record only): the result is the index of the first set bit strictly above the
destination's incoming value, read as a signed integer of the operand width (so -1 starts at bit 0), or the
operand width when no such bit exists. That held in 135 of 135 cases per width, with incoming destinations from -2
to 100. In the cases inspected, CF=1 exactly when no bit is found and ZF=1 when the result is 0. The 32-bit form
clears bits 63:32. GCC has no pattern that would use it, and this ticket does not enable it.

## 3. What enabling means in GCC

- POPCNT and LZCNT are separate ISA flags (`PTA_POPCNT`, `PTA_LZCNT`). `PTA_ABM` would also turn on `-mabm`
  and is not needed.
- TZCNT lives under `TARGET_BMI` in GCC. `-mbmi` also enables ANDN, BEXTR, BLSI, BLSR and BLSMSK, which KNC
  does not have (the k1om assembler rejects `andn`, `bextr`, `blsi` and `blsr` as "not supported on k1om"). So `PTA_BMI` must not be set. TZCNT needs its own
  condition on the ctz patterns and on `CTZ_DEFINED_VALUE_AT_ZERO`.
- The `popcount`, `clz` (lzcnt) and `ctz` (tzcnt) patterns take an `rm` source and include HImode. On KNC only
  register SImode/DImode forms assemble, so the memory alternative and the HImode patterns must be off for KNC.
- Side effects of setting the ISA flags: `__POPCNT__` and `__LZCNT__` become defined. The 16-bit intrinsics in
  `lzcntintrin.h` (`__lzcnt16`) would then compile to a 16-bit lzcnt that the k1om assembler rejects.

## 4. What the change does (GCC knc branch, S15-06 commits)

- `-march=knc` sets `PTA_POPCNT | PTA_LZCNT` (KNC row of the processor table only).
- New condition macros in `i386.h`, true on x86 and false only for KNC unless named otherwise:
  `TARGET_TZCNT` (BMI or KNC), `TARGET_BITCNT_MEM` and `TARGET_BITCNT_HI`. They have to live in `i386.h`, not
  `i386-knc.h`: `CTZ_DEFINED_VALUE_AT_ZERO` is expanded in middle-end files that never include `tm_p.h`.
- `i386.md` (round 3): twelve new `*knc_` patterns cover popcount, clz/lzcnt, ctz/tzcnt and its CCC form, the
  zero-extended forms, the lzcnt/tzcnt builtins and ffs without cmov (which uses TZCNT's carry). They take a
  register source only and have no HImode form and no false-dependency split.
- The x86 insns keep their bodies and `rm` alternatives exactly; each gets `TARGET_BITCNT_MEM` (true on x86) in its
  condition, so the x86 and KNC insns are mutually exclusive and neither depends on pattern order. A first try
  that relied on order failed: recog picked the named x86 insn over a `*knc_` one placed before it.
  - The three names used as optabs or builtins (`popcount<mode>2`, `ctz<mode>2`, `<lt_zcnt>_<mode>`) are now
    `define_expand`s that emit the same RTL. The x86 insns are renamed `*popcount<mode>2`, `*ctz<mode>2` and
    `*<lt_zcnt>_<mode>`.
  - The expanders take `bitcnt_nonimmediate_operand` (`nonimmediate_operand` except on KNC, where it is
    `register_operand`), so a KNC memory source is loaded into a register first.
  - The ffs and clz expanders get a KNC-only `force_reg`; the HImode patterns need `TARGET_BITCNT_HI`.
- Round 2 had instead split `rm` into `r,m` alternatives, with `m` enabled off KNC. The x86 identity check showed
  that this changed register allocation (gcc.c-torture/compile/fold-popcount-1.c at -O2 -mavx512f), so it was
  dropped. A KNC-gated memory constraint would not work either: LRA accepts a spilled pseudo for any memory
  constraint without testing it.
- The 16-bit lzcnt/tzcnt builtins (`__lzcnt16`, `__builtin_clzs`, and `__tzcnt_u16`/`__builtin_ctzs` under a
  `bmi` target pragma) expand for KNC to the 32-bit instruction: zero-extend and subtract 16 for lzcnt, set bit 16
  for tzcnt.
- The KNC patterns have no false-dependency split, so no `xor` is added before popcnt/lzcnt/tzcnt on KNC. That
  dependency matters on out-of-order x86 cores; whether KNC's in-order core has one was not measured.

## 5. Development corpus count (`python3.12.exe tools/s15_06_bitcount.py census`)

These are all 19 development units from the `tools/s15_13_census.py` list, at -O2 and -O3, compiled with the installed
gcc-knc-16.2.0-4 ("old") and with slot 1 at the S15-06 head ("new"). The new build uses the same driver with
`-B gcc-build/gcc/`. Held-out units were not compiled. Output is in `.work/_state/s15-06/census.tsv`.

| Level | old: libgcc popcount/clz/ctz calls, bsf, bsr | new: popcnt, lzcnt, tzcnt | Units that change |
| --- | --- | --- | --- |
| -O2 | 0, 0, 5 | 0, 5, 0 | SQLite only (5 bsr + fixup become lzcnt) |
| -O3 | 0, 0, 13 | 0, 13, 0 | SQLite only (13 sites, after inlining) |

No other unit uses population count or bit scans in the compiled code. The 5% gate does not apply: this is ISA
enablement, and the count above is the whole effect on the development set.
