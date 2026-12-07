"""Machine parameter provenance, operating conditions and scenario quantiles."""
import json
import math
import os
from pathlib import Path
import re

from .records import unique


TEAM = ("clock", "cores", "threads_per_core", "placement")
CONDITIONS = (*TEAM, "pages", "clock_khz")
KINDS = ("microbenchmark", "document")


def number(value, label, *, positive=False, integer=False):
    if value is None:
        return None
    if (type(value) not in (int, float) or not math.isfinite(value) or value < 0
            or (positive and value == 0) or (integer and type(value) is not int)):
        raise ValueError(f"invalid {label}: {value!r}")
    return value


def point(value, rank, label, *, inverse=False):
    """Evaluate a piecewise-linear quantile function. Rank is in wall-time order."""
    if not isinstance(value, dict):
        return number(value, label, positive=inverse)
    if set(value) != {"min", "median", "max"}:
        raise ValueError(f"{label} needs min, median and max")
    lo, mid, hi = (number(value[k], label, positive=inverse) for k in ("min", "median", "max"))
    if None in (lo, mid, hi) or not lo <= mid <= hi:
        raise ValueError(f"invalid range for {label}")
    if inverse:
        rank = 1 - rank
    return mid + (2 * rank - 1) * (mid - lo if rank < 0.5 else hi - mid)


def source_id(source):
    path = str(source).strip().replace("\\", "/").split("#", 1)[0]
    path = re.sub(r"(?:,?\s+(?:lines?|rows?|pages?|p\.)\s*\d+(?:[-–]\d+)?|\s+\(median\))$", "", path, flags=re.I)
    return os.path.normcase(os.path.abspath(re.sub(r":\d+(?::\d+)?$", "", path)))


def independent(capture, sources):
    if capture and any(source_id(src) == source_id(capture) for src in sources):
        raise ValueError(f"program measurement {capture!r} cannot supply a parameter")


def load_runtime(path, capture):
    if not path:
        return {}
    independent(capture, [path])
    table = json.loads(Path(path).read_text(encoding="utf-8"), object_pairs_hook=unique)
    if table.get("base_machine") != "docs/research/knc-machine.yaml":
        raise ValueError(f"{path}: expected the S16-243 KNC runtime profile")
    rows = {}
    for name, row in table["costs"].items():
        family = name.split(".")[0]
        probe = {"omp": "team", "libm": "math", "autopar": "visit", "process": "process"}.get(family)
        provenance = table["provenance"].get(row["provenance"], {})
        if (not probe or provenance.get("probe") != f"tools/xcost/probes/knc/{probe}.c"
                or any(data.get("kind", "microbenchmark") != "microbenchmark" for data in (table, row, provenance))
                or not provenance.get("run")):
            raise ValueError(f"{path}: {name} requires KNC probe provenance")
        refs = [f"{path}#{name}", provenance["probe"], provenance["run"]]
        if provenance.get("log"):
            refs.append(provenance["log"])
        independent(capture, [*refs, row.get("source", ""), provenance.get("source", "")])
        if row.get("status") == "not_emitted":
            rows[name] = dict(unit=row["unit"], refs=refs, status="not_emitted")
            continue
        # The S16-243 place.c launcher pins libm/visit to one context on each
        # of 60 cores, process to one context, and team to the requested size.
        cores, density = 60, 1
        if family == "omp":
            size = int(name.rsplit(".", 1)[1])
            if size not in (15, 30, 60, 120, 240):
                raise ValueError(f"{name}: no S16-243 placement for this size")
            cores = min(60, size)
            density = size // cores
        elif family == "process":
            cores = 1
        turbo = provenance["turbo"]
        if turbo not in ("on", "off"):
            raise ValueError(f"{name}: unknown turbo state")
        rows[name] = dict(unit=row["unit"], seconds={k: row[k] * 1e-9 for k in ("min", "median", "max")},
                          refs=refs, clock="turbo on" if turbo == "on" else "1.238 GHz",
                          clock_khz=provenance["clock_khz"], cores=cores, threads_per_core=density,
                          placement="spread")
        if "serial_baseline" in row:
            rows[name]["serial_baseline"] = {k: ns * 1e-9 for k, ns in row["serial_baseline"].items()}
    return rows


class Parameters:
    def __init__(self, rank, runtime, capture):
        self.rank, self.runtime, self.capture = rank, runtime, capture

    def read(self, entry, field, label, state, *, required=(), units=(), conditions=CONDITIONS, net_visit=False):
        if entry is None:
            return None, []
        if not isinstance(entry, dict) or ("kind" in entry and entry["kind"] not in KINDS):
            raise ValueError(f"{label} requires a document or microbenchmark parameter")
        independent(self.capture, [entry.get("source", "")])
        name = entry.get("runtime")
        if name is not None:
            if name in ("omp.fork_join", "omp.barrier"):
                size = (state.get("cores") or 0) * (state.get("threads_per_core") or 0)
                name = f"{name}.{size}"
            entry = self.runtime.get(name)
            if entry is None:
                return None, [name]
            if entry["unit"] not in units:
                raise ValueError(f"{label}: incompatible runtime unit {entry['unit']}")
            if entry.get("status") == "not_emitted":
                return None, entry["refs"]
            refs, value = entry["refs"], entry["seconds"]
            if name.startswith("process."):
                conditions = ("clock", "clock_khz")
            elif name.startswith("libm."):
                conditions = ("clock", "clock_khz", "threads_per_core")
        else:
            if (entry.get("kind") not in KINDS or not isinstance(entry.get("source"), str)
                    or not entry["source"].strip()):
                raise ValueError(f"{label} requires kind microbenchmark or document and a source locator")
            refs, value = [entry["source"]], entry.get(field)
        value = point(value, self.rank, label, inverse=field in ("per_second", "ghz"))
        if net_visit and name and entry.get("unit") == "ns/visit":
            baseline = point(entry.get("serial_baseline"), 1 - self.rank, label)
            workers = entry["cores"] * entry["threads_per_core"] if name.endswith(".fork") else 1
            value = value - baseline / workers if baseline is not None else None
            if value is not None and value < 0:
                return None, refs
        if any(entry.get(k) is None for k in required) or any(
                entry[k] != state.get(k) for k in conditions if k in entry):
            return None, refs
        return value, refs
