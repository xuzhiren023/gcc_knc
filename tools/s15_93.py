#!/usr/bin/env python3
"""S15-93: stage the card jobs for automatic parallelization behind a run-time overlap check. Nothing is run here.

  card                    build tests/regress/s15_93/overlap.c (code under test, serial reference, driver), lint it and
                          print its card_run line (.work/_shared/S15-93/test)
  ice                     compile GCC's C test corpora with the check forced on small loops; count compiler crashes
  build-wp | build-m5 --arm A (Cygwin python3) | census | stage | collect CAPTURE...
                          tools/s15_83.py's commands on the S15-83 programs whose `alias` share is above 20%, with
                          three arms from one compiler: knc-ser, knc-off60 (before: the check switched off) and
                          knc-par60 (after). Staging and tables: .work/_shared/S15-93 (card/lead.sh).

The compiler is this lane's installed prefix (gcc-knc-16.2.0-2 for slot 2; tools/s7_09_checks.py install)."""
import argparse
import shutil
import subprocess
import sys
from pathlib import Path

TOOLS = Path(__file__).resolve().parent
sys.path.insert(0, str(TOOLS))
import storage  # noqa: E402
import s15_83 as E  # noqa: E402
S, W = E.S, E.W

SLOT = storage.gcc_slot()
PREFIX = W.SHARED / ('gcc-knc-16.2.0' + ('' if SLOT == '1' else '-' + SLOT))
OUT = W.SHARED / 'S15-93'
PROGRAMS = ['fannkuch-redux', 'tramp3d-v4', 'PB-gemm', 'PB-cholesky', 'PB-ludcmp', 'PB-jacobi-2d', 'PB-heat-3d']
PAR = ['-ftree-parallelize-loops=60', '-fopt-info-loop-optimized']
ARMS = {E.REFERENCE: ('knc', E.BASE + ['-g']),
        'knc-off60': ('knc', E.BASE + PAR + ['--param=parloops-max-alias-checks=0']),
        'knc-par60': ('knc', E.BASE + PAR)}
TEST = OUT / 'test'
RUN = '''#!/bin/sh
# S15-93 card test (tools/s15_93.py card): every call must print "ok"; the last line is PASS or FAIL n.
cd "$(dirname "$0")" || exit 2
export LD_LIBRARY_PATH=$PWD
./overlap.mic
echo "S15-93 exit $?"
'''


def setup():
    """tools/s15_83.py's machinery with this ticket's folder, programs, arms and compiler."""
    OUT.mkdir(parents=True, exist_ok=True)
    E.OUT, E.CARD, E.ARMS, E.programs = OUT, OUT / 'card', ARMS, lambda: PROGRAMS
    S.OUT, S.ARMS, S.REFERENCE, S.BASELINE, S.ABSTOL, S.RELTOL = OUT, ARMS, E.REFERENCE, None, 0, 0
    W.KNC_BIN = PREFIX / 'bin'
    for name in [p for p in W.PROGRAMS if p not in PROGRAMS]:
        del W.PROGRAMS[name]
    cc = W.compile_commands  # keep symbols, as S15-83 does; its stage strips the card copies
    W.compile_commands = lambda *x: (lambda c, b: (c[:-1] + [[w for w in c[-1] if w != '-s']], b))(*cc(*x))


def build_m5(arm):
    T = S.recipes()
    T.corpus.compiler_prefix = lambda name: PREFIX
    for unit in [p for p in PROGRAMS if p not in W.PROGRAMS]:
        out = OUT / 'build' / arm / S.W_slug(unit)
        shutil.rmtree(out, ignore_errors=True)
        out.mkdir(parents=True)
        binary, args, files = T.S.build_uncached(unit, ARMS[arm][1], out)
        S.save_build(unit, arm, dict(status='built', binary=str(binary), args=list(args), files=[str(f) for f in files[1:]]))
        print('%-15s %-10s built' % (unit, arm), flush=True)


def stage():
    E.stage()
    lead = E.CARD / 'lead.sh'  # the same jobs under this ticket's name
    W.write_lf(lead, lead.read_text().replace('S15-83 card jobs (tools/s15_83.py stage)', 'S15-93 card jobs (tools/s15_93.py stage)')
               .replace('tools/s15_83.py collect', 'tools/s15_93.py collect'))


def card():
    TEST.mkdir(parents=True, exist_ok=True)
    env = W.env()
    gcc, src = W.posix(PREFIX / 'bin/k1om-mpss-linux-gcc'), W.posix(TOOLS.parent / 'tests/regress/s15_93/overlap.c')
    base, objs = [gcc, '-O3', '-march=knc'], []
    for name, flags in (('par', ['-DS93_KERNELS=par'] + PAR), ('ser', ['-DS93_KERNELS=ser']), ('main', [])):
        objs.append(W.posix(TEST / (name + '.o')))
        done = subprocess.run(base + flags + ['-c', src, '-o', objs[-1]], env=env, capture_output=True, text=True, check=True)
        if name == 'par':
            (TEST / 'par.log').write_text(done.stderr)
            for line in done.stderr.splitlines():
                if 'parallelizing' in line:
                    print(line)
    subprocess.run(base + objs + ['-ftree-parallelize-loops=60', '-Wl,--wrap=GOMP_parallel'] + W.LINK +
                   ['-o', W.posix(TEST / 'overlap.mic')], env=env, check=True)
    shutil.copyfile(PREFIX / 'k1om-mpss-linux/lib64/libgomp.so.1.0.0', TEST / 'libgomp.so.1')
    for scrap in objs:
        Path(scrap).unlink()
    subprocess.run([sys.executable, str(TOOLS / 'knc_lint'), str(TEST / 'overlap.mic')], check=True)
    W.write_lf(TEST / 'run.sh', RUN)
    rel = '.work/_shared/S15-93/test/'
    W.write_lf(TEST / 'files.txt', ''.join(rel + f + '\n' for f in ('overlap.mic', 'libgomp.so.1')))
    print('python tools/card_run --threads 240 --timeout 300 --file-list %sfiles.txt %srun.sh > %sout.txt 2>&1' % (rel, rel, rel))


def ice():
    """Compile GCC's own C corpora with the check forced on small loops (2 threads, 2 iterations per thread): an
    internal compiler error is a failure; counts the loops that got a guard. A failing file is recompiled with the
    check off to tell whether the failure is this ticket's."""
    from concurrent.futures import ThreadPoolExecutor
    root = W.SHARED / storage.GCC_SLOTS[SLOT][0] / 'gcc/testsuite'
    flags = ['-O3', '-march=knc', '-ftree-parallelize-loops=2', '--param=parloops-min-per-thread=2',
             '-fopt-info-loop-optimized', '-w', '-S', '-o', '/dev/null']
    gcc = W.posix(PREFIX / 'bin/k1om-mpss-linux-gcc')
    run = lambda f, more=(): subprocess.run([gcc] + flags + list(more) + [W.posix(f)], env=W.env(), capture_output=True,
                                            text=True, errors='replace', timeout=600).stderr
    bad = lambda text: 'internal compiler error' in text or 'Segmentation fault' in text
    sources = [f for d in ('gcc.c-torture/compile', 'gcc.c-torture/execute', 'gcc.dg/vect', 'gcc.dg/autopar', 'gcc.dg/graphite')
               for f in sorted((root / d).rglob('*.c'))]
    with ThreadPoolExecutor(8) as pool:
        texts = list(pool.map(run, sources))
    guarded = sum(t.count('address range') for t in texts)
    failed = [f for f, t in zip(sources, texts) if bad(t)]
    ours = [f for f in failed if not bad(run(f, ['--param=parloops-max-alias-checks=0']))]
    print('%d files, %d loops parallelized behind a guard, %d internal compiler errors, %d of them only with the check on'
          % (len(sources), guarded, len(failed), len(ours)))
    for f in failed:
        print('ICE%s %s' % (' (check on only)' if f in ours else '', f.relative_to(root).as_posix()))
    return 1 if ours else 0


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('command', choices=['card', 'ice', 'build-wp', 'build-m5', 'census', 'stage', 'collect'])
    p.add_argument('captures', nargs='*')
    p.add_argument('--arm', choices=list(ARMS), help='build-m5: the arm (one process per arm)')
    a = p.parse_args(argv)
    setup()
    sys.exit({'card': card, 'ice': ice, 'build-wp': S.build_wp, 'build-m5': lambda: build_m5(a.arm), 'census': E.census, 'stage': stage,
     'collect': lambda: E.collect(a.captures)}[a.command]())


if __name__ == '__main__':
    main()
