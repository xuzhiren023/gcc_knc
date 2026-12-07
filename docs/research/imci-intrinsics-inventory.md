# IMCI intrinsic inventory

The TSV contains 750 intrinsic names, five types and 328 named constants.
The first demand set consists of the 241 names used by the ISPC 1.8.2 core
header. FFTW is held out. The lead measures its KCVI coverage in S16-197.

## Demand and order

Count static sites in `examples/intrinsics/knc.h`. Join continued lines and
discard comments and literals. Retain both arms of conditional compilation so
the count covers alternative source configurations. Count a named call in a
macro body once. If a macro constructs the name, count the resulting sites at
each invocation. Header inclusion adds no sites to the core count.

There are 756 explicitly named sites and 225 distinct literal names. Eight
math macro invocations contribute 16 further names and 24 sites because each
double-precision operation occurs twice. This gives 780 sites in total.
The most frequent call is `_mm512_mask_permutevar_epi32` with 48. All eight
literal mentions of `_mm512_mask_swizzle_ps` occur inside a block comment.
[ISPC 1.8.2 core header](https://github.com/ispc/ispc/blob/v1.8.2/examples/intrinsics/knc.h)

Rows with `first=yes` appear in descending site count, then name order.
Other intrinsics follow their first cited ISA page, with ties broken by name.
Library and convenience interfaces without an ISA page follow the instructions.
Types and constants are grouped by kind and type. Demand measures usage. The
`evidence` column gives the independent status of each interface.

## Interpreting an intrinsic row

- `result` and `parameters` give the C types in call order. A parameter list of
  `void` denotes zero arguments. A pointer to a mask is a separate output.
- `merge(n)` identifies the one-based source of inactive vector lanes.
  `select(2)` identifies the alternate vector in a blend. A masked comparison
  clears inactive result bits. A masked reduction excludes the inactive input
  lanes. For a masked store, affected memory is the observable result.
- The mask column identifies a write or selection mask. A mask-register logic
  operation can therefore take two mask operands and still be unmasked.
  An unmasked partial load can also retain parts of its input vector at an
  alignment boundary. See R27 ch. 6 pp. 350–351.
- A vertical bar separates alternative mnemonics. Extended loads select a
  load or broadcast according to the operand controls. The three common
  FMA operand orders allow different physical destination registers.
  `sequence` covers composed operations and library interfaces. It specifies
  no implementation. `no instruction` denotes an interface with no dedicated
  opcode; producing a physical result can still require a transfer.

R27 references are printed page numbers in 327364-001, the early KNC
architectural specification. They describe the documented ISA. Production
hardware has not been tested for this inventory. ICC GUIDs identify an
individual MIC page or the topic index that lists the name. A blank ISA cell
means the available evidence establishes no direct ISA entry for that API.
[Reference register](knc-references.md) · [Source index](knc-intrinsics-sources.md)

## Evidence and discrepancies

Completeness is measured against the union of the R27 declarations, the
reachable ICC 16.0 MIC topic indexes and the ISPC 1.8.2 core demand set.
The MIC bitwise, comparison, rounding-library and root-library indexes
were unavailable. Individual entries from those groups are included where
R27, reachable guide pages or ISPC provided evidence. S16-195 and S16-197
can identify further software-only names through implementation and corpus
coverage.

The 358 normalized interfaces obtained from the manual's declaration blocks
include masked arithmetic, comparisons, conversions, data movement and mask
operations. A second extraction from the local PDF in reading order recovered
declarations split across columns in the layout-oriented text. Repeated
declarations occupy one row with all relevant instruction choices.

The MIC topic indexes add C interfaces absent from those blocks, including
64-bit-index gathers, reductions, rounded arithmetic, initialization and
library math. Optional parts in a topic name are expanded only for that topic.
The evidence labels distinguish direct declarations, spellings normalized
from the PDF, and inferences from sibling declarations or ISPC call sites.
A topic GUID alone establishes the name. C types inferred from a family still
need confirmation where the interface matters to the implementation.

For `_mm512_mask_permute4f128_epi32`, R27 p. 483 gives the first parameter
as `__m512i`. The MIC family page gives `__m512`. The row retains the ISA
type and marks the conflict for S16-195. The same discrepancy occurs for
`_mm512_mask_shuffle_epi32` on p. 537. For the generic signed integer
comparison, R27 p. 465 gives an enum parameter and the guide gives an integer.
R27 p. 375 associates `_mm512_log2_ps` with the approximate instruction.
The guide also lists that name under library math and gives the approximate
operation its own name. The conflict applies to both mask variants.

## Type widths and constants

For types, `value` gives the vector width or number of significant predicate
bits. For constants, `value` gives the C integer. `selector`
gives the unshifted architectural field where applicable. The eight exponent
adjustments occupy three selector bits at positions 6 through 4 of the
immediate. R27 ch. 6 p. 157 establishes that encoding. The MIC family page
identifies the eight C names without stating their enumeration integers.

The full permutation enum has 256 values. A, B, C and D select 0 through 3,
and the rightmost letter supplies the low two bits. The C values of the common
permutation, comparison, rounding and prefetch constants were checked in the
bundled GNU C compiler's public headers (`avx512fintrin.h`, `smmintrin.h`,
`xmmintrin.h`, GCC 14). For the eviction hint, the MIC load and store pages
explicitly specify the C integers for `_MM_HINT_NONE` and `_MM_HINT_NT`.

GCC-KNC defines each of the 49 enum values whose ICC integers are unverified
as its unshifted ISA selector. Users can pass these constants by name as
compile-time operands. For example, `_MM_EXPADJ_16` has C value 4, which the
instruction places in immediate bits 6 through 4 (R27 ch. 6 p. 157).
The evidence field records this GCC-KNC choice for the affected constants.

## Reproducing the checks

Run `tools/check_imci_inventory.py` with the local R27 text path and either
`--core PATH` for the tagged ISPC header or `--counts PATH` for independent
two-column counts (`name`, `knc_h_sites`). It compares every name, count and
first-set flag. For the verbatim check, it compares eight consecutive word
tokens across each complete deliverable with the manual's PDF text. It folds
case and punctuation and retains underscores in identifiers.

Intel and Xeon Phi are trademarks of Intel Corporation or its subsidiaries.
