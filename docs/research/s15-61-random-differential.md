# S15-61: random-program differential testing (Csmith, YARPGen v2)

Engineer, 2026-11-19 (EST). Record: `docs/research/s15-61-difftest.json`. Driver: `tools/s15_61_difftest.py`.

## Setup

- Generators (run-only, built out of tree in `.work/_shared/S15-61/build`, never in git):
  Csmith `0ec6f1bad2df` (BSD-2), YARPGen v2 `1adb290f4535` (Apache-2.0), from the owner-approved codeload tarballs.
  Csmith at its defaults (no FP); YARPGen `--std=c`, integer types only. Exact commands are in the record.
- Compilers: GCC-KNC `gcc-knc-16.2.0-5` (knc 975d3a900ea), MPSS GCC 5.1.1
  for attribution. Configurations: knc-O0 `-O0`, knc-O2 `-O2`, knc-O3 `-O3 -march=knc`, knc-phinix `-mphinix`,
  gcc511-O2 `-O2`.
- Oracle: host Cygwin gcc 14.4.0 x86_64 (LP64) at `-O0`.
- Seeds: compile-only 1..1000 per generator; run 1..300 per generator.

## Exclusion rules (fixed before any result was read)

- Csmith: a seed whose host `-O0` run takes longer than 10 s is excluded: 35 of 300.
- YARPGen: a seed whose `driver.c` defines more than 256 MiB of static array data is excluded (lead approved
  2026-11-19): 85 of 300. Some seeds define tens of GiB, which Cygwin cannot link (2 GiB image limit) and which
  would not be a sensible card job. 22 of the 85 are between 256 MiB and 2 GiB and would link, so the cap is also a
  card-time and card-memory choice, not only a link limit. The compile-only hunt keeps every seed.

## Compile-only ICE hunt (host, 2026-11-19, gcc-knc-16.2.0-5, 2691 s, 8 jobs; an earlier run on `-4` gave the same counts)

| Generator | Seeds | knc-O0 | knc-O2 | knc-O3 | knc-phinix | gcc511-O2 |
|-----------|-------|--------|--------|--------|------------|-----------|
| Csmith    | 1000  | 0      | 0      | 0      | 0          | 0         |
| YARPGen   | 1000  | 0      | 0      | 0      | 0          | 3         |

No ICE, compile error or assembler error from GCC-KNC in 2000 programs x 4 configurations.

**DONOR-1** (GCC 5.1.1 only, not a GCC-KNC defect, no ticket): YARPGen seeds 223, 470 and 801 at `-O2` make
MPSS GCC 5.1.1 emit a `kmov` with an operand size the MPSS assembler rejects. GCC-KNC compiles all three at every
configuration. Cases kept under `.work/_shared/S15-61/failures/yarpgen-{223,470,801}/`.

## Card results (lead ran the ten batches 2026-11-20 overnight, Turbo on, serial runner, all rc=0)

Every batch reported all programs (`DONE 265` / `DONE 215`). Checksums compared with the host `-O0` oracle:

| Generator | Programs | knc-O0 | knc-O2 | knc-O3 | knc-phinix | gcc511-O2 |
|-----------|----------|--------|--------|--------|------------|-----------|
| Csmith    | 265      | 265 match | 265 match | 265 match | 265 match | 265 match |
| YARPGen   | 215      | 214 match, 1 timeout | 215 match | 215 match | 215 match | 215 match |

Card binaries were built by `stage` with gcc-knc-16.2.0-5 (knc 975d3a900ea) and MPSS GCC 5.1.1 (recorded as
`card_toolchain` in the record).

Zero mismatches and zero crashes in 2400 card runs. 11 Csmith seeds (56, 71, 76, 93, 107, 173, 220, 227, 240, 261,
296) hash no globals and always print checksum 0, so their match compares nothing: 254 Csmith programs and 215 YARPGen
programs per configuration had a real comparison. The one timeout is YARPGen seed 196 at knc-O0 (20 s limit): its host
`-O0` run takes 1.9 s and it matches at every optimized configuration, so it is likely slow `-O0` code, not a hang;
not proven, because the runner records no time. Recorded, not a failure (ticket rule).

`collect` refuses a batch in which a staged program has no RESULT line, the closing `DONE <n>` disagrees with the
RESULT count, or the `.out` is missing while results are recorded for it.

## Card run (commands used)

Batches in `.work/_shared/S15-61/card/`, one per generator and configuration: dynamic binaries `p<seed>`, `list.txt`,
and the static runner `s15-61-runner.mic` (serial, one program at a time, 20 s per program; a timeout is recorded,
not a failure). Csmith 265 programs per batch (8-25 MiB), YARPGen 215 (3 MiB). Ten jobs, from the main checkout:

```
python tools/card_run --timeout 6000 --file-list .work/_shared/S15-61/card/<gen>-<cfg>.files.txt \
  .work/_shared/S15-61/card/s15-61-runner.mic 20 list.txt > .work/_shared/S15-61/card/<gen>-<cfg>.out
```

for `<gen>` in csmith, yarpgen and `<cfg>` in knc-O0, knc-O2, knc-O3, knc-phinix, gcc511-O2. The runner is
serial on one core as the ticket asks. A batch's worst case is 265 x 20 s = 88 min; most programs finish in well under
a second on the host. Then `python tools/s15_61_difftest.py collect` fills the matrix.

## Defect drafts

None. No GCC-KNC ICE (2000 programs x 4 configurations, compile-only) and no output mismatch (480 programs x 4
configurations on the card; 469 with a real comparison), so there is nothing to reduce. DONOR-1 is GCC 5.1.1 only and gets no ticket.
