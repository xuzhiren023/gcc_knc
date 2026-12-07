# S16-127 design for unguarded x86 intrinsics

KNC installs verified SIMDe v0.8.2 headers and notices in GCC’s private include tree. C99 and C++ use scalar mode. C89 retains the S16-120 helpers. Remove `SIMDE_NO_VECTOR` when S20B story 1 supports typed 128-bit operations and by-value calls and the family goldens pass on the card. Revec needs those lane types. The x86 SIMD feature macros stay undefined pending ADR-0025 approval. [Building GCC-KNC](../BUILDING.md#11-the-two-repositories)

The card comparator uses native x64 bytes from GCC with `-O2 -mavx2 -mfma -fno-fast-math -ffp-contract=off`. It checks rounding conversions in the active direction, explicit NEAREST ties to even, and invalid conversions and FMA NaN sign under fast math. Explicit FMA rounds once per active lane and yields −2⁻⁴⁶ in the cancellation case. Ordinary multiply/add follows ADR-0025. The comparator prints both add-pd values for the x87 deviation permitted by ADR-0003 point 6. MXCSR reads report IMCI flags and FTZ/DAZ. Scalar x87 has separate status and can retain denormals. The FTZ setter diagnoses writes. The DAZ constants and getter are available. The unsupported setter is omitted so callers can guard it with `#ifdef`. Integer reciprocal estimates preserve flags, handle special values and meet a relative error bound of 1.5 × 2⁻¹² for normal results (SDM vol. 2B §4.3 pp. 4-536, 538, 591, 593).

With the installed 16.2.0-5 driver and candidate headers, H11 Box2D linked using S16-126's SIMD-disabled CMake configuration plus -DCMAKE_C_STANDARD_LIBRARIES=-lpthread. Its x64 platform code reads the flush mode with _mm_getcsr. S9 minimap2 linked with make sse2only=1, S16-126's target zlib and ordinary GCC intrinsic headers. Its build copy selected KSW sources under __KNC__ and removed the explicit -msse2 flag. Neither program needed a feature macro.

S16-134 covers missing SSE4.2 string queries, S16-135 covers AVX register-clearing and reduction interfaces, and S16-137 owns the JPEG row timing and extended golden coverage.

S16-142 removes the libm calls from setting the rounding direction, rounding to nearest even and converting to int32. The family test still links with `-lm` for `fmaf` (one rounding for an explicit fused operation) and its own calls to `feclearexcept` and `fetestexcept`.

## S16-137 native KNC results

Both N7 `stb_image` JPEG kernels produced byte-identical output through the SIMD tier and the library's portable C. The SIMD tier took 11.2× as long for `resample_hv_2` and 4.0× as long for `YCbCr_to_RGB` on KNC.

The single-threaded driver warmed each arm once, then timed 512 calls on the same 1,024-element inputs with `CLOCK_MONOTONIC` during an exclusive card run. Both arms used GCC-KNC 16.2.0-5 with the SIMD-tier headers from `b0bf610c58f` and `-O2 -march=knc -fno-fast-math -ffp-contract=off`. The portable build defined `STBI_NO_SIMD`. The driver compared all 2,048 resampling bytes and 4,096 color conversion bytes after timing. The table records one timed sample per arm.

| JPEG kernel | Portable C (ms) | SIMD tier (ms) | SIMD tier / portable | Bytes equal |
| --- | ---: | ---: | ---: | --- |
| `resample_hv_2` | 10.681 | 119.698 | 11.2× | Yes |
| `YCbCr_to_RGB` | 41.403 | 163.948 | 4.0× | Yes |

The golden comparator also passed with 57 native x64 rows, including the 11 new saturation, packing, lane order and FMA rows. The reciprocal and reciprocal square root checks passed at 2, 16 and −7. The comparator reported the existing x87 `add_pd` last-bit deviation under ADR-0003 point 6. Both card jobs exited 0. Captured stdout is in `.work/_shared/S16-137/stb.stdout` and `.work/_shared/S16-137/golden.stdout`.

### Model

The pre-run model used one context and L1-resident data. The time conversion uses the production 7120P nominal clock of 1.238 GHz (verified, R15 Table I p. 1619). The issue floor uses the documented minimum interval of two cycles per bundle on one context (verified architectural description, R01 pp. 19, 23–24, stepping unspecified). The measured clock and each kernel's share of full JPEG decoding are unknown. [Machine parameters](knc-machine.yaml)

| Arm | Issue floor (ms) | Predicted (ms) | Issue floor / measured | Predicted / measured | Core issue / measured | L1 port / measured |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Portable resample | 6.776 | 10.166 | 63.4% | 95.2% | 31.7% | 15.9% |
| Portable color conversion | 25.863 | 38.156 | 62.5% | 92.2% | 31.2% | 7.2% |
| SIMD tier resample | ≥15.021 | Unavailable | ≥12.5% | Unavailable | Unknown | Unknown |
| SIMD tier color conversion | ≥48.913 | Unavailable | ≥29.8% | Unavailable | Unknown | Unknown |

The portable knc-twin 0.4.0 runs on `card-7120-measured` returned `ok`. The issue floor was the largest term for both kernels. The predictions are unvalidated estimates from assembly with a fixed L1 data level, hot instruction cache and inferred scalar extension timing. Instruction encoding and alignment effects were omitted. The adapter rejected `shldq` in the compatibility function. Those floors use only mandatory instructions from the main-loop prefixes, with ideal pairing. Both exceeded the corresponding portable predictions, and the card confirmed the predicted direction. The ratios compare modeled terms to measured time. The compatibility timings quantify the cost of using the tier for these two kernels.

## Draft upstream issue for owner approval

**SIMDe v0.8.2 scalar SSE/SSE2 comparisons and conversions differ from native x64.** We compared the v0.8.2 scalar paths (`SIMDE_NO_NATIVE`, `SIMDE_NO_VECTOR`) with GCC x64 intrinsics using runtime inputs. Both ran in round-to-nearest-even mode. The scalar build used the GCC-KNC rounding hooks from S16-127. The inputs and native output bytes are in `tests/t1/knc-simde-families.c` and `tools/s16_127_x64.rows`.

- With a quiet NaN in A's low lane and 1 in B's low lane, `cmpnlt`, `cmpnle`, `cmpngt` and `cmpnge` return zero in that lane for all four suffixes (`ps`, `ss`, `pd`, `sd`). Native x64 returns all ones.
- For 2147483647.0, `cvtsd_si32`, `cvttsd_si32`, `cvtpd_epi32` and `cvttpd_epi32` return −2147483648 in the converted lane. Native x64 returns 2147483647. The scalar range check uses a strict comparison with 2147483647.0.
- With float lanes 40000, −40000, 4294967296 and 2.5, the native `cvtps_pi16` result is `ff7f008000800200` in memory and `cvtps_pi8` is `7f80800200000000`. The scalar word path narrows without saturation. The scalar byte path clamps 4294967296 to 127 and writes only four bytes. Native x64 produces −128 in that lane and zeros in the high four bytes.
