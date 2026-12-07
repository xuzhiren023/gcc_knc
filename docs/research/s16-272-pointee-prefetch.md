# S16-272: one-level pointee prefetch (result: default off)

Pass: `tree-ssa-loop-prefetch.cc`, `--param=knc-pointee-prefetch=1` (default 0). Integer-index and pointer (range-for)
walks of a unit-stride pointer array; prefetches `*a[i+d]` (second line when size > alignment); the future index is
clamped to n - 1, so the extra load stays inside the array. d = clamp(ceil(6 x l2-distance / body time), 2, 16).

Card, boot 36cc7bae, Turbo, all outputs exact:
| Job | Base | New | Ratio |
|---|---|---|---|
| walk kernel (48 MiB pointees, guard page) | 0.267-0.271 s | 0.037-0.038 s | 7.1x |
| C1 product run, workers=120 (batch 3) | 11.725 s | 11.858 s | 0.989x |
| G4 (batch 3) | 1.3427 s | 1.3414 s | neutral |
| C1 serial, workers=1 (batch 4) | 12.638 s | 12.471 s | 1.013x (5 of 5 rounds faster) |
The first C1 build (batch 2, 1.002x) did not fire in `Program::NumResiduals`: a range-for over a vector steps a pointer;
fixed afterwards. Gate 1.05x on C1 not met. Pointer walks fire only when the PHI step equals the loaded pointer size and the offset is zero (`q += 2` reading `q[1]` is rejected).

Builds: walk kernel ran on 41805de0ba7; C1 batch 3/4 and G4 ran on the pointer-walk build 0e2299fec74; the fire counts below are from 0e2299fec74. The final code (c343b21345d) adds only the legality fix and is not card-measured. 0.989x at 120 workers is a small regression, not noise.

Fire counts (-fopt-info, build 0e2299fec74): C1 62 sites in 9 files (incl. `program.cc:485`), G4 23 in 5 (HPIPM tree-QP,
`ocp_nlp_common` setup), C5 7 in 2 (libstdc++ headers only); N stratum not built.

Why it missed (S16-281, `.work/S16-281` note at a91bc910, `docs/research/s16-281-staggered-prefetch.md`): the Evaluate lambda is out of
line and the per-block loop (about 55% of the C1 profile) only calls it, so no loop holds both the pointer load and `i` and the pass cannot
match it. In `NumResiduals` it emits the same prefetch as hand `l1`, and `l1` itself gave only 1.047x on this build (the pass 1.010x), so
coverage alone could not reach 1.05x; the 1.077x of S16-268 did not transfer.
Legality (param on): the index clamp assumes the loop reaches n - 1, so the pass needs the START < END entry test (integer form), clamps a
pointer walk from below, and accepts calls only when every callee is const/pure, non-looping and nothrow (a noreturn, longjmp or throwing call would break the clamp).
T1: prefetch group passes; full T1 shows only the known reds S16-258, S16-259, S16-260.
