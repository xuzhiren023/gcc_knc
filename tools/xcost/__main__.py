"""Evaluate three JSON records and emit the Tier-0 report."""
import argparse
import json
from pathlib import Path
import sys

from .bound import evaluate
from .records import read_record


def display(item):
    seconds = item["seconds"]
    if seconds is None:
        return "unknown"
    suffix = " (partial)" if item["status"] == "partial" else ""
    if item.get("unpriced_regions"):
        suffix = f" (partial, {item['unpriced_regions']} regions unpriced)"
    if item.get("interval_80") and None not in item["interval_80"]:
        lo, hi = item["interval_80"]
        suffix += f" (80% interval {lo:.8g}–{hi:.8g})"
    return f"{seconds:.8g}{suffix}"


def source_list(refs):
    files = {}
    other = []
    for ref in refs:
        path, _, line = ref.rpartition(":")
        if path and line.isdecimal():
            files.setdefault(path, set()).add(int(line))
        else:
            other.append(ref)
    groups = [f"`{path}` lines " + ", ".join(map(str, sorted(lines)))
              for path, lines in files.items()]
    return ". ".join([*groups, *other])


def markdown(report):
    records = report["records"]
    title = records["workload"].get("name") or "Exclusive regions"
    boundary = records["execution"].get("timing_boundary") or "unknown"
    lines = [f"# {title}", "", f"KNC Tier-0 estimate. Timing boundary — {boundary}.", "",
             "| Region | Conditional floor (s) | Scenario estimate (s) | Dominant floor term |",
             "| --- | ---: | ---: | --- |"]
    citations = {}

    def cited(item):
        refs = tuple(item["provenance"])
        if item["seconds"] is None or not refs:
            return display(item)
        index = citations.setdefault(refs, len(citations) + 1)
        return f"{display(item)} [^{index}]"

    assumptions = list(report["assumptions"])
    for name, row in report["regions"].items():
        lines.append(f"| {name} | {cited(row['floor'])} | {cited(row['forecast'])} "
                     f"| {row['dominant'] or 'unknown'} |")
        assumptions.extend(row["assumptions"])
    total = report["total"]
    lines.append(f"| Total | {cited(total['floor'])} | {cited(total['forecast'])} | |")
    if "measurement" in total:
        lines += ["", f"Measured wall time {cited(total['measurement'])} s. "
                  f"Accounted scenario time {cited(total['accounted'])} s. "
                  f"Unmodelled wall time {cited(total['residual'])} s."]
    for label, items in (("Assumptions", assumptions), ("Unsupported", report["unsupported"])):
        if items:
            lines.extend(["", f"**{label}**", "", *("- " + item for item in dict.fromkeys(items))])
    for refs, index in citations.items():
        lines.extend(["", f"[^{index}]: " + source_list(refs)])
    return "\n".join(lines) + "\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("workload", "implementation", "execution"):
        parser.add_argument(name, type=Path)
    parser.add_argument("--knc-machine", type=Path, required=True)
    parser.add_argument("--json", type=Path, help="JSON report (default stdout)")
    parser.add_argument("--markdown", type=Path, help="Markdown summary (default stderr)")
    args = parser.parse_args()
    locations = {}
    try:
        paths = [args.workload, args.implementation, args.execution, args.knc_machine]
        records = {name: read_record(getattr(args, name), name, locations)
                   for name in ("workload", "implementation", "execution")}
        if records["execution"].get("runtime_table"):
            paths.append(Path(records["execution"]["runtime_table"]))
        used = {path.resolve() for path in paths}
        for output in (args.json, args.markdown):
            if output is not None:
                if output.resolve() in used:
                    parser.error(f"{output} must be a separate output file")
                used.add(output.resolve())
        report = evaluate(**records, knc_machine=args.knc_machine, locations=locations)
        outputs = [(args.json, sys.stdout, json.dumps(report, indent=2, allow_nan=False) + "\n"),
                   (args.markdown, sys.stderr, markdown(report))]
        for path, stream, content in outputs:
            if path is None:
                stream.write(content)
            else:
                path.write_text(content, encoding="utf-8")
    except (OSError, ValueError, TypeError, AttributeError, KeyError) as error:
        parser.exit(2, f"xcost: {error}\n")


if __name__ == "__main__":
    main()
