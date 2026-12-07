"""Check an IMCI inventory against independent demand counts and a source text."""

import argparse
import csv
import re
import unicodedata
from collections import Counter
from pathlib import Path


RESEARCH = Path(__file__).resolve().parents[1] / "docs" / "research"
INVENTORY = RESEARCH / "imci-intrinsics-inventory.tsv"
METHOD = INVENTORY.with_suffix(".md")
WINDOW = 8


def read_tsv(path):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream, delimiter="\t"))


def words_in(text):
    return re.findall(r"[a-z0-9_]+", unicodedata.normalize("NFKC", text).lower())


def word_windows(words):
    return zip(*(words[start:] for start in range(WINDOW)))


def check_verbatim(manual, paths):
    """Check eight artifact words at a time, expanding Unicode ligatures.

    R27 extraction can lose letters of fi/fl/ff/ffi/ffl and split the
    surrounding word. Check those windows against the compact character
    stream too. For a quick filter strip f/i/l on both sides, then confirm
    each candidate using a regex that permits loss only within ligatures.
    """
    source = words_in(manual.read_bytes().decode("utf-8", errors="replace"))
    exact = set(word_windows(source))
    compact = "".join(source)
    discard = str.maketrans("", "", "fil")
    skeleton = compact.translate(discard)
    ligature = re.compile(r"ff[il]?|f[il]")
    overlap = False
    for path in paths:
        candidates = set(word_windows(words_in(path.read_text(encoding="utf-8"))))
        hits = candidates & exact
        for window in candidates - hits:
            if not any(ligature.search(word) for word in window):
                continue
            if "".join(window).translate(discard) not in skeleton:
                continue
            pattern = "".join(ligature.sub(lambda m: "".join(c + "?" for c in m[0]), word)
                              for word in window)
            if re.search(pattern, compact):
                hits.add(window)
        print(f"{path.name} intersecting {WINDOW}-word windows with {manual.name}: {len(hits)}")
        overlap |= bool(hits)
    if overlap:
        raise SystemExit("Review source-text overlap before acceptance")


def core_counts(header):
    source = header.read_text(encoding="utf-8").replace("\\\n", "")
    source = re.sub(r'''/\*[\s\S]*?\*/|//[^\n]*|"(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*' ''',
                    " ", source, flags=re.VERBOSE)
    counts = Counter(re.findall(r"\b(_mm512_\w+)\s*\(", source))
    template = re.search(r"^#define TRANSCENDENTALS\(op\) (.*)$", source, re.MULTILINE)
    if template is None:
        raise ValueError("ISPC 1.8.2 math macro missing")
    suffixes = re.findall(r"_mm512_##op##_([a-z]+)\s*\(", template[1])
    for operation in re.findall(r"^TRANSCENDENTALS\((\w+)\)", source, re.MULTILINE):
        counts.update("_mm512_" + operation + "_" + suffix for suffix in suffixes)
    return counts


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manual", type=Path, help="plain text of R27, 327364-001")
    inputs = parser.add_mutually_exclusive_group(required=True)
    inputs.add_argument("--core", type=Path, help="ISPC 1.8.2 examples/intrinsics/knc.h")
    inputs.add_argument("--counts", type=Path, help="independent name/knc_h_sites TSV")
    inputs.add_argument("--headers", type=Path, nargs="+", help="check IMCI header text against R27")
    args = parser.parse_args()
    if args.headers:
        return check_verbatim(args.manual, args.headers)
    if args.core:
        expected = core_counts(args.core)
    else:
        expected = {row["name"]: int(row["knc_h_sites"]) for row in read_tsv(args.counts)}

    rows = read_tsv(INVENTORY)
    if len({r["name"] for r in rows}) != len(rows):
        raise SystemExit("Duplicate inventory name")
    intrinsics = [r for r in rows if r["kind"] == "intrinsic"]
    actual = {}
    for row in intrinsics:
        sites = int(row["sites"])
        if (row["first"] == "yes") != (sites > 0):
            raise SystemExit("Demand flag disagrees with count for " + row["name"])
        if sites:
            actual[row["name"]] = sites
    mismatch = sorted(k for k in expected.keys() | actual.keys() if expected.get(k) != actual.get(k))
    if mismatch:
        raise SystemExit("ISPC count mismatch for " + ", ".join(mismatch))
    print(f"ISPC core {len(actual)}/{len(expected)} distinct names, {sum(actual.values())} sites")

    check_verbatim(args.manual, (INVENTORY, METHOD))


if __name__ == "__main__":
    main()
