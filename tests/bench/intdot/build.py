"""S15-67: build the intdot card binaries for every option, save vectorizer notes and
inner-loop assembly, lint, and print one summary line per loop x option. No card job.

Usage: build.py                       all four options
       build.py --kernel NAME FILE   a hand-written loops replacement (.c or .s)

Output (overwritten each run) under .work/_shared/S15-67/<option>/:
  intdot.mic, loops.s, vec.txt (-fopt-info-vec-all), summary.txt
and the card job directory .work/_shared/S15-67/card/: intdot-<option>.mic, card.sh.
Only loops.c takes the option under test; ref.c is -O0 and intdot.c -O2, both with the
same compiler. loops.c and ref.c use -std=c11: KNC scalar float is x87
(__FLT_EVAL_METHOD__ 2), and only standard excess precision makes the in-order float
outer sum of blk32 independent of register allocation, so -O0 is a fixed reference.
"""
import os
from pathlib import Path
import re
import runpy
import shutil
import subprocess
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
PROJECT = ROOT.parent.parent if ROOT.parent.name == '.work' else ROOT
SHARED = PROJECT / '.work/_shared'
TC = SHARED / 'toolchain'
KNC = SHARED / 'gcc-knc-16.2.0-5/bin/k1om-mpss-linux-gcc'
OLD = TC / 'cross/bin/k1om-mpss-linux-gcc'  # MPSS GCC 5.1.1
OUT = SHARED / 'S15-67'
OPTIONS = {
    'knc-O2': (KNC, ['-O2', '-march=knc']),
    'knc-O3': (KNC, ['-O3', '-march=knc']),
    'knc-mphinix': (KNC, ['-mphinix', '-march=knc']),
    'gcc511-O2': (OLD, ['-O2']),
}
LOOP_LINES = {'s8s8': 12, 'u8s8': 21, 's16s16': 30, 'q4s8': 40, 'blk32': (53, 55)}


def run(args, env, **kw):
    print('+', ' '.join(map(str, args)), flush=True)
    return subprocess.run(list(map(str, args)), env=env, check=True, timeout=600, **kw)


def summarize(name, vec, asm):
    """Per loop: vectorized or not, the decisive vectorizer lines, the inner loop."""
    lines = vec.splitlines()
    out = []
    for loop, ln in LOOP_LINES.items():
        nums = ln if isinstance(ln, tuple) else (ln,)
        mine = [l for l in lines if any(re.search(r'loops.c:%d:' % k, l) for k in nums)]
        done = [l for l in mine if 'loop vectorized' in l]
        why = [l for l in mine if re.search(r'missed: +(not vectorized|couldn.t vectorize|.*not supported|'
                                             r'.*unsupported|.*failed)', l)]
        status = 'vectorized' if done else 'scalar'
        out.append('%s %s %s' % (loop, name, status))
        out += ['  ' + re.sub(r'^.*/(loops\.c:)', r'\1', l) for l in dict.fromkeys(done + why)][:8]
        # Inner loop: the backward-branch block densest in vector instructions
        # (the vector main loop when there is one, else the scalar loop).
        body = re.search(r'\ndot_%s:\n(.*?)\n\t\.size\tdot_%s' % (loop, loop), asm, re.S)
        if body:
            text = body.group(1).splitlines()
            labels = {t[:-1]: i for i, t in enumerate(text) if re.match(r'\.L\w+:$', t)}
            best = None
            for i, t in enumerate(text):
                m = re.match(r'\s+j\w+\s+(\.L\w+)$', t)
                if m and labels.get(m.group(1), i) < i:
                    block = text[labels[m.group(1)]:i + 1]
                    vector = sum(1 for b in block if re.match(r'\s+v', b))
                    key = (vector > 0, vector / len(block), vector)
                    if best is None or key > best[0]:
                        best = (key, block)
            if best:
                out.append("  inner loop: %d instructions, %d vector" % (len(best[1]) - 1, best[0][2]))
                out += ['    ' + b.strip() for b in best[1]]
    return '\n'.join(out) + '\n'


def main():
    env = os.environ.copy()
    env['PATH'] = os.pathsep.join(str(TC / p) for p in ('cross/bin', 'cygwin/bin')) + os.pathsep + env.get('PATH', '')
    if os.name == 'nt':
        script = subprocess.check_output([str(TC / 'cygwin/bin/cygpath.exe'), '-u', str(Path(__file__))], text=True).strip()
        args = [subprocess.check_output([str(TC / 'cygwin/bin/cygpath.exe'), '-u', a], text=True).strip()
                if Path(a).is_file() else a for a in sys.argv[1:]]
        return subprocess.call([str(TC / 'cygwin/bin/python3.12.exe'), script, *args], env=env)
    env['LC_ALL'] = 'C'
    env['TMPDIR'] = str(SHARED / 'tmp')
    lint = runpy.run_path(str(ROOT / 'tools/knc_lint'))['lint']
    common = ['--sysroot=' + str(TC / 'sysroot'), '-Wall', '-Wextra']
    report = []
    card = OUT / 'card'
    card.mkdir(parents=True, exist_ok=True)
    options = OPTIONS
    if sys.argv[1:2] == ['--kernel']:
        # A hand-written replacement for loops.c (.c or .s defining every dot_* symbol),
        # built with GCC-KNC -O2 -march=knc; same harness, references and card job.
        name, source = sys.argv[2], Path(sys.argv[3]).resolve()
        options = {name: (KNC, ['-O2', '-march=knc'], source)}
    for name, spec in options.items():
        cc, flags = spec[:2]
        source = spec[2] if len(spec) > 2 else HERE / 'loops.c'
        out = OUT / name
        out.mkdir(parents=True, exist_ok=True)
        loops = ['-std=c11', *flags, *common, source]
        # Relative name, run in out: GCC 5.1 splits -fopt-info-...=FILE at any '-' in FILE.
        if source.suffix == '.c':
            run([cc, *loops, '-S', '-o', 'loops.s', '-fopt-info-vec-all=vec.txt'], env, cwd=out)
        else:
            shutil.copyfile(source, out / 'loops.s')
            (out / 'vec.txt').write_text('')
        run([cc, *loops, '-c', '-o', out / 'loops.o'], env)
        run([cc, '-std=c11', '-O0', *common, '-c', HERE / 'ref.c', '-o', out / 'ref.o'], env)
        run([cc, '-std=gnu11', '-O2', *common, '-pthread', HERE / 'intdot.c', out / 'loops.o', out / 'ref.o',
             '-lrt', '-o', out / 'intdot.mic'], env)
        (out / 'loops.o').unlink()
        (out / 'ref.o').unlink()
        bad = list(lint(out / 'intdot.mic', TC, env))
        if bad:
            print('\n'.join(map(str, bad[:10])))
            return 1
        shutil.copyfile(out / 'intdot.mic', card / ('intdot-%s.mic' % name))
        text = summarize(name, (out / 'vec.txt').read_text(), (out / 'loops.s').read_text())
        (out / 'summary.txt').write_text(text)
        report.append(text)
    shutil.copyfile(HERE / 'card.sh', card / 'card.sh')
    print(''.join(report))
    print('PASS intdot card build and lint for %d options (not executed)' % len(options))
    return 0


if __name__ == '__main__':
    sys.exit(main())
