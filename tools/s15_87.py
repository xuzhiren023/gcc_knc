#!/usr/bin/env python3
"""S15-87: -mphinix turns on OpenMP. All arms of a program run in one card job (tools/s15_77.py layout) on the
M5 development units (never the held-out units) and the serial S15-63 programs clox, tramp3d-v4 and bullet:
  phinix-old    -mphinix -fno-openmp (the expansion before S15-87)
  phinix-omp    -mphinix
  phinix-par60  -mphinix -ftree-parallelize-loops=60 (interaction only; S15-83 decides on autopar)
Every arm must print the old arm's output token for token (no tolerance), except the units with user OpenMP
reductions (OMP_UNITS), where the program's own check decides and the difference is reported. The S15-63 recipe's
explicit -lpthread is dropped, so the old arm of a serial program does not load libpthread and the omp arm's
-pthread cost (libstdc++ atomics) shows. Staging: .work/_shared/S15-87 (not in git).
  build-wp | build-m5 --arm A (Cygwin python3) | host | stage | collect CAPTURE...
"""
import argparse, json, re, shutil, subprocess, sys  # noqa: E401
from pathlib import Path

TOOLS = Path(__file__).resolve().parent
sys.path.insert(0, str(TOOLS))
import s15_77 as S  # noqa: E402
W = S.W

OUT = W.SHARED / 'S15-87'
PREFIX = W.SHARED / 'gcc-knc-16.2.0'  # slot 1, where S15-87 is installed
PHINIX = ['-mphinix', '-march=knc', '-mknc-card=7120']
ARMS = {'phinix-old': ('knc', PHINIX + ['-fno-openmp']), 'phinix-omp': ('knc', PHINIX),
        'phinix-par60': ('knc', PHINIX + ['-ftree-parallelize-loops=60', '-fopt-info-loop-optimized'])}
REFERENCE = 'phinix-old'
WP = ('clox', 'tramp3d-v4', 'bullet')
OMP_UNITS = ('STREAM', 'NPB-CG', 'NPB-EP', 'NPB-MG', 'NPB-IS')  # HPCG's serial recipe defines HPCG_NO_OPENMP
S.OUT, S.CARD, S.ARMS, S.REFERENCE, S.BASELINE = OUT, OUT / 'card', ARMS, REFERENCE, REFERENCE
S.EXACT_OF = {a: REFERENCE for a in ARMS if a != REFERENCE}
S.ABSTOL = S.RELTOL = 0.0
W.KNC_BIN = PREFIX / 'bin'
for name in [p for p in W.PROGRAMS if p not in WP]:
    del W.PROGRAMS[name]
S.programs = lambda: list(WP) + S.M5
_commands = W.compile_commands


def compile_commands(name, config, directory):
    commands, binary = _commands(name, config, directory)
    commands[-1] = [w for w in commands[-1] if w != '-lpthread']
    return commands, binary


W.compile_commands = compile_commands


def build_m5(arm, units):  # tools/s15_77.py build_m5 with slot 1's prefix
    T = S.recipes()
    T.corpus.compiler_prefix = lambda name: PREFIX
    for unit in units:
        out = OUT / 'build' / arm / S.W_slug(unit)
        shutil.rmtree(out, ignore_errors=True)
        out.mkdir(parents=True)
        try:
            binary, args, files = T.S.build_uncached(unit, ARMS[arm][1], out)
            result = dict(status='built', binary=str(binary), args=list(args), files=[str(f) for f in files[1:]])
        except Exception as error:
            result = dict(status='failed', cause=str(error)[:300], log=str(out / 'build.log'))
        S.save_build(unit, arm, result)
        print('%-15s %-13s %s %s' % (unit, arm, result['status'], result.get('cause', '')), flush=True)


def tool(name):
    return W.posix(W.DONOR_BIN / ('k1om-mpss-linux-' + name))


def code(binary):
    """.text instructions without addresses: linking libpthread or libgomp moves code, it does not change it."""
    text = subprocess.check_output([tool('objdump'), '-d', '-j', '.text', '--no-show-raw-insn', W.posix(binary)],
                                   text=True, env=W.env())
    text = re.sub(r'(?m)^.*file format.*$|^\s*[0-9a-f]+:\s*|\s*<[^>]*>|\s*#.*$', '', text)
    return re.sub(r'\b(0x)?[0-9a-f]{4,}\b', 'A', text)


def host():
    """Host facts per program: code identical to the old arm, DT_NEEDED libgomp/libpthread, the Fortran arrays that
    -fopenmp (-frecursive) moves from static storage to the stack, and the loops -ftree-parallelize-loops=60 took,
    marked when their source file has OpenMP directives (a nest at run time is possible only there)."""
    builds, rows = S.load_builds(), []
    for program in S.programs():
        b = builds.get(program, {})
        if any(b.get(a, {}).get('status') != 'built' for a in ARMS):
            rows.append(dict(program=program, built=False))
            continue
        row = dict(program=program, built=True, same_code={}, needed={})
        for arm in ARMS:
            binary = OUT / b[arm]['binary']
            dyn = subprocess.check_output([tool('readelf'), '-d', W.posix(binary)], text=True, env=W.env())
            row['needed'][arm] = [n for n in ('libgomp.so.1', 'libpthread.so.0') if '[%s]' % n in dyn]
            if arm != REFERENCE:
                row['same_code'][arm] = code(binary) == code(OUT / b[REFERENCE]['binary'])
        logs = {a: (OUT / 'build' / a / S.W_slug(program) / 'build.log') for a in ARMS}
        text = {a: p.read_text(errors='replace') if p.exists() else '' for a, p in logs.items()}
        row['to_stack'] = sorted(set(re.findall(r"Array '(\w+)' at \(1\) is larger than limit", text[REFERENCE])))
        taken = re.findall(r'(?m)^((?:[A-Za-z]:)?[^:\s]+):(\d+):\d+: optimized: parallelizing (?:inner|outer) loop',
                           text['phinix-par60'])
        row['autopar'] = []
        for f, line in sorted(set(taken)):
            source = Path(f) if Path(f).is_file() else None
            omp = bool(source and re.search(r'#\s*pragma\s+omp|!\$omp', source.read_text(errors='replace'), re.I))
            row['autopar'].append('%s:%s%s' % (Path(f).name, line, ' (file has OpenMP)' if omp else ''))
        rows.append(row)
    (OUT / 'host.json').write_text(json.dumps(rows, indent=1) + '\n')
    for r in rows:
        if not r['built']:
            print('%-15s not built in every arm' % r['program'])
            continue
        print('%-15s same code omp/par60=%s/%s  NEEDED %s  to-stack %d %s  autopar %d %s' % (
            r['program'], r['same_code']['phinix-omp'], r['same_code']['phinix-par60'],
            ' | '.join('%s:%s' % (a[7:], ','.join(n) or '-') for a, n in r['needed'].items()),
            len(r['to_stack']), ','.join(r['to_stack'][:6]), len(r['autopar']), ' '.join(r['autopar'][:8])))


def stage():
    S.stage()  # writes card/lead.sh with --threads 1: the OpenMP arms need the whole card
    lead = S.CARD / 'lead.sh'
    text = lead.read_text().replace('--threads 1 ', '--threads 240 ').replace('S15-77', 'S15-87')
    W.write_lf(lead, text.replace('s15_77.py', 's15_87.py'))
    ship_libgomp()
    print(lead)


def ship_libgomp():
    """S15-63's builds record no runtimes (static libstdc++ and libgcc); the OpenMP arms need libgomp.so.1."""
    root = W.ROOT.parent.parent if W.ROOT.parent.name == '.work' else W.ROOT
    for program in WP:
        job = S.CARD / S.W_slug(program)
        target = job / 'phinix@libgomp.so.1'
        if not target.exists():
            shutil.copyfile(PREFIX / 'k1om-mpss-linux/lib64/libgomp.so.1', target)
            subprocess.run([tool('strip'), '--strip-debug', W.posix(target)], check=True, env=W.env())
        names = sorted(p for p in job.iterdir() if p.name != 'files.txt')
        (job / 'files.txt').write_text(''.join(p.resolve().relative_to(root).as_posix() + '\n' for p in names))


def collect(paths):
    slugs = {S.W_slug(p): p for p in S.programs()}
    table = S.evaluate({slugs[Path(p).stem]: S.parse_capture(Path(p).read_text(errors='replace')) for p in paths})
    (OUT / 'report.json').write_text(json.dumps(table, indent=1) + '\n')
    fmt = lambda v: '-' if v is None else '%.3f' % v
    print('| program | arm | old/arm time | max abs | max rel | own check | exact |\n' + '|---' * 7 + '|')
    for program, rows in table.items():
        for arm, r in rows.items():
            if arm == REFERENCE:
                continue
            if program in OMP_UNITS and r['ran'] and r['own']:  # thread-count lines differ by design
                r['speedup_vs_exact'] = S.ratio(rows[REFERENCE]['seconds'], r['seconds'])
            note = 'yes' if r['ok'] else ('no (user OpenMP reduction; own check decides): ' if program in OMP_UNITS
                                          else 'NO: ') + r['why'][:120]
            print('| %s | %s | %s | %.3g | %.3g | %s | %s |' % (program, arm, fmt(r['speedup_vs_exact']),
                                                                r['max_abs'], r['max_rel'], r['own'], note))


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('command', choices=['build-wp', 'build-m5', 'host', 'stage', 'collect'])
    p.add_argument('captures', nargs='*')
    p.add_argument('--arm', choices=list(ARMS), help='build-m5: the arm (one process per arm)')
    p.add_argument('--units', help='build-m5: comma list (default: every development unit)')
    a = p.parse_args(argv)
    OUT.mkdir(parents=True, exist_ok=True)
    {'build-wp': S.build_wp, 'host': host, 'stage': stage, 'collect': lambda: collect(a.captures),
     'build-m5': lambda: build_m5(a.arm, a.units.split(',') if a.units else S.M5)}[a.command]()


if __name__ == '__main__':
    main()
