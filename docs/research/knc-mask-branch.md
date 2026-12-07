# KNC mask branches at the MPSS assembler fragment boundary

MPSS GAS 2.22.52.20120302 can encode a mask branch with the wrong displacement. GCC commit `797e7d933af` uses `kortest` and an ordinary conditional branch for KNC mask-empty guards and gather/scatter retries. Existing affected binaries need reassembly from corrected compiler output and relinking. Handwritten `jkzd` and `jknzd` still use the original assembler path.

## Trigger and fix

The assembler reserves eight bytes before saving the mask branch's opcode pointer. It uses four, then requests up to five more for the part of the branch that relaxation determines. With exactly eight bytes available at the first reservation, the second allocation opens a new fragment. Relaxation writes the displacement beside the opcode in the old fragment, but the assembler emits displacement storage from the new one.

In the scatter reproducer the label is at `0xf55`, the branch starts at `0xf5c`, and the required displacement is −12. The release assembler emits zero there. The observed corpus findings all fell through, but the host investigation also reproduced a wrong nonzero target. Forcing a near mask branch still produced a wrong displacement.

The early KNC ISA specifies that testing a mask against itself with `kortest` sets ZF exactly when all 16 bits are zero. A gather or scatter can leave pending lanes in its mask. GCC branches on nonzero to retry and on zero for the forward empty-mask guard. The guard produces a CCZ flags value. The compound retry instruction declares its flags clobber so a later instruction cannot reuse flags from before the memory operation. These semantics were verified in the architectural reference, R27 pp. 73–78, 101, 300–302 and 595–600. [Reference index](knc-references.md)

## Checking a binary

From Cygwin, run `python3 tools/check_kbranch.py program.mic`. From Git Bash in a ticket worktree, the following invocation uses project Cygwin Python and passes paths through MSYS unchanged.

```sh
MSYS2_ARG_CONV_EXCL='*' ../_shared/toolchain/cygwin/bin/python3.12.exe tools/check_kbranch.py program.mic
```

In the main checkout the interpreter is `.work/_shared/toolchain/cygwin/bin/python3.12.exe`. A standalone copy of the checker can use `KNC_TOOLCHAIN` to locate the cross tools and Cygwin DLLs.

The tool also accepts objects, shared libraries and archives. The JSON includes the number of decoded branches, branches following a same-mask `kortest`, provisional relocations, identifiable retry targets and flagged sites. Exit status 0 means no findings, 1 means findings and 2 means an input or tool error. A resolved branch to its own end is suspect. A retry with a known target must reach the matching memory instruction or retained retry label. An arbitrary forward target can require matching compiler assembly to establish intent after stripping. [Checker and full usage](../../tools/check_kbranch.py)

## Regression evidence

The historical audit found 40 sites in 22 of 5,770 binary paths. Of these, 32 missed a retry and eight missed a forward guard. Installed target libraries had zero findings across 24,466 mask branches. The shared ticket report lists every original file, section, address, target and source attribution, along with the retained-corpus coverage limits. It is at `.work/_shared/S16-78/REPORT.md`.

T1 reproduced the bad target using the release-5 compiler's own scatter sequence. With the fixed compiler, all 33 literal padding lengths from 3912 through 3944 passed for each of three cases: a backward retry, a short forward empty-mask guard and a near forward empty-mask guard. Each comparison uses the disassembled branch target and the actual address of its assembly label. The nine existing T1 fixture files updated for the new spelling passed, as did the linked affine T2 check. [Focused test](../../tests/t1/knc-mask-branch.py)

The fixed-compiler rescan covered counterparts of all 22 flagged paths, including the stripped card copies. It decoded 98,786 mask branches across paths and reported zero findings.

| Workload | Rebuilt paths | Original findings | Findings after rebuild |
| --- | ---: | ---: | ---: |
| PolyBench Jacobi 2D | 9 | 9 | 0 |
| Bullet | 6 | 6 | 0 |
| tramp3d-v4 | 2 | 3 | 0 |
| MilkyWay N-body | 3 | 3 | 0 |
| WRF | 2 | 19 | 0 |

WRF used a targeted rebuild. The nine Fortran translation units containing the 19 sites were recompiled from the retained preprocessed sources. Both executables were relinked with those objects and the original dependencies. The whole-image checker therefore saw both branch forms. Its reports cover 48,711 branches in `wrf.exe` and 38,392 in `real.exe`. The other workloads used their recorded compile and link commands with the fixed compiler. The MilkyWay diagnostic copy was recreated with S16-64's counter-neutralization script. The staged control uses the instrumented guard build.

The original MilkyWay-large corrected-branch control matched full production stderr, including likelihood `-2456.554095852806768`. The fixed compiler rebuilt the guard executable from source, with all 139 mask branches using the replacement and all 135 identifiable retries reaching their targets. The input list for its native comparison is `.work/_shared/S16-78/milkyway-control.txt`.

## Cost on one hot gather

The fix adds one mask test per execution of a retry or forward guard. A successful first gather attempt also pays for the test. The card probe compared two otherwise identical dependency chains on one hardware thread of the production 7120P. Sixteen lanes gathered from one hot 64-byte line. Each gather's result contributed to the next index vector. Eight pairs of two million gathers alternated execution order.

| Per completed gather | Original branch | Test and branch |
| --- | ---: | ---: |
| Measured mean, TSC ticks | 15.1158 | 15.0733 |
| Observed range, TSC ticks | 15.0169–15.2391 | 15.0105–15.1552 |
| knc-twin prediction, core cycles | 15.0625 | 15.0781 |
| Predicted / measured, with historical clock conversion | 0.992 | 0.995 |

The difference of −0.0425 ticks per gather is within the observed variation. This probe detected no slowdown. It measures one-line gather completion on one thread. The forward guard, scatter and whole-program costs were not timed.

knc-twin 0.4.0 reported functional and timing status `ok`, no unsupported instructions and timing class `unvalidated_scenario_estimate`. Its 128-gather traces used fixed L1 residency, one completion per line, resident instructions and no encoding or layout information. The independent occupancy and issue-spacing terms give conditional bounds of 7.00 and 7.04 core cycles per gather respectively for the old and new loops. The dependency-path estimates of 1925 and 1926 cycles over each whole trace include cold start. The ratios in the table use the earlier 7120 characterization clocks of 1.232 GHz TSC and 1.238 GHz core. Those clocks were not remeasured during this probe. The eight pairs are in `.work/_shared/S16-78/gather-cost.txt`. [Machine inputs](knc-machine.yaml)
