# S16-279: eliminate scalar byte and integer work with IMCI (consultant round 2, P1-P4)

Status: FINAL, round claude5 (lead review fixes, note only). Two card batches (boot 36cc7bae, Turbo). Every timed arm in batch 2
and the B1 and H4 arms in batch 1 matched base exactly; batch-1 B8 was invalid (hd offset bug, fixed, retimed).
Measured: H4 3.63x, B8 1.246x, B1 1.193x (P3, P4, P3); B2 1.044x and B7 0.986x missed. P1 and P2 fail the
coverage gate. Staging: `.work/_shared/S16-279/` (`b1-*.out`, `b2-*.out`).

## Method

- Inputs only: S16-273 census (`census.tsv`, `symbols.tsv`: function seconds of the profiled binary), S16-149
  `regions.tsv` (functions past the top 12), S16-276, S16-278 ledger. Profile seconds sum to T1, so f = function
  seconds / T1 throughout (serial at 60 cores is not within 2% of T1 for B7, 14.68 vs 17.79, nor for H5, N2-cpp, N2-fortran, N7, B1). Per-PC samples: S16-276 `fnpc.py` and the
  card libc (`toolchain/sysroot/lib64/libc.so.6`, glibc 2.21 generic C string functions) for libc functions.
- Gate (ticket): f = eligible share; bound at 2x and 4x regional, 1/(1-f/2) and 1/(1-3f/4). Kill a mechanism
  when fewer than 3 programs from at least 2 strata reach 1.10x at 4x (f >= 12.1%). S16-273 L2 sites counted as P4.
- Models: machine file (`knc-machine.yaml`): one-thread issue every 2 cycles (vector ops U pipe only), integer
  vector latency 4.02 ticks (`int_vector_op_issue_and_latency`), swizzle/permute 6. Scalar `imul` 9.08 ticks
  dependent (S16-273 M1c). Price by instruction count first, claim latency only above the issue interval
  (S16-276 lesson). Discount for modelled instruction-count rewrites: 0.82 of the saved time (S16-278).

## Step 1: coverage (the gate)

Every function over 1% of its program in strata B, C, G, H and N's byte loops, classified. f in % of T1.

| Mech | Program (str) | Function (s) | Evidence: loop, element, exits, state | f % | 2x | 4x |
|---|---|---|---|---|---|---|
| P1 | N7 (N) | `flip_block<uchar>` 9.31, `stbiw__encode_png_line` 2.10, `stbi_write_png_to_mem` 1.17 | byte transpose (strided `movzbl`, no exit); PNG filters `z[i]-z[i-n]`, avg, paeth on `unsigned char`, no exit; filter estimate `sum abs((signed char)b)` | 63.1 | 1.46 | 1.90 |
| P1 | N2-cpp (N) | `encode_png_line` 2.90, `write_png_to_mem` 2.44 | same stb code | 11.6 | 1.06 | 1.095 |
| P1 | N2-fortran (N) | same, 1.97 + 1.55 | same | 11.1 | 1.06 | 1.09 |
| P1 | H7 (H) | `h2v2_fancy_upsample` 0.28, `h2v2_downsample` 0.10 | byte arithmetic, widened, no exit | 9.6 | 1.05 | 1.08 |
| P2 | G8 (G) | `libconfig_yylex` 0.74 | flex DFA, one table transition per byte; runs exist only in self-loop states known from const tables | 28.0 | 1.16 | 1.27 |
| P2 | B6 (B) | `json_next_token` 1.45 (upper bound: whole function) | JSON lexer: string body exits on `"`, `\\`, control bytes; numbers, keywords | 12.6 | 1.07 | 1.104 |
| P2 | C8 (C) | nlohmann `lexer` 0.27 | per-char switch in `scan_string` | 2.0 | 1.01 | 1.02 |
| P3 | B1 (B) | `LZ4_XXH32_update` 0.391 | 4 independent u32 accumulators, `v = rotl(v + in*P2, 13) * P1` per 16-byte stripe | 21.7 | 1.12 | 1.19 |
| P3 | B2 (B) | `blake3_compress_in_place_portable` 8.14 + `hash_many` 0.16 | 4 column G's then 4 diagonal G's per round, u32 add/xor/rotate | 97.5 | 1.95 | 3.72 |
| P3 | H4 (H) | `main` 10.88 (threefry2x64, 160M tries) | counter loop: iterations independent; u64 add/rotl/xor, then `x*x+y*y < 2^62` count | 100 | 2.00 | 4.00 |
| P3 | H7 (H) | `jpeg_fdct_islow` 0.84, `jpeg_idct_islow` 0.81 | 8 independent rows / columns; `int` data, `JLONG` (64-bit) products | 41.2 | 1.26 | 1.45 |
| P3 | H7 (H) | `forward_DCT` 0.485 | per 8x8 block: widen samples into the workspace, call the DCT, quantize 64 independent coefficients by an integer divide with sign handling (IJG libjpeg structure; source not re-read). Lanes fit, but IMCI has no integer vector divide: needs a reciprocal-multiply table or exact float division. H7 P3 with it: 53.3%, 2x 1.36, 4x 1.67 | +12.1 | | |
| none | H7 | `encode_one_block` 0.221, `decode_mcu` 0.151, `__write` 0.094, `__read` 0.057 | Huffman bit packing and decoding (one carried bit buffer per stream); I/O syscalls | | | |
| P4 | N2-cpp, N2-fortran, N7 (N) | `stbiw__zlib_countm` 11.2, 7.5, 2.5 | S16-273 L2 (first-mismatch byte loop), measured 1.26x, 1.25x, 1.29x | 24.3, 23.6, 12.5 | 1.14, 1.13, 1.07 | 1.22, 1.22, 1.104 |
| P4 | B8 (B) | libc `memcmp` 4.06 (sort `compare`, uniq) | `memcmp(a, b, MIN(alen, blen))`, lines `group-NN\tpass`: n = 13; glibc takes its byte loop for n < 16 | 50.5 | 1.34 | 1.61 |
| P4 | B8 (B) | `cut_fields_bytesearch` 0.44, gnulib `rpl_memchr` 0.38 + 0.14 | cut's delimiter search and memchr: find-byte, early exit (B8 with these: 62.3%, 4x 1.88) | +11.8 | | |
| none | B8 | `wc` 0.34, `readlinebuffer_delim` 0.28, `write_line` 0.27 | wc's in-word state per byte (carried state, P2-shaped, 4.2% alone); `getc` per byte until the delimiter (libc I/O per call); `fwrite` | | | |
| none | B8 | `sequential_sort` 0.711, `compare.part.0.isra.0` 0.481, `__write` 0.144, `_IO_file_xsputn` 0.128 | merge sort of line pointers (pointer moves, one compare call per step); the compare wrapper around `memcmp` (its `memcmp` is in the P4 row); stdio output | | | |
| P4 | B10 (B) | `phr_parse_request` 0.533 + `parse_headers` 0.506 (token scans; upper bound: whole functions), `get_token_to_eol` 0.220, libc `memchr` 0.207, `strlen` 0.151, `strchrnul` 0.128 (libc 0.486) | find first byte out of a class / CR-LF / NUL, early exit, 3-16 byte tokens | 47.5 | 1.31 | 1.55 |
| none | B10 | libc `_IO_getline_info` 0.151, `_IO_fgets` 0.155 | stdio line reading inside libc: no call site the compiler sees | | | |
| none | B10 | libc `_IO_vfprintf` 0.704 (19.2%), `_IO_file_xsputn` 0.155, `??` 0.102 (unexported libc) | printf's format interpreter and number conversion (dispatch per directive, digit chains); stdio buffer append; unidentified | | | |
| P4 | B7 (B) | libc `memcmp` 2.01 | `BytewiseComparator` on keys `to_string(row % 1024)`: n = 1-4 | 11.3 | 1.06 | 1.093 |
| P4 | B4 (B) | `end_of_line` 0.31, libc `memchr` 0.28 | newline search | 10.5 | 1.06 | 1.085 |
| none | B4 | libc `L0 str/mem internal at 0x7f600` 0.27 | unidentified glibc string/memory internal (no symbol); not counted | | | |
| none | B7 | libc `_IO_getc` 2.112 (11.9%), `_IO_ungetc` 1.026, libstdc++ `getline` 1.018, `_IO_sputbackc` 0.308; `crc32c::Extend` 0.316 | per-character stdio reads inside libc/libstdc++ (no loop the compiler sees; a buffered scan would be a source or library change); table-driven CRC, one carried chain of lookups | | | |
| none | G8 | `libconfig_yyparse` 0.244, malloc internals 0.231 + 0.127 + `__libc_malloc` 0.047, `_IO_vfprintf` 0.114, `__printf_fp` 0.100, I/O internal 0.053, `config_setting_add` 0.050; str/mem internal at 0x39b30 0.074 | LALR table-driven parser (dispatch); allocator; printf; list append and calls; unidentified string internal, not counted | | | |
| none | B5 | `stage2` 0.682 (29.0%), `main` 0.136, stdio/iostream output 0.112 + 0.080 + 0.063 + 0.063 + 0.059 + 0.045 + 0.045 | tape build: dispatch per structural index (S16-276), number and string parse calls; output formatting | | | |
| none | B1 | `__write` 0.108 (6.0%) | syscall | | | |
| mem | G6, B4, B10, B9, others | libc `memcpy` / `memset`: G6 0.854 + 0.688 (23.6%), B4 0.398 + 0.117 (9.1%), B10 0.296 (8.1%), B9 0.132 (7.2%), all others <= 4.4% | bulk copy and fill: no early exit, no compare; IMCI form is 64-byte loads/stores with a masked tail | G6 23.6, B4 9.1, B10 8.1 | G6 1.13 | G6 1.21, B4 1.07, B10 1.065 |
| P4 | G8, G6, H2, C8, B5 | `strlen`, `memchr`, `memcmp` 1.2-4.6% each | libc string calls | <= 4.6 | | < 1.04 |
| none | B1 | `LZ4_compress_fast_extState_fastReset` 51%, `LZ4_decompress_safe` 18% | hash-probe match search (64-bit `imul` hash, data-dependent branches; `LZ4_count` already 8-byte xor + ctz); overlapping wild copies | | | |
| none | B4, B6, B7, C6, C8, G6, G7, B9 | interpreters, GC walks, skip list, tree predict, allocator, flatcc builder, HarfBuzz lookups, printf | pointer chasing, dispatch, calls (S16-276 M6) | | | |
| none | C5, G1, G2, G4, H1, H2, H5, H8, H9, N-float | FP kernels, libm, x87 | not integer or byte work | | | |
| none | C6 `DenseBin<uint8>::ConstructHistogram` 8% | scatter-add with conflicts; `Atof` 4% (digit chain, in a double) | | | | |
| none | H7 `rgb_ycc_convert`, `ycc_rgb_convert` 20% | per-pixel table lookups (gathers), not packed arithmetic | | | | |

Excluded as decided elsewhere: B5 stage 1 (S16-253), H3 SFMT (S16-276, measured 1.84x), N7 `horizontal_blur`
(running sum: one carried chain per row).

**Gate result.**
- **P1 killed:** 1 program reaches 1.10x at 4x (N7). N2-cpp (11.6%, 1.095x), N2-fortran (11.1%) and H7 (9.6%)
  miss. N7 `flip_block` alone (49%) is a one-program byte transpose for the vectorizer, not a SWAR lever.
- **P2 killed:** 2 programs at most (G8; B6 only if all of `json_next_token` were string scanning), strata G and B.
  G8's runs come from the contents of flex's const tables, not from code a compiler can recognize.
- **P3 survives:** B1, B2, H4, H7 (strata B, H).
- **P4 passes the coverage gate:** N2 (both workloads), N7 (1.104x), B8, B10: 4 programs, strata N and B. B7 (1.093x)
  and B4 (1.085x) miss it; B7 was still measured, as the short-key case. After step 2's prices only N2/N7 (`countm`,
  S16-273's own transform) and B8 are expected to gain: B10's token scans price at 0.7-0.85x regional and B7 at
  0.96-0.98x program, so a compare-mask call expansion (R2) is supported by B8 alone.
- **`memcpy`/`memset` are out of P4:** P4 is early exit with compare masks, and these have neither; their IMCI form
  is a plain vector copy/fill (masked tail) in the runtime or a call expansion. As their own mechanism they reach 1.10x
  at 4x in one program only (G6 1.21x; next B4 1.07x, B10 1.065x), so they fail the kill rule; G6's copy and fill
  sizes are not known (flatcc tables), so they are not priced. Counted inside P4 anyway they would add G6 (stratum G).

## Step 2: models of the survivors

### P3, independent integer chains in one zmm

| Site | Scalar today | IMCI form | Model region | Model program |
|---|---|---|---|---|
| B1 XXH32 bulk loop | measured 6.2 ticks/byte: 0.391 s over 83.9 MB (checksum on compress and on decompress); the loop is 16 `imul` per 32 bytes (`0x85ebca77` and `0x9e3779b1`), imul-issue bound | 4 accumulators in lanes 0-3. Per 64-byte block: 1 load (aligned, or `vloadunpackld/hd`), 1 `vpmulld` for in x P2 on all 16 lanes, 3 `valignd` to bring stripes 1-3 into lanes 0-3 (off the chain); per stripe the chain `vpaddd` -> `vpslld`/`vpsrld` -> `vpord` -> `vpmulld`, 4 x 4.02 = 16.1 ticks per 16 bytes = 1.0 tick/byte; 6 ops per stripe issue in 12 ticks, under the chain | 6.2 -> 1.0-1.2 ticks/byte: about 5x | T1 1.80 -> 1.48 s: 1.22x (discounted 1.17x) |
| B2 blake3 compress | measured 1550 ticks per 64-byte compress (8.14 s / 6.99M compresses: 447 MB) | state rows a, b, c, d as 4-lane vectors (SSE2-style); G per half round is a dependent chain of about 17 ops (rotates are shift, shift, or) = 68 ticks, plus 2 swizzles (6) per diagonal shuffle: about 148 ticks/round, 7 rounds + setup: about 1100 ticks. The 4 chunks of each 4096-byte update are independent, but the portable build hashes one chunk per call (`MAX_SIMD_DEGREE` 1): packing them needs a source change, not a compiler one | 1.4x | 8.52 -> 6.2 s: 1.37x |
| H4 threefry2x64 counter loop | measured 181 ticks per counter (10.88 s / 80M counters) | 16 counters per lane group, u64 held as lo/hi `v16si` (split layout): add64 modelled as add, unsigned compare, blend, subtract (4 ops; the hand build runs 5, see below; 2 with `vpaddsetcd`/`vpadcd` in this layout), rotl64 = 4 shifts + 2 ors, xor64 = 2; 20 rounds + 5 key injections + hit test (`vpmulld`/`vpmulhd` squares, 64-bit sum, signed compare of the high word): about 310 ops per 16 counters = 620 ticks issue, chain about 560: 39 ticks/counter | 4.6x | 10.88 -> about 2.4 s: 4.5x |
| H7 islow DCTs | not measured per block | rows or columns as lanes; `JLONG` products need 32x32->64 emulation (`vpmulld` + `vpmulhd`, carry adds) unless value ranges prove 32 bits | not priced | not prototyped |

### P4, early exit and string/memory idioms with compare masks

| Site | Scalar today | IMCI form | Model region | Model program |
|---|---|---|---|---|
| N2/N7 `countm` | S16-273: byte loop 10 ticks/byte; 8-byte xor+tzcnt arm measured (84-85% of the region recovered on N2, 70% on N7) | 16 bytes per step with `{uint8}` up-converting loads + `vpcmpd` -> k -> `kortest`; over the 8-byte arm it can only take part of the remaining 15-16% on N2 (30% on N7) | small over L2 | S16-273 draft 1 (separate transform) |
| B8 `memcmp`, n = 13 | card libc samples (sort, 1153 in `memcmp`): 346 on the first two byte loads (line misses on randomly ordered lines), about 770 in the byte loop, rest prologue/epilogue (6 pushes): about 250 ticks/call over about 21M calls | n <= 16: two `vloadunpackld {uint8}` (16 bytes each into 16 dword lanes; a `vloadunpackhd` only when the bytes cross a 64-byte line), `vpcmpd` ne under the length mask, `kortest`; on a mismatch `bsf` of the mask gives the byte index directly (one byte per lane), return the byte difference like glibc. About 15 instructions modelled, no stack frame (the prototype runs 33 for a mismatch in the first 16 bytes) | 4.06 -> about 1.6 s (the misses stay) | 8.05 -> 5.6 s: 1.44x (discounted 1.34x) |
| B10 tokens + libc string calls | byte loop about 3 instructions per byte (load, class test, branch), about 2-3 ticks/byte, plus about 10 ticks of call/setup per token; tokens 3-16 bytes (mean about 8): about 30-35 ticks per token. S16-276: 8-byte SWAR priced 1.15x on the scans | per token: setup (mask, alignment tests, loads) about 12 instructions = about 24 ticks, one 16-byte step with the class test as a range (`vpcmpd` >= 0x21, <= 0x7e) plus delimiter compares and `kand`, about 8 U-pipe ops = 16 ticks, then `bsf`: about 40-45 ticks per token regardless of length (2.5-15 ticks/byte for 16-3 bytes). Pays only for tokens over about 16 bytes | 30-35 against 40-45 ticks at the 8-byte mean: about 0.7-0.85x on the 1.74 s upper-bound region (a slowdown) | below 1.0x: B10 drops from the P4 model survivors |
| B7 `memcmp`, n = 1-4 | glibc n < 16 path: 6 pushes + frame, then the byte loop; keys `0`..`1023` usually differ at byte 0, so one iteration: about 25 instructions, about 13 bundles = about 26 ticks per call (6.5-26 ticks/byte), no tail | same routine: mask build 4, two loads + two alignment tests 8, `vpcmpneqd` + `kortest` + branch 3, `bsf` + 2 byte loads + subtract: about 33 instructions as counted in `b8/s279_memcmp.S` for n <= 4 with a byte-0 mismatch (zero test, min, mask, loads, two line tests, compare, `kortest`, `bsf`, byte difference), the vector ones U pipe only and dependent (load -> compare -> `kortest`): about 30-35 ticks per call, setup included, no tail | 26 against 30-35 ticks: 0.74-0.87x | 0.96-0.98x (measured 0.986x; the model at staging, 1.06x, assumed a 4-byte loop) |

**Legality.** Every wide load stays inside the object or inside one 64-byte line that holds a byte of the object
(an aligned line never crosses a page): `vloadunpackld` reads only from the address to the end of its line, and
`vloadunpackhd` is issued only when the object continues into the next line. Bytes past n inside the line are
masked out of the compare. Side effects: none in these regions (pure loads and a returned value, or registers
written back once). Results exact: integer arithmetic mod 2^32 is the same in lanes (XXH32, threefry); `memcmp`
returns the same byte difference as glibc. A compiler form must also keep the scalar order of any stores.

**Picked for prototypes (at most 3):** P3 B1 XXH32 (lead's pick; tests the lane-chain model), P4 B8 `memcmp`
(largest non-N P4 coverage, a `memcmp` call expansion), P3 H4 threefry counters (largest P3 model; tests packing
independent iterations with 64-bit lanes emulated). B2 stays a model: its 1.4x needs the same chain-latency
assumption that B1 measures.

## Step 3: hand prototypes (batch 1)

Built with the installed S16-253 knc head, `-O2 -mphinix -fno-tree-parallelize-loops`; base rebuilt the same way
(B8 uses the census binaries unchanged in both arms). Staging `.work/_shared/S16-279/stage/`, script `run.sh`
(interleaved reps, each output file compared with base rep 1 and reported per file).

| Arm | What changes | Host/static check |
|---|---|---|
| B1 `xxh` | `XXH32_update`'s stripe loop: whole 64-byte blocks go to `s279_xxh32_bulk` (file-scope IMCI asm in `xxhash.c`, `b1/patch_xxh.py`, `b1/mkasm.py`): accumulators in lanes 0-3, one `vpmulld` per block for in x P2, 3 `valignd`, then per stripe `vpaddd`, `vpslld`/`vpsrld`, `vpord`, `vpmulld`; aligned loads or `vloadunpackld/hd`; tail stays scalar | lz4 frames carry the XXH32 content checksum: `records.lz4` must equal base and `lz4 -d` verifies it |
| B8 `memcmp` | `LD_PRELOAD` of `s279memcmp.so` (`b8/s279_memcmp.S`) on cut, sort, uniq, wc: 16 bytes per step, `{uint8}` up-converting `vloadunpackld` (+`hd` only when the bytes cross a line), `vpcmpneqd` under the length mask, `kortest`, `bsf`; returns the byte difference like glibc | card self-test first (`B8-selftest.mic`): all alignment pairs 0-63, n 0-80, a mismatch at each position, objects ending at a page followed by `PROT_NONE` |
| H4 `tf` | `main` calls `s279_groups` (`h4/s279_tf.h`, GCC vector extensions, no asm) before the original loop: 16 counters per group, u64 as lo/hi lanes (add with an unsigned-compare carry, rotates as shift pairs or a lane swap for 32), hit test with an emulated signed high square; the original loop finishes any rest | host: 160M tries, `pi.out` byte-identical to the unchanged program |

## Card batch 1 (boot 36cc7bae, Turbo, `.work/_shared/S16-279/b1-*.out`)

| Arm | Base s (reps) | Arm s (reps) | Program | Outputs | Model |
|---|---|---|---|---|---|
| B1 `xxh` (P3) | 1.65-1.68, median 1.67 (5) | 1.40-1.44, median 1.43 (5) | **1.168x** | `records.lz4`, `decoded.tsv` EQUAL every rep | 1.22x |
| H4 `tf` (P3) | 10.90 (3) | 3.00 (3) | **3.63x** | `pi.out` EQUAL every rep | 4.5x |
| B8 `memcmp` (P4) | 8.08-8.11 | 6.04-6.06 | invalid | self-test FAIL (1141175 of 2863265 bad), `sorted.tsv`, `frequencies.txt` DIFF | 1.44x |

- **B1 miss.** Saved 0.24 s against 0.32 modelled: the arm's region is about 0.15 s, 1.8 ticks/byte, not 1.0. The
  asm loop has no prefetch, while the base loop issues `vprefetch1`/`vprefetch0` every 32 bytes; lz4 hashes 4 MB
  blocks, past the 512 KB L2, so an unprefetched stream pays one-core line loads (19.48 ticks/line, 0.3 tick/byte)
  on top of the chain. Batch 2 arm `xxhpf` adds the base's prefetch distances once per 64-byte block.
- **H4 miss.** 50 ticks/counter against 39 modelled. The loop body (`h4/tf.dis`, lines 65-412) is 348 instructions
  per 16 counters, not the modelled 310, because GCC's add64 from vector extensions is 5 ops, not 4: `vpaddd` (low),
  `vpcmpud`, `vpaddd` (high), `vpblendmd`, `vpsubd` (tf.dis 120-127; the `vpxord` between them is the following xor).
  The carry is `vpcmpud` + `vpblendmd` + `vpsubd`; the native `vpaddsetcd` + `vpadcd` pair, 2 ops for the whole add64,
  is what R1 assumes. It has no spills: the 13 `vmovaps` are rip-relative constant loads in `main`'s preheader, run
  once. At one issue every 2 ticks the body costs about 700 ticks per group, 43-44 ticks per counter; the stated chain
  (about 560 ticks per group) gives 35 ticks per counter, under the issue bound, so the remaining 6-7 ticks are
  unexplained in-order stall exposure.
  Still the largest gain of the screen, exact.
- **B8 bug.** `vloadunpackhd` walks from its address minus 64 to the next line boundary and loads the elements after
  it, for any up-conversion, so its operand is the start + 64, not start + 16 (one memory vector of 16 `uint8`). With
  +16 the bytes past the line were never loaded and stale lanes were compared. A host model of the asm with the ISA
  pseudo-code (`b8/hostemu.c`) reproduces the card count exactly (1141175 bad) with +16 and gives 0 bad with +64.
  The XXH32 arm used +64 (no up-conversion) and was right. The B8 timing does not count.

## Batch 2 (`LEAD-REQUEST-2.md`)

| Job | Arms | Purpose | Check |
|---|---|---|---|
| B8 | base, `memcmp` (fixed) | P4 on 13-byte `memcmp` | self-test gates timing: on FAIL only base runs |
| B7 | base, `memcmp` (same `.so`) | P4 on 1-4 byte keys (model at staging 1.06x; corrected 0.96-0.98x, step 2) | same gate; `ordered-records.out` |
| B2 | base, `lanes` | P3 within one function: blake3 compress, rows as 4-lane vectors (`b2/s279_compress.inc`, vector extensions; 7 rounds, 70 `vpermd` for message and diagonals); model about 1.3-1.4x | host: 200000 random blocks, lengths, flags and counters equal to the unchanged compress; `blake3.txt` |
| B1 | base, `xxh`, `xxhpf` | B1 model miss: prefetch | `records.lz4`, `decoded.tsv` |

## Card batch 2 (21:17 EST; self-test PASS, 2863265 checks, 0 bad; preload maps=3)

| Arm | Base s (median) | Arm s (median) | Program | Model | Outputs |
|---|---|---|---|---|---|
| B8 `memcmp` (P4, n = 13) | 8.02-8.07 (8.05) | 6.45-6.54 (6.46) | **1.246x** | 1.44x | all 4 EQUAL |
| B7 `memcmp` (P4, n = 1-4) | 14.59-14.65 (14.63) | 14.81-14.85 (14.84) | **0.986x** (slower) | 0.96-0.98x (staged at 1.06x) | EQUAL |
| B2 `lanes` (P3, within one compress) | 8.53-8.55 (8.54) | 8.17-8.18 (8.18) | **1.044x** | 1.3-1.4x | EQUAL |
| B1 `xxhpf` (P3, with the base's prefetch) | 1.67 | 1.40 | **1.193x** | 1.22x | EQUAL |

## Measured against the model, all five

| Site | Model | Card | Why |
|---|---|---|---|
| H4 threefry, 16 counters per group | 4.5x | 3.63x | 348 instructions per group, not 310 (add64 is 5 ops: two `vpaddd`, carry `vpcmpud`+`vpblendmd`+`vpsubd`); no spills in the loop; 43-44 ticks/counter issue against 50 measured, 6-7 unexplained in-order stall exposure (the chain, 35, is under the issue bound) |
| B1 XXH32, 4 lanes | 1.22x | 1.168x, 1.193x with prefetch | the asm dropped the base loop's prefetch (4 MB blocks stream past L2); with it the gap to the model is 0.03 s |
| B8 `memcmp`, n = 13 | 1.44x | 1.246x | saved 1.59 s of the modelled 2.45: PLT call, mask build (`shl %cl`, `kmov`), two alignment tests and a 4-op dependent vector chain (load, compare, `kortest`) per call; about 75 ns saved per call of about 190 |
| B7 `memcmp`, n = 1-4 | 0.96-0.98x (1.06x at staging) | 0.986x | keys `0`..`1023` usually differ at byte 0: glibc's byte loop exits after one pairable compare, the IMCI path pays its fixed setup and U-pipe-only chain every call |
| B2 blake3 rows as 4-lane vectors | 1.3-1.4x | 1.044x | about 1490 ticks per compress against 1550 scalar: the scalar code runs 4 independent G chains that pair in U and V; the vector form is one chain of about 18 dependent ops per half round at 4+ ticks, plus `vpermd` (6 ticks) for every diagonal shuffle; it fills 4 of 16 lanes |

Lesson for the model: packing independent scalar chains into one zmm pays when the scalar side is limited by a slow
unpipelined op (`imul` in XXH32: 6.2 -> about 1.5 ticks/byte) or when there are 16 independent iterations (H4); it
does not pay for 4 chains of 1-cycle ALU ops, which already pair on the scalar side (B2). Compare-mask idioms pay
only above a length where the fixed setup (33 instructions in the prototype, the vector ones U pipe only) beats an early byte exit (B8 n = 13
yes, B7 n <= 4 no).

## Step 4: recommendation (compiler transformations implied)

| # | Transformation | Measured | Programs, strata | Size estimate | Advice |
|---|---|---|---|---|---|
| R1 | Vectorize integer loops with 64-bit integers held in the **split layout**: each u64 becomes two V16SI registers (low words, high words), so 16 elements per op pair (SLP over the counter pairs / 64-bit type splitting in the vectorizer). In that layout add64 = `vpaddsetcd` + `vpadcd` (2 ops per 16 qwords), rotate by R < 32 = 4 shifts + 2 ors, by 32 a register swap (free), xor = 2; signed 32x32->64 = `vpmulld` + `vpmulhd`; compare on the high word; plus the conditional-count reduction | H4 3.63x (hand, split layout, carry by compare: 5 ops); split with carry instructions: 348 -> about 252 instructions per group, issue bound about 32 ticks/counter, chain at most 35: about 5.2-5.6x (not measured) | H4 (H); the same gap blocks H7's `JLONG` DCT products (41% of H7, not measured) | split-layout mode in the vectorizer + V16SI carry-pair patterns + rotate/widening-multiply/high-word-compare expanders, about 500-700 GCC lines + tests; deep | file: the largest measured gain of the screen; check breadth first (corpus census of 64-bit integer loops that fail to vectorize) |
| R1' | Same loops in the **V8DI layout** (qword lanes, what S4-04 provides): add64 is 4 instructions per 8 qwords (`{cdab}` move, `vpaddsetcd`, `vpaddd`, `vpadcd{kodd}`; `knc-masks.md` section 3), so 8 per 16 counters against 2 split; rotate = `{cdab}` swizzle + shift + shift + or, 3-4 per 8 (same as split); xor 1 per 8 (same) | priced only: per round 16 ops per 16 counters (split with carry 10, measured split form 13); about 430 ops per group, about 54 ticks/counter: about 3.3x on H4 | H4 | needs, on top of S4-04's V8DI add: the conditional-count reduction with two increments per iteration, V16SI -> V8DI sign extension, V8DI multiply, V8DI rotate | the cheaper first step; the split layout is about 1.6x faster |
| | **Why H4 does not vectorize today with S4-04 present:** `-fdump-tree-vect-details` on the unchanged `pi_capi.c` with the S16-253 head (`.work/_shared/S16-279/h4/vect-details-pi_capi.log`): the first failure is the `hits` reduction. The unrolled `j` loop gives two chained conditional increments of `hits`: "reduction used in loop", "Unknown def-use cycle pattern" (log lines 35-36), then at mark-relevant "Unsupported pattern", "pi_capi.c:44:5: missed: not vectorized: unsupported use in stmt" and "Analysis failed with vector mode V8DI" (lines 376-379). Probes (`h4/probe-v8di.c`, `h4/vect-details-probe-v8di.log`): V8DI add and xor vectorize; `_6 = _4 * _4` fails (V8DI multiply, "op not supported by target"); `(long long) int` fails ("conversion not supported by target"); rotate by 16 fails ("Build SLP failed: op not supported by target"); a two-increment conditional count fails like H4. | | | | |
| R2 | `memcmp` call expansion under `-mphinix` (its own proposal; not S16-273 draft 1): calls with n not known small go to an out-of-line compare-mask routine (`{uint8}` up-converting `vloadunpackld` at the start and `vloadunpackhd` at start + 64, `vpcmpneqd` under a length mask, `kortest`, `bsf`) that returns the byte difference, behind an inline first-byte compare and a scalar path for n <= 4 | B8 1.246x came from an `LD_PRELOAD` routine with none of R2's inline first-byte compare or n <= 4 branch; in B8 every line starts with `group-`, so the first-byte compare is pure overhead there. B7 0.986x shows why the short path is needed | B8 (B) only: B10's token and string-call price is a slowdown at its 8-byte mean (0.7-0.85x regional) and B7's too (0.96-0.98x); the B4 and G8 `strlen`/`memchr` calls are under the gate and not priced | runtime routine + call redirection in the KNC backend, about 250 lines + tests (all alignment pairs, page-end objects, as `b8/selftest.c`); standard | backlog: after pricing it gains on one program (B8); keep the n <= 4 path in any later form. Separate from S16-273 draft 1, an inline match-length loop transform measured at 1.25-1.29x; a compare-mask step could take only part of its remaining 15-16% on N2 (30% on N7) (step 2), so the two are not merged |
| R3 | SLP of independent accumulator chains into lanes of one zmm when the chain holds `imul` (XXH32 idiom: rotate + multiply), with the loop's prefetch kept | B1 1.193x | B1 (B) only | partial-vector SLP (V16SI with 4 active lanes) + rotate pattern, about 300 lines | backlog: one program |
| - | SLP of 4 ALU-only chains (blake3 compress) | B2 1.044x | B2 | | do not file |
| - | P1 packed SWAR, P2 SIMD-assisted serial | gate | P1: N only; P2: 2 programs at most | | closed for S17B; N7 `flip_block` (byte transpose, 49% of N7) stays a vectorizer item |

Legality for R1-R3: integer results are mod 2^32/2^64 in lanes and equal to scalar; R2 reads only the 64-byte lines
that hold a byte of either object (an aligned line never crosses a page), returns glibc's byte difference, and needs
no ordering of side effects (it has none). Corpus effect of the measured arms on serial seconds at 60 cores: H4
10.88 -> 3.00, B8 8.05 -> 6.46, B1 1.67 -> 1.40 (card medians) (9.7 s of 626.7 s saved; geomean over 48 workloads about 1.036x).

## Not proven yet

- R1: the split layout with carry instructions (about 5.2-5.6x on H4 by issue and chain count) and the V8DI form (about
  3.3x priced) were not measured; which layout the compiler should choose rests on op counts only. Breadth of 64-bit
  integer loops beyond H4 and H7 is unknown.
- R2 as designed (inline first-byte compare, n <= 4 scalar path, out-of-line routine) was never measured; the 1.246x
  is the preload routine without them. Its effect on B7 (expected about 1.0x) and on the B10/B4 string calls is
  unknown; `strlen`/`memchr` arms were not built.
- The compare-mask step on `countm` (the S16-273 L2 site) was not measured.
- H7 DCTs (P3, 41%; 53% with `forward_DCT`'s quantization) were classified but not priced or prototyped.
- `memcpy`/`memset` (G6 23.6%): sizes unknown, not priced; out of P4 (no exit, no compare) and one program alone.
- H4's 6-7 ticks per counter over the issue bound are unexplained (in-order stall exposure, not modelled).
