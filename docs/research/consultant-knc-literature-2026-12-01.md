# KNC and IMCI optimization literature: consultant review, forwarded by the owner on 2026-12-01

Owner: "Review this consultant's opinion and add in future sprint after milestone c convluded accordingly."
This is condensed as received. It is input for review, not an adopted decision.

## Thesis

- The remaining opportunity is reducing the cost of getting data into useful vector lanes, discovering SIMD parallelism in irregular computations, and coordinating vectorization with thread-level execution. Conventional instruction tuning is not the opportunity.
- Successful KNC optimization comes from reorganizing computation and data before instruction generation.
- Recommended central themes for S20: data movement, packing elimination and irregular vectorization.

## Papers and proposed placement, by section

**1. Compiler research**
- 1.1 Aleen et al. 2017-18, IJPP, DOI 10.1007/10766-016-0485-7. Grouping adjacent gathers and scatters, and combined stencil accesses. Up to 25% on KNC. Proposed for S20, after auditing GCC's existing load grouping and permutation capabilities.
- 1.2 Huo, Ren and Agrawal, ICS 2014. Runtime SIMD parallelization of irregular code: data reorganization, masked control flow, combined SIMD and multicore scheduling. Uses a special API. Proposed for S20, with runtime parts in conditional S21.
- 1.3 Tian et al. 2015, DOI 10.1155/2015/269764. ICC's KNC vectorizer: short loops, masked tails, alignment, multidimensional vectorization, vector functions. Mostly overlaps completed work. Use it for an ICC capability comparison: vector-function cloning, and safe padding and alignment proofs.
- 1.4 Höhnerbach, Wende and Krizikalla 2016. Dynamic SIMD lane scheduling, which refills finished lanes. The KNC version cannot rely on KNL compress/expand. S20 research, if real coverage exists.

**2. Memory access and data movement**
- 2.1 Ma et al. 2015 (Intel). Non-contiguous access: hybrid vectorization across and within iterations, and contiguous loads plus in-register rearrangement instead of gathers. 25-40% over ICC on MD kernels. Same mechanism family as 1.1. Very high priority for S20.
- 2.2 Multi-stage coordinated prefetching, ICS 2014, DOI 10.1145/2597652.2597660. ROSE implementation; 1.55x geomean over hardware prefetch and 1.30x over ICC on Xeon Phi. Audit the existing two-level prefetch first.
- 2.3 Krishnaiyer et al. 2013. ICC prefetch and streaming-store generation. Non-temporal stores rarely fire without a known large trip count; idea: choose temporal or non-temporal stores by a runtime guard.
- 2.4 Hadade et al. Software prefetching for unstructured-mesh CFD: distance autotuning, cache destination, layout. 1.99x full application on KNC. S19, if it targets measured bottlenecks.
- 2.5 ISPASS 2015. Interaction of hardware and software prefetch. Supporting material for the cost model and digital twin.

**3. Autoparallelization and runtime**
- 3.1 Park et al. 2015, HPCG, DOI 10.1177/1094342015593157. Dependency-preserving Gauss-Seidel plus fusion of Gauss-Seidel with SpMV. Multicolor reordering on coarse levels changes the numerics. The new mechanism is phase fusion, investigated after integration.
- 3.2 Elafrou, Goumas and Koziris 2017. Input-adaptive SpMV, 2.2x over MKL on average. Adaptive selection, low-overhead inspection, reuse. High priority for conditional S21.
- 3.3 Rodchenko et al. 2015. Barriers on KNC's ring and distributed tag directories. Compare with our libgomp only if profiling shows barriers matter.
- 3.4 Dolbeau 2014. Barrier address selection, about 15% lower latency. Low priority.
- 3.5 JPDC 2018. Fine-grained scheduling of complementary phases on many-core (query processing). S21 research backlog.

**4. Irregular, integer and branch-heavy code** (the N/C/G/B classes)
- 4.1 Polychroniou, Raghavan and Ross, SIGMOD 2015, DOI 10.1145/2723372.2747645. SIMD selection and filtering, hash tables, partitioning, sorting and joins, including KNC. Up to 10x. Very high research value for S20, but automatic recognition is substantial work.
- 4.2 Jha et al. 2015. Hash joins on KNC. Medium to high.
- 4.3 TPDS 2019. Vectorized BFS on KNC, about 1.3-1.37x. Medium.
- 4.4 Keliris and Maniatakos 2014. Large-integer arithmetic on IMCI is limited by missing instructions. Negative evidence relevant to SSE2 compatibility.

**5. Restructuring and code generation**
- 5.1 Hadade et al. 2019, DOI 10.1016/j.cpc.2018.07.001; GPL source. Renumbering, layout, SIMD restructuring, coloring, gathers and scatters, prefetch, SMT. 8.6x on KNC. Very high priority for S19; separate numerical reorderings.
- 5.2 Springer, Sankaran and Bientinesi 2016. TTC tensor transposition compiler. Up to 32x over ICC on KNC. Very high priority for S18/S20 packing feasibility.
- 5.3 CAMWA 2017. 3-D stencil modernization on KNC and KNL, up to 15x. High.
- 5.4 CPC 2016. Multiblock CFD on KNC, Sandy Bridge and Haswell: the best sub-vector layout matches the native SIMD width; recomputation does not necessarily help KNC. High, as a competitive reference.
- 5.5 Al Farhan, Kaushik and Keyes 2016. Unstructured aerodynamics: 5x, reaching parity with Sandy Bridge. High reference value for S19.

**6. Libraries:** Linpack on KNC (about 90% of DGEMM peak), two-pass 3D FFT (2.22x MKL), tiled Cholesky with tasks, QPACE 2, IDCT 5.82x, and LIBXSMM (historical KNC configurations) to investigate before building a new kernel generator.

**7. Modelling references:** Fang et al. 2013; memory microbenchmarking 2014; McCalpin 2014; Rahman 2013; SIMD@OpenMP 2015; the Mittal survey 2020; the PRACE MIC reports; Deslippe et al. 2015.

## Consultant's provisional gap table

| Status | Mechanisms |
|---|---|
| Substantially implemented | Conventional IMCI vectorization |
| Implemented | Masked tails and short loops (mixed profitability); alignment and peeling; two-level prefetch; streaming stores |
| Opt-in | Small-matrix 2-D vectorization |
| S17 development | Threading profitability; scratch privatization |
| Feasibility demonstrated | Gauss-Seidel scheduling |
| High remaining value | Grouped gathers and scatters; in-register layout; vectorization across calls; partial-width SLP; packing reuse; phase fusion; adaptive irregular SIMD; filtering and partitioning |
| Do not reopen | Virtual IMCI (S16-105); synthetic big core (S16-106); LUT low-bit arithmetic |

## Top 10 (consultant's judgement)

1. Aleen
2. Ma
3. Huo
4. Hadade CFD
5. TTC
6. Polychroniou
7. Tian
8. Park HPCG
9. Coordinated prefetching
10. Höhnerbach

## Directive to the lead

Run a historical KNC optimization capability audit. For each paper:
- extract the mechanism;
- confirm it is KNC, not KNL;
- record the original benchmark, contract and baseline;
- separate automatic transformations from hand rewrites;
- find the related GCC-KNC implementations and tickets;
- classify it as implemented, partial, ineffective, rejected, missing or unknown;
- estimate the remaining coverage;
- define the smallest decisive experiment;
- estimate the cost;
- recommend a sprint, the backlog, or no further work.

Priorities: grouped gather/scatter elimination, contiguous loads with in-register rearrangement, reusable packing and layout, interprocedural vector functions, partial-width SLP, phase fusion, irregular SIMD, and historically competitive workloads.

Rules:
- Preserve ADR-0003 and GCC option semantics.
- Do not reopen virtual IMCI, synthetic cores or LUT kernels without new evidence.
- No production code changes and no large native batch during the audit.

Deliver a gap matrix and at most five ranked mechanisms, refining S19-S21 rather than expanding them.
