#!/usr/bin/env python3
"""S17C-01 cross-language reach probe (data, not T1): compile each mNN.{c,cc,f90}
and report per function whether the mechanism's code appears.  Compile only.
usage: run_probe.py [--compiler xgcc|installed] [mNN ...]"""
import os, re, subprocess, sys, json
HERE = os.path.dirname(os.path.abspath(__file__))
W = os.path.abspath(os.path.join(HERE, "../../../_shared")).replace(chr(92), "/")
B = W + "/S16-253/gcc-build/gcc"
P = W + "/gcc-knc-16.2.0-ce1f78844d1"
CXXINC = ["-isystem", P + "/k1om-mpss-linux/include/c++/16.2.0", "-isystem", P + "/k1om-mpss-linux/include/c++/16.2.0/k1om-mpss-linux"]
CC = {"c": [B + "/xgcc", "-B" + B], "cc": [B + "/xg++", "-B" + B] + CXXINC, "f90": [B + "/gfortran", "-B" + B]}
KNC = ["-march=knc"]
PH = ["-mphinix", "-mknc-card=7120"]
# id: (name, options, positive regex, negative regex or None, kind)
M = {
 "m01": ("scan lowering", ["-O2"] + PH, r"__knc_scan", None),
 "m02": ("phinix autopar", ["-O2"] + PH, r"_loopfn|__knc_autopar|GOMP_", None),
 "m03": ("O2 vectorizer", ["-O2"] + KNC, r"%zmm\d", None),
 "m04": ("fast-math reduction", ["-O3", "-ffast-math"] + KNC, r"vaddps\s+%zmm\d+\{cdab\}", None),
 "m05": ("gather", ["-O3", "-fvect-cost-model=unlimited"] + KNC, r"vgatherdps", None),
 "m06": ("scatter", ["-O3", "-fvect-cost-model=unlimited"] + KNC, r"vscatterdps", None),
 "m07": ("masked tail", ["-O2", "-ftree-vectorize", "--param=vect-masked-epilogue-min-niters=0"] + KNC, r"vaddps\s[^\n]*\{%k[1-7]\}", None),
 "m08": ("prefetch", ["-O3", "-ffp-contract=off"] + KNC, r"vprefetch0", None),
 "m09": ("vmath", ["-O2", "-fno-math-errno"] + KNC, r"__knc_vmath_sinf_16", None),
 "m10": ("fp max", ["-O2", "-ftree-vectorize", "-fno-math-errno", "-ffinite-math-only", "-fno-signed-zeros"] + KNC, r"vgmaxps", None),
 "m11": ("copy stays vector", ["-O2"] + KNC, r"vmov\w*pd\s+%zmm|vpackstore[lh]pd", r"\b(memcpy|memmove)\b"),
 "m12": ("parloops histogram", ["-O2", "-ftree-parallelize-loops=4"] + KNC, r"GOMP_parallel", None),
 "m13": ("parloops int sum", ["-O3", "-ftree-parallelize-loops=4"] + KNC, r"GOMP_parallel", None),
 "m14": ("parloops rows", ["-O3", "-ftree-parallelize-loops=60"] + KNC, r"GOMP_parallel", None),
 "m15": ("byte convert", ["-O2", "-ftree-vectorize"] + KNC, r"\{[us]int8\}", None),
 "m16": ("NGO store", ["-O2", "-ffp-contract=off", "-fno-unroll-loops"] + KNC, r"vmovnrngoap", None),
 "m17": ("permute loops", ["-O3"] + KNC, r"\bvpermd\s", None),
 "m18": ("column walk", ["-O3", "-fopt-info-loop-optimized"] + KNC, None, None),
 "m19": ("small products", ["-O3", "--param=knc-small-nest-slp=1"] + KNC, r"vfmadd\d+ps", None),
}
def funcs(src, lang):
    t = open(src).read()
    if lang == "f90":
        return sorted(set(re.findall(r"(?im)^\s*(?:subroutine|function)\s+(m\d\d_\w+)", t)))
    return sorted(set(re.findall(r"\b(m\d\d_\w+)\s*\(", t)))
def blocks(asm):
    out, cur, name = {}, [], None
    for ln in asm.splitlines():
        m = re.match(r"^([A-Za-z_][\w.$]*):", ln)
        if m and not ln.startswith(".L"):
            if name: out[name] = "\n".join(cur)
            name, cur = m.group(1), []
        elif name: cur.append(ln)
    if name: out[name] = "\n".join(cur)
    return out
def run(mid, lang, extra=()):
    src = f"{HERE}/{mid}.{lang}"
    name, opts, pos, neg = M[mid]
    cmd = CC[lang] + opts + list(extra) + ["-S", "-o", "-"]
    if lang == "f90": cmd += ["-ffree-form"]
    r = subprocess.run(cmd + [src], capture_output=True, text=True, env=dict(os.environ, PATH=W + "/toolchain/cygwin/bin" + os.pathsep + os.environ["PATH"]))
    if r.returncode: return None, repr(cmd[:2])+r.stderr
    return (r.stdout, r.stderr), None
def main():
    ids = [a for a in sys.argv[1:] if a in M] or sorted(M)
    res = {}
    for mid in ids:
        name, opts, pos, neg = M[mid]
        for lang in ("c", "cc", "f90"):
            src = f"{HERE}/{mid}.{lang}"
            if not os.path.exists(src): continue
            o, err = run(mid, lang)
            if o is None:
                print(f"{mid} {lang} COMPILE-FAIL: {err.strip().splitlines()[:3]}"); continue
            asm, info = o
            bl = blocks(asm)
            for f in funcs(src, lang):
                sym = f + ("_" if lang == "f90" else "")
                txt = "\n".join(v for k, v in bl.items() if k == sym or k.startswith(sym + "."))
                if not txt and not any(k.startswith(sym) for k in bl):
                    st = "ABSENT"
                elif pos is None:
                    lines = open(src).read().splitlines()
                    defs = sorted((i + 1, g) for g in funcs(src, lang) for i, l in enumerate(lines)
                                  if (g in l) and (lang == "f90" or "(" in l) and not l.lstrip().startswith("end"))
                    first = {}
                    for ln, g in defs: first.setdefault(g, ln)
                    order = sorted(first.items(), key=lambda t: t[1])
                    hit = False
                    for l in info.splitlines():
                        mm = re.search(r"(m\d\d)\.\w+:(\d+):\d+: optimized: column walk", l)
                        mm = mm if mm and mm.group(1) == mid else None
                        if mm:
                            ln = int(mm.group(2)); owner = ([g for g, s0 in order if s0 <= ln] or [None])[-1]
                            hit |= owner == f
                    st = "FIRES" if hit else "no"
                else:
                    ok = bool(re.search(pos, txt)) and not (neg and re.search(neg, txt))
                    st = "FIRES" if ok else "no"
                res[f"{mid}.{lang}.{f}"] = st
                print(f"{mid} {name:22s} {lang:3s} {f:20s} {st}")
    json.dump(res, open(HERE + "/probe-results.json", "w"), indent=1, sort_keys=True)
if __name__=="__main__": main()
