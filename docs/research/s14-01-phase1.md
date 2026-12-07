# S14-01 phase 1: card probe (staged) and the butterfly model

Date 2026-11-18. ADR-0014 amendment 1 is the contract. Nothing here ran on the card; the model
numbers are knc-twin 0.4.0 predictions (`unvalidated_scenario_estimate`, fixed_level L1 memory), not
measurements.

## 1. Card probe (staged, not run)

Source `tests/regress/knc-s14-01-probe.c`. Binary (built with the installed GCC-KNC, `-O2 -march=knc
-Wa,--march=k1om`, `tools/knc_lint` clean on the `.s` and the binary):
`.work/_shared/S14-01/knc-s14-01-probe.mic`.

Card commands (single thread, a few seconds):

```
python tools/card_run .work/_shared/S14-01/knc-s14-01-probe.mic
python tools/card_run .work/_shared/S14-01/knc-s14-01-probe.mic --control
```

Expected output of the first, one line per case, then the verdict:

```
S14-01 startup mxcsr=0x... page=4096
S14-01 flags V4SF exact 1+2 rep=0x00 ref=0x00 exp=0x00 mof=0x.. OK       (12 case rows x 4 types; rcp23 rows for V4SF, V8SF)
...
S14-01 page checks=... failures=0
S14-01 PROBE PASS flagcases=<n> flagdiff=0 pagechecks=<n> pagefail=0      exit 0
```

Flags are MXCSR bits 5:0 (IE 1, DE 2, ZE 4, OE 8, UE 0x10, PE 0x20), cleared before each op.
- `rep`: object broadcast into every 128-bit lane (`vbroadcastf32x4`) or 256-bit half
  (`vbroadcastf64x4`), then a lane-wise op (`vaddps/vsubps/vmulps` and the `pd` forms, `vrcp23ps`, and
  GCC-KNC's own V16SF/V8DF division sequences from ADR-0003) with one live lane raising.
- `ref`: the same live lanes, benign 1.0 in every other lane, no replication.
- `exp`: what IEEE says the live lanes raise (a guess for the division-sequence overflow row: a
  difference there is noted as "rep!=exp: look", it does not fail).
- `mof`: informational only, the op write-masked to the live lanes while the masked-off lanes hold the
  raising pattern (ADR-0007 point 5: do masked-off lanes raise?). Never fails; 0xff = no masked form.
- Pass criterion for the design: `rep == ref` on every row. A `DIFF` stops S14-01 (ADR consequence).

Page part: 16- and 32-byte objects at every natural offset of the first line after a PROT_NONE page and
of the last line before one (so the last bytes before the guard), loaded with `vbroadcastf32x4/
vbroadcasti32x4` (16 B) and `vbroadcastf64x4/vbroadcasti64x4` (32 B), stored with `vpackstorelps/pd`
under the mask of exactly the object's elements (4-byte and 8-byte element sizes). Passes when every
broadcast copy equals the object, the stored bytes equal the object, and every other byte of the line
stays 0xA5. A fault prints `S14-01 FAULT ...` and exits 3.

`--control` must exit 3 with `S14-01 FAULT sig=11 at=control-loadunpack-pair`: a 16-byte object ending
at the page end read with the unaligned `vloadunpackl`/`h` pair (the form the ADR forbids) reads the
guard line. If it does not fault ("control did NOT fault", exit 1) the page-end PASS above proves
nothing; tell the lead.

Not covered: faults suppressed by empty masks, UC memory (R12 CD26, see knc-unaligned-probe.md).

## 2. Model: one generic-simd128 butterfly

FFTW source is not on this machine (not downloaded). The butterfly is written by hand from the
generic-simd pattern, `tests/regress/s14-01-model/bfly.c`: V4SF = two complex floats; `t = w*b` by
duplicate-real, duplicate-imag, flip-and-sign (`__builtin_shuffle`), one mul and one fma; `a+t`, `a-t`.
256 butterflies, 8 passes over L1-resident arrays (inputs: dyadic floats, seed 1; the 5 arrays 0x1040
apart), one context, profile card-7120-measured v0.3.0, kernels from `from_gcc_s.py --function bfly`.

- Today: `bfly.c` through the installed GCC-KNC at `-O2 -march=knc`: `bfly.s` is all x87 scalar
  (unrolled by 4, `flds/fmuls/fadd/fstps/fxch`, plus vprefetch).
- Low-lane form: `bfly_rep.s`, written by hand as ADR amendment 1 describes the output:
  3 `vbroadcastf32x4` loads (a, b, w), 2 `vpermd` (dup-real, dup-imag), `vmulps` with the `{cdab}`
  source swizzle (flip, free), `vmulps`, `vfmadd231ps`, `vaddps`, `vsubps`, 2 `vpackstorelps` under
  k=0xf. Assembles with `--march=k1om`, lint clean.

| Per butterfly (2 complex) | x87 today | replicated zmm |
|---|---|---|
| dynamic instructions | 70.0 | 15.0 (12 body + 3 loop) |
| VPU arithmetic ops | 0 | 5 (2 mul, fma, add, sub) |
| shuffles/permutes | 0 (done in registers) | 2 `vpermd` (+1 free swizzle) |
| memory ops | ~17 `flds`, ~9 `fstps` (loop body, static) | 3 broadcast loads, 2 packstores |
| twin predicted cycles, 1 context | 203.1 | 33.0 |
| twin lower bound (`bounds`), 1 context | 128 | 20 |
| limiting constraints | issue spacing, x87 serial, dependency, store interlock | issue spacing, dependency |

Predicted speed-up of the replicated form over x87, one context: about 6.1x. The replicated form
uses 4 of 16 lanes; a full-width 64-byte butterfly would do 4x the work for about the same
instruction count, so this form is the portable-code floor, not the best KNC form. Caveats: the x87
count per butterfly is the static main-loop count (the 70 dynamic figure includes the loop's tail
code); the mix is a model of ADR output, not compiler output; bound > prediction caveat in the twin
guide applies to the dependency term only. Per the guide the twin cannot separate variants within
about 20%; 6x is far outside that. Measured speed comes from the card after the backend exists.

Reproduce: `python ../knc-twin/scripts/from_gcc_s.py X.s --function bfly --init init.json --out k.json`
then `knc_twin.py simulate k.json --out d` and `bounds`. `init.json`: rdi/rsi/rdx/rcx/r8 =
0x100000, 0x101040, 0x102080, 0x1030c0, 0x104100 (oa, ob, a, b, w), r9=256, rsp=0x7f000, f32 memory
blocks for a, b, w (1024 random multiples of 1/8 in [-2,2], seed 1), unit of work 2048 butterflies.
