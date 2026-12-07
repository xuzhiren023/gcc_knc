# Architecture decision records

Reviewed 2026-11-28 (owner request: remove ADRs superseded by the consultant-driven decisions). An independent review classified every ADR, and a second check verified each one considered for removal.

- **Result: no ADR is fully superseded.**
- The consultant-driven ADRs (0020, its amendments 1-4, 0021 and 0022) build on the earlier ones and say so. They replace only specific parts, listed below. Every other rule is still in force and often cited (ADR-0006 has 123 inbound references).
- Removing any file would lose live rules, so none was removed.
- The overtaken parts are marked in their files and listed here. Git history keeps every earlier text.

**Where to read the current rules first:** ADR-0003 (FP contract), ADR-0020 (direction, consolidated), ADR-0021 (`-mphinix`), ADR-0022 (numerical categories), ADR-0023 (GCC option compatibility), ADR-0024 (single-core work policy).

| ADR | Subject | Status | Overtaken parts (by what) |
|---|---|---|---|
| [0001](0001-base-repo-and-toolchain.md) | GCC base, repositories, toolchain pins | Live, amended | The GCC 14.4 fallback is closed (M0 decision 2026-11-02). "LTO disabled" is outdated: S14-07 showed LTO works with ld 2.22.52, though it is not the default. |
| [0002](0002-imci-separate-isa.md) | IMCI is a separate ISA | Live, amended | Point 3's mode list is extended by 0005 and 0008. Point 4's M1 line count is historical (M1 accepted; 0006 point 7 sets the reporting rule). |
| [0003](0003-fp-defaults-and-division.md) | FP contract and vector division | **Live**, the normal contract | Point 6 is read with 0020 decision 7. Result-changing transformations are governed by 0020 decision 8 and 0022. |
| [0004](0004-knc-registers-and-scalar-abi.md) | Registers and scalar FP ABI | Live, amended | Point 2 is amended by 0005 and 0007. Vector arguments are added by 0014. Point 7 (the M1 budget) is historical. |
| [0005](0005-knc-packed-vector-modes.md) | Packed vector modes | Live, amended | Point 6 is amended by 0014. V16QI and V16HI are transport-only (0008 point 7). |
| [0006](0006-portable-shared-i386.md) | Portable shared i386 code, x86 identity | **Live** | None. Reaffirmed by 0020 amendment 2 and 0021. |
| [0007](0007-knc-masks.md) | Masks | Live, amended | Point 7's profitability paragraph is superseded by 0009 amendment 1 point 9. |
| [0008](0008-knc-data-movement.md) | Data movement | Live | Probe-conditional clauses are resolved by its own amendments. |
| [0009](0009-knc-tuning-model.md) | Tuning model | Live, amended | Single-thread priority is lowered by 0020 decision 2. Its rules stand. |
| [0010](0010-knc-measurement-protocol.md) | Measurement protocol | Live, amended | Within its own amendments: amendment 2 replaces items 3 and 4 of amendment 1. |
| [0011](0011-knc-vector-math-names.md) | Vector math names, copied sources | Partly superseded | Point 3 (calling convention, binding) is replaced by 0014 decisions 1-2. Point 2 is narrowed by 0014 amendment 2. Point 4 is done (S10-02). Points 1-2 are live. |
| [0012](0012-knc-malloc-arena-default.md) | malloc arena default | Live, amended | Its own amendment 1. |
| [0013](0013-knc-intrinsics-clean-room.md) | Intrinsics clean room | **Live** | None. Reaffirmed by 0018, 0019 and 0020. |
| [0014](0014-knc-vector-abi-and-vmath-binding.md) | Vector ABI and vmath binding | Live, amended | Its own amendments. |
| [0015](0015-m4-scoring-and-measurement.md) | M4 scoring and measurement | Live (protocol), historical (M4) | M4 is accepted (2026-11-16). Its timing protocol is still inherited by 0016 and the corpus tools. |
| [0016](0016-m5-definition.md) | M5 definition | Live, amended | Demoted to the engineering control by 0017 amendment 1. Still frozen as written. |
| [0017](0017-whole-card-metric.md) | Whole-card metric | Live, amended | Amendment 1's route into `-mphinix` and its headline row are replaced by 0021 points 4-5. Rule 4 (small-input 5%) is live and is the Milestone B gate. |
| [0018](0018-s17-llm-edition-scope-and-numerics.md) | LLM edition | Live, rescheduled | Sprint 18 (owner 2026-11-29, consultant's order; 0024 decision 7). Ticket ids keep S17-nn. |
| [0019](0019-s16-evidence-based-single-thread-work.md) | S16 single-thread work | Partly superseded | Decision 5 (the P1-P4 priority list) is replaced by 0020 decision 2; decision 1 (general single-thread goal) by 0024 for new work. The 14-point acceptance protocol is live for in-flight tickets (S15-54, S16-61). |
| [0020](0020-automatic-whole-card-acceleration.md) | Automatic whole-card acceleration | **Live**, direction | Consolidated 2026-11-28: amendments 1-4 are folded into decisions 1-11. Its "Former references" table maps the old citations. |
| [0021](0021-phinix-intelligent-accelerator-mode.md) | `-mphinix` identity | **Live** | Point 2's parallel-reduction rule is read with 0022 (category B needs explicit opt-in). |
| [0022](0022-numerical-transformation-categories.md) | Numerical transformation categories A/B/C | **Live** | Category B activation is through existing GCC options (0023). |
| [0023](0023-gcc-compatibility-zero-additional-learning.md) | GCC compatibility and zero additional learning | **Live** | None. |
| [0024](0024-bottleneck-driven-single-core-work.md) | Single-core work driven by application bottlenecks | **Live** | None (newest). Replaces 0019's general single-thread goal for new work. |
