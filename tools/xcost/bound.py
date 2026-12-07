"""Conditional floors and serial-transfer scenarios for exclusive KNC regions."""
from operator import mul, sub

from .parameters import Parameters, TEAM, load_runtime, number
from .profile import known, machine_point, machine_profile, rates
from .records import location


FLOOR = "conditional floor"
SCENARIO = "scenario estimate"


def quantity(value, kind, sources, *, unit="seconds", partial=False):
    status = "unknown" if value is None else ("partial" if partial else "known")
    return {unit: value, "class": kind, "status": status,
            "provenance": list(dict.fromkeys(sources))}


def sources_of(items):
    return list(dict.fromkeys(src for item in items for src in item["provenance"]))


def add(items, kind):
    values = [item["seconds"] for item in items]
    total = sum(values) if values and None not in values else None
    return quantity(total, kind, sources_of(items),
                    partial=any(item["status"] == "partial" for item in items))


def charge(value, key, source, params, state, *, units, count=1, refs=()):
    # A literal zero declares that this boundary excludes the event.
    if type(value) in (int, float) and value == 0:
        seconds, sources = 0, []
    else:
        seconds, sources = params.read(value, "seconds", key, state, units=units, net_visit="ns/visit" in units)
    return quantity(0 if count == 0 else known(mul, seconds, count), SCENARIO, [source, *refs, *sources])


def external_cost(name, execution, pattern, ref, params):
    state = execution["state"]
    if name.startswith("call:") and name[5:]:
        path = ("library_costs", name[5:])
        entries = (execution.get(path[0]) or {}).get(path[1])
        if entries is None and name in (execution.get("term_costs") or {}):
            return None
        field, required, units = "seconds_per_call", TEAM, ("ns/call",)
    else:
        path = ("ceilings", name)
        ceilings = execution.get("ceilings") or {}
        patterns = execution.get("pattern_ceilings") or {}
        if any(name in rows for rows in patterns.values()):
            path = ("pattern_ceilings", pattern, name)
            ceilings = patterns.get(pattern, {})
            if name not in ceilings:
                return None, [ref("pattern_ceilings")], {}
        elif name in ceilings and name in execution["ambiguous_ceilings"]:
            return None, [ref("ceilings", name)], {}
        if name not in ceilings:
            return None
        entries = ceilings[name]
        field, required, units = "per_second", TEAM[:3], ()
    matched = []
    refs = [ref(*path)]
    for entry in entries if isinstance(entries, list) else [entries]:
        value, sources = params.read(entry, field, name, state, required=required, units=units)
        refs.extend(sources)
        if value is not None:
            cost = 1 / value if field == "per_second" else value
            matched.append((cost, [ref(*path), *sources], entry))
    if len(matched) > 1:
        raise ValueError(f"{name}: overlapping machine parameters for {state}")
    return matched[0] if matched else (None, refs, {})


def forecast_region(overlap, terms, complete):
    if overlap != "serial_transfers":
        raise ValueError(f"unsupported overlap rule {overlap!r}")
    values = {name: term["seconds"] for name, term in terms.items()}
    seconds = None
    if complete:
        # Issue, FP, load/store and recurrence constrain the same body.
        # Transfers and disjoint calls serialize with that in-core envelope.
        gather = sum(t for name, t in values.items() if terms[name]["service"] == "gather")
        chain = sum(t for name, t in values.items() if terms[name]["service"] == "chain")
        core = max(gather, chain, max((t for name, t in values.items() if terms[name]["service"] == "core"), default=0))
        kernel = max((t for name, t in values.items() if terms[name].get("coverage") == "full_kernel"
                      or terms[name]["service"] == "level"), default=0)
        transfers = sum(t for name, t in values.items() if terms[name]["service"] == "transfer"
                        and terms[name].get("coverage") != "full_kernel")
        calls = sum(t for name, t in values.items() if terms[name]["service"] == "serial")
        seconds = max(kernel, core + transfers) + calls
    return quantity(seconds, SCENARIO, sources_of(terms.values()))


def evaluate_region(name, work, build, execution, profile, locations, params):
    def wref(*keys):
        return location(locations, "workload", "regions", name, *keys)

    def bref(*keys):
        return location(locations, "implementation", "regions", name, *keys)

    def eref(*keys):
        if keys[0] in override and len(keys) > 1 and keys[1] in override[keys[0]]:
            return location(locations, "execution", "regions", name, *keys)
        return location(locations, "execution", *keys)

    override = (execution.get("regions") or {}).get(name, {})
    execution = {**execution, **{k: {**(execution.get(k) or {}), **override.get(k, {})}
                                 for k in ("state", "team")}}
    parallel = work.get("parallel")
    if parallel is not None and type(parallel) is not bool:
        raise ValueError(f"{name}: parallel must be true, false or null")
    dependent = work.get("dependent_iterations", parallel is False)
    if type(dependent) is not bool:
        raise ValueError(f"{name}: dependent_iterations must be true or false")
    trips = number(work.get("iterations"), "iterations", integer=True)
    visits = number(work.get("visits", 1), "visits", integer=True)
    levels = number(work.get("levels"), "levels", integer=True)
    state = execution["state"]
    if parallel is False:
        state.update(cores=1, threads_per_core=1)
    pattern = build.get("memory_pattern")
    costs, workers = rates(profile, execution, parallel, pattern, eref, params)
    terms, unsupported = {}, []
    amounts = build.get("per_iteration") or {}
    per_level = build.get("per_level") or {}
    if per_level:
        path_costs, _ = rates(profile, execution, parallel, pattern, eref, params, path_worker=True)
    if not amounts and not per_level:
        unsupported.append("missing region work")
    if parallel is None:
        unsupported.append("missing parallel structure")
    if trips is None and amounts:
        unsupported.append("missing iteration count")
    counts = [(key, False) for key in amounts] + [(key, True) for key in per_level]
    for key, on_path in counts:
        lookup = execution
        if on_path and not key.startswith("call:"):
            lookup = dict(execution, state=dict(state, cores=1, threads_per_core=1))
        external = external_cost(key, lookup, pattern, eref, params)
        table = path_costs if on_path else costs
        cost, refs, rate = external if external is not None else table.get(key, (None, [], {}))
        declaration = (execution.get("term_costs") or {}).get(key, {})
        chain = (key == "vector_chain_steps" or "assumed_chain_cycles" in declaration
                 or ("row" in declaration and declaration.get("scale", "chain") == "chain"))
        calls = key.startswith("call:") or rate.get("per_worker")
        repeats = trips
        if on_path:
            repeats = levels
        elif calls or (chain and not dependent):
            # Each balanced batch completes a whole chain, even a short final batch.
            repeats = known(lambda n, w: (n + w - 1) // w, trips, workers)
        count = known(mul, repeats, number((per_level if on_path else amounts)[key], key))
        refs = [wref("parallel"), eref("machine"), *refs]
        if not on_path:
            refs.extend([wref("iterations"), bref("per_iteration", key)])
            if chain:
                refs.append(wref("dependent_iterations"))
        else:
            refs.extend([wref("levels"), bref("per_level", key)])
        if external is not None:
            refs.extend([eref("state", field) for field in TEAM])
        if key == "memory_bytes" or "pattern_ceilings" in execution:
            refs.append(bref("memory_pattern"))
        seconds = known(mul, count, cost)
        if count == 0 and (key in costs or external is not None):
            seconds = 0
        if seconds is None:
            unsupported.append(f"{key}: unknown work or applicable machine cost")
        full_kernel = rate.get("coverage") == "full_kernel"
        scenario_only = (full_kernel or "runtime" in rate or rate.get("kind") in ("microbenchmark", "assumption")
                         or (chain and not dependent and not on_path))
        if on_path:
            service = "level"
        elif key.startswith("call:") or rate.get("service") == "serial":
            service = "serial"
        elif chain:
            service = "chain"
        elif key in ("gathers", "gather_one_line", "gather_sixteen_lines"):
            service = "gather"
        elif key in ("l2_bytes", "memory_bytes") or full_kernel:
            service = "transfer"
        else:
            service = "core"
        if on_path and key in terms:
            key = "per_level:" + key
            while key in terms or key in amounts or key in per_level:
                key = "per_level:" + key
        terms[key] = quantity(seconds, SCENARIO if scenario_only else FLOOR, refs)
        terms[key]["service"] = service
        if full_kernel:
            terms[key]["coverage"] = "full_kernel"

    body = forecast_region(profile["overlap"], terms, not unsupported)
    for key, term in terms.items():
        if term["class"] == SCENARIO:
            unsupported.append(f"{key}: no defensible floor supplied")
    priced = [key for key, term in terms.items() if term["class"] == FLOOR and term["seconds"] is not None]
    dominant = max(priced, key=lambda k: terms[k]["seconds"]) if priced else None
    floor = quantity(terms[dominant]["seconds"] if dominant else None, FLOOR,
                     sources_of(terms[k] for k in priced), partial=bool(unsupported))
    team = {}
    if parallel is not False:
        costs = execution.get("team") or {}
        for key in ("fork_join_seconds", "imbalance_seconds"):
            team[key] = charge(costs.get(key), key, eref("team", key), params, state,
                               units=("ns/event", "ns/visit"), count=visits,
                               refs=[wref("visits"), *(eref("state", k) for k in TEAM)])
            if team[key]["seconds"] is None:
                unsupported.append(f"team.{key}: unknown")
    forecast = add([body, *team.values()], SCENARIO)
    # Fraction of balanced useful time retained after team overhead.
    efficiency = known(lambda t, wall: t / wall if wall else None,
                       body["seconds"], forecast["seconds"])
    assumptions = [*execution.get("assumptions", []), *work.get("assumptions", []),
                   *build.get("assumptions", []),
                   "Distributable work balances across the team. Chain counts describe sequential steps on the critical path.",
                   "L1 service overlaps issue. Full-kernel rates include in-core service. Transfer-only costs add to in-core time."]
    return {"terms": terms, "dominant": dominant, "floor": floor, "body": body,
            "team": team, "forecast": forecast, "assumptions": assumptions,
            "team_efficiency": quantity(efficiency, SCENARIO, forecast["provenance"], unit="ratio"),
            "unsupported": unsupported}


def evaluate(workload, implementation, execution, *, knc_machine, locations=None):
    """Evaluate the median and the two central-80% scenario endpoints."""
    locations = locations or {}
    capture = (execution.get("measurement") or {}).get("source")
    runtime = load_runtime(execution.get("runtime_table"), capture)
    profile = machine_profile(knc_machine, (execution.get("term_costs") or {}).values(), capture)

    def scenario(rank):
        params = Parameters(rank, runtime, capture)
        return evaluate_scenario(workload, implementation, execution, machine_point(profile, rank), locations, params)

    report = scenario(0.5)
    for rank in (0.1, 0.9):
        endpoint = scenario(rank)
        for name, region in report["regions"].items():
            region["forecast"].setdefault("interval_80", []).append(endpoint["regions"][name]["forecast"]["seconds"])
        report["total"]["forecast"].setdefault("interval_80", []).append(endpoint["total"]["forecast"]["seconds"])
    report["profile"] = profile
    if runtime:
        report["profile"]["runtime_costs"] = runtime
    report["assumptions"].append("Scenario quantiles interpolate from min through median to max. "
                                 "Service times rise together as capacities fall.")
    return report


def evaluate_scenario(workload, implementation, execution, profile, locations, params):
    work = workload.get("regions") or {}
    builds = implementation.get("regions") or {}
    if (set(builds) | set(execution.get("regions", {}))) - set(work):
        raise ValueError("region absent from the workload")
    ambiguous = set()
    for key in execution.get("ceilings") or {}:
        patterns = {b.get("memory_pattern") for b in builds.values()
                    if key in (b.get("per_iteration") or {}) or key in (b.get("per_level") or {})}
        if len(patterns) > 1:
            ambiguous.add(key)
    regional_execution = dict(execution, ambiguous_ceilings=ambiguous)
    regions = {name: evaluate_region(name, region, builds.get(name) or {}, regional_execution,
                                     profile, locations, params) for name, region in work.items()}
    overhead = {}
    unsupported = [f"{name}: {reason}" for name, region in regions.items()
                   for reason in region["unsupported"]]
    if not regions:
        unsupported.append("missing workload regions")
    for key in ("startup_seconds", "io_seconds"):
        entry = execution.get(key)
        count = number(entry.get("count", 1), key) if isinstance(entry, dict) else 1
        overhead[key] = charge(entry, key, location(locations, "execution", key), params,
                               execution["state"], units=("ns/process",) if key == "startup_seconds" else ("ns/MB",),
                               count=count)
        if overhead[key]["seconds"] is None:
            unsupported.append(f"{key}: unknown")
    phases = [r["forecast"] for r in regions.values()]
    modeled = add(phases, SCENARIO)
    forecast = add([modeled, *overhead.values()], SCENARIO)
    floors = [r["floor"] for r in regions.values() if r["floor"]["seconds"] is not None]
    floor = add(floors, FLOOR)
    floor["unpriced_regions"] = len(regions) - len(floors)
    if floors and floor["unpriced_regions"]:
        floor["status"] = "partial"
    total = {"floor": floor, "forecast": forecast, "overhead": overhead}
    if execution.get("measurement") is not None:
        measurement = execution["measurement"]
        seconds = number(measurement.get("seconds"), "measured wall seconds")
        refs = [location(locations, "execution", "measurement", "seconds")]
        if measurement.get("source"):
            refs.append(measurement["source"])
        total["measurement"] = quantity(seconds, "measurement", refs)
        # Only complete exclusive phases and known overheads enter reconciliation.
        accounted = [item for item in [*phases, *overhead.values()] if item["seconds"] is not None]
        subtotal = sum(item["seconds"] for item in accounted)
        total["accounted"] = quantity(subtotal, SCENARIO, sources_of(accounted),
                                      partial=forecast["seconds"] is None)
        total["residual"] = quantity(known(sub, seconds, subtotal), "measurement minus scenario estimate",
                                     [*refs, *sources_of(accounted)], partial=forecast["seconds"] is None)
        if seconds is not None and floor["seconds"] is not None and seconds < floor["seconds"]:
            unsupported.append("Measured wall time is below the floor. Check work, ceilings and timing boundary.")
    return {"records": {"workload": workload, "implementation": implementation, "execution": execution},
            "profile": profile, "regions": regions, "total": total,
            "assumptions": ["Regions are exclusive and sequential. Startup and I/O are outside all regions."],
            "unsupported": unsupported}
