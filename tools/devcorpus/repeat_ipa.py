"""Compare linked KNC builds of two bounded cross-TU workloads."""
import re
import subprocess

from repeat_inputs import BASE, SCRATCH, SHARED


def main():
    gcc = SHARED / "gcc-knc-16.2.0-5/bin/k1om-mpss-linux-gcc"
    iris = SHARED / "S16-129/corpus/serial/N10/build/source"
    kpp = BASE / "G2/build/source"
    programs = {"N10": [iris / "example4.c", iris / "genann.c"],
                "G2": sorted(p for p in kpp.glob("corpus_*.c") if "_mex_" not in p.name)}
    for name, sources in programs.items():
        dest = SCRATCH / "ipa" / name
        dest.mkdir(parents=True, exist_ok=True)
        for lto in ("-fno-lto", "-flto"):
            for pure in ("-fno-ipa-pure-const", "-fipa-pure-const"):
                subprocess.run([gcc, "-O2", "-std=gnu17", "-march=knc", "-ftree-parallelize-loops=60",
                                lto, pure, "-fdump-tree-optimized-blocks-lineno",
                                *sources, "-lm", "-o", "probe"], cwd=dest, check=True)
                print(name, lto, pure)
                # Print source-located operations at the driver calls and dot
                # products. In an LTO link only the LTRANS dumps are post-IPA.
                for f in sorted(dest.glob("*.optimized")):
                    if lto != "-flto" or "ltrans" in f.name:
                        with f.open(errors="replace") as data:
                            for line in data:
                                if re.search(r"(?:example4.c:(?:96|103)|genann.c:(?:241|267)|"
                                             r"corpus_Integrator.c:(?:627|632)):\d+\]", line):
                                    print(line.strip()[:380])
                    f.unlink()


if __name__ == "__main__":
    main()
