# S16-252: consultant's virtual-big-core prototype on the card (2026-12-05)

**Setup.**
- Prototype: the owner-supplied `knc-virtual-big-core.zip`, read in full before building.
- Build: bundled generated C, built with GCC-KNC `ce1f78844d1` at `-O2`.
- Runner: the consultant's `card-run.sh`, unchanged apart from one line. The card's busybox awk has no `^`, so the CPU mask is computed in sh (first run: `vbc-run1-awkfail.out`).
- Card: 7120, MPSS 3.8.6, run through the lead queue with the whole card reserved. Output: `.work/_shared/S16-252/vbc.out`.
- Rules: each grouped call includes thread creation, ordered commit and teardown. Every row is paired with the original serial function inside the same process, 6 repeats, alternating order. All results exact; no FAIL lines.

**Byte scanner with a carried escape state** (`count_unescaped`, 32 MiB, 64 KiB blocks, 7,461,986 delimiters in every run; serial 0.32 s):

| Placement | Width | Merge (median paired speedup) | Predict | Dual |
|---|---:|---:|---:|---:|
| One context on each of N cores | 2 | 1.97× | 0.98× | 1.00× |
| | 4 | **3.86×** | 1.28× | 1.98× |
| | 8 | 7.22× | | |
| | 16 | **11.02×** | | |
| 4 contexts of **one** core | 2 | 1.51× | | |
| | 4 | 1.64× | | |

Merge duplicated 587 bytes out of 33.5 M at width 2. Predict replayed half the blocks, and dual doubled the work, which is what their counters predict.

**Other checks.**
- **EP, exponent 24** (16.8 M pairs, binary64 storage, ordered per-term fold, exact against its serial reference, NAS class S histogram passes): serial 7.08 s; 1 core 6.85 s, 2 cores 3.62 s, **4 cores 1.97 s (3.6×)**.
- **Quote-parity scanner** (states never converge; predict mode): 0.60× at width 1, 0.92× at width 2, 1.45× at width 4.

**Reading.**
- A serial loop with a real carried dependence between bytes scales almost linearly to 4 cores (97%) and reaches 11× at 16 cores, exactly. Per-call thread creation and mutex handoffs are not limiting at 32 MiB.
- Sibling contexts of one core give 1.5–1.6×. That fits KNC's issue rule, under which one thread uses at most half the core's issue slots. Separate cores are the right placement.
- Not yet measured:
  - where it stops paying (input size break-even, small inputs);
  - persistent workers between calls;
  - the 512-bit vector unit inside a block;
  - wider widths (32, 60);
  - how common such scan loops are in the corpus (generality gate).

## Scale-out and one Haswell-EP core (2026-12-05 01:0x EST)

**Haswell baseline.**
- The same unchanged `count_unescaped` and the same generated 32 MiB input (7,461,986 delimiters, identical count), built with host GCC 14.4.0 at `-O3 -march=native`.
- Run on the Z840's Xeon E5-2690 v3, pinned to one CPU (`VC_CPUS=4`), 6 repeats.
- Serial time: **0.109–0.119 s, median about 0.115 s** (`.work/_shared/S16-252/host/haswell-1core.txt`).
- One Haswell core is 2.8× faster than one KNC core (0.322 s) on this branchy byte loop.

**KNC, one context per core, merge mode** (`vbc60.out`; 64 KiB blocks unless noted):

| Cores | Grouped time | Vs KNC serial | Vs one Haswell core |
|---:|---:|---:|---:|
| 4 | 0.083 s | 3.86× | 1.4× faster |
| 16 | **0.030 s** | 10.7× | **3.8× faster** |
| 32 | 0.034 s | 9.6× | 3.4× faster |
| 60 | 0.045 s | 7.3× | 2.6× faster |
| 32 (32 KiB blocks) | 0.039 s | 8.5× | 2.9× faster |
| 60 (32 KiB blocks) | 0.072 s | 4.5× | 1.6× faster |

**Reading.**
- The virtual big core beats one Haswell-EP core from 4 KNC cores up. The best result is 16 cores: 3.8× faster than one Haswell core.
- Beyond 16 cores the per-call costs dominate: thread creation, condition-variable handoffs and the caller's ordered commit. Smaller blocks make it worse.
- Persistent parked workers and a cheaper commit (the S16-253 design) are the expected way past 16 cores.
- Caveats:
  - Haswell runs the plain build of the same source. A hand-written AVX2 scanner, or the same multi-core scheme on Haswell's own cores, would be much faster.
  - This is one loop shape and one large input.
