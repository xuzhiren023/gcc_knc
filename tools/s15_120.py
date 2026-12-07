#!/usr/bin/env python3
"""S15-120: vector math census parsers. Classify -fopt-info-vec-missed lines (which loops a math call refuses) and
objdump call lines (scalar libm vs __knc_vmath_* calls, in loops or not). Held-out units are never built.
Driver and report (builds 194 programs x 3 flag sets) live in .work/_shared/S15-120/census.py, not in git.
"""
import re, sys  # noqa: E401
from pathlib import Path

TOOLS = Path(__file__).resolve().parent
ROOT = TOOLS.parent
sys.path.insert(0, str(TOOLS))

# What GCC vectorizes with glibc libmvec on x86 (S10-07), and what libknc_vmath binds (S10-02/03, S10-07, S10-08).
SET = set('acos acosh asin asinh atan atan2 atanh cbrt cos cosh erf erfc exp exp10 exp2 expm1 hypot log log10 log1p '
          'log2 pow sin sincos sinh tan tanh'.split())
UNBOUND = {'atan', 'acosh', 'asinh', 'atanh', 'sincos'}  # no __knc_vmath_<name>_<lanes>; float atanf is bound
OTHER = set('gamma lgamma tgamma lgamma_r j0 j1 jn y0 y1 yn fmod remainder remquo drem ceil floor round trunc rint '
            'nearbyint lrint llrint lround llround fabs sqrt fma ldexp scalbn scalbln frexp modf nextafter nexttoward '
            'copysign fmin fmax fdim logb ilogb significand scalb exp10 pow10 isnan isinf finite cabs hypot'.split()) - SET
COMPLEX = {'cabs', 'carg', 'cimag', 'creal', 'conj', 'cproj', 'cexp', 'clog', 'cpow', 'csqrt', 'csin', 'ccos', 'ctan',
           'casin', 'cacos', 'catan', 'csinh', 'ccosh', 'ctanh', 'casinh', 'cacosh', 'catanh', 'clog10'}
CONFIGS = {  # name: flags
    'O2': ['-O2', '-march=knc'],
    'O2-nomatherrno': ['-O2', '-march=knc', '-fno-math-errno'],
    'phinix': ['-mphinix', '-march=knc', '-mknc-card=7120'],
}
OPTINFO = '-fopt-info-vec-missed'
LIBRARY = re.compile(r'^(_ZNS|_ZNK?S[a-z]|_ZSt|_ZN9__gnu|_ZNK9__gnu|__knc_vmath|__cxa|__gxx|_Unwind|_dl_|__libc|_IO_)')


def base_of(name):
    """(base name, precision) of a libm name: sinf is ('sin', 'float'), sinl ('sin', 'long double')."""
    name = re.sub(r'^__(.*?)(_finite)?$', r'\1', name)
    if name in SET or name in OTHER or name in COMPLEX:
        return name, 'double'
    for suffix, prec in (('f', 'float'), ('l', 'long double')):
        stem = name[:-1]
        if name.endswith(suffix) and (stem in SET or stem in OTHER or stem in COMPLEX):
            return stem, prec
    return None, None


def kind_of(name):
    """libm-set (libmvec set), libm-other, complex, long-double, vmath (an entry point), or None (not math)."""
    if re.match(r'__knc_vmath_[a-z0-9]+_(8|16)(_m)?$', name):
        return 'vmath'
    base, prec = base_of(name)
    if base is None:
        return None
    if prec == 'long double':
        return 'long-double'
    return 'complex' if base in COMPLEX and base not in SET else 'libm-set' if base in SET else 'libm-other'


def bound(name):
    """True if libknc_vmath has an entry point for this libm name (float or double)."""
    base, prec = base_of(name)
    return base in SET and prec in ('float', 'double') and not (base in UNBOUND and not (base == 'atan' and prec == 'float'))


# ------------------------------------------------------------------------------------------------ opt-info
LOOP = re.compile(r"^(\S+?):(\d+):(\d+): missed: couldn't vectorize loop")
CLOBBER = re.compile(r'^(\S+?):(\d+):(\d+): missed: statement clobbers memory: (?:\S+ = )?(?:\([^)]*\) )?([A-Za-z_]\w*) \(')
REASON = re.compile(r'^(\S+?):(\d+):(\d+): missed: (?!couldn\'t vectorize loop|statement clobbers memory)(.*)$')


def classify_optinfo(text, errno=True):
    """One row per (loop, math function) from -fopt-info-vec-missed text. A block runs from a "couldn't vectorize
    loop" line to the next one. reason: 'errno' (set function, errno on), 'not in set' (math function outside the
    libmvec set, or without an entry point), 'other refusal in loop' (the loop has a different refusal too),
    'other' (a set function with no errno and no other reason). Non-math calls are not listed."""
    blocks, cur = [], None
    for line in text.splitlines():
        m = LOOP.match(line)
        if m:
            cur = dict(file=m[1], line=int(m[2]), col=int(m[3]), calls=[], other=[])
            blocks.append(cur)
        elif cur is not None:
            c = CLOBBER.match(line)
            r = REASON.match(line)
            if c:
                cur['calls'].append(c[4])
            elif r and 'KNC candidate' not in r[4]:
                cur['other'].append(r[4].strip())
    rows = []
    for b in blocks:
        for func in dict.fromkeys(b['calls']):
            kind = kind_of(func)
            if kind in (None, 'vmath'):
                continue
            if kind != 'libm-set' or not bound(func):
                reason = 'not in set'
            elif b['other']:
                reason = 'other refusal in loop'
            else:
                reason = 'errno' if errno else 'other'
            rows.append(dict(file=b['file'], line=b['line'], func=func, kind=kind, reason=reason,
                             other='; '.join(dict.fromkeys(b['other']))[:120]))
    return rows


# ------------------------------------------------------------------------------------------------ objdump
HEADER = re.compile(r'^([0-9a-f]+) <(.+)>:$')
INSN = re.compile(r'^\s*([0-9a-f]+):\s+(?:[0-9a-f]{2} )*\s*(\w+)\s*(.*)$')


def classify_objdump(text):
    """Calls to math functions in objdump -d text: dict(caller, callee, kind, in_loop). in_loop: a backward branch
    of the same function spans the call. Library functions (libstdc++, libknc_vmath internals) are skipped."""
    rows, func, calls, jumps = [], None, [], []

    def close():
        for addr, callee in calls:
            if func and not LIBRARY.match(func):
                rows.append(dict(caller=func, callee=callee, kind=kind_of(callee),
                                 in_loop=any(t <= addr <= j for j, t in jumps)))
    for line in text.splitlines():
        h = HEADER.match(line)
        if h:
            close()
            func, calls, jumps = h[2], [], []
            continue
        m = INSN.match(line)
        if not m or func is None:
            continue
        addr, op, rest = int(m[1], 16), m[2], m[3]
        target = re.match(r'([0-9a-f]+)\s+<([^>]*)>', rest)
        if op.startswith('call') and target:
            callee = re.sub(r'(@plt|\+0x[0-9a-f]+)$', '', target[2])
            if kind_of(callee):
                calls.append((addr, callee))
        elif op.startswith('j') and target and int(target[1], 16) <= addr:
            jumps.append((addr, int(target[1], 16)))
    close()
    return [r for r in rows if r['kind']]
