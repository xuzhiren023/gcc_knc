# S16-280: native IMCI multiword integer arithmetic (CPA-R1/R2)

Inputs: S16-279 note and arms (`.work/_shared/S16-279/`), consultant memo round 3 items 1.1-1.5. Staging,
generators and outputs: `.work/_shared/S16-280/` (`mb/`, `h4/`, `b1/`, `b3/`, `probe/`, `prof/`, `static/`, `stage/`,
`b1-{MB,H4,B1}.out`).

**Result.** On H4 (threefry2x64), with all arms on the same boot and in the same batch, every output was EQUAL.
Native carry (`vpaddsetcd`/`vpadcd`), `vpmulhd` and the multiply-add rotate take H4 from 3.00 s (S16-279's best
arm) to **1.36 s (2.21x; 8.0x over base 10.91 s)**. Each step lands within 2% of an issue-count model at 2.03 ticks
per vector instruction (fitted; the pre-run model used 2.0, and the arms ran 1.2-1.5% above it). The kill rule
does not apply: (a) + (b) give 1.62 s, 1.85x. B1 (XXH32): the fused arm's 1.02x median does not count (rep 1
overlaps). Only H4 is measured; H7 (JLONG DCT and quantize) is modelled at about 1.27x on H7. Of the 13 gate
programs S16-273 did not profile (239.7 s), C1, C2 and C3 have card profiles (job A), B3 has a measured timing
split (LEAD-REQUEST-3: curve arithmetic 0.968 of B3, SHA-512 0.0135), and the other nine are estimates from
compiler output and source. None is a compiler client for the split layout: B3 (Ed25519) fits the instructions
only as a hand batch of 16 signatures (about 2.03x on B3, a source change), and C3's integer work is chained
uint64 division. Under the adopted gate (1.10x needs f >= 20.2% at 4x; 3 programs in 2 strata) **none of
IS1-IS5 passes**: every client is in stratum H. All five go to the backlog in the order below. Instruction
selection is missing V16SI high multiply (which also blocks vectorized division by a constant), carry-idiom
recognition, the multiply-add rotate, and V8DI multiply/rotate/shift/extension. What would
speed up compiled H4 (uint64 source) is IS4 plus the two-increment hits reduction, with IS1 for the widening
square.

## Machine facts from the manual (R27, 327364-001, printed pages)

| Instruction | What it does (own words) | Page |
|---|---|---|
| `vpaddsetcd zmm1{k1}, k2, S(zmm3/m)` | zmm1 += src per int32 lane; the lane's carry-out goes to bit n of k2; lanes off in k1 keep zmm1 and k2 | p.435 |
| `vpadcd zmm1{k1}, k2, S(zmm3/m)` | zmm1 += src + k2[n]; the carry-out replaces k2[n]; same write-mask rule | p.429 |
| `vpmulhd zmm1{k1}, zmm2, S(zmm3/m)` | high 32 bits of the signed 32x32 product | p.509 |
| `vpmulhud zmm1{k1}, zmm2, S(zmm3/m)` | high 32 bits of the unsigned 32x32 product | p.512 |
| `vpmulld zmm1{k1}, zmm2, S(zmm3/m)` | low 32 bits of the 32x32 product | p.515 |
| `vpmadd231d zmm1{k1}, zmm2, S(zmm3/m)` | zmm1 = zmm2 * src + zmm1, low 32 bits (destructive accumulator) | p.490 |

All take a `{1to16}` broadcast memory source, so constants cost no register. The carry pair is destructive in
zmm1; the mask carry never moves between lanes (knc-masks.md section 3). In AT&T syntax the operand order is
reversed: `vpaddsetcd %src, %k, %dst`, `vpmadd231d %src3, %src2, %dst`. Inline asm takes zmm and mask operands
through the KNC constraints `YJ` (zmm), `YK` (any mask) and `YL` (nonzero mask) (`imci.md:8-13`; used by
`tests/bench/membw/membw.c`; `probe/yj.c` builds a `vpaddsetcd`/`vpadcd` pair with `"+YJ"` and `"=YK"`). Only the
generic `"v"`/`"x"` give "impossible constraint", which I tried first; the arms here use file-scope or `.S` asm.

## Model (before the first timed run)

One thread issues a vector instruction at most every 2 ticks (`thread_issue_interval` 2, vector ops U pipe);
integer vector latency 4 (`int_vector_op_issue_and_latency` 4.02). With two independent groups interleaved
instruction by instruction, every dependent pair has one other instruction between, so the chain is hidden and
the loop is issue bound.

| H4 arm (32 counters per iteration, 2 groups interleaved) | add64 | rotate (r < 32) | high square | Vector instr. / 32 counters | Issue ticks / counter | Predicted s (80M counters, 1.33 ticks/ns) |
|---|---|---|---|---|---|---|
| S16-279 `tf` (GCC, 16 counters, measured 3.00 s) | 5 ops (`vpaddd`, `vpcmpud`, `vpblendmd`, `vpaddd`, `vpsubd`) | 6 | emulated (`s279_sqhi`) | 688 (344 vector + 4 scalar per 16) | 43.0 (+ stalls) | 3.00 measured |
| `a0` asm control: compare carry | 4 (`vpaddd`, `vpcmpud`, `vpaddd`, masked `vpaddd`) | 6 | emulated | 649 | 40.6 | 2.44 |
| `a` native carry | 2 (`vpaddsetcd`, `vpadcd`) | 6 | emulated, native carry | 529 | 33.1 | 1.99 |
| `b` = a + `vpmulhd` | 2 | 6 | `vpmulld` + `vpmulhd` | 425 | 26.6 | 1.60 |
| `c` = b + multiply-add rotate | 2 | 4 (`vpsrld` x2, `vpmadd231d` x2) | `vpmulld` + `vpmulhd` | 357 | 22.3 | 1.34 |

`a0` separates the asm/interleave effect from the carry instructions. The arms keep S16-279's round-1 folding only
(x1 = 0), GCC folded a little more (round 2 too).

| B1 arm (XXH32 bulk, S16-279 interface, with its prefetch) | Per 64-byte block | Chain per block | Model |
|---|---|---|---|
| S16-279 `xxhpf` (measured 1.40 s) | 1 load + `vpmulld` + 3 `valignd` + 4 x (`vpaddd`, `vpslld`, `vpsrld`, `vpord`, `vpmulld`) = 25 | 16 ops = 64 ticks (1.0 tick/byte) | 1.40 |
| `xxhmadd`: v += in*P2 by `vpmadd231d`, rotate = `vpsrld` + `vpmadd231d` | 1 + 3 + 4 x 4 = 20 | 16 ops (unchanged) | 1.40 (chain bound: no gain) |
| `xxhfuse`: carry a = v + in*P2; next a = w + a*K + (a >> 19)*P1, K = 2^13 P1 mod 2^32 | 1 + 1 + 3 + 1 + 3 x 3 + 3 = 18 | 9 ops = 36 ticks (0.56 tick/byte) | about 1.38 (about 84 MB hashed, region about 0.08 s -> 0.055 s) |

The fused form uses that rotl(a, 13) * P1 = a * (2^13 P1) + (a >> 19) * P1 mod 2^32 (the two rotate parts do not
overlap, so OR is ADD); checked on 20000 random cases in `b1/check_fuse.py`. B1's gain is predicted below the
noise (S16-279 B1 spread 0.04 s); the job measures whether `vpmadd231d` in the chain costs more than 4 ticks.

## Correctness checks before the card

- H4: `h4/gen_tf.py check` emulates every emitted instruction (AT&T order, mask and carry semantics as above)
  against a Python threefry2x64-20 and pi_capi's hit test on 10 x 32 counters, plus hit-test extremes
  (|x| = 2^31, int64 wrap). Two mutants (carry dropped, one shift count off) fail it; `h4/mutants.py`
  reruns them and exits 1 if either passes. The C wrapper
  (`h4/s280_tf.h`) with a scalar stand-in for the asm gives a byte-identical `pi.out` on the host (160M tries).
- B1: the build recipe reproduces S16-279's `B1-xxhpf.mic` byte for byte; the lz4 frame carries the XXH32
  content checksum, so `records.lz4` must equal base and `-d` verifies it.

## Step 1: measured machine facts (card batch 1, boot 36cc7bae, one thread, `b1-MB.out`)

TSC ticks, min of 7 runs; medians within 1%. Latency = a dependent chain; throughput = 7-8 independent copies.
The 2.13 throughput includes the loop overhead, 2 + 2/16 (one `decq`/`jnz` bundle per 16 units): the issue
interval itself is 2.0.

| Kernel | Latency | Throughput | Note |
|---|---|---|---|
| `vpaddd`, `vpmulld`, `vpmulhud`, `vpmulhd`, `vpslld`, `vpord`, `vmovdqa32` (reg) | 4.01 | 2.13 | multiplies cost the same as adds |
| `vpmadd231d` | 4.01 via the accumulator, 4.01 via a multiplicand | 2.13 | |
| `vpaddsetcd`, `vpadcd` | 4.01 (`vpadcd` via zmm or via the k carry alone) | 2.13 | the mask carry costs no more than a vector operand |
| `vpaddsetcd` -> k -> `vpadcd` -> zmm -> ... | 8.03 per pair | | 4 ticks per hop |
| `vpcmpud` -> k -> masked `vpaddd` | 8.03 per pair | | same as the carry path |
| add64, native (2 ops) | | 5.45 per add64 | `vpadcd` reads k right after `vpaddsetcd` in each copy, so the pair stalls; interleaved (H4), 2 x 2.03 |
| add64, compare + masked add (4 ops) | | 9.61 | |
| add64, GCC's form (5 ops: `vpaddd`, `vpcmpud`, `vpblendmd`, `vpaddd`, `vpsubd`) | | 14.51 | |
| mix round x0 += x1; x1 ^= x0 (64-bit, chained) | native 9.11, compare 13.12, GCC 18.17 | | |
| rotl32 by 13 | shift 9.05, multiply-add 8.05 | shift 6.15, multiply-add 6.56 | the multiply-add copy has 2 dependent rotates per unit, which limits its throughput; H4 (c) is the clean measure |

Moves forced by destructive destinations cost a full issue slot (a 2.13-tick `vmovdqa32`). In the H4 arms the only
moves are the 2 counter copies per group, because the generator renames instead of copying. GCC's V8DI add (S4-04)
needs one `{cdab}` move per add (probe below).

## Step 2: H4 against 3.00 s (same batch, `b1-H4.out`, 3 reps each, `pi.out` EQUAL in every rep)

| Arm | s (reps) | x vs tf | Vector instr. / 32 counters | Ticks / instr. | Model s |
|---|---|---|---|---|---|
| base | 10.91, 10.90, 10.91 | | | | |
| tf (S16-279, GCC vector extensions) | 3.00, 3.00, 2.99 | 1.00 | 688 | 2.32 | |
| a0 (asm, compare carry) | 2.46, 2.48, 2.47 | 1.21 | 649 | 2.02 | 2.44 |
| a (native carry) | 2.02, 2.02, 2.01 | 1.49 | 529 | 2.03 | 1.99 |
| b (a + `vpmulhd`) | 1.62, 1.62, 1.62 | 1.85 | 425 | 2.03 | 1.60 |
| c (b + multiply-add rotate) | 1.36, 1.36, 1.37 | **2.21** | 357 | 2.03 | 1.34 |

Ticks per instruction = s x 1.33e9 / (2.5M iterations x vector instructions); tf runs 5M iterations of half the
size. None of the spreads overlap. The pre-run model assumed 2.0 ticks per instruction; the arms ran 1.2-1.5%
slower. 2.03 is fitted from the measurements, so the predictions below use it.

**Gain by step.** All the asm arms are issue bound at 2.03 ticks per instruction, so each step's gain is the
number of instructions it removes.
- tf -> a0, 0.53 s:
  - 0.15 s (1.06x) from 39 fewer instructions: 56 add64 per 32 counters at 4 ops instead of 5, less GCC's extra
    round-2 folding. At 2.03 ticks, tf's 688 instructions would take 2.62 s.
  - 0.38 s (1.14x) from stalls removed: GCC's single group runs at 2.32 ticks per instruction against 2.03 with
    two groups interleaved.
- a0 -> a, native carry, 0.45 s (1.22x): 120 fewer instructions, from 56 add64 at 4 -> 2 ops and 8 square
  carries at 4 -> 3. Predicted 0.46 s.
- a -> b, `vpmulhd`, 0.40 s (1.25x): 104 fewer, from 8 high squares at 14 ops -> 1. Predicted 0.40 s.
- b -> c, multiply-add rotate, 0.26 s (1.19x): 68 fewer, from 34 rotates at 6 -> 4 ops. Predicted 0.26 s.
- Carry and high multiply together, on the same schedule (a0 -> b): 1.52x.

## Step 3: B1 XXH32 against 1.40 s (same batch, `b1-B1.out`, 5 reps, outputs EQUAL in every rep)

| Arm | s (5 reps) | x vs xxhpf |
|---|---|---|
| base | 1.68, 1.67, 1.67, 1.67, 1.67 | |
| xxhpf (S16-279) | 1.41, 1.40, 1.40, 1.41, 1.40 | 1.00 |
| xxhmadd | 1.40, 1.39, 1.39, 1.39, 1.40 | 1.007, spread overlaps xxhpf: does not count |
| xxhfuse | 1.41, 1.37, 1.37, 1.38, 1.37 | 1.022 (median), rep 1 overlaps xxhpf: does not count |

B1 gives no measured gain under the noise rule. xxhfuse's median of 1.37 matches the 1.38 model. The loop is
chain bound, so one `vpmadd231d` in the chain costs
the same 4 ticks as `vpaddd`; cutting the chain from 16 to 9 ops per block is what helps. The gain is a small
part of B1's 1.68 s; most of B1 is LZ4 match finding. XXH32 is 4 lanes per stream, and the content checksum is
one chained stream, so no batching is available. B1 stops here.

## Step 4: coverage census

Two sources:
- **The 48 S16-273 workloads** (T1 sum 637.4 s): `.work/_shared/S16-273/symbols.tsv` and `hot-loops.tsv`, every
  symbol over 1% searched for hashes, RNGs, CRCs and integer transforms. They contain no XXH64/XXH3, SipHash,
  wyhash, Philox or SHA-512.
- **The 13 runnable gate pairs S16-273 does not cover** (`devcorpus-build-report.md`, consolidated gate; 239.7 s
  serial time, S16-214/S16-215 round 2): H6, H11, N9, S9, H10, C2, C7, C4, B3, C3, C1, S5, S8. Neither S16-149
  nor S16-214/S16-215 has a symbol profile for them. Job A (LEAD-REQUEST-2, 100 Hz sampler, `prof/A.out`,
  `python prof/prof.py prof/A.out`) profiled C1, C2 and C3. C1's profile workload differs from the gate run: 219
  processes of about 0.86 s (187.5 s) against one 12.17 s gate run. B3 and C4 did not finish, and it was not the
  sampler: `run-prof.sh`'s repeat counts (from S16-212) far exceeded the cap, 278 x 13.64 s and 221 x 14.78 s,
  and `card_run` does not own the driver loop, so after each kill the loop started the next run (evidence in
  S16-286). Job B did not run, and preloading the sampler stays banned until S16-286 closes. B3 was then measured
  without any preload (LEAD-REQUEST-3, below). The other nine rows are **estimates**: the static instruction mix
  of each gate binary (`static/mix.py`; outputs `static/<ID>.txt`; objdump of the staged serial binary:
  64x64 -> 128 `mul`, `adc`/`sbb`, rotates, `shld`/`shrd`, vector integer multiplies, FP, and the functions
  holding them), plus the source. They carry no time fraction; f is pending where nothing measured it.

| Program (stratum) | Hot work (s, f of T1) | Independent? | Mechanism fit | Effect |
|---|---|---|---|---|
| H4 (H) | threefry2x64 counter loop, `main` 10.88 s, f 1.00 | yes: iterations independent | add64, rotate64, xor, signed 32x32 -> 64 squares, two conditional increments per counter | **measured** 10.91 -> 1.36 s, 8.0x (hand); 9.55 s saved |
| H7 (H) | `jpeg_fdct_islow` 0.84 + `jpeg_idct_islow` 0.81 = 1.65 s (f 0.41); quantize in `forward_DCT`, 113 of its 155 samples = 0.35 s (f 0.09; sample count from the lead review) | DCT within a call: 8 columns, then 8 rows. Quantize: 64 independent coefficients per block. Across calls: blocks are independent, but each goes through an indirect call (`do_dct`, `inverse_DCT`), and fdct reuses one workspace | DCT: JLONG (64-bit) products of int x constant, i.e. sign-extending 32x32 -> 64 (`vpmulld` + `vpmulhd`), plus add64; idct has a DC-only shortcut branch. Quantize: unsigned 32x32 high product (`vpmulhud`, IS1) | **modelled**: DCT in 8 V8DI lanes, about 400 vector instructions against about 1100 scalar per block, r about 3; quantize r about 8. Saving 0.6 x (0.41 x 2/3 + 0.09 x 7/8) = 0.21, so S = **1.27x on H7**, 1.0 s |
| B2 (B) | `blake3_compress_in_place_portable` 8.14 s, f 0.96 | chunks are independent, but this build has `MAX_SIMD_DEGREE` 1: `blake3_compress_subtree_wide` recurses down to one chunk, and the loop in `blake3_hash_many_portable` sees `num_inputs` = 1. No calling loop holds independent calls; batching needs the source's degree | 32-bit add/xor/rotate in 4 lanes; within the call the rotates are on the chain | multiply-add rotate: 1 tick of 9 saved per rotate on the chain, about 8 of 148 ticks per round, so the 4-lane form gains about 5%; x 0.6 gives **about 1.03x on B2** (modelled). Below the gate |
| B1 (B) | `LZ4_XXH32_update` 0.39 s, f 0.22 | one chained stream (4 lanes) | multiply-add | 1.02x median for xxhfuse, **not counted** (rep 1 overlaps xxhpf) |
| H3 (H) | SFMT `gen_rand_array` + `sfmt_gen_rand_all` 1.35 s, f 0.74 | no: each 128-bit word depends on the previous two | 128-bit shifts and xor, no multiply/add/rotate | out of scope (multiword shift, 4 lanes at most) |
| B7 (B) | `crc32c::Extend` 0.32 s, f 0.02 | chained | table lookups | out of scope |
| N2, N7 (N) | `stbi_zlib_compress` 11.7 / 7.8 / 3.8 s | the 3-byte hash per position is independent, but table updates are ordered | 32-bit add/shift/xor: no new instruction needed | S16-282's form (independent preparation), not this mechanism |
| B1 (B) | LZ4 position hash `* 2654435761` | inside the data-dependent match loop | 32-bit multiply | P2/S16-282, not this mechanism |

**The 13 gate programs** (s = round-2 serial time; "profile" = job A samples, "static" = estimate from the
binary's instruction mix and the source):

| Program (stratum), s | Hot work | Independent? | Mechanism fit | Effect |
|---|---|---|---|---|
| B3 (B) libsodium, 13.68 | 8193 records, each `crypto_sign_detached` + `crypto_sign_verify_detached` (17-byte messages). Static (`static/B3.txt`): `fe25519_mul` (400 insns) and `fe25519_sq` (366) are 64x64 -> 128 `mul` with `adc` chains (fe_51 with `__int128`); `SHA512_Transform` (993, 160 rotates); `sc25519_*` int64 multiplies. **Measured** (timing split below): curve arithmetic (base-point multiply, double scalar multiply, decompression, two inversions) **f 0.968**; SHA-512 (4 blocks per record) 0.0135; scalar reduce and muladd about 0.004 | records are independent, but only across library calls in the driver's `fgets` / sign / verify / `puts` loop. Within a signature everything is chained (point ladder, inversion chain). Inside `fe25519_mul` the 5 output limbs are independent, but each is a sum of 64x64 -> 128 products | the instructions fit (IS1 high multiply, IS2 carry, split layout), but only in a **hand 16-signature batch** with 32-bit limbs (radix 2^25.5): about 100 products x (`vpmulld`, `vpmulhd`, `vpaddsetcd`, `vpadcd`) + about 70 carry ops = about 470 vector instructions per 16 field multiplies, about 60 ticks each against 585 measured (r 9.8); the square has about 55 products, about 37 ticks against 419 (r 11.3). Field adds, table selects and carries gain less, so r = 8 for the curve as a whole. It needs the driver to batch 16 records and a batched library, i.e. a source change. No compiler path: SLP over the 5 limbs of one call needs a 64x64 -> 128 vector multiply (4 products and carries per lane) in 5 of 16 lanes. SHA-512 at 1.35% rules out any rotate (IS3) or IS4 client in B3 | hand batch S = 1/(1 - 0.6 x 0.968 x 7/8) = **about 2.03x on B3** (6.9 s; 2.09x at r 9.8), modelled; compiler (IS1-IS5): about 1.0x |
| C3 (C) pbrt3, 12.69 | profile: FP ray work (`Sphere::Intersect` 0.235, `IntersectP`, `Quadratic`, camera, film). Integer: `ScrambledRadicalInverseSpecialized<5/7/11>` + `RadicalInverseSpecialized<3>` 0.108 (1.37 s), uint64 divide by small primes in a digit loop; `ComputeRadicalInversePermutations` 0.036 (serial PCG32 + shuffle) | the digit loop is chained (each step divides the previous quotient); dimensions are independent only far up, in the sampler's calls per pixel sample | uint64 / constant is a 64-bit high multiply (V8DI), not IS1's V16SI one, and the chain leaves nothing to vectorize. PCG32 jump-ahead is S16-282's form | 0 by this mechanism |
| C2 (C) spectra, 17.76 | profile: Eigen `gebp_kernel` 0.396 + `gemm_pack_lhs` 0.331 + `product_selfadjoint_matrix` 0.070 (FP64 GEMM), `main` 0.127 | | FP64 | 0 |
| C1 (C) ceres, 12.17 | profile: residual evaluation and autodiff (`ResidualBlock::Evaluate` 0.153, `ProgramEvaluator` 0.147), libm 0.104, validity checks | | FP64 and bookkeeping | 0 |
| H6 (H) dav1d, 35.27 | static: no 64x64 -> 128 `mul`; `imul` and `adc`/`sbb` (flag materialization) spread over `decode_coefs`, `decode_b`; 28 vector integer multiplies. A checksum routine exists, but the gate writes Y4M, not the checksum muxer | entropy decoding is serial per tile; transforms are int16/int32 | 32-bit transforms, no multiword | 0 (static); f pending |
| H11 (H) box2d, 28.82 | static: 46k FP of 163k instructions; solver functions (`b2ApplyRestitution_WideW4`, `b2Solve`) are FP | | FP32 | 0 (static) |
| N9 (N) seq-align, 26.88 | static: integer DP; the only 64x64 -> 128 `mul` are in zlib's `adler32_z` and `strbuf_append_ulong` | anti-diagonals independent | 32-bit add/max; no multiword | 0 (static); f pending |
| S9 (S) minimap2, 24.20 | static: no hot 64x64 multiply; source: `hash64` (64-bit shift/add/xor) per k-mer in `mm_sketch`; KSW extension in SIMDe | k-mer hashes are independent, but the rolling k-mer and the minimizer window are ordered | the hash needs V8DI shifts/add/xor (IS4) after an S16-282-style split | at most IS4 on `mm_sketch`; f pending (no profile) |
| H10 (H) llama-cpp, 20.77 | static: 39k FP of 1.19M instructions; ggml dot products | | FP and quantized dot products; no 64-bit integer arithmetic | 0 (static); f pending |
| C7 (C) quantlib, 14.96 | static: 75k FP of 622k instructions; no hot 64x64 multiply | | FP64 | 0 (static) |
| C4 (C) nwgraph, 14.78 | static: no integer multiply in hot candidates; TBB/pstl merges and traversal | | graph traversal and sorting | 0 (static) |
| S5 (S) ecrad, 9.40 | static: 155k FP of 909k instructions in the SPARTACUS / Tripleclouds solvers | | FP64 | 0 (static) |
| S8 (S) richdem, 8.36 | static: `PriorityFlood_Zhou2016` (heap and queue) | priority order | integer compare/queue | 0 (static) |

**B3 timing split** (LEAD-REQUEST-3, `b3-split.out`; no preload; `b3/b3var.c`, gate compiler and `libsodium.a`;
ticks per call, median of 5 rounds, spreads under 1.2%; written predictions in the request). The gate binary ran
in 13.64 s and the split driver's copy of the gate driver in 13.65 s, with EQUAL output.

| Piece | Ticks | Predicted | Piece | Ticks | Predicted |
|---|---|---|---|---|---|
| sign | 521k | 620k (450-800k) | fe_mul | 585 | 500 (380-650) |
| verify | 1697k | 1.57M (1.2-1.9M) | fe_sq | 419 | 440 (330-570) |
| smb (base-point multiply) | 377k | 420k (300-600k) | fe_inv | 108k | 117k (90-150k) |
| dsm (double scalar multiply) | 1440k | 1.28M (1.0-1.6M) | SHA-512, one block | 7.5k | 8k (5-15k) |
| dec (decompression) | 115k | 125k (90-160k) | sc_red / sc_madd | 2.1k / 4.1k | 2k / 3k (1-5k / 1.5-6k) |

All 13 land in their ranges. Sign + verify = 2.218M ticks against the gate's 2.215M per record (13.64 s x
1.33e9 / 8192). Sign's pieces (smb + inv + 3 SHA + 2 reduce + muladd = 516k) are 1.0% under it; verify's (dsm +
dec + inv + SHA + reduce = 1672k) are 1.5% under it. Curve share (smb + dsm + dec + 2 inv) / (sign + verify) =
2147k / 2218k = 0.968; SHA-512 = 4 x 7.5k / 2218k = 0.0135.

**Coverage verdict.** Only H4 is measured. H7 is modelled, in the same stratum. No gate program outside H4 is a
compiler client for the split layout (IS5): B3, the one other program whose hot work is multiword arithmetic,
needs a hand batch across library calls (a source change, about 2.03x on B3), and C3's integer work is a chained
uint64 division. S9's `mm_sketch` (`hash64`) is the only possible third program and second stratum for IS4,
after an S16-282 split; its f is unmeasured and probably small.

**Adopted gate** (consultant memo, `s17b-cpa-consultant-memo.md` line 61: S = 1/(1 - d f (1-1/r)), d = 0.6 on
modelled savings; 1.10x needs f >= 20.2% at r = 4; a mechanism needs 3 programs in 2 strata):

| # | Programs at or above 1.10x | Below the gate or not a compiler path | Strata | Gate |
|---|---|---|---|---|
| IS4 | H4 (about 3.3x in V8DI layout, modelled from S16-279 R1'), H7 (about 1.27x, modelled) | S9 `mm_sketch` possible third, f unmeasured | H | **fail** (2 programs, 1 stratum) |
| IS1 | H4 (with IS4, widening square) | H7 quantize alone about 1.05x (f 0.09, r about 8); C3's division is uint64, not V16SI; B3 hand batch only | H | **fail** |
| IS3 | H4 (c) step 1.19x (hand) | B2 about 1.03x (modelled); B3 SHA-512 1.35% | H | **fail** |
| IS2 | H4 (a) step 1.22x (hand) | B3 hand batch only; no split-word source elsewhere | H | **fail** |
| IS5 | H4 (8.0x hand ceiling) | B3 hand batch only | H | **fail** |

So IS1-IS5 all go to the backlog, in the order below.

## Step 5: compiler probes (S16-253 knc prefix, `-O2 -mphinix -fno-tree-parallelize-loops`, `probe/p.c`, `probe/q.c`)

| Idiom (loop over arrays) | GCC-KNC today | Missing |
|---|---|---|
| split-word carry `l = al + bl; h = ah + bh + (l < bl)` | vectorized, V16SI, 5 ops: `vpaddd`, `vpcmpud $6`, `vpblendmd`, `vpaddd`, `vpsubd` | recognizing the idiom as carry-out / carry-in: `vpaddsetcd` + `vpadcd` (2 ops; measured throughput 5.45 against 14.51 ticks per add64) |
| `uint64 r = a + b` (V8DI) | vectorized (S4-04, `knc_<insn>_carry_outv16si` / `_carry_inv16si`, `imci.md:1883-1937`): `vmovdqa32 {cdab}`, `vpaddsetcd` with a `{cdab}` source, `vpaddd`, `vpadcd{kodd}`: 4 ops per 8 | fine for V8DI; the split layout needs 2 per 16 |
| `(u64)a*b >> 32`, `(i64)a*b >> 32` (V16SI) | **not vectorized**: "SLP build failed", V16SI analysis failed | `umulv16si3_highpart` / `smulv16si3_highpart` -> `vpmulhud` / `vpmulhd` |
| `a / 7u`, `a / 10`, `a % 1000u` (V16SI) | **not vectorized** ("unsupported SLP instances"); scalar multiply-shift sequence | the same highpart optabs: the vectorizer's divide-by-constant pattern needs them |
| `(i64)a * b` widening, `u64 a * b`, `x*x + y*y < 2^62` on int64, rotl64 | not vectorized ("unsupported SLP instances"; S16-279: no V8DI rotate) | V8DI multiply (truncated: `vpmulld`, `vpmulhud`, 2 `vpmadd231d`, plus swizzles), widening V16SI -> V8DI multiply, V8DI rotate and shifts by constant, V16SI <-> V8DI sign extension and truncation, V8DI compare |
| rotl32 `(x << 13) \| (x >> 19)` | vectorized, 3 ops (`vpslld`, `vpsrld`, `vpord`) | constant rotate as `vpsrld` + `vpmadd231d` by 2^r (2 ops, latency 8 against 9) |
| `r += a * C` | already `vpmadd231d` with a broadcast constant | none |
| inline asm with zmm / mask operands | works with `YJ` / `YK` / `YL` (`probe/yj.c`); `"v"` and `"x"` give "impossible constraint" | documentation only: the KNC constraints are marked `@internal` |

**What speeds up compiled H4.** H4's source is uint64 code: threefry2x64 on a counter, then per counter two
`x*x + y*y < 2^62` tests on sign-extended 32-bit halves, each adding to `hits`. None of IS1-IS3 alone vectorizes
it. The loop vectorizes only with all of the following:
- V8DI rotate, shifts, sign extension/truncation and compare (IS4);
- the widening square (IS1's `vpmulhd`, or a V8DI multiply);
- the two-increment conditional-count reduction (`hits++` twice per iteration).

S16-279's R1' prices that V8DI form at about 3.3x on H4. The split layout (IS5) is the 8.0x ceiling measured here.

**Instruction-selection tickets implied (sizes are GCC lines plus tests):**

| # | Ticket | Size | Evidence | Programs |
|---|---|---|---|---|
| IS4 | **delivers compiled H4**: V8DI rotate and shifts by constant, V16SI <-> V8DI sign extension and truncation, V8DI compare enabled, V8DI multiply (truncated and widening), plus the two-increment conditional-count reduction (`hits++` twice per iteration) | about 300-450 + tests; deep | H4 in V8DI layout about 3.3x (S16-279 R1', modelled); H7 about 1.27x (modelled) | H4, H7 |
| IS1 | V16SI high multiply: `smul`/`umulv16si3_highpart` -> `vpmulhd`/`vpmulhud` | about 40 + 2-3 tests; light | H4 (b): 1.25x step (hand); H7 quantize; unblocks vector divide/modulo by constants | H7 quantize, H4 (widening square with IS4), any loop with `/ c`, `% c` or a high product; breadth needs a census of hot loops with constant division |
| IS3 | constant V16SI rotate as `vpsrld` + `vpmadd231d` | about 30-50; light | MB: rotate latency 8.05 against 9.05, 2 issue slots against 3; H4 (c): 1.19x step (hand); B1 does not count | rotate-heavy hashes (B2 4-lane chain about 1.03x, modelled) |
| IS2 | carry idiom -> `vpaddsetcd` + `vpadcd`. S4-04's `knc_<insn>_carry_out/in` insns exist (`imci.md:1883-1937`). New work: an unswizzled V16SI carry-out form and idiom recognition. The 5-insn compare/blend/subtract form is past combine's 4-insn limit, so this is likely a vectorizer pattern | about 80-150; standard | H4 (a): 1.22x step (hand); add64 2 ops against 5 (MB) | split-word source (none in the corpus outside H4's hand form); IS5 |
| IS5 | split-layout 64-bit vectorization (S16-279 R1) on top of IS1-IS3, including the hits reduction | about 500-700; deep | H4 hand ceiling 8.0x over base | H4 only (census: B3 needs a hand batch across calls, not a compiler path); **backlog** |
| (doc) | document `YJ`/`YK`/`YL` for user inline asm, or alias them from `v`/`k` under KNC | doc, or about 10 | `probe/yj.c` | users' hand kernels |

Backlog order (none passes the gate): IS4 for H4 and H7, which needs IS1 too; IS4 is re-gated if S9 `mm_sketch`
is measured above 1.10x after an S16-282 split. IS1 also stands alone for its breadth. Then IS3, then IS2, then
IS5 (no client besides H4). A batched Ed25519 for B3 is library work, outside the compiler.

## Housekeeping

In round 1, `.work/_shared/S16-279/b1/s279_xxh.inc` was overwritten by mistake with S16-279's pf variant. It is
restored to the state S16-279 left: `mkasm.py` without `pf`, the version written last at 21:09:07. Patched into
`xxhash.c.orig`, it equals S16-279's `src/lib/xxhash.c`, and rebuilt with the same recipe it gives
`stage/B1-xxh.mic` byte for byte.
