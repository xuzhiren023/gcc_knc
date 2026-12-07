"""Recompute the S19 pilot reports with ``python -m tools.xcost.s19``."""
import argparse
from hashlib import sha256
from pathlib import Path
from statistics import median

from .bound import evaluate
from .profile import machine_profile
from .records import read_record


ROOT = Path(__file__).resolve().parents[2]
RECORDS = Path(__file__).with_suffix("")
MACHINE = ROOT / "docs/research/knc-machine.yaml"
RUNTIME = ROOT / "tools/xcost/machines/knc-7120-runtime.json"


def stream_ceilings(execution, state, patterns, machine):
    rows = machine_profile(machine, [{"row": "stream_sweep2_bandwidth"}])["parameters"]
    bandwidth = rows["stream_sweep2_bandwidth"]
    ratio = state["core_clock"]["ghz"] / rows["characterization_core_clock"]["value"]
    ceilings = {}
    for pattern in patterns:
        rate = bandwidth["value"][pattern] * 1e9
        # xcost interpolates 80% of the way from the center to each endpoint.
        interval = {"min": rate - (rate - rate / ratio) / 0.8, "median": rate,
                    "max": rate + (rate * ratio - rate) / 0.8}
        ceilings[pattern] = {"memory_bytes": dict(state, kind="microbenchmark", per_second=interval,
                                                   source=bandwidth["source"], coverage="full_kernel")}
    execution["pattern_ceilings"] = ceilings


def model(work, build, common, case, arm, machine, runtime):
    state = dict(common["state"])
    execution = dict(common, machine="KNC 7120", state=state, runtime_table=runtime)
    if arm == "floor":
        state["threads_per_core"] = 4
        execution["ceilings"] = {"memory_bytes": dict(common["dram_peak"], **state)}
        regions = build["floor"]
    else:
        observed = case[arm]
        if arm == "C" or observed.get("one_context"):
            state.update(cores=1, threads_per_core=1)
        regions = build[build[arm].get("counts_from", arm)]["regions"]
        execution.update(library_costs=case.get("library_costs"), io_seconds=case.get("io_seconds"),
                         measurement={"seconds": median(observed["wall"]), "source": case["source"]})
        execution["regions"] = {name: {"state": {"cores": cores, "threads_per_core": density}}
                                for name, (cores, density) in observed.get("teams", {}).items()}
        if arm == "F" and case.get("ngo_trial"):
            stream_ceilings(execution, state, (region["memory_pattern"] for region in regions.values()), machine)
            execution["team"] = dict(common["team"], fork_join_seconds={"runtime": "omp.fork_join"})
    return evaluate({"regions": {name: work["regions"][name] for name in regions}}, {"regions": regions},
                    execution, knc_machine=machine)


def verdict(floor, audit, case):
    low = floor["total"]["floor"]["seconds"]
    limits = {"wall": low or 0, "prior_wall": low or 0}
    audited = bool(floor["regions"])
    for name, region in floor["regions"].items():
        term = audit.get(name, {})
        phase = term.get("phase")
        if phase:
            limits[phase] = limits.get(phase, 0) + (region["floor"]["seconds"] or 0)
        audited = audited and bool(region["terms"]) and all(
            t["class"] == "conditional floor" and t["seconds"] is not None and key in term.get("audited", [])
            for key, t in region["terms"].items())
    for arm in ("C", "F"):
        for phase, limit in limits.items():
            if any(seconds < limit for seconds in case[arm].get(phase, [])):
                raise ValueError(f"Measured {arm} {phase} is below its conditional floor ({limit:.7g} s)")
    return {arm: "parity hardware-limited" if audited and low is not None and low > case[arm][0]
            else f"open, needs {case['missing']}" for arm in ("plain", "rewrite")}


def measured(readings):
    center, lo, hi = readings if len(readings) == 3 else (median(readings), min(readings), max(readings))
    return f"{center:.7g} [{lo:.7g}–{hi:.7g}]"


def model_rows(arm, result, wall):
    for name, region in result["regions"].items():
        forecast = region["forecast"]
        amount = forecast["seconds"]
        lo, hi = forecast["interval_80"]
        if amount is None:
            yield f"| {arm} {name} | unknown | | {'. '.join(region['unsupported'])} |"
            continue
        terms = ", ".join(f"{key} {item['seconds']:.4g}" +
                          (" (measured at the other clock)" if item.get("coverage") == "full_kernel" else "")
                          for key, item in region["terms"].items())
        yield f"| {arm} {name} | {amount:.6g} [{lo:.6g}–{hi:.6g}] | {amount / wall:.1%} | {terms} |"
    for key, item in result["total"]["overhead"].items():
        if item["seconds"] is not None:
            amount = item["seconds"]
            yield f"| {arm} {key} | {amount:.6g} | {amount / wall:.1%} | S16-243 process probe |"


def render_reports(*, records=RECORDS, knc_machine=MACHINE, runtime_table=RUNTIME):
    paths = [records / f"{name}.json" for name in ("workload", "implementation", "execution")]
    workload, implementation, execution = (read_record(path, path.stem, {}) for path in paths)
    inputs = " ".join(f"{path.name}={sha256(path.read_bytes()).hexdigest()}" for path in (*paths, knc_machine, runtime_table))
    lines = ["# xcost S19 pilot", "", f"Input SHA-256 {inputs}", "", execution["boundary"], "", "## Model", "",
             "The floor uses the 60-core, four-context KNC 7120 runner at turbo, the documented 352 GB/s DRAM peak and the issue ceilings (R01 pp.19,23–24 and R17 slides 10–14, verified architecture). Scenarios overlap issue and arithmetic, then add disjoint calls and transfers. Process prices use S16-243 production-card probes. Times are seconds, with observed ranges for measurements and central 80% scenario intervals. S19 credits 80% of each exclusive saving. [ADR-0026](../adr/0026-cost-estimation-validation.md)"]
    for name, case in execution["programs"].items():
        work, build = workload[name], implementation[name]
        c, f = (median(case[arm]["wall"]) for arm in ("C", "F"))
        floor = model(work, build, execution, case, "floor", knc_machine, runtime_table)
        low = floor["total"]["floor"]["seconds"]
        verdicts = verdict(floor, build["floor"], case)
        capture = execution["capture_fraction"]
        scenarios = {arm: model(work, build, execution, case, arm, knc_machine, runtime_table) for arm in ("C", "F")}
        lines += ["", f"## {name}", "", work["description"], ""]
        for arm in ("plain", "rewrite", "C", "F"):
            contract = ". ".join(build[arm]["contract"].values())
            lines.append(f"- {arm} build. {contract}. {build[arm]['description']}")
        lines += ["",
                  "| Quantity | Seconds or ratio | Class and source |", "| --- | ---: | --- |",
                  *(f"| T_host {arm} | {measured(case[arm])} | Measurement, `{case['host_source']}` |"
                    for arm in ("plain", "rewrite")),
                  *(f"| T_now {arm} | {measured(case[arm]['wall'])} | Measurement, `{case['source']}` |"
                    for arm in ("C", "F"))]
        if "prior_source" in case:
            lines.extend(f"| Prior T_now {arm} | {measured(case[arm]['prior_wall'])} | Measurement, `{case['prior_source']}` |"
                         for arm in ("C", "F"))
        if "historical_card" in case:
            gap = case["historical_card"][0] / case["rewrite"][0]
            lines += [f"| S14-09 card versus rewritten host | {gap:.2f}× | Different contracts, labelled, not ranked. `{case['host_source']}` |"]
        for phase in (key for key in case["C"] if key in case["F"] and key[:1].isupper()):
            pc, pf = (median(case[arm][phase]) for arm in ("C", "F"))
            lines += [f"| {phase} C / F | {pc:.6g} / {pf:.6g} | Measured, {pc / c:.1%} / {pf / f:.1%} of wall, `{case['source']}` |"]
        terms = ", ".join(f"{key} {row['floor']['seconds']:.6g}" for key, row in floor["regions"].items()
                          if row["floor"]["seconds"] is not None)
        lines += [f"| T_LB | {f'{low:.6g}' if low is not None else 'unknown'} | Conditional floor ({terms}) |"]
        demonstrated = 0.0
        for label, phases in case["gains"].items():
            delta = sum(median(case["C"][phase]) - median(case["F"][phase]) for phase in phases)
            demonstrated += delta
            lines += [f"| {label} | {delta:.6g} | Measured C-to-F saving, {', '.join(phases)} |"]
        plausible = 0.0
        if trial := case.get("ngo_trial"):
            before = sum(trial["parallel_ticks"].values()) / trial["tsc_hz"]
            after = sum(scenarios["F"]["regions"][region]["forecast"]["seconds"]
                        for region in trial["parallel_ticks"])
            plausible = max(0, before - after)
            lines += [f"| B. NGO in the outlined Copy and Triad loops | {plausible:.6g} | Scenario saving, "
                      f"{before:.6g} preflight visit seconds minus {after:.6g} modeled NGO plus fork/join |"]
        after_c = c - capture * (demonstrated + plausible)
        after_f = f - capture * plausible
        unpriced = case.get("unpriced")
        for arm, estimate, wall in (("C", after_c, c), ("F", after_f, f)):
            cell = f"{estimate:.7g}" if not unpriced else "≤ T_now" if estimate == wall else f"≤ {estimate:.7g}"
            lines += [f"| T_AB from {arm} | {cell} | {unpriced or f'Scenario, wall minus {capture:.0%} of eligible savings'} |"]
        utilization = f"{100 * low / f:.4g}%" if low is not None else "unknown"
        lines += ["", f"Floor audit. {work['audit']} T_LB/T_now F is {utilization}.", "",
                  "| Priced scenario term | Seconds | Share of measured wall | Resource seconds before overlap |",
                  "| --- | ---: | ---: | --- |"]
        for arm, wall in (("C", c), ("F", f)):
            result = scenarios[arm]
            lines.extend(model_rows(arm, result, wall))
            total = result["total"]
            accounted = total["accounted"]["seconds"]
            validation = median(case[arm]["Validation"]) if case.get("exclusive_validation") else 0
            residual = wall - accounted - validation
            deduction = f" and {validation:.6g} s of exclusive validation" if validation else ""
            lines += [f"| {arm} modeled subtotal | {accounted:.6g} | {accounted / wall:.1%} | Scenario estimate |",
                      f"| {arm} wall residual | {residual:.6g} | {residual / wall:.1%} | Measured wall minus scenario{deduction} |"]
        ratios = []
        for arm in ("plain", "rewrite") if not unpriced else ():
            label = " (different contracts, labelled, not ranked)" if build["F"]["contract"] != build[arm]["contract"] else ""
            ratios.append(f"T_AB from F / {arm} host is {after_f / case[arm][0]:.4g}×{label}.")
        decisions = " · ".join(f"{arm} host — {result}" for arm, result in verdicts.items())
        if verdicts["plain"] == verdicts["rewrite"]:
            decisions = f"plain and rewritten host — {verdicts['plain']}"
        lines += ["", " ".join([case["diagnosis"], *ratios]), "", f"**Verdict · {decisions}.**"]
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True, type=Path)
    for option, default in (("records", RECORDS), ("knc-machine", MACHINE), ("runtime-table", RUNTIME)):
        parser.add_argument(f"--{option}", type=Path, default=default)
    args = parser.parse_args()
    args.output.write_text(render_reports(records=args.records, knc_machine=args.knc_machine,
                                          runtime_table=args.runtime_table), encoding="utf-8")
