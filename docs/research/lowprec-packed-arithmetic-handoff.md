# Owner's research handoff (2026-11-19): Software-Defined Low-Precision Matrix Acceleration on Intel Xeon Phi KNC

The owner wrote this with a GPT agent and pasted it into the lead chat for an independent review. It is reproduced
below, condensed only in wording.

## 1. Executive summary
Goal: substantially more low-precision (INT4/INT8) matrix throughput on KNC (7120P) without hardware changes, through
software-defined packing, arithmetic encoding, instruction sequences, compiler optimization and matrix kernels, so that
quantized LLM workloads run more like on a GPU with comparable usable arithmetic capacity. This is not physical
Tensor Cores. Preliminary conclusion: the broad objective is feasible and some packed constructions are mathematically
valid, but nothing shows that 8 independent Q4 values packed in an FP32-sized lane give 8 independent products in one
KNC instruction, or that packing beats native KNC integer vector arithmetic. Strongest direction: a matrix-oriented
IMCI kernel architecture, with packed arithmetic as an optional technique.

## 2. How the idea developed
- Stage 1: llama.cpp PR #6440 (2024, julialongtin) added an IMCI assembly kernel for Q5_K x Q8_K dot products;
  Mistral 7B Instruct Q5K went 0.18 -> 1.2 tokens/s (about 6.7x). The share of x87 scalar arithmetic before is not
  established; the speedup also involved quantized-data processing, instruction selection and memory handling.
  https://github.com/ggml-org/llama.cpp/pull/6440
- Stage 2: optimize whole matrix computations, not isolated dot products: several outputs together, reuse of
  activations and weights, tiles, less unpacking and memory traffic, keep the SIMD units fed.
- Stage 3: pack low-precision integers into wider elements: 8 Q4 per 32-bit, 128 Q4 per 512-bit vector; use FP32/FP64
  arithmetic, discard precision, or new assembly-level operations on bit ranges. Packing data is easy; packed
  arithmetic is not.
- Stage 4: software-defined instructions (compiler operation, intrinsic, macro, microkernel, e.g. a packed-Q4 dot
  product) built from existing IMCI; an assembly mnemonic cannot create a new physical execution mode.

## 3. Hardware (7120P)
61 cores, 244 threads, 512-bit IMCI, 16 FP32 / 8 FP64 per vector, ~2.42 TFLOPS FP32 / ~1.21 FP64 peak (theoretical),
16 GB GDDR5, 352 GB/s stated. Native integer vector ops include VPMADD231D (32-bit multiply-add), VPMULLD, shifts,
masks, bitwise ops, and memory up-conversion of narrower integers into INT32 or FP32 elements. No native INT4/INT8
dot-product hardware, but integer multiply hardware exists. Source: Intel 327364-001 (local copy:
.work/_shared/intel-327364-001-xeon-phi-isa.pdf/.txt).

## 4. Floating point as an integer engine
A. FP32 (24-bit significand) and FP64 (53) represent INT4/INT8 values and their products exactly; dot products are
   exact while partial sums stay inside the exact integer range. FP32 is not 32 bits of exact integer.
B. Packing two values per operand, A = a0 + B a1, C = b0 + B b1, gives A*C = a0b0 + B(a0b1+a1b0) + B^2 a1b1: cross
   products interfere through overlapping fields and carries. FP precision does not remove them.
C. Worked example (unsigned Q4, 0..15): A = a0 + 512 a1, B = b0 + 512 b1, P = A*B, p0 = P & 255,
   p1 = (P >> 18) & 255 gives a0b0 and a1b1. Exhaustive check of all 65,536 inputs: zero failures; max 59,213,025
   fits signed INT32. Speedup on KNC not established; signed and Q4 x Q8 need their own constructions.
D. Precedent: SWAR and SAMD (Anderson & Gregg, arXiv 1809.10572).

## 5. Eight-Q4-per-lane proposal
8 x 16 = 128 Q4 per vector is storage density, not arithmetic throughput. Obstacles: cross terms; results need more
bits than inputs; accumulation needs headroom; signed values and zero points; packing/unpacking cost; native integer
vector ops may already be cheaper. Distinguish: 8 independent Q4 x Q4 products; 8 Q4 values times one shared scalar;
a dot product returning one sum; several output channels sharing activations. The last three may pack better.

## 6. GPU-like on IMCI
Reuse operands across outputs; tiles; fuse unpacking with arithmetic; several independent accumulators; fewer serial
dependencies on in-order cores; enough work to hide latency; keep weights compressed until needed; different kernels
for GEMV and GEMM. Decode (batch 1) is GEMV-like and memory sensitive; prefill/large batch is GEMM-like with reuse.

## 7. Blackwell comparison
Cap a Blackwell at 2 trillion relevant ops/s and compare with KNC at a similar ceiling. Equal sustained useful ops
on the same computation and precision give comparable arithmetic time, but Blackwell keeps advantages in memory
movement, on-chip reuse, scheduling, native low-precision overhead and small/irregular ops. A 2 TFLOPS FP32 cap does
not cap its INT8/INT4 rate; that must be constrained explicitly. Matching a capped Blackwell on a compute-bound
matrix workload is plausible; matching full LLM inference is unproven.

## 8. Questions for the reviewer (do not assume success)
A. ISA: exact throughput, latency and issue limits of KNC integer multiply-add, multiply, shift and bitwise ops; can
   packed arithmetic use otherwise idle resources; cost of narrow up-conversion; do these ops run concurrently or
   share a pipeline; can the compiler generate good sequences.
B. Encoding: exact constructions for 2/4/8 Q4 values; Q4xQ4 and Q4xQ8; signed and unsigned; shared-scalar; independent
   pairwise; multi-output dot products; fused accumulation over real quantization blocks; precise correctness
   conditions (rounding, signedness, carries, accumulator overflow).
C. End-to-end: does any candidate take fewer total cycles than the existing IMCI kernel, counting packing/unpacking,
   arithmetic, accumulators, scales/metadata, register pressure, memory traffic, stalls.
D. Architecture: when could KNC approach a 2-TFLOPS-capped Blackwell? Separate pure FP32 GEMM, quantized GEMM,
   quantized GEMV, full prefill, full decode. No equating FP TFLOPS with integer throughput without a defined
   operation-counting convention.

## 9. Proposed experiments
Phase 1 baseline (a correct existing IMCI kernel: sustained int/FP arithmetic, dot latency/throughput, Q4/Q5 x Q8
speed, unpack overhead, real tokens/s). Phase 2 microbenchmarks: widened INT32 MAC; FP32 FMA with conversion; 2-Q4
packed INT32 multiply; wider SWAR/SAMD; multi-output shared-activation packed kernel; tiled unpack-once kernel - each
against an optimized baseline. Phase 3 correctness (exhaustive small spaces, random/formal larger; signed, scales,
zero points, overflow, agreement with GGML, model output quality). Phase 4 workloads (batch-1 decode, prefill, larger
batch, several formats; latency, tokens/s, cycles per useful op, bandwidth, instruction mix). Phase 5 compiler
integration only after repeatable gains: intrinsics, md patterns, kernel selection, library routines; never replace
integer arithmetic globally.

## 10-11. Verdict and direction (owner's table)
KNC can run LLM matrix work efficiently with IMCI: established in principle. Integer vector arithmetic exists:
confirmed. FP exact small-integer products: confirmed. Several Q4 per wider multiply: possible for restricted
constructions. Two unsigned Q4 products from one INT32 multiply: verified. 8 Q4 stored per 32 bits: confirmed. One FP32
instruction multiplying 8 arbitrary Q4 pairs: not supported. New assembly abstractions: feasible. Physical Tensor
Cores by software: impossible. Packed arithmetic accelerating LLM inference: unproven. Approaching a capped Blackwell on
suitable matrix work: plausible under strict conditions. Equal FP32 peak => equal tokens/s: false.
The question: can a valid encoding plus scheduled IMCI sequence do more useful quantized matrix ops per cycle than
KNC's existing integer-vector and FP-vector implementations? A negative result for 8-way packing should not end the
project; shared operands, grouped accumulators, partial dot products and reuse may still pay.

## 12. References
Intel 327364-001 KNC ISA manual; Intel 7120P specs (ark 75799); llama.cpp PR #6440; Anderson & Gregg arXiv 1809.10572;
NVIDIA Matrix Multiplication Background and GPU Performance Background user guides.

Instruction to the reviewer: independently challenge the hardware assumptions, the math and the performance
conclusions; separate theoretical capability from demonstrated implementation; prioritise evidence; identify
overlooked alternatives; recommend the highest-value experiments before any specialised GCC-KNC backend work.
