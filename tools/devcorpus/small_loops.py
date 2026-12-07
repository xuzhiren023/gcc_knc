#!/usr/bin/env python3
"""Nominate source sites from archived par60 diagnostics for dependence/profile review."""
import argparse
from bisect import bisect_right
from collections import Counter, defaultdict
import os
from pathlib import Path
import re

from reach import cygwin_path


DIAG = re.compile(r"^(.+?):(\d+):\d+: optimized:\s+(.*)")
SHORT = re.compile(r"loop with (\d+) iterations completely unrolled")
EXCLUDE = re.compile(r"bzip2|(?:^|[/_.-])(?:q3|q5|pb-adi|pb-durbin)(?:$|[/_.-])|fftw|"
                     r"zmmintrin\.h|immintrin\.h|/gcc-knc-[^/]+/|/usr/include/", re.I)
SOURCE = re.compile(r"\.(c|cc|cpp|cxx|h|hpp|hxx|inc|f|for|f90|f95|f03|f08)$", re.I)
TOKEN = re.compile(r'''(?ms)//[^\n]*|/\*.*?\*/|"(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*'|'''
                   r'''^[ \t]*\#(?:\\\r?\n|[^\n\\]|\\[^\n])*|\w+|[^\s]''')
CONTROL = {"for", "if", "switch", "while", "catch", "sizeof", "alignof", "return"}


def diagnostics(log):
    sites = defaultdict(lambda: defaultdict(set))
    with log.open(errors="replace") as lines:
        for line in lines:
            m = DIAG.match(line)
            if not m:
                continue
            name, number, message = m.groups()
            name = cygwin_path(name)
            if EXCLUDE.search(name) or not SOURCE.search(name):
                continue
            short = SHORT.match(message)
            if short and 2 <= int(short[1]) <= 120:
                sites[name]["short"].add(int(number))
            elif message.startswith("parallelizing "):
                sites[name]["outlined"].add(int(number))
    return sites


def resolve_sources(names, build, source):
    """Prefer the build copy. Ambiguous relative names stay unresolved."""
    wanted = {Path(name).name for name in names if not Path(name).is_absolute()}
    index = defaultdict(list)
    if wanted:
        for root in (build, source):
            for base, _, files in os.walk(root):
                for file in wanted.intersection(files):
                    index[file].append(Path(base, file))
    for name in names:
        local = re.sub(r"^/cygdrive/([a-z])/", r"\1:/", name) if os.name == "nt" else name
        path = Path(os.path.normpath(local))
        if path.is_absolute():
            if path.is_relative_to(build) or path.is_relative_to(source):
                if path.is_file():
                    yield name, path
            continue
        suffix = path.as_posix().removeprefix("./")
        while suffix.startswith("../"):
            suffix = suffix[3:]
        matches = [p for p in index[path.name] if p.as_posix().endswith("/" + suffix)]
        copies = [p for p in matches if p.is_relative_to(build)]
        matches = copies or matches
        if len(matches) == 1:
            yield name, matches[0]


def c_structure(source):
    """Balanced C/C++ headers and compound blocks. Macro control flow is outside this screen."""
    newlines = [m.start() for m in re.finditer("\n", source)]
    tokens, lines = [], []
    for m in TOKEN.finditer(source):
        token = m[0].strip()
        if token.startswith(("//", "/*", "#")):
            continue
        tokens.append(token)
        lines.append(1 + bisect_right(newlines, m.start()))
    pairs, stacks = {}, {"(": [], "{": []}
    for i, token in enumerate(tokens):
        if token in stacks:
            stacks[token].append(i)
        elif token in (")", "}"):
            stack = stacks["(" if token == ")" else "{"]
            if stack:
                pairs[stack.pop()] = i
    loops, functions, calls = [], [], []
    for i, name in enumerate(tokens[:-1]):
        if tokens[i + 1] != "(" or i + 1 not in pairs:
            continue
        end = pairs[i + 1]
        body = end + 1
        if body >= len(tokens):
            continue
        if name in ("for", "while"):
            if tokens[body] == "{" and body in pairs:
                last = pairs[body]
            else:
                last = body
                while last < len(tokens) and tokens[last] not in (";", "{", "}"):
                    last = pairs.get(last, last) + 1
                if last == len(tokens) or tokens[last] != ";":
                    continue
            loops.append((i, last, lines[i], lines[end]))
        elif name not in CONTROL and re.fullmatch(r"[A-Za-z_]\w*", name):
            if tokens[body] == "{" and body in pairs:
                functions.append((i, pairs[body], name))
            elif tokens[body] == ";":
                calls.append((i, body, lines[i], name))
    return loops, functions, calls


def fortran_structure(source):
    loops, functions, calls = [], [], []
    stack, proc = [], None
    # Use consecutive statement numbers so comments and blank lines do not split runs.
    pos = 0
    for number, line in enumerate(source.splitlines(), 1):
        stmt = line.split("!", 1)[0].strip().lower()
        if not stmt or stmt.startswith("#"):
            continue
        pos += 1
        if re.match(r"end\s*(?:subroutine|function)\b|^end$", stmt):
            if proc:
                functions.append((proc[0], pos, proc[1]))
            proc, stack = None, []
        elif m := re.match(r"(?:\w+\s+)*(?:subroutine|function)\s+(\w+)", stmt):
            proc, stack = (pos, m[1]), []
        elif re.match(r"end\s*do\b", stmt):
            if stack:
                head, lineno = stack.pop()
                loops.append((head, pos, lineno, lineno))
        elif re.match(r"do(?:\s+\w+\s*=|\s+(?:while|concurrent)\s*\(|\s*$)", stmt):
            stack.append((pos, number))
        elif m := re.match(r"call\s+(\w+)\s*\(", stmt):
            calls.append((pos, pos, number, m[1]))
    return loops, functions, calls


def nominate(path, sites):
    source = path.read_text(errors="replace")
    parse = fortran_structure if path.suffix.lower().startswith(".f") else c_structure
    loops, functions, calls = parse(source)
    def marked(loop, marks):
        return any(n in marks for n in range(loop[2], loop[3] + 1))
    outlined = [l for l in loops if marked(l, sites["outlined"])]
    parents = [l for l in loops if not any(p[0] <= l[0] <= p[1] for p in outlined)]
    short = [l for l in parents if marked(l, sites["short"])]
    def parent(pos):
        return max((l for l in parents if l[0] < pos < l[1]), default=None)
    names = set()
    for start, _, line, _ in short:
        outer = parent(start)
        if outer:
            yield "a", line, f"outer {outer[2]}"
        owner = max((f for f in functions if f[0] < start < f[1]), default=None)
        if owner:
            names.add(owner[2])
    sections = [(l[0], l[1], l[2]) for l in short]
    for start, end, line, name in calls:
        if (name in names and any(f[0] < start < f[1] for f in functions)
                and not any(p[0] < start < p[1] for p in outlined)):
            if outer := parent(start):
                yield "c", line, f"{name} in outer {outer[2]}"
            sections.append((start, end, line))
    by_start = {s[0]: s for s in sections}
    successors = {s[1] + 1 for s in sections}
    for start, end, line in sorted(sections):
        if start in successors:
            continue
        run = [line]
        while end + 1 in by_start:
            _, end, next_line = by_start[end + 1]
            run.append(next_line)
        if len(run) > 1:
            yield "b", line, ",".join(map(str, run))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--shared", type=Path, required=True)
    args = parser.parse_args()
    shared = args.shared.resolve()
    print("program\tform\tfile\tline\tevidence")
    for row in Path(__file__).with_name("programs.tsv").read_text().splitlines():
        stratum, *projects = row.split()
        for i, project in enumerate(projects, 1):
            program = f"{stratum}{i}"
            roots = (shared / f"S16-{t}/corpus/parallel" / program for t in (131, 129, 126))
            root = next((p for p in roots if (p / "build.log").is_file()), None)
            if not root:
                print(f"{program}\tcoverage\t-\t0\tmissing log")
                continue
            sites = diagnostics(root / "build.log")
            wanted = [name for name, s in sites.items() if s["short"]]
            source = shared / "S16-126/src" / project
            merged = defaultdict(lambda: defaultdict(set))
            resolved = 0
            for name, path in resolve_sources(wanted, root / "build", source):
                resolved += 1
                for tag, lines in sites[name].items():
                    merged[path][tag].update(lines)
            count = Counter()
            for path, marks in merged.items():
                for form, line, why in sorted(set(nominate(path, marks))):
                    print(program, form, path.relative_to(shared), line, why, sep="\t")
                    count[form] += 1
            print(f"{program}\tcoverage\t{root.relative_to(shared)}/build.log\t0\t"
                  f"files={resolved}/{len(wanted)} a={count['a']} b={count['b']} c={count['c']}",
                  flush=True)


if __name__ == "__main__":
    main()
