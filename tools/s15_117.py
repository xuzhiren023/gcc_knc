#!/usr/bin/env python3
"""S15-117: stage the card jobs of the column-walk pass. Nothing is run on the card here.

  cmp A B   the card driver's dump comparison (tools/s15_92/run.sh cmp): EQUAL, or DIFFER and exit 1
  stage     build PB-ludcmp and PB-cholesky at N=512, plus a large vectorized column walk with an
            overlapping call, with the pass off (stock) and on (cw) at both contraction settings.
            Lint each executable and print the card_run commands and compiler decisions.
  ice       compile GCC's C test corpora with the pass forced onto every nest; count compiler crashes

The compiler comes from the lane's GCC build tree."""
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import storage  # noqa: E402
import s15_92 as P  # noqa: E402

SLOT = storage.gcc_slot()
BUILD = P.SHARED / ('gcc-build' if SLOT == '1' else 'gcc-build-' + SLOT) / 'gcc'
KNC = [BUILD / 'xgcc.exe', '-B' + BUILD.as_posix() + '/']
OUT = P.SHARED / 'S15-117'
ARMS = {'stock': ['-fno-loop-column-walk'], 'cw': []}
FORCE = ['-floop-column-walk', '--param=colwalk-min-stride=1']


def stage():
    card, gen = OUT / 'card', OUT / 'gen'
    card.mkdir(parents=True, exist_ok=True)
    P.sources(gen)
    lines = []
    for name in [*P.POLY, 'colwalk']:
        size = '2000' if name == 'colwalk' else '512'
        src = P.ROOT / 'tools/s15_117/colwalk.c' if name == 'colwalk' else gen / (name + '-stock.c')
        inc = [] if name == 'colwalk' else ['-I', P.PB / 'utilities', '-I', (P.PB / P.POLY[name][0]).parent,
                                            '-DDATA_TYPE_IS_DOUBLE', P.PB / 'utilities/polybench.c']
        if name == 'colwalk':
            update = next(i for i, line in enumerate(src.read_text().splitlines(), 1) if 'c[r][s] -=' in line)
            vect_msg = re.compile(r'colwalk\.c:(%d|%d):\d+: optimized: loop vectorized' % (update - 1, update))
        prog = name + size
        for tag, contract in P.TAGS.items():
            rows = []
            for arm, flags in ARMS.items():
                exe = card / ('%s-%s-%s.mic' % (prog, arm, tag))
                cmd = [*KNC, '-O3', '-march=knc', '-DN=' + size, *contract, *flags, '-DS92_ARM_NAME=' + arm,
                       '-fopt-info-optimized', '-I', P.SRC, src, *inc, '-o', exe, '-lm']
                done = P.sh(cmd, capture_output=True, text=True, errors='replace')
                if done.returncode:
                    raise SystemExit('failed: %s\n%s' % (' '.join(map(str, cmd)), done.stderr))
                P.build([sys.executable, P.ROOT / 'tools/knc_lint', exe])
                rows.append('.work/_shared/S15-117/card/' + exe.name)
                tiled = re.findall(r'^.+: optimized: column walk: loop nest tiled.*$', done.stderr, re.M)
                vectorized = name == 'colwalk' and bool(vect_msg.search(done.stderr))
                print(prog, arm, tag, 'tiled:', bool(tiled), 'vectorized update:', vectorized if name == 'colwalk' else 'n/a')
                for decision in tiled:
                    print(decision)
                if (arm == 'cw') != bool(tiled) or (name == 'colwalk' and not vectorized):
                    raise SystemExit('unexpected compiler decision for %s\n%s' % (exe.name, done.stderr[-2500:]))
            (card / ('%s-%s.list' % (prog, tag))).write_text('\n'.join(rows) + '\n', newline='\n')
            lines.append('python tools/card_run --benchmark --threads 1 --timeout 600 --file-list .work/_shared/S15-117/'
                         'card/%s-%s.list .work/_shared/S15-117/card/run.sh %s %s %d cw > .work/_shared/S15-117/'
                         'card/out/%s-%s.txt' % (prog, tag, prog, tag, 3 if tag == 'def' else 1, prog, tag))
    (card / 'out').mkdir(exist_ok=True)
    (card / 'run.sh').write_bytes((P.ROOT / 'tools/s15_92/run.sh').read_bytes().replace(b'\r', b''))
    (card / 'lead.sh').write_text('\n'.join(lines) + '\n', newline='\n')
    print('\n'.join(lines))


def ice():
    tests = P.SHARED / ('gcc' if SLOT == '1' else 'gcc-' + SLOT) / 'gcc/testsuite'
    files = [f for d in ('gcc.c-torture/compile', 'gcc.c-torture/execute', 'gcc.dg/vect', 'gcc.dg/graphite')
             for f in sorted((tests / d).glob('*.c'))]
    took = crashes = compiled = 0
    for f in files:
        done = P.sh([*KNC, '-O3', '-march=knc', '-w', *FORCE, '-fopt-info-loop-optimized', '-S', f,
                     '-o', OUT / 'ice.s'], cwd=OUT, capture_output=True, text=True, errors='replace')
        took += done.stderr.count('column walk:')
        compiled += done.returncode == 0
        if 'internal compiler error' in done.stderr:
            crashes += 1
            print('ICE', f.name, done.stderr.splitlines()[0][:200])
    print('files %d, compiled %d, nests taken %d, internal compiler errors %d' % (len(files), compiled, took, crashes))
    return 1 if crashes or not compiled else 0


if __name__ == '__main__':
    if sys.argv[1:2] == ['cmp'] and len(sys.argv) == 4:
        sys.exit(P.main(sys.argv[1:]))
    sys.exit({'stage': stage, 'ice': ice}.get(sys.argv[1] if len(sys.argv) == 2 else '', lambda: sys.exit(__doc__))())
