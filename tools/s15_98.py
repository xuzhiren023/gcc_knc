#!/usr/bin/env python3
"""S15-98: temporal blocking of two-buffer stencils (grid2, PB-jacobi-2d, PB-heat-3d): build, stage and collect.
Exact bytes are the contract: an arm whose dump or printed result differs from the unmodified serial build is a BUG,
an arm without a dump verdict is UNVERIFIED; both are listed first and get no ratio. No card job is started here.
  host | selfcheck [--plant] | cmp A B | stage | collect CAPTURE...
Hand sources (tile driver tb.h, hooks s98.h, grid2.c, launcher) live in .work/_shared/S15-98/src, outside git."""
import os, re, shutil, statistics, subprocess, sys  # noqa: E401
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SHARED = ROOT.parent / '_shared' if (ROOT.parent / '_shared').is_dir() else ROOT / '.work/_shared'
OUT, SRC = SHARED / 'S15-98', SHARED / 'S15-98/src'
CYG, PREFIX = SHARED / 'toolchain/cygwin/bin', SHARED / 'gcc-knc-16.2.0-2'  # slot 2: ADR-0009 amendment 4 (lead)
PB = SHARED / 'S15-10/src/polybench-c-4.2.1-beta'
LINK = ['-Wl,-rpath-link,%s/lib64' % (SHARED / 'toolchain/sysroot').as_posix(), '-lm']
POLY = {'jacobi': 'stencils/jacobi-2d/jacobi-2d.c', 'heat': 'stencils/heat-3d/heat-3d.c'}
SIZES = {'xl': '-DEXTRALARGE_DATASET', 'l': '-DLARGE_DATASET', 'm': '-DMEDIUM_DATASET'}
CHECK = {'grid2': [], 'jacobi': ['-DN=70', '-DTSTEPS=2'], 'heat': ['-DN=24', '-DTSTEPS=3']}
# key -> (program, binary suffix, arguments, serial seconds estimated, arm set)
KEYS = {'grid2-big': ('grid2', '', '4096 640', 120, 'big'), 'grid2-cache': ('grid2', '', '160 20000', 3, 'small'),
        'grid2-odd': ('grid2', '', '1027 65', 1, 'small'), 'grid2-overlap': ('grid2', '', '1027 65 o', 1, 'guard'),
        **{'%s-%s' % (p, s): (p, '-' + s, '', e, 'big' if s == 'xl' else 'small') for p in POLY
           for s, e in zip(SIZES, (200, 20, 1))}}
PIN = {1: 'OMP_NUM_THREADS=60 OMP_PLACES=cores OMP_PROC_BIND=spread', 2: 'OMP_NUM_THREADS=120 OMP_PLACES=threads OMP_PROC_BIND=spread'}
TW = {'t%dw%d' % (t, w): 'S98_T=%d S98_TEAM=%d %s' % (t, 60 * w, PIN[w]) for t in (1, 2, 4, 8) for w in (1, 2)}
STREAM = {'n%dw%d' % (t, w): TW['t%dw%d' % (t, w)] + ' S98_NT=1' for t, w in ((1, 1), (1, 2), (4, 2))}  # no-read stores
AUTO = {'auto': 'OMP_PLACES=threads OMP_PROC_BIND=spread'}
ARMS = {'small': {'ser': '', **TW, **AUTO}, 'guard': {'ser': '', 't4w2': TW['t4w2'], **AUTO},
        'big': {'ser': '', **TW, **STREAM, **AUTO, **{a + 'h': e + ' S98_HUGE=1' for a, e in {**TW, **STREAM}.items()}}}
REPS = 3


def sh(cmd, extra=(), **kw):
    env = dict(os.environ, PATH=str(CYG) + os.pathsep + os.environ['PATH'], **dict(extra))
    return subprocess.run([c.as_posix() if isinstance(c, Path) else str(c) for c in cmd], env=env, **kw)


def build(cmd):
    done = sh(cmd, capture_output=True, text=True, errors='replace')
    if done.returncode:
        raise SystemExit('failed: %s\n%s' % (' '.join(map(str, cmd)), (done.stdout + done.stderr)[-2500:]))


def once(old, new, text):
    if text.count(old) != 1:
        raise SystemExit('expected one %r, found %d' % (old, text.count(old)))
    return text.replace(old, new)


def sources():
    """gen/<program>-stock.c: the source plus the hooks (marks, sum, dump; arrays through s98_alloc);
    gen/<program>-hand.c: the same with the nest's call sent to the tile driver and the self-check entry."""
    gen = OUT / 'gen'
    gen.mkdir(parents=True, exist_ok=True)
    entry = '\n{\n  if (getenv("S98_CHECK")) return s98_check(getenv("S98_CHECK")[0] == \'p\');'
    for name in ('grid2', *POLY):
        if name == 'grid2':
            stock = '#include "s98.h"\n' + (SRC / 'grid2.c').read_text()
            hand = once('  relax(n, steps, a, b);', '  s98_grid2(n, steps, a, b);', stock)
            hand = once('int main(int argc, char **argv)\n{', '#include "tb_grid2.h"\nint main(int argc, char **argv)' + entry, hand)
        else:
            fn = 'kernel_' + Path(POLY[name]).stem.replace('-', '_')
            stock = '#include "s98.h"\n#include "polybench.c"\n' + (PB / POLY[name]).read_text()
            stock = once('polybench_start_instruments;', 'polybench_start_instruments; s98_begin();', stock)
            stock = once('polybench_stop_instruments;', 's98_end(); polybench_stop_instruments;', stock)
            stock = once('polybench_prevent_dce(print_array(n, POLYBENCH_ARRAY(A)));', 'polybench_prevent_dce(print_array(n, POLYBENCH_ARRAY(A)));\n'
                         '  s98_sum("%s", (double *)*A, sizeof *A / 8); s98_done("%s", *A, *B, sizeof *A, sizeof *B);' % (name, name), stock)
            hand = re.sub(re.escape(fn) + r' ?\(tsteps, n, POLYBENCH_ARRAY', 's98_kernel(tsteps, n, POLYBENCH_ARRAY', stock)
            hand = once('int main(int argc, char** argv)\n{', '#include "tb_%s.h"\nint main(int argc, char** argv)' % name + entry, hand)
            assert hand.count('s98_kernel(') == 1
        (gen / (name + '-stock.c')).write_text(stock, newline='\n')
        (gen / (name + '-hand.c')).write_text(hand, newline='\n')
    return gen, ['-I', SRC, '-I', PB / 'utilities', '-I', PB / 'stencils/jacobi-2d', '-I', PB / 'stencils/heat-3d', '-DDATA_TYPE_IS_DOUBLE']


def host():
    gen, inc = sources()
    out = OUT / 'host'
    out.mkdir(exist_ok=True)
    for name, size in CHECK.items():
        for mask in (0, 4):
            build([CYG / 'gcc.exe', '-O2', '-fopenmp', '-ffp-contract=off', '-DTB_EMU', '-DTB_MINMASK=%d' % mask, *size, *inc,
                   gen / (name + '-hand.c'), '-o', out / ('%s-m%d.exe' % (name, mask)), '-lm'])
    build([CYG / 'gcc.exe', '-O2', SRC / 's98run.c', '-o', out / 's98run.exe'])


def selfcheck(plant):
    bad = 0
    for exe in sorted((OUT / 'host').glob('*-m?.exe')):
        done = sh([exe], {'S98_CHECK': 'p' if plant else '1', 'OMP_NUM_THREADS': '5'}, capture_output=True, text=True)
        print(done.stdout, end='')
        bad |= done.returncode != 0 or 'CHECK ' not in done.stdout
    return int(bad)


def stage():
    gen, inc = sources()
    card, cc = OUT / 'card', PREFIX / 'bin/k1om-mpss-linux-gcc.exe'
    rel = lambda p: '.work/_shared/' + Path(p).resolve().relative_to(SHARED.resolve()).as_posix()
    shutil.rmtree(card, ignore_errors=True)
    (card / 'out').mkdir(parents=True)
    commands = []
    for prog in ('grid2', *POLY):
        job = card / prog
        job.mkdir()
        for suffix, size in ([('', [])] if prog == 'grid2' else [('-' + s, [f]) for s, f in SIZES.items()]) + [('-check', CHECK[prog])]:
            for arm, flags in (('ser', []), ('hand', ['-fopenmp'])):
                if suffix != '-check' or arm == 'hand':
                    build([cc, '-O3', '-march=knc', '-std=gnu11', *flags, *size, *inc, gen / ('%s-%s.c' % (prog, 'hand' if flags else 'stock')),
                           *LINK, '-o', job / ('bin.%s%s' % (arm, suffix))])
        build([cc, '-O2', SRC / 's98run.c', *LINK, '-lrt', '-o', job / 's98run'])
        lib = max((PREFIX / 'k1om-mpss-linux/lib64').glob('libgomp.so.1*'), key=lambda f: len(f.name))
        shutil.copyfile(lib, job / 'rt@libgomp.so.1')
        for f in job.iterdir():
            build([SHARED / 'toolchain/cross/bin/k1om-mpss-linux-strip', f])
            if f.name.startswith('bin.'):
                build([sys.executable, ROOT / 'tools/knc_lint', f])
        (job / 'driver.sh').write_bytes((ROOT / 'tools/s15_98/driver.sh').read_bytes().replace(b'\r', b''))
        plan, seconds = ['%s-check|check|0|600|bin.hand-check|S98_CHECK=1 OMP_NUM_THREADS=5||' % prog], 60.0
        for key, (p, suffix, args, est, kind) in KEYS.items():
            arms = ARMS[kind] if p == prog else {}
            for rep in range(REPS + 1 if arms else 0):  # launch 0 verifies (serial first), then rotated order
                order = list(arms) if rep == 0 else list(arms)[rep:] + list(arms)[:rep]
                for arm in order:
                    if arm == 'ser' and rep and kind == 'big':
                        continue  # the long serial run is the reference only
                    cost = est if arm == 'ser' else est / 40 + 2
                    plan.append('|'.join([key, arm, str(rep), str(int(max(60, 6 * cost))), 'bin.%s%s' % ('ser' if arm == 'ser' else 'hand', suffix),
                                          arms[arm], '1' if rep == 0 else '', args]))
                    seconds += 1.3 * cost + 1
        (job / 'plan').write_text('\n'.join(plan) + '\n', newline='\n')
        (job / 'files.txt').write_text(''.join(rel(p) + '\n' for p in sorted(job.iterdir()) if p.name not in ('files.txt', 'driver.sh')), newline='\n')
        commands.append('python tools/card_run --benchmark --threads 240 --timeout %d --file-list %s %s plan > %s/out/%s.txt 2>&1  # est %.0f min'
                        % (2 * seconds + 600, rel(job / 'files.txt'), rel(job / 'driver.sh'), rel(card), prog, seconds / 60))
    (card / 'lead.sh').write_text('#!/bin/sh\n# S15-98 card jobs (tools/s15_98.py stage; compiler %s), lead only, from the main checkout root, one at a time.\n'
                                  '# Then: python tools/s15_98.py collect %s/out/*.txt\n' % (PREFIX.name, rel(card)) + '\n'.join(commands) + '\n', newline='\n')
    print((card / 'lead.sh').read_text())


def parse(text):
    runs, run = [], None
    for line in text.splitlines():
        f = dict(x.split('=', 1) for x in line.split()[1:] if '=' in x)
        if line.startswith('S98B '):
            run = dict(key=f['key'], arm=f['arm'], rep=int(f['rep']), out=[], vec=None, exit=None, timeout=True, wall=None, e={})
        elif run is None:
            continue
        elif line.startswith('S98T '):
            run.update(wall=int(f['wall_ns']) / 1e9, exit=int(f['exit']), timeout=f['timeout'] == '1', rss=int(f['rss_kb']))
        elif line.startswith('S98O '):
            run['out'].append(line[5:])
        elif line.startswith('S98E '):
            run['e'].update(f)
        elif line.startswith('S98V '):
            run['vec'] = line[5:]
        elif line == 'S98X':
            runs.append(run)
            run = None
    return runs


def collect(paths):
    runs = [r for p in paths for r in parse(Path(p).read_text(errors='replace'))]
    by = {}
    for r in runs:
        by.setdefault((r['key'], r['arm']), []).append(r)
    bad, rows = {}, []
    for (key, arm), mine in by.items():
        ref, bug, gap = by.get((key, 'ser'), []), [], []
        if arm == 'check':
            bug += ['self-check failed'] if any(r['exit'] or r['timeout'] or 'CHECK ' not in ' '.join(r['out']) for r in mine) else []
        else:
            if any(r['exit'] != 0 or r['timeout'] for r in mine):
                bug.append('a launch failed or timed out')
            if not ref or not ref[0]['out'] or not any((r['vec'] or '').startswith('same') for r in ref):
                gap.append('no serial output or dump to compare with')
            elif any(r['out'] != ref[0]['out'] for r in mine):
                bug.append('output differs from serial')
            if any((r['vec'] or '').startswith('differ') for r in mine):
                bug.append('dump differs from serial (%s)' % next(r['vec'] for r in mine if (r['vec'] or '').startswith('differ')))
            if not any((r['vec'] or '').startswith('same') for r in mine):
                gap.append('no dump verdict (%s)' % (mine[0]['vec'] or 'none'))
        if bug or gap:
            bad[(key, arm)] = ['BUG %s %s: %s' % (key, arm, x) for x in bug] + ['UNVERIFIED %s %s: %s' % (key, arm, x) for x in gap]
    med = lambda rs, get: (lambda v: statistics.median(v) if v else None)(
        [get(r) for r in rs if get(r) is not None and (r['rep'] or not any(x['rep'] for x in rs))])
    for (key, arm), mine in by.items():
        if arm == 'check':
            continue
        base = by.get((key, re.sub(r'^[tn]\d', 't1', arm)), []) if re.match(r'[tn]\d', arm) else []
        ok = lambda k: not bad.get(k) and not bad.get((key, 'ser'))
        sec, reg = med(mine, lambda r: r['wall']), med(mine, lambda r: float(r['e']['region_s']) if 'region_s' in r['e'] else None)
        bsec, breg, ssec = med(base, lambda r: r['wall']), med(base, lambda r: float(r['e'].get('region_s', 0)) or None), med(by.get((key, 'ser'), []), lambda r: r['wall'])
        good = ok((key, arm))
        ratio = lambda a, b: '%.2f' % (a / b) if good and a and b and (not base or ok((key, base[0]['arm']))) else '-'
        e = next((r['e'] for r in mine if 'useful' in r['e']), mine[0]['e'])
        use = float(e.get('useful', 0)) or None
        rows.append('| %s | %s | %s | %s | %s | %s | %s | %s | %s | %s | %s | %s | %s |' % (
            key, arm, '%.4f' % sec if good and sec else (bad[(key, arm)][0].split()[0] if not good and bad.get((key, arm)) else 'UNVERIFIED'),
            ratio(bsec, sec), '%.4f' % reg if reg else '-', ratio(breg, reg), ratio(ssec, sec),
            '%s/%s' % (e.get('T', '-'), e.get('team', e.get('fallback', '-'))), '%.3f' % (float(e['points']) / use) if use else '-',
            '%.2f' % ((float(e['read_b']) + float(e['write_b']) * (1 if e.get('nt') == '1' else 2)) / use) if use else '-',
            '%.0f' % ((float(e.get('hwm_kb', 0)) + float(e.get('huge_kb', 0))) / 1024), e.get('page_kb', '-'), '%s/%s' % (e.get('cpus', '-'), e.get('percore', '-'))))
    lines = sorted(x for v in bad.values() for x in v) + ['%d arms with a difference or unverified' % len(bad), '',
             '| key | arm | seconds | x over t1 | region s | region x over t1 | x over ser | T/team | work | bus B/update | peak MiB | page kB | cpus/per core |', '|---' * 13 + '|'] + rows
    (OUT / 'report.md').write_text('\n'.join(lines) + '\n')
    print('\n'.join(lines))


def main(argv):
    if argv[:1] == ['host']:
        host()
    elif argv[:1] == ['selfcheck']:
        return selfcheck('--plant' in argv)
    elif argv[:1] == ['cmp'] and len(argv) == 3:
        return sh([OUT / 'host/s98run.exe', *argv]).returncode
    elif argv[:1] == ['stage']:
        stage()
    elif argv[:1] == ['collect'] and len(argv) > 1:
        collect(argv[1:])
    else:
        raise SystemExit(__doc__)
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
