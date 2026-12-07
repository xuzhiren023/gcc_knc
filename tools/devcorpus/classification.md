# Missed-optimization classification

Run against an S16-148 JSON ledger.

```
python tools/devcorpus/classify.py ledger.json --output classified.json
```

Each source-loop key gets one primary result. Evidence of vectorization,
parallelization, unrolling, or coverage by a parallel outer loop gives
`optimized`. A loop removed as a non-loop gets `eliminated`. If both appear
across instances, the surviving optimized instance takes precedence.

S16-191 supplies pass names and raw refusal lines in each arm's `reasons`.
For remaining loops, the earliest blocking pass determines the primary miss
bucket. Within a pass, explicit refusals take priority over supporting messages.
The S and L arms supply vector evidence. V5 records the cost refusal even when
x64 evidence is unavailable. P4 includes failed scalar independence checks.

Use `kind: "non_loop"` for L0 rows. `exclusive_seconds` supplies the time for
the primary-bucket percentages. Inclusive time stays on the original rows.
The gate uses `unclassified_percent`, the percentage of missed located loops
assigned U. `optimized` and `eliminated` have their own counts. `unlocated`
counts refusal records without a source-loop key and sits outside the gate.
`no_parloops_verdict` counts located L-arm sites with that collector status.
Those sites can still receive a primary bucket from their vector evidence.

`buckets.json` is the source of the reason wording for S16-121. An empty
pattern list means no specific refusal for that bucket has been established in
the frozen evidence inspected so far. A null off-the-shelf field means the
audits did not establish shipment for that mechanism.

The default `hsf-pairs.tsv` records checked scalar/SIMD siblings and Wave 0
build choices from the S16-126 report. Add reviewed sites with `--hsf-pairs`.
When the S16-117 path table is ready, pass its program IDs and build paths as a
JSON object using `--simd-paths`. The build paths are `scalar`, `simd`, and
`simde`. A program's selected SIMD build path takes precedence over the
provisional build choice for a source pair.

## Frozen Wave 0 result

On the S16-191 S/L ledger for compiler `4baa063d400`, taxonomy version 3
identified 23,783 optimized and 8,176 eliminated loops among 99,861 located
loops. Of the 67,902 missed located loops, 614 were U (0.904%), below the 10%
gate. There were 27,138 unlocated records. All ten reviewed HSF sites matched.
The 46-program figures use counts because S16-149 timings were unavailable.
`.work/_shared/S16-147/` contains `classified.json`, `coverage.tsv` by program,
and `remaining-u.tsv` with the ten most frequent messages on located U loops.
Each message counts once per loop and a loop may carry more than one message.
