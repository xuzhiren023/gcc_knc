# Matrix/tensor optimization layer for GCC-KNC: owner proposal (2026-11-19)

Filed by the lead on 2026-11-19 at the owner's request. The owner sent this to the PhiWeather session by mistake,
and PhiWeather relayed it unchanged. The independent review is in
[matrix-layer-review.md](matrix-layer-review.md). Follow-up is the owner's decision.

## 1. Goal

Extend GCC-KNC so that existing IMCI instructions combine into higher-level operations that behave like modern
hardware features. The main example is native matrix computation, similar in function to the matrix operations that
GPUs expose.

- New compiler-level operations: matrix multiplication, matrix multiply-accumulate, and possibly others that the KNC
  ISA has no single instruction for.
- Built from existing KNC instructions only. No change to processor, firmware or microcode.
- GCC recognises these calculations in ordinary C, C++ and Fortran, so developers need no assembly or intrinsics.
- Uses IMCI vector instructions, FMA, broadcast, swizzle, memory conversion, register reuse and instruction scheduling.
- Aims for matrix workloads near KNC's arithmetic and memory limits.
- Later: matrix and tensor programming for scientific computing, LLM inference and other workloads.

## 2. Research findings (owner's table)

| Question | Finding |
| --- | --- |
| New physical KNC opcode | No supported method |
| Compiler-level matrix instruction | Yes: it can represent a whole matrix operation internally |
| Existing IMCI can implement it | Yes: vector FMA, broadcasts, loads, register tiling |
| Runs natively on KNC | Yes: as normal K1OM instructions or calls to native kernels |
| Automatic recognition | Partial: structured operations straightforward, arbitrary loops may not be recognisable |
| GPU matrix behaviour | Yes for supported types and semantics, but not Tensor Core throughput |
| Bandwidth the only bottleneck | No: arithmetic, issue, latency, cache and register pressure remain |

Evidence cited: Intel KNC DGEMM research, LLVM matrix intrinsics, LIBXSMM's historical KNC support, and GCC
internals (patterns, combine passes, loop optimisations).

References:
- https://webee.technion.ac.il/~ran/web%20048874/LinpackXeonPhi2013.pdf
- https://llvm.org/docs/LangRef.html
- https://gcc.gnu.org/onlinedocs/gccint/Patterns.html
- https://libxsmm.readthedocs.io/libxsmm_samples/

## 3. Proposed design

C/C++/Fortran (loops, BLAS, MATMUL) -> new matrix operation layer (recognise operations, dimensions, types,
dependencies) -> optimisation and lowering (tiling, register reuse, packing, FMA selection, scheduling) -> existing
K1OM/IMCI instructions -> native KNC execution.

Key decision: keep the matrix structure inside GCC until the high-level optimisation is done.

## 4. Expected limits (7120P nominal)

- Theoretical peaks: FP32 2.42 TFLOPS, FP64 1.21 TFLOPS, 352 GB/s advertised bandwidth, 61 cores.
- Large FP32 GEMM could become compute-bound.
- Single-token LLM GEMV would stay bandwidth-bound.
- INT8/INT4 need unpacking.
- Small or irregular operations are limited by scheduling and overhead.

The target is utilisation, not pretend Tensor Cores.

## 5. Direction

A first-class matrix/tensor layer, starting with FP32/FP64 multiply-accumulate. Stages: semantics, native IMCI
kernels, connection to GCC IR, automatic recognition, then quantized and tensor operations. The compiler layer and a
kernel library are complementary.
