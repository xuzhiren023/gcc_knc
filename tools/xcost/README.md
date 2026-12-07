# KNC Tier-0 cost report

From the project root, run the three hand-described STREAM records through the CLI.

```text
python -m tools.xcost tools/xcost/examples/workload.json tools/xcost/examples/implementation.json tools/xcost/examples/execution.json --knc-machine docs/research/knc-machine.yaml --json report.json --markdown report.md
```

JSON goes to stdout and Markdown to stderr when the corresponding output path is omitted.
The JSON includes the original records, the selected machine rows with their evidence,
and the source locations of derived results. The examples describe a scenario.

## Records

Workload regions have a common name across the three inputs. Each workload region gives
its total logical `iterations` and whether those iterations are `parallel`. A serial
region uses one worker. Distributable work balances across the active team. Include
all visits in iteration counts. Workload `visits` (default 1) counts team events.
Execution `regions[NAME].state` and `regions[NAME].team` override individual program
defaults, so one report can account for different adaptive teams.

The implementation gives mandatory counts per logical iteration in `per_iteration`.
Specify every resource the scenario prices. Omit inapplicable resources and use JSON
`null` for an applicable resource whose count is unknown. An empty work description,
an unknown resource, or an absent applicable rate leaves the forecast unknown.

| Count | Unit and applicability |
| --- | --- |
| `issue_bundles` | Legal bundles. Both thread issue spacing and core issue capacity constrain service. |
| `fp_vector_ops` | Vector arithmetic instructions of the classes covered by the VPU arithmetic rate. |
| `load_store_ops` | Load/store operations of the class covered by the supplied ceiling. |
| `gather_one_line`, `gather_sixteen_lines` | Completed gathers matching the machine file's characterized endpoints and thread density. |
| `gathers` | Other disjoint gathers with an explicit completion ceiling. |
| `l1_bytes`, `l2_bytes`, `memory_bytes` | Bytes serviced at each level under the ceiling's traffic convention. |
| `vector_chain_steps` | Sequential vector arithmetic steps on the critical path. |
| `call:NAME` | Calls to a named function. Its body is excluded from the other counts. |

Execution selects `KNC 7120`, active cores, threads per core, placement, page backing,
timing boundary and clock. Select `1.238 GHz` or `turbo on`. Turbo cycle-based terms
need a separately sourced `state.core_clock` object with `ghz`. The turbo TSC rate
cannot supply core GHz. For the STREAM case 3 full-kernel rate, select `memory_pattern`
`triad_useful_ngo` on the implementation region and the matching full-card team,
spread placement, huge pages and the fixed clock. This forecast already includes in-core work.

In the execution record, `pattern_ceilings[PATTERN][RESOURCE]` supplies the
`per_second` rate for all active workers together. The implementation's
`memory_pattern` selects the row. Once a resource has pattern-specific rates,
a missing pattern gives unknown. The older `ceilings[RESOURCE]` shorthand works
when all regions using that resource have one pattern. Each ceiling must match
clock, cores and threads per core, plus any specified placement or page condition.
Use `library_costs[NAME].seconds_per_call` for one service cost per named function.
These parameters require `kind` (`microbenchmark` or `document`) and a `source`
giving the file and line or document and page. Both ceilings and library costs require
a matching `clock`. Library costs also require matching cores, threads per core
and placement. A list of rows for one function or ceiling can cover multiple
team configurations. Exactly one applicable numeric row supplies the price.
Achieved microbenchmark rates contribute only to the scenario.
For a full-kernel bandwidth, specify `coverage: "full_kernel"`. Use a documented
upper rate or minimum service time for a floor.

## Time accounting

The region floor is the largest known mandatory term in seconds. Missing terms mark a
known floor partial. The KNC scenario takes the largest in-core constraint, then adds
L1–L2 transfer, memory transfer and disjoint library service. L1 service is in-core.
An achieved full-kernel rate covers the loop body, including its transfers.
The program sums known regional floors and reports the count of wholly unpriced regions.
Each visit to a parallel region incurs its `team.fork_join_seconds` and
`team.imbalance_seconds`. Imbalance is a declared scenario input per visit.
Team efficiency is balanced body time divided by time including those charges.
The program forecast adds the exclusive regions and the two execution terms
`startup_seconds` and `io_seconds`. Each charge is a sourced object with `seconds`,
or a literal zero for a boundary that excludes the cost. Missing charges remain unknown.

Optional `measurement.seconds` is observed wall time over the same boundary.
The signed residual subtracts the accounted forecast from that measurement. With
incomplete inputs, reconciliation names the unsupported work and uses only complete
regions and known overheads in its accounted subtotal. Measurements never set a ceiling.

## Regional examples

- **HPCG SpMV** selects `memory_pattern: "indirect_rows"` and a rate in `pattern_ceilings.indirect_rows.memory_bytes`.
- **HPCG SYMGS** gives the workload a total number of sequential `levels`.
  Implementation `"per_level": {"vector_chain_steps": 10}` describes ten dependent steps
  on each level's critical worker. Different resources on the path overlap by maximum.
  Use `per_iteration` for balanced work. If a term occurs in both sets of counts,
  the report prefixes its path contribution with `per_level:`.
- **NPB-EP** can count `rng_divides` with
  `"term_costs": {"rng_divides": {"row": "x87_dependency", "key": "divide", "scale": "chain", "threads_per_core": 1}}`.
  A dotted key selects a nested value. Scale by `core` or `worker` for divisible service,
  `card` for aggregate service, or `chain` for a recurrence. Characterization ticks
  convert to cycles at the characterization core/TSC ratio, then to seconds at the
  selected core clock. Absolute service times and bandwidths retain their measured state.
- **STREAM** uses the three example files above. Executable examples of all four shapes are in `tests/tools/test_xcost_regions.py`.

Independent iterations pay a complete chain on the busiest worker in the scenario.
An explicit `dependent_iterations: true` prices one sequential recurrence across iterations.
Legacy serial regions default to sequential iterations.

## Runtime rows and intervals

Set `runtime_table` to `tools/xcost/machines/knc-7120-runtime.json` relative to the invocation directory.
For EP, `"library_costs": {"log": {"runtime": "libm.x87.log"}}` prices `call:log` at the recorded
clock and density. The S16-243 process rows match clock independently of the region teams.
Measured runtime rows carry `clock_khz` as well as the turbo state.

Use `{"runtime": "omp.fork_join"}` for a team-size-specific fork/join charge or
`"term_costs": {"sync": {"runtime": "omp.barrier"}}` to count barrier events.
Full autopar visit terms include the probe body. A team charge subtracts its serial baseline,
divided by team size on the fork path under the balanced-work assumption.
Unmeasured sizes and paths have unknown cost.

Scalar machine parameters can instead give min/median/max. Region and program forecasts report
median seconds and `interval_80`, the 10th and 90th percentiles under piecewise-linear interpolation.
Service times rise together as capacities fall. Runtime team, visit and process extrema span nine repeats.
For libm, extrema span repeat ranges across retained cores and the center is the median of core medians.
The scenario treats these extrema as distribution endpoints. Empirical coverage requires validation under ADR-0026.
