"""S15-61: random-program differential testing for GCC-KNC (Csmith and YARPGen v2).

Run-only tools live outside git in .work/_shared/S15-61/src (unpacked by the lead from the pinned codeload
tarballs) and are built out of tree in .work/_shared/S15-61/build with Cygwin g++. Nothing from them is copied
into the project.

Subcommands (all host side; card jobs are the lead's):
  build                  build csmith and yarpgen out of tree
  hunt [--count N]       compile-only ICE hunt over the compile seed range, every configuration
  oracle                 host x86-64 gcc -O0 build and run of the run seeds (the oracle)
  stage                  build card binaries for the run seeds, one batch directory per generator and configuration
  collect                read card outputs (RESULT lines) into the results file
  check                  print non-matching cells and counts from the results file

Results: docs/research/s15-61-difftest.json (statuses only, aligned to the seed ranges).
"""
import argparse
import concurrent.futures
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SHARED = ROOT.parent / '_shared' if ROOT.parent.name == '.work' else ROOT / '.work/_shared'
WORK = SHARED / 'S15-61'
SRC = WORK / 'src'
BUILD = WORK / 'build'
DATA = ROOT / 'docs/research/s15-61-difftest.json'
TOOLCHAIN = SHARED / 'toolchain'
KNC_PREFIX = SHARED / os.environ.get('S15_61_KNC', 'gcc-knc-16.2.0-5')

PINS = {'csmith': '0ec6f1bad2df865beadf13c6e97ec6505887b0a5',
        'yarpgen': '1adb290f453505838f3aa33dc571f292b0c1810f'}
CONFIGS = {'knc-O0': '-O0', 'knc-O2': '-O2', 'knc-O3': '-O3 -march=knc',
           'knc-phinix': '-mphinix', 'gcc511-O2': '-O2'}
COMMANDS = {'csmith': 'csmith -s {seed} -o <dir>/random.c',
            'yarpgen': 'yarpgen --std=c --seed={seed} --out-dir=<dir>'}
FAILURES = ('mismatch', 'ice', 'compile-error', 'crash')
ICE = re.compile(r'internal compiler error|Segmentation fault|killed by signal|Assertion .* failed'
                 r'|Error: |unrecognizable insn|during RTL pass|during GIMPLE pass')


# ---- pure helpers (host-tested) -------------------------------------------------------------------------

def classify_compile(rc, stderr, timed_out=False):
    if timed_out:
        return 'timeout'
    if rc == 0:
        return 'ok'
    return 'ice' if ICE.search(stderr or '') else 'compile-error'


def is_failure(status):
    return status.split('|')[0] in FAILURES


def normalize(generator, stdout):
    """The program's result as upper-case hex: Csmith prints 'checksum = %X', YARPGen '%llu'."""
    lines = [l.strip() for l in (stdout or '').splitlines() if l.strip()]
    if not lines:
        return None
    last = lines[-1]
    if generator == 'csmith':
        m = re.match(r'^checksum = ([0-9A-Fa-f]+)$', last)
        return format(int(m.group(1), 16), '08X') if m else None
    if 'ERROR' in ' '.join(lines):
        return None
    return format(int(last), '016X') if last.isdigit() else None


def check(oracle, raw, seeds):
    """Compare observed values per configuration with the oracle.

    oracle: list aligned with seeds (hex value or 'excluded:...'); raw: {config: [hex value or status]}.
    Returns (seed, config, status) for every cell that is not a match."""
    found = []
    for cfg, cells in raw.items():
        for seed, want, got in zip(seeds, oracle, cells):
            if want.startswith('excluded:'):
                status = 'not-run:oracle excluded'
            elif re.fullmatch(r'[0-9A-F]{8}([0-9A-F]{8})?', got or ''):
                status = 'match' if got == want else 'mismatch'
            else:
                status = got or 'not-run:no output'
            if status != 'match':
                found.append((seed, cfg, status))
    return found


# ---- environment -----------------------------------------------------------------------------------------

def env():
    e = dict(os.environ)
    e['PATH'] = os.pathsep.join([str(TOOLCHAIN / 'cygwin/bin'), str(TOOLCHAIN / 'cross/bin'), e.get('PATH', '')])
    return e


def tool(name):
    return str(TOOLCHAIN / 'cygwin/bin' / name)


def compiler(cfg):
    if cfg == 'gcc511-O2':
        return [str(TOOLCHAIN / 'cross/bin/k1om-mpss-linux-gcc.exe')]
    return [str(KNC_PREFIX / 'bin/k1om-mpss-linux-gcc.exe')]


def flags(cfg):
    return CONFIGS[cfg].split()


def run(cmd, cwd=None, timeout=None, stdin=None):
    try:
        p = subprocess.run([str(c) for c in cmd], cwd=cwd, env=env(), capture_output=True, text=True,
                           timeout=timeout, stdin=stdin, errors='replace')
        return p.returncode, p.stdout, p.stderr, False
    except subprocess.TimeoutExpired as e:
        return -1, '', str(e), True


def srcdir(gen):
    hits = sorted((SRC / gen).glob('%s-%s' % (gen, PINS[gen])))
    if not hits:
        sys.exit('source not found: %s/%s-%s' % (SRC / gen, gen, PINS[gen]))
    return hits[0]


# ---- build -----------------------------------------------------------------------------------------------

CSMITH_CONFIG = '''#define HAVE_DLFCN_H 1
#define HAVE_INTTYPES_H 1
#define HAVE_LRAND48 1
#define HAVE_MEMORY_H 1
#define HAVE_STDINT_H 1
#define HAVE_STDLIB_H 1
#define HAVE_STRINGS_H 1
#define HAVE_STRING_H 1
#define HAVE_SYS_STAT_H 1
#define HAVE_SYS_TYPES_H 1
#define HAVE_UNISTD_H 1
#define PACKAGE "csmith"
#define PACKAGE_BUGREPORT ""
#define PACKAGE_NAME "csmith"
#define PACKAGE_STRING "csmith 2.4.0"
#define PACKAGE_TARNAME "csmith"
#define PACKAGE_URL ""
#define PACKAGE_VERSION "2.4.0"
#define VERSION "2.4.0"
'''


def objects(sources, out, cxx, jobs=8):
    out.mkdir(parents=True, exist_ok=True)

    def one(src):
        obj = out / (src.stem + '.o')
        if obj.exists() and obj.stat().st_mtime > src.stat().st_mtime:
            return obj, ''
        rc, _, err, _ = run(cxx + ['-c', src, '-o', obj])
        return (obj if rc == 0 else None), err

    with concurrent.futures.ThreadPoolExecutor(jobs) as pool:
        results = list(pool.map(one, sources))
    bad = [e for o, e in results if o is None]
    if bad:
        sys.exit('compile failed:\n' + bad[0][-3000:])
    return [o for o, _ in results]


def version_header():
    return '#define BUILD_VERSION "%s"\n#define BUILD_DATE "2026-11-19"\n' % PINS['yarpgen'][:12]


def build():
    gxx = tool('g++.exe')
    # Csmith
    cs, out = srcdir('csmith'), BUILD / 'csmith'
    (out / 'runtime').mkdir(parents=True, exist_ok=True)
    (out / 'config.h').write_text(CSMITH_CONFIG)
    (out / 'git_version.cpp').write_text('#include "git_version.h"\nconst char git_version[] = "%s";\n'
                                         % PINS['csmith'][:12])
    for name in ('safe_math', 'safe_math_macros', 'safe_math_macros_notmp'):
        with open(cs / 'runtime' / (name + '.m4'), 'rb') as f:
            rc, text, err, _ = run([tool('m4.exe')], stdin=f)
        if rc:
            sys.exit('m4 failed: ' + err)
        (out / 'runtime' / (name + '.h')).write_text(text)
    srcs = sorted(cs.glob('src/*.cpp')) + [out / 'git_version.cpp']
    objs = objects(srcs, out / 'obj', [gxx, '-std=gnu++14', '-O2', '-w', '-DHAVE_CONFIG_H',
                                       '-I', out, '-I', cs / 'src'])
    rc, _, err, _ = run([gxx, '-o', out / 'csmith.exe'] + objs)
    if rc:
        sys.exit('csmith link failed: ' + err[-2000:])
    # YARPGen
    ys, out = srcdir('yarpgen'), BUILD / 'yarpgen'
    srcs = [p for p in sorted(ys.glob('src/*.cpp')) if not p.stem.endswith('_test')]
    out.mkdir(parents=True, exist_ok=True)
    # Quoted -D strings do not survive the Windows-to-Cygwin command line; use a forced include instead.
    (out / 'version.h').write_text(version_header())
    objs = objects(srcs, out / 'obj', [gxx, '-std=c++17', '-O2', '-w', '-include', out / 'version.h',
                                       '-I', ys / 'src'])
    rc, _, err, _ = run([gxx, '-o', out / 'yarpgen.exe'] + objs)
    if rc:
        sys.exit('yarpgen link failed: ' + err[-2000:])
    print('built', BUILD / 'csmith/csmith.exe', BUILD / 'yarpgen/yarpgen.exe')


# ---- generation and compilation ----------------------------------------------------------------------------

def generate(gen, seed, d):
    """Write the program for one seed into directory d; return the C files to compile (main file last)."""
    d.mkdir(parents=True, exist_ok=True)
    if gen == 'csmith':
        rc, _, err, to = run([BUILD / 'csmith/csmith.exe', '-s', seed, '-o', d / 'random.c'], timeout=120)
        return [d / 'random.c'] if rc == 0 and not to else None
    rc, _, err, to = run([BUILD / 'yarpgen/yarpgen.exe', '--std=c', '--seed=%d' % seed, '--out-dir=%s' % d],
                         timeout=120)
    return [d / 'func.c', d / 'driver.c'] if rc == 0 and not to else None


SIZES = {'_Bool': 1, 'signed char': 1, 'unsigned char': 1, 'short': 2, 'unsigned short': 2, 'int': 4,
         'unsigned int': 4, 'long long int': 8, 'unsigned long long int': 8}
DECL = re.compile(r'^((?:unsigned |signed )?(?:_Bool|char|short|int|long long int))\s+\w+\s*((?:\[\d+\]\s*)+);')
STATIC_CAP_MIB = 256


def static_mib(path):
    """Static array data a YARPGen driver.c defines, in MiB. YARPGen arrays reach tens of GiB on some seeds,
    beyond Cygwin's 2 GiB image limit and a sensible card job, so run seeds above STATIC_CAP_MIB are excluded
    (rule fixed before any result was read; compile-only hunting keeps every seed)."""
    total = 0
    for line in Path(path).read_text(errors='replace').splitlines():
        m = DECL.match(line.strip())
        if m:
            n = 1
            for d in re.findall(r'\[(\d+)\]', m.group(2)):
                n *= int(d)
            total += n * SIZES[m.group(1)]
    return total / 2**20


def includes(gen):
    if gen == 'csmith':
        return ['-I', BUILD / 'csmith/runtime', '-I', srcdir('csmith') / 'runtime']
    return []


def compile_one(gen, files, cfg, out, link):
    """Compile (and optionally link) one program; returns (status, stderr)."""
    # GCC 16 on Cygwin does not find "init.h" beside a Windows-path source, so name the directory.
    inc = includes(gen) + ['-I', files[0].parent]
    if cfg == 'host-O0':
        base = [tool('gcc.exe'), '-O0', '-w'] + inc
    else:
        base = compiler(cfg) + flags(cfg) + ['-w'] + inc
    if link:
        rc, _, err, to = run(base + [*files, '-o', out], timeout=600)
        return classify_compile(rc, err, to), err
    for f in files:
        rc, _, err, to = run(base + ['-c', f, '-o', out.with_suffix('.%s.o' % f.stem)], timeout=600)
        status = classify_compile(rc, err, to)
        if status != 'ok':
            return status, err
    return 'ok', ''


def load():
    if DATA.is_file():
        return json.loads(DATA.read_text(encoding='utf8'))
    return {'configurations': CONFIGS, 'oracle': 'host Cygwin gcc 14.4.0 x86_64 -O0', 'toolchain': {},
            'generators': {g: {'revision': PINS[g], 'command': COMMANDS[g]} for g in PINS}}


def save(data):
    DATA.write_text(json.dumps(data, indent=1) + '\n', encoding='utf8')


def keep_failure(gen, seed, cfg, files, err):
    d = WORK / 'failures' / ('%s-%d' % (gen, seed))
    d.mkdir(parents=True, exist_ok=True)
    for f in files:
        if f.exists():
            shutil.copy2(f, d / f.name)
    (d / ('%s.stderr.txt' % cfg)).write_text(err[-20000:], encoding='utf8')


def hunt(args):
    data = load()
    data['toolchain'] = toolchain_info()
    seeds = range(args.first, args.first + args.count)
    tmp = Path(tempfile.mkdtemp(prefix='hunt-', dir=WORK))

    def one(item):
        gen, seed = item
        d = tmp / ('%s-%d' % (gen, seed))
        files = generate(gen, seed, d)
        res = []
        if files is None:
            res.append({'seed': seed, 'config': 'generator', 'status': 'not-run:generator failed'})
        else:
            for cfg in CONFIGS:
                status, err = compile_one(gen, files, cfg, d / cfg, link=False)
                if status != 'ok':
                    res.append({'seed': seed, 'config': cfg, 'status': status})
                    keep_failure(gen, seed, cfg, files, err)
        shutil.rmtree(d, ignore_errors=True)
        return gen, res

    started = time.time()
    gens = [g for g in PINS if g in args.generators]
    exceptions = {g: [] for g in gens}
    with concurrent.futures.ThreadPoolExecutor(args.jobs) as pool:
        for n, (gen, res) in enumerate(pool.map(one, [(g, s) for s in seeds for g in gens]), 1):
            exceptions[gen].extend(res)
            if n % 100 == 0:
                print('%d programs, %.0f s' % (n, time.time() - started), flush=True)
    shutil.rmtree(tmp, ignore_errors=True)
    for gen in gens:
        info = data['generators'][gen]
        info['compile'] = {'first': args.first, 'count': args.count}
        info['compile_exceptions'] = sorted(exceptions[gen], key=lambda c: (c['seed'], c['config']))
    save(data)
    print('hunt done in %.0f s' % (time.time() - started))
    report(data)


def toolchain_info():
    rc, out, err, _ = run(compiler('knc-O2') + ['-v'])
    return {'gcc-knc': '%s (%s)' % (KNC_PREFIX.name, (err.strip().splitlines() or ['?'])[-1]),
            'gcc511': 'MPSS k1om-mpss-linux-gcc 5.1.1', 'host': 'Cygwin gcc 14.4.0 x86_64'}


def oracle(args):
    data = load()
    tmp = Path(tempfile.mkdtemp(prefix='oracle-', dir=WORK))

    def one(item):
        gen, seed = item
        d = tmp / ('%s-%d' % (gen, seed))
        files = generate(gen, seed, d)
        if files is None:
            return 'excluded:generator failed'
        mib = static_mib(files[-1]) if gen == 'yarpgen' else 0
        if mib > STATIC_CAP_MIB:
            shutil.rmtree(d, ignore_errors=True)
            return 'excluded:static data %.0f MiB > %d' % (mib, STATIC_CAP_MIB)
        status, err = compile_one(gen, files, 'host-O0', d / 'host.exe', link=True)
        if status != 'ok':
            return 'excluded:host %s' % status
        rc, out, _, to = run([d / 'host.exe'], timeout=args.timeout)
        shutil.rmtree(d, ignore_errors=True)
        if to:
            return 'excluded:host timeout %ds' % args.timeout
        value = normalize(gen, out)
        return value if rc == 0 and value else 'excluded:host exit %d' % rc

    for gen in PINS:
        if gen not in args.generators:
            continue
        seeds = list(range(args.first, args.first + args.count))
        with concurrent.futures.ThreadPoolExecutor(args.jobs) as pool:
            values = list(pool.map(one, [(gen, s) for s in seeds]))
        info = data['generators'][gen]
        info['run'] = {'first': args.first, 'count': args.count}
        info['oracle'] = values
        info['results'] = {cfg: ['not-run:card pending'] * args.count for cfg in CONFIGS}
    shutil.rmtree(tmp, ignore_errors=True)
    save(data)
    report(data)


# ---- card staging ------------------------------------------------------------------------------------------

def stage(args):
    """One batch directory per generator and configuration: dynamic binaries, a list, and the static runner."""
    data = load()
    runner = WORK / 'card/s15-61-runner.mic'
    runner.parent.mkdir(parents=True, exist_ok=True)
    # Static like claude-unpack (docs/card-run.md): the shared sysroot has no libc.a, so link read-only against
    # the bootstrap sysroot's static library in place.
    static = Path(os.environ.get('S15_61_STATIC_SYSROOT',
                                 ROOT.parents[2] / 'PhiWeather/.tools/knc-bootstrap/sysroot'))
    rc, _, err, _ = run([str(TOOLCHAIN / 'cross/bin/k1om-mpss-linux-gcc.exe'), '-O2', '-Wall', '-Werror', '-static',
                         '--sysroot=%s' % (TOOLCHAIN / 'sysroot'), '-L%s' % (static / 'usr/lib64'),
                         ROOT / 'tools/s15_61_runner.c', '-o', runner])
    if rc:
        sys.exit('runner build failed: ' + err)
    tmp = Path(tempfile.mkdtemp(prefix='stage-', dir=WORK))
    data['card_toolchain'] = toolchain_info()   # which compilers built the card binaries collect will read
    for gen in [g for g in PINS if g in args.generators]:
        info = data['generators'][gen]
        seeds = list(range(info['run']['first'], info['run']['first'] + info['run']['count']))
        for cfg in CONFIGS:
            batch = WORK / 'card' / ('%s-%s' % (gen, cfg))
            shutil.rmtree(batch, ignore_errors=True)
            batch.mkdir(parents=True)

            def one(i):
                seed = seeds[i]
                if info['oracle'][i].startswith('excluded:'):
                    return i, 'not-run:oracle excluded'
                d = tmp / ('%s-%s-%d' % (gen, cfg, seed))
                files = generate(gen, seed, d)
                exe = batch / ('p%d' % seed)
                status, err = compile_one(gen, files, cfg, exe, link=True)
                if status != 'ok':
                    keep_failure(gen, seed, cfg, files, err)
                shutil.rmtree(d, ignore_errors=True)
                return i, ('not-run:card pending' if status == 'ok' else status)

            with concurrent.futures.ThreadPoolExecutor(args.jobs) as pool:
                for i, status in pool.map(one, range(len(seeds))):
                    info['results'][cfg][i] = status
            names = ['p%d' % s for i, s in enumerate(seeds) if info['results'][cfg][i] == 'not-run:card pending']
            (batch / 'list.txt').write_text(''.join(n + '\n' for n in names), newline='\n')
            rel = os.path.relpath(batch, ROOT.parent.parent).replace(os.sep, '/')
            files = [rel + '/list.txt'] + [rel + '/' + n for n in names]
            (batch.parent / ('%s-%s.files.txt' % (gen, cfg))).write_text('\n'.join(files) + '\n', newline='\n')
            size = sum(p.stat().st_size for p in batch.iterdir()) / 2**20
            print('%s-%s: %d programs, %.1f MiB' % (gen, cfg, len(names), size), flush=True)
    shutil.rmtree(tmp, ignore_errors=True)
    save(data)


class CollectError(Exception):
    """Card output that cannot be trusted as a complete record."""


CARD_DONE = ('match', 'mismatch', 'timeout', 'crash')


def collect_data(data, card):
    """Read 'RESULT <name> <status> <stdout tail>' lines and the closing 'DONE <n>' from card stdout files
    card/<gen>-<cfg>.out into data. A column with no .out is left alone while it is still pending; a column that
    already holds card results must keep its .out. Every program in the batch must report exactly once and DONE
    must agree. Returns (generator, seed, config, status) for every cell that is neither a match nor excluded."""
    failures = []
    for gen, info in data['generators'].items():
        seeds = list(range(info['run']['first'], info['run']['first'] + info['run']['count']))
        for cfg in CONFIGS:
            cells = info['results'][cfg]
            batch = [i for i, c in enumerate(cells) if c == 'not-run:card pending' or c in CARD_DONE]
            out = Path(card) / ('%s-%s.out' % (gen, cfg))
            if not out.is_file():
                if any(cells[i] in CARD_DONE for i in batch):
                    raise CollectError('%s missing, but results are recorded for it' % out.name)
                continue
            seen, done = {}, None
            for line in out.read_text(errors='replace').splitlines():
                parts = line.split(' ', 3)
                if len(parts) >= 3 and parts[0] == 'RESULT':
                    if parts[1] in seen:
                        raise CollectError('%s: %s reported twice' % (out.name, parts[1]))
                    tail = parts[3] if len(parts) > 3 else ''
                    if parts[2] == 'OK':
                        seen[parts[1]] = normalize(gen, tail.replace('\\n', '\n')) or 'crash'
                    else:
                        seen[parts[1]] = {'TIMEOUT': 'timeout'}.get(parts[2], 'crash')
                elif len(parts) == 2 and parts[0] == 'DONE' and parts[1].isdigit():
                    done = int(parts[1])
            names = {'p%d' % seeds[i] for i in batch}
            missing = sorted(names - set(seen), key=lambda n: int(n[1:]))
            if missing:
                raise CollectError('%s: no RESULT for %s' % (out.name, ' '.join(missing)))
            extra = sorted(set(seen) - names)
            if extra:
                raise CollectError('%s: RESULT for programs not in the batch: %s' % (out.name, ' '.join(extra)))
            if done != len(seen):
                raise CollectError('%s: DONE %s but %d RESULT lines' % (out.name, done, len(seen)))
            raw = [seen.get('p%d' % s, cells[i]) for i, s in enumerate(seeds)]
            bad = {s: st for s, _, st in check(info['oracle'], {cfg: raw}, seeds)}
            for i in batch:
                cells[i] = bad.get(seeds[i], 'match')
                if cells[i] != 'match':
                    failures.append((gen, seeds[i], cfg, cells[i]))
    return failures


def collect(args):
    data = load()
    try:
        collect_data(data, WORK / 'card')
    except CollectError as e:
        sys.exit('collect: %s' % e)
    save(data)
    report(data)


def report(data):
    for gen, info in data['generators'].items():
        exc = info.get('compile_exceptions', [])
        if 'compile' in info:
            print('%s compile-only seeds %d..%d:' % (gen, info['compile']['first'],
                                                     info['compile']['first'] + info['compile']['count'] - 1))
            for cfg in ['generator'] + list(CONFIGS):
                counts = {}
                for c in exc:
                    if c['config'] == cfg:
                        counts[c['status']] = counts.get(c['status'], 0) + 1
                if counts:
                    print('  %-11s %s' % (cfg, counts))
        if 'results' in info:
            ex = sum(1 for v in info['oracle'] if v.startswith('excluded:'))
            print('%s run seeds %d (oracle excluded %d):' % (gen, info['run']['count'], ex))
            for cfg, cells in info['results'].items():
                counts = {}
                for c in cells:
                    k = c.split('|')[0]
                    counts[k] = counts.get(k, 0) + 1
                print('  %-11s %s' % (cfg, counts))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('command', choices=('build', 'hunt', 'oracle', 'stage', 'collect', 'check'))
    ap.add_argument('--first', type=int, default=1)
    ap.add_argument('--count', type=int, default=2000)
    ap.add_argument('--jobs', type=int, default=8)
    ap.add_argument('--timeout', type=int, default=10)
    ap.add_argument('--generators', default='csmith,yarpgen')
    args = ap.parse_args()
    args.generators = args.generators.split(',')
    if args.command == 'build':
        build()
    elif args.command == 'hunt':
        hunt(args)
    elif args.command == 'oracle':
        oracle(args)
    elif args.command == 'stage':
        stage(args)
    elif args.command == 'collect':
        collect(args)
    else:
        report(load())


if __name__ == '__main__':
    main()
