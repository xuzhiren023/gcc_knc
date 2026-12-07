# Low-precision throughput on KNC (GPT 6.2 consultant, two responses), forwarded by the owner 2026-11-29

Owner: "I was discussing with gpt 6.2 consultant about how to softwarely squeeze multiply of Tflops from knc's old
fp32 and fp64 throughput. Here's two responses. Please review it with Fable 5.2 on default thinking depth and update
s18 work items accordingly."

Recorded as received, condensed. Input for review, not an adopted decision. Published techniques named here are
reimplemented independently (ADR-0013 clean room for vendor material; ADR-0018 for the LLM edition).

---

## Response 1: precision does not add arithmetic lanes

- KNC's VPU has eight arithmetic units, each one FP64 or two FP32 operations per cycle. There are no FP16, FP8 or FP4
  arithmetic lanes; KNC has FP16/INT8/INT16 memory up-conversions only.
- Peak at 60 cores x 1.238 GHz: FP32 60 x 1.238 x 16 x 2 (FMA) = 2.38 TFLOPS; FP64 1.19 TFLOPS. Hypothetical FP16
  4.75, FP8 9.51, FP4 19.02 would need hardware lane subdivision, which compilation cannot create.
- Where software can help:
  - **A. Several low-precision products per wide multiply (ULPPACK, MLSys 2022, up to 2.1x over Google's
    low-precision GEMM for some 3-bit cases).** Example: A = a0 + 512 a1, B = b1 + 512 b0; the middle 9 bits of AB
    hold a0 b0 + a1 b1. INT arithmetic, not FP4.
  - **B. Lookup tables instead of multiplication (T-MAC, Microsoft; up to 4x inference throughput over its llama.cpp
    baseline on other CPUs).** VPERMD selects among 16 dwords: 4 binary weights have 16 combinations; precompute
    their activation sums in one register and select.
  - **C. Bit-level parallelism** (512 one-bit values per register) for binary/ternary models and bit-plane
    arithmetic; cost grows quickly with precision; promising for 1-2 bits, not FP8.
  - **D. Hardware-assisted conversions** (FP16, INT8, INT16 memory operands): no peak gain, less traffic and fewer
    conversion instructions.
- Memory-bound decode can gain 2x (FP16) to 8x (FP4) in weight bytes per parameter, less unpacking, scales, KV-cache
  traffic and other overhead. Compute-bound prefill gains little unless the arithmetic algorithm changes.
- Recommended S18 order: 1 register lookup-table arithmetic; 2 packed integer multiplication; 3 integrated memory
  conversions; 4 bit-plane computation; 5 general FP8/FP4 software arithmetic (compatibility, not speed).

## Response 2: how many pairs fit in a 32-bit lane, and packing across outputs

- KNC integer multiplies keep 32 low bits (VPMULLD), high bits (VPMULHUD), and multiply-add (VPMADD231D). FP32 has
  only 24 significand bits, so integer lanes are the packing medium.
- Carry-free ULPPACK capacity per 32-bit lane (unsigned, full range), from d (2^w - 1)(2^a - 1) < 2^floor(32/d):

  | Weight x activation | Exact pairs per lane | Useful products per 512-bit multiply |
  |---|---|---|
  | INT8 x INT8 | 1 | 16 |
  | INT4 x INT8 | 2 | 32 |
  | INT4 x INT4 | 3 | 48 |
  | INT3 x INT3 | 4 | 64 |
  | INT2 x INT2 | 5 | 80 |
  | INT1 x INT1 | 8 | 128 |

  Signed operands need encoding and correction. These are capacities, not measured throughput.
- **Three INT4 pairs exactly:** A = (a0 + 2^10 a1 + 2^20 a2) << 2, B = b2 + 2^10 b1 + 2^20 b0; the dot product is
  bits 22-31 of the low 32-bit product, extracted by one logical shift right by 22. The consultant reports an
  exhaustive host check of all 16,777,216 inputs.
- **Accumulation capacity limits depth** (INT4 x INT4, worst case): one pair 19,088,743 packed accumulations before
  extraction; two pairs 145; three pairs 1. Two-pair packing can chain VPMADD231D and amortize extraction; three-pair
  needs multiply, shift, accumulate each time. This fits the project's measured 1.15-1.27x for nibble_pair_dot
  (two-pair, CURRENT_STATE S15-121 entry).
- **Shared-activation, multi-output packing:** pack four INT4 weights of different output channels,
  W = w0 + 2^8 w1 + 2^16 w2 + 2^24 w3, and multiply by one shared activation x: each 8-bit field holds w_i x exactly,
  with no cross-products. 64 useful INT4 products per 512-bit multiply. Field width trades density against
  accumulation: INT4 x INT4 four outputs/lane 1 accumulation, three outputs 4, two outputs 291; INT4 x INT8 two
  outputs 17. Costs: no activation packing, no cross-products, but a larger packed weight footprint; keep weights
  compressed in GDDR5 and build packed tiles on the fly unless measurement says otherwise.
- **Beyond uniform packing:** range-aware packing with proved bounds (four pairs in 8-bit fields if operands are in
  0..7), signed balanced digits, high+low half multiplies (two instructions), block fixed point for low-precision
  floats (exponent handling, numerical contract).
- Proposed S18 experiments: two-pair ULPPACK with long accumulation (baseline); three-pair with shift-only
  extraction; shared-activation multi-output packing; range-aware adaptive packing; register lookup-table arithmetic.
  Measure the complete cost (packing, extraction, accumulation, scale correction, memory traffic, horizontal
  reductions). Keep exact integer subtotals; final FP scaling follows ADR-0018 and the model's numerical contract.
- Consultant's conclusion: the next gain is more likely from exploiting matrix structure so fewer unwanted
  intermediate products are generated (shared-activation packing) than from deeper pair packing. Arithmetic limits
  are mathematical; KNC performance is unmeasured.
