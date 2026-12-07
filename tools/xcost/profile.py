"""Price resources from the selected rows of the KNC machine file."""
import json
from pathlib import Path
import re

from .parameters import CONDITIONS, KINDS, independent, number, point

ROWS = {
    "characterization_core_clock", "thread_issue_interval", "core_bundle_rate",
    "runner_compute_cores", "hardware_threads_per_core", "vpu_arithmetic_rate",
    "vector_arithmetic_latency", "cache_line_bytes", "l1_l2_transfer_service",
    "stream_triad_baseline_bandwidth", "characterization_tsc_clock",
    "gather_core_reciprocal_throughput_endpoints",
}


def known(function, *values):
    if None in values:
        return None
    return function(*values)


def machine_profile(path, declarations=(), capture=None):
    rows = {}
    row = None
    selected = ROWS.copy()
    for declaration in declarations:
        if declaration.get("kind", "document") not in KINDS:
            raise ValueError("term parameters require microbenchmark or document provenance")
        independent(capture, [declaration.get("source", "")])
        selected.add(declaration.get("row"))
    independent(capture, [path])
    parents = {}
    for line_no, line in enumerate(Path(path).read_text(encoding="utf-8").splitlines(), 1):
        if line and not line.startswith((" ", "#")):
            key = line.removesuffix(":")
            row = None
            if key in selected:
                if key in rows:
                    raise ValueError(f"{path}:{line_no}: duplicate {key}")
                row = rows[key] = {}
        elif row is not None and line.startswith("  "):
            indent = len(line) - len(line.lstrip())
            field, _, value = line.strip().partition(":")
            value = value.strip()
            if indent == 2:
                parents = {}
            if (field == "value" and indent == 2) or indent - 2 in parents:
                # Machine values use nested block mappings and JSON-like flow mappings.
                target = row if indent == 2 else parents[indent - 2]
                if indent == 2:
                    row["location"] = f"{path}:{line_no}"
                if value:
                    value = re.sub(r'([{,]\s*)([a-z_][a-z_0-9]*)(?=\s*:)', r'\1"\2"', value)
                    target[field] = json.loads(re.sub(r": not_emitted(?=[,}])", ': "not_emitted"', value))
                else:
                    parents[indent] = target[field] = {}
            elif indent == 2 and field in ("source", "unit", "evidence", "hardware_status", "note", "kind"):
                row[field] = json.loads(value) if value.startswith('"') else value
    for key in ROWS | rows.keys():
        if "value" not in rows.get(key, {}) or not rows[key].get("source"):
            raise ValueError(f"{path}: missing machine record {key}")
        independent(capture, [rows[key].get("source", "")])
        if rows[key].get("kind", "document") not in KINDS:
            raise ValueError(f"{path}: forbidden parameter kind for {key}")
        row = rows[key]
        unit = row.get("unit", "")
        row["clock"] = "turbo on" if "turbo on" in row.get("hardware_status", "").lower() else "1.238 GHz"
        if ("core cycle" in unit or ("TSC tick" in unit and "knc-characterization.md" in row["source"])
                or unit == "bytes per line"):
            row["clock"] = "any"
    rows["gather_core_reciprocal_throughput_endpoints"]["kind"] = "microbenchmark"
    rows["stream_triad_baseline_bandwidth"]["coverage"] = "full_kernel"
    return {"machine": "KNC 7120", "overlap": "serial_transfers", "parameters": rows}


def rates(profile, execution, parallel, traffic, ref, params, *, path_worker=False):
    """Return seconds per aggregate unit at this region's active placement."""
    rows = profile["parameters"]
    state = execution.get("state") or {}
    if execution.get("machine") != profile["machine"]:
        raise ValueError("execution must select the KNC 7120 machine")
    clock = state.get("clock")
    clock_refs = [ref("state", "clock")]
    if clock == "1.238 GHz":
        ghz = rows["characterization_core_clock"]["value"]
        clock_refs.append(rows["characterization_core_clock"]["location"])
    elif clock == "turbo on":
        # The turbo TSC rate in the machine file is not a core clock.
        ghz, sources = params.read(state.get("core_clock"), "ghz", "turbo core clock", state,
                                   conditions=("clock", "clock_khz"))
        clock_refs += [ref("state", "core_clock"), *sources]
    else:
        raise ValueError("execution must select clock 1.238 GHz or turbo on")
    hz = known(lambda x: x * 1e9, number(ghz, "core GHz", positive=True))
    cores = number(state.get("cores"), "cores", positive=True, integer=True)
    density = number(state.get("threads_per_core"), "threads per core", positive=True, integer=True)
    full_cores = (rows["runner_compute_cores"]["value"] or {}).get("full")
    for count, limit in ((cores, full_cores),
                         (density, rows["hardware_threads_per_core"]["value"])):
        if count is not None and limit is not None and count > limit:
            raise ValueError("worker placement exceeds the full KNC profile")
    if parallel is False:
        cores, density = 1, 1
    elif parallel is None:
        cores, density = None, None
    workers = known(lambda c, d: c * d, cores, density)
    if path_worker:
        cores = workers = 1
    placement = [ref("state", "cores"), ref("state", "threads_per_core")]
    costs = {}

    def core_cost(name, keys, denominator, formula):
        values = [rows[key]["value"] if rows[key]["clock"] in ("any", clock) else None for key in keys]
        cost = known(formula, hz, denominator, *values)
        sources = [*placement, *clock_refs, *(rows[key]["location"] for key in keys)]
        costs[name] = cost, sources, rows[keys[0]]

    core_cost("issue_bundles", ["thread_issue_interval", "core_bundle_rate"], workers,
              lambda f, w, gap, rate: max(gap / w, 1 / (cores * rate)) / f)
    core_cost("fp_vector_ops", ["vpu_arithmetic_rate"], cores,
              lambda f, c, rate: 1 / (f * c * rate))
    core_cost("vector_chain_steps", ["vector_arithmetic_latency"], 1,
              lambda f, _, latency: latency / f)
    core_cost("l2_bytes", ["l1_l2_transfer_service", "cache_line_bytes"], cores,
              lambda f, c, cycles, size: cycles / (f * c * size))

    bw = rows["stream_triad_baseline_bandwidth"]
    memory = None
    if (clock == bw["clock"] and traffic == "triad_useful_ngo" and density == 1
            and cores is not None and cores == full_cores
            and state.get("placement") == "spread" and state.get("pages") == "huge"):
        memory = known(lambda b: 1 / (b * 1e9), bw["value"])
    costs["memory_bytes"] = memory, [bw["location"], *placement, ref("state", "pages"),
                                     ref("state", "placement"), ref("state", "clock")], bw
    gather = rows["gather_core_reciprocal_throughput_endpoints"]
    tsc = rows["characterization_tsc_clock"]
    base_clock = rows["characterization_core_clock"]
    tick_seconds = known(lambda f, c, t: c / t / f, hz, base_clock["value"], tsc["value"])
    for endpoint in ("one_line", "sixteen_lines"):
        cost = None
        if density == 4:
            ticks = (gather["value"] or {}).get(endpoint)
            cost = known(lambda t, c, s: t * s / c, ticks, cores, tick_seconds)
        costs["gather_" + endpoint] = cost, [
            gather["location"], tsc["location"], base_clock["location"], *placement, *clock_refs], gather
    for name, declaration in (execution.get("term_costs") or {}).items():
        if "assumed_chain_cycles" in declaration:
            cycles = point(declaration["assumed_chain_cycles"], params.rank, name)
            costs[name] = known(lambda delay, f: delay / f, cycles, hz), [
                ref("term_costs", name), *clock_refs, declaration["source"]], {"kind": "assumption"}
            continue
        if "runtime" in declaration:
            units = ("ns/call",) if name.startswith("call:") else ("ns/visit", "ns/event", "ns/process", "ns/MB", "ns/call")
            seconds, refs = params.read(declaration, "seconds", name, state, units=units)
            runtime = params.runtime.get(declaration["runtime"], {})
            costs[name] = seconds, [ref("term_costs", name), *refs], {
                "kind": "microbenchmark", "service": "serial", "per_worker": runtime.get("unit") == "ns/call"}
            continue
        if name.startswith("call:"):
            raise ValueError(f"{name} requires a library cost with measured operating conditions")
        row = rows.get(declaration.get("row"), {})
        seconds = declared_cost(declaration, row, state, cores, workers, hz, tick_seconds)
        refs = [ref("term_costs", name), *placement, *clock_refs]
        refs.extend(ref("state", k) for k in CONDITIONS if k in declaration)
        if row:
            refs += [row["location"], row["source"]]
        if "TSC tick" in row.get("unit", ""):
            refs.extend([tsc["location"], base_clock["location"]])
        costs[name] = seconds, refs, {"kind": "document" if row.get("evidence") == "V" else "microbenchmark"}
    return costs, workers


def declared_cost(declaration, row, state, cores, workers, hz, tick_seconds):
    clock = state["clock"]
    if row.get("clock") not in ("any", clock) or any(
            declaration[k] != state.get(k) for k in CONDITIONS if k in declaration):
        return None
    value = row.get("value")
    measured_density = {"x87_dependency": 1, "x87_core_reciprocal_throughput": 4}.get(declaration["row"])
    for field in filter(None, declaration.get("key", "").split(".")):
        value = value.get(field) if isinstance(value, dict) else None
        if re.fullmatch(r"threads_\d+", field):
            measured_density = int(field.split("_")[1])
    if measured_density not in (None, state.get("threads_per_core")) or type(value) not in (int, float):
        return None
    unit = row.get("unit", "")
    scale = declaration.get("scale", "chain")
    capacity = {"chain": 1, "card": 1, "core": cores, "worker": workers}
    if scale not in capacity:
        raise ValueError(f"unknown machine scale {scale!r}")
    if "TSC tick" in unit and (row["clock"] == "any" or clock == "1.238 GHz"):
        ticks = 1 / number(value, unit, positive=True) if "per TSC tick" in unit else value
        seconds = known(lambda s: ticks * s, tick_seconds)
    elif unit.startswith("core cycles"):
        seconds = known(lambda f: value / f, hz)
    elif "per core cycle" in unit:
        seconds = known(lambda f: 1 / (value * f), hz)
    elif unit.startswith("decimal GB/s"):
        seconds = 1 / (value * 1e9)
    elif unit.startswith("ns"):
        seconds = value * 1e-9
    else:
        return None
    return known(lambda s, c: s / c, seconds, capacity[scale])


def machine_point(profile, rank):
    def select(value, key, inverse):
        if isinstance(value, str):
            return value
        if isinstance(value, dict) and set(value) != {"min", "median", "max"}:
            return {k: select(v, key, inverse) for k, v in value.items()}
        return point(value, rank, key, inverse=inverse)

    rows = {}
    for key, row in profile["parameters"].items():
        unit = row.get("unit", "")
        inverse = unit.startswith(("GHz", "decimal GB/s", "bytes per line")) or any(
            rate in unit for rate in ("per core cycle", "per TSC tick"))
        rows[key] = dict(row, value=select(row.get("value"), key, inverse))
    return dict(profile, parameters=rows)
