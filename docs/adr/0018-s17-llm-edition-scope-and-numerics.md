# ADR-0018: S17 LLM edition - an opt-in KNC backend for llama.cpp, and the LLM numerical contract

**Status:** Accepted 2026-11-27 (owner: "adopt both recommended options for llm and same for ticket order").
**Amended 2026-11-28 (owner: "Milestone c run before s17"):** the LLM edition runs in sprint 18, after ADR-0020 Milestone C. Scope and numerics are unchanged, and tickets keep their S17-nn ids.
**Amended 2026-11-29 (owner: "Move all milestone b/c to sprint 17, original s17/18 become 18/19"):** the LLM edition is sprint 19. Ticket ids stay S17-nn.
**Amended 2026-11-29 later (owner: "Use consultant's order", ADR-0024 decision 7):** the LLM edition is sprint 18, right after S17. Ticket ids stay S17-nn.
**Does not change:** ADR-0013 (clean room; PR 6440 is a baseline only), ADR-0014 (vector ABI and vmath binding),
ADR-0017 (whole-card metric).
**Source:** `.work/_shared/llm-opt-codex/INVENTORY.md` (owner-choices table) and `INVENTORY-2.md` (gap account,
engine design point, ticket order); escalation on S17-01, 2026-11-27 05:50 EST.

## Why

S17's goal (owner, 2026-11-27) is every local-LLM operation limited by the card's hardware ceiling. Inventory
round 2 shows the compiler alone, on unmodified llama.cpp, tops out near Mistral-7B 0.4 decode tok/s, below the
2024 hand port (0.64) and about 1% of the decode roof (~36.9 tok/s at 186 GB/s). The design point (80% of measured
read bandwidth on decode, 32% of FP32 peak on prefill: Qwen3.5-0.8B 294 D / 733 P, Mistral 29.5 D / 54 P tok/s)
needs a resident compact weight layout, token-tiled prefill and a persistent scheduler that llama.cpp's generic
CPU path does not expose.

## Decision

1. **Two scoreboards.** (a) Unmodified llama.cpp at the pinned revision, built by GCC-KNC: the compiler's own
   score; compiler-only tickets (S17-01, S17-02) keep improving it. (b) The same llama.cpp revision plus an opt-in
   GGML KNC backend: the S17 engine score. Both are always reported; (b) never replaces (a).
2. **The backend.** Independently written per ADR-0013 (no PR 6440 or vendor code), kept in this repository under
   `contrib/knc-ggml/`, built only when requested. It may repack weights at load time, fuse operators, own its
   thread pool and scratch, and fall back to the generic CPU path for anything unsupported. The original GGUF
   files always load unchanged; no new on-disk format.
3. **Numerical contract.**
   - The compiler stays exact: no change to the language's FP semantics by default (unchanged rule).
   - Integer steps (quantized dot products, nibble/bit-plane unpack, integer sums) are bit-exact against the
     reference everywhere, compiler and backend.
   - In the backend only, FP operations may differ from the reference within llama.cpp's own per-operator test
     tolerances (`test-backend-ops`), plus fixed-prompt checks of logits (and Qwen recurrent state) against the
     pinned reference at fixed seed. FMA, regrouping and online softmax merges are allowed there only.
   - New quantization formats, lossy or lower-precision KV cache, changed context semantics or sampler
     distribution need a separate model-level quality gate and the owner's sign-off.
4. **Ticket order** follows INVENTORY-2 section 3: price the baseline (S17-06), compact full-model matrix
   replay (S17-07), token-tiled prefill (S17-08), persistent layer scheduling and state (S17-09), then the
   measured-bottleneck loop (S17-10); compiler tickets S17-01 (Q4_0) and S17-02 (Q5_K/Q6_K) run in parallel.
   Gates: 35% R / 8% F, then 55% R / 20% F, then 80% R / 32% F, each measured end to end before the next is funded.

## Consequences

- Work that only adds factors to the generic scalar path and that the engine replaces is not funded (INVENTORY-2
  rule); S14-08, S14-28, S15-35 and S15-42 are inputs to S17-07, not separate work.
- Each backend change reports both scoreboards and the share of the roof, against the hand port where it applies.
