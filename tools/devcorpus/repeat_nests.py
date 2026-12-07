"""Screen loop bodies and searches in all resolved corpus optimization-report files."""
import argparse
from bisect import bisect_right
from collections import Counter, defaultdict
import csv
import re
import sys
from pathlib import Path

from repeat_inputs import ROOT, SCRATCH, SHARED
from reach import cygwin_path


SEARCH = re.compile(r"\b(bsearch|binary_search|lower_bound|upper_bound|find_if|"
                    r"find|memchr|strchr|strstr|indexof)\s*\(", re.I)
EXIT = re.compile(r"\b(break|return|goto|exit)\b", re.I)
# No optimized diagnostic file for these IDs. Inspect the workload sources
# separately, without attributing dynamic execution to a failed/absent build.
EXTRA = {"H6": ["src/decode.c"], "G5": ["apps/local_laplacian/local_laplacian_generator.cpp"],
         "B8": [f"src/{app}.c" for app in ("cut","sort","uniq","wc")],
         "B10": ["picohttpparser.c"]}


def bodies(parser, path):
    source = path.read_text(errors="replace")
    lines = source.splitlines()
    if path.suffix.lower().startswith(".f"):
        loops, _, _ = parser.fortran_structure(source)
        numbers = [0]
        for n, line in enumerate(lines, 1):
            stmt = line.split("!", 1)[0].strip()
            if stmt and not stmt.startswith("#"):
                numbers.append(n)
        clean = [line.split("!", 1)[0] for line in lines]
    else:
        loops, _, _ = parser.c_structure(source)
        newlines = [m.start() for m in re.finditer("\n", source)]
        numbers, clean = [], [""] * len(lines)
        for m in parser.TOKEN.finditer(source):
            token = m[0].strip()
            if token.startswith(("//", "/*", "#")):
                continue
            n = bisect_right(newlines, m.start())
            numbers.append(n+1)
            if token[:1] not in ("'", '"'):
                clean[n] += token + " "
    parents = []
    for start, end, head, last_header in sorted(loops):
        while parents and parents[-1][1] < start:
            parents.pop()
        last = numbers[end]
        yield head, last_header, last, (parents[-1][2] if parents else 0), clean
        parents.append((start, end, head))


def sites(parser, path, seeds):
    seen = set()
    indices = {}
    for head, header_end, last, outer, clean in bodies(parser, path):
        iv = re.search(r"\b([a-z_]\w*)\s*=(?!=)", " ".join(clean[head-1:header_end]), re.I)
        indices[head] = iv[1] if iv else ""
        # Restrict exit evidence to a conditional body. A return in a nested
        # body is a review lead, never proof of a repeated lookup.
        body = clean[head-1:last]
        exits = [head+i for i,s in enumerate(body) if EXIT.search(s)]
        tests = [head+i for i,s in enumerate(body) if re.search(r"\bif\b", s, re.I)]
        calls = [(head+i, m[1]) for i,s in enumerate(body) for m in SEARCH.finditer(s)]
        searches = " ".join(f"{name}@{line}" for line,name in calls)
        if not (outer or searches or (tests and exits)):
            continue
        old = head in seeds
        seen.add(head)
        parent_index = indices.get(outer)
        parent_uses = [head+i for i,s in enumerate(body) if parent_index and
                       re.search(r"\b"+re.escape(parent_index)+r"\b",s,re.I)]
        uses = []
        if iv:
            var = iv[1]
            for i,s in enumerate(clean[header_end:last], header_end+1):
                if re.search(r"\b"+re.escape(var)+r"\b", s, re.I):
                    uses.append(str(i))
        yield (head, last, outer, int(old), iv[1] if iv else "", ",".join(uses[:3]),
               parent_index, ",".join(map(str,parent_uses[:3])),
               ",".join(map(str, tests[:3])), ",".join(map(str, exits[:3])), searches)
    if seeds-seen:
        raise ValueError(f"lost inherited nests {path}: {sorted(seeds-seen)}")


def main(seed, parser):
    inherited = defaultdict(lambda: defaultdict(set))
    logs = {}
    with seed.open() as data:
        for r in csv.DictReader(data, delimiter="\t"):
            if r["form"] == "a":
                inherited[r["program"]][SHARED / r["file"]].add(int(r["line"]))
            elif r["form"] == "coverage":
                logs[r["program"]] = SHARED / r["file"]
    SCRATCH.mkdir(exist_ok=True)
    with (SCRATCH / "nested-search.tsv").open("w", newline="") as out:
        write = csv.writer(out, delimiter="\t").writerow
        write(("program","file","line","end","outer","seed","index","index uses",
               "outer index","outer uses","condition lines","exit lines","named searches"))
        for row in (ROOT / "tools/devcorpus/programs.tsv").read_text().splitlines():
            group, *projects = row.split()
            total = Counter()
            for i, project in enumerate(projects, 1):
                program = f"{group}{i}"
                log = logs[program]
                names = set()
                if log.is_file():
                    with log.open(errors="replace") as stream:
                        for line in stream:
                            if m := parser.DIAG.match(line):
                                name = cygwin_path(m[1])
                                if (not parser.EXCLUDE.search(name) and parser.SOURCE.search(name)
                                        and not re.search(r"ispc|/intel/|svml|libimf",name,re.I)):
                                    names.add(name)
                resolved = dict(parser.resolve_sources(names, log.parent / "build",
                                                       SHARED / "S16-126/src" / project))
                paths = set(resolved.values()) | set(inherited[program])
                counts = Counter(files=len(paths), unresolved=len(names)-len(resolved))
                for pattern in EXTRA.get(program, []):
                    path, = (SHARED / "S16-126/src" / project).glob("**/"+pattern)
                    paths.add(path)
                    counts["manual_files"] += 1
                for path in sorted(paths):
                    if parser.EXCLUDE.search(path.as_posix()) or re.search(
                            r"ispc|/intel/|svml|libimf", path.as_posix(), re.I):
                        continue
                    # Several lexical loop headers can share one physical line.
                    counts["seed"] += len(inherited[program][path])
                    for result in sites(parser, path, inherited[program][path]):
                        write((program, path.relative_to(SHARED), *result))
                        counts["nested"] += bool(result[2])
                        counts["search"] += bool(result[-1] or result[-2] and result[-3])
                print(program, dict(counts), flush=True)
                total.update(counts)
            print(group, "TOTAL", dict(total), flush=True)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--parser-dir", type=Path, default=ROOT / "../S16-184/tools/devcorpus")
    cli.add_argument("--seed", type=Path, default=ROOT / "../S16-184/.scratch/sites.tsv")
    args = cli.parse_args()
    sys.path.insert(0, str(args.parser_dir))
    import small_loops
    main(args.seed, small_loops)
