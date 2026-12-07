#!/usr/bin/env python3
"""knc-autotune (S15-49, S15-78, S15-80, BACKLOG E7-18): measure which whole-program settings make one program fastest
on the card, with results unchanged, and print them as one tuning option.

Given a build command and the program's arguments, it builds the program with the base flags
(`-mphinix`), then compares candidates against the best so far in ABBA pairs on the card
(knc_autotune_pair.c), in this order (docs/research/s15-28-autotune.md, P2-7):

  1. run-time density, OpenMP programs only (no rebuild): GOMP_KNC_THREADS_PER_CORE=1, 2, 3 against 4;
  2. 2 MiB pages: the same build linked with -mknc-huge-alloc. Kept unless it is slower (owner
     decision 2, 2026-11-19);
  3. whole-program builds: -O2 -march=knc and -mphinix, each with and without
     --param=knc-threads-per-core=D (D = the chosen density, 1 for a serial program) and -flto.

A candidate replaces the best so far only when every one of its outputs equals the baseline's (stdout,
stderr and each --keep file, after dropping --ignore lines) and its median pair ratio is below 1 by more
than the pairs' spread (half their range) and than --min-gain (1%). Each arm is first launched
--warmup times, untimed. A candidate whose binary is byte-identical to the best so far
is not run. The result is written to WORK/knc-autotune.json and printed as the tuning-note option of
S15-46 (-mknc-tune=tpc=N,huge-alloc) and as today's equivalent (GOMP_KNC_THREADS_PER_CORE,
-mknc-huge-alloc).

  knc-autotune --build 'make CFLAGS="{flags}" LDFLAGS="{flags}" OUT={out}'  # one argv, see --build
               --run 'input.dat 100' --file input.dat [--keep result.bin] [--ignore 'Time|MB/s']

Runners (--runner): `card_run` (default inside the GCC-KNC repository: tools/card_run --benchmark;
staged files must be inside the repository), `local` (runs the pair driver on this host, for tests),
or a command template. A template is split like a shell line; `{dir}` is the staged job folder (the pair
driver is `{dir}/pair`, everything it needs is in that folder), `{args}` stands for the driver's
arguments as separate words and `{args_str}` for them as one shell-quoted string, `{timeout}` and
`{threads}` as below. Example: 'sh -c "ssh mic0 mkdir -p /tmp/kat && scp -qp {dir}/* mic0:/tmp/kat/ && ssh mic0 \"cd /tmp/kat &&
./pair {args_str}\""' (one line).
"""
import argparse
import json
import os
from pathlib import Path
import re
import shlex
import shutil
import statistics
import subprocess
import sys

TOOLS = Path(__file__).resolve().parent
REPO = TOOLS.parent if (TOOLS / 'card_run').exists() else None
PAIR_SRC = TOOLS / 'knc_autotune_pair.c'
TRIPLE = 'k1om-mpss-linux'


def verdict(ratios, min_gain=0.0):
    """'faster' or 'slower' when the median B/A pair ratio is off 1 by more than the spread (half the
    range of the ratios) and by more than MIN_GAIN, else 'same'."""
    median = statistics.median(ratios)
    margin = max((max(ratios) - min(ratios)) / 2, min_gain) + 1e-9   # exactly the margin is not more
    if median < 1 and 1 - median > margin:
        return 'faster'
    if median > 1 and median - 1 > margin:
        return 'slower'
    return 'same'


def find_shared():
    """The repository's shared area (also from a ticket worktree under .work/)."""
    if REPO is None:
        return None
    return REPO.parent / '_shared' if REPO.parent.name == '.work' else REPO / '.work/_shared'


def default_prefix():
    if os.environ.get('KNC_PREFIX'):
        return Path(os.environ['KNC_PREFIX'])
    if (TOOLS.parent / 'bin' / (TRIPLE + '-gcc')).exists():        # installed as <prefix>/bin/knc-autotune
        return TOOLS.parent
    shared = find_shared()
    if shared:
        installs = sorted(shared.glob('gcc-knc-16.2.0-*'), key=lambda p: int(p.name.rsplit('-', 1)[1]))
        if installs:
            return installs[-1]
    return None


class Tuner:
    def __init__(self, args, execute=None):
        """EXECUTE(driver_args, job_dir) -> the driver's output replaces the runner (tests: scripted times)."""
        self.args = args
        self.injected = execute
        self.timeout_floor = 120
        self.work = Path(args.work).resolve()
        self.bins = self.work / 'bin'
        self.job = self.work / 'job'
        self.bins.mkdir(parents=True, exist_ok=True)
        self.trials = []
        self.timeout = args.timeout
        self.log = open(self.work / 'knc-autotune.log', 'w')

    def say(self, text):
        print(text, flush=True)
        self.log.write(text + '\n')
        self.log.flush()

    # Building -------------------------------------------------------------------------------------

    def build(self, flags):
        """Build with FLAGS; the binary's path (one per distinct flag list, reused)."""
        name = re.sub(r'[^A-Za-z0-9]+', '_', ' '.join(flags)).strip('_') or 'none'
        out = self.bins / name
        if out.exists():
            return out
        words = []
        for word in shlex.split(self.args.build):
            if word == '{flags}':
                words += flags
            else:
                words.append(word.replace('{flags}', ' '.join(flags)).replace('{out}', out.as_posix()))
        self.say('build: ' + ' '.join(flags))
        result = subprocess.run(words, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        self.log.write(result.stdout)
        if not out.exists() and Path(str(out) + '.exe').exists():
            os.replace(str(out) + '.exe', out)
        if result.returncode or not out.exists():
            self.say('build failed (%d): %s' % (result.returncode, ' '.join(words)))
            self.say(result.stdout[-2000:])
            return None
        return out

    def build_pair(self):
        out = self.work / 'pair'
        cc = shlex.split(self.args.driver_cc)
        result = subprocess.run(cc + [str(PAIR_SRC), '-o', str(out)], stdout=subprocess.PIPE,
                                stderr=subprocess.STDOUT, text=True)
        if not out.exists() and Path(str(out) + '.exe').exists():
            os.replace(str(out) + '.exe', out)
        if result.returncode or not out.exists():
            sys.exit('knc-autotune: cannot build the pair driver: ' + result.stdout[-2000:])
        lint = REPO / 'tools/knc_lint' if REPO else None
        if lint and lint.exists() and self.args.runner != 'local':
            check = subprocess.run([sys.executable, str(lint), str(out)], stdout=subprocess.PIPE,
                                   stderr=subprocess.STDOUT, text=True)
            if check.returncode:
                sys.exit('knc-autotune: the pair driver fails knc_lint: ' + check.stdout[-2000:])
        return out

    # Staging and running a pair -------------------------------------------------------------------

    def libraries(self, binaries):
        """Runtime libraries from --lib-dir whose names the binaries (or those libraries) mention."""
        if not self.args.lib_dir:
            return []
        libdir = Path(self.args.lib_dir)
        names = {p.name: p for p in libdir.glob('*.so*') if p.is_file()}
        found, todo = {}, list(binaries)
        while todo:
            data = Path(todo.pop()).read_bytes()
            for name, path in names.items():
                if name not in found and name.encode() + b'\0' in data:
                    found[name] = path
                    todo.append(path)
        return list(found.values())

    def run_pair(self, a_bin, b_bin, env_b=(), env_a=()):
        """Stage and run one ABBA job; (ratios, exact, failed arm or None, summary dict)."""
        shutil.rmtree(self.job, ignore_errors=True)
        self.job.mkdir(parents=True)
        if self.pair:
            shutil.copyfile(self.pair, self.job / 'pair')
        shutil.copyfile(a_bin, self.job / 'A')
        shutil.copyfile(b_bin, self.job / 'B')
        for f in [*self.args.file, *self.libraries([a_bin, b_bin])]:
            shutil.copyfile(f, self.job / Path(f).name)
        for f in self.job.iterdir():
            f.chmod(0o755)
        args = []
        for e in env_a:
            args += ['-a', e]
        for e in env_b:
            args += ['-b', e]
        for r in self.args.ignore:
            args += ['-i', r]
        for k in self.args.keep:
            args += ['-k', k]
        for u in self.args.unlink:
            args += ['-u', u]
        if self.args.warmup:
            args += ['-w', str(self.args.warmup)]
        args += [str(self.args.reps), './A', './B', *shlex.split(self.args.run)]
        output = self.execute(args)
        self.log.write(output)
        ratios = [float(m) for m in re.findall(r'^PAIR \d+ (\S+)', output, re.M)]
        summary = re.findall(r'^SUMMARY .*$', output, re.M)
        if not summary:
            sys.exit('knc-autotune: the runner returned no SUMMARY line (infrastructure failure); '
                     'see %s' % (self.work / 'knc-autotune.log'))
        fields = summary[-1].split()[1:]
        info = dict(zip(fields[::2], fields[1::2]))
        failed = None if info.get('failed') == 'none' else info.get('failed')
        if failed is None:
            slowest = max(float(info['medianA']), float(info['medianB']))
            self.timeout = max(self.timeout_floor, int(2 * self.args.reps * slowest * 2 + 120))
        return ratios, info.get('exact') == 'yes', failed, info

    def execute(self, args):
        threads = self.args.card_threads or (240 if self.openmp else 1)
        if self.injected:
            return self.injected(args, self.job)
        if self.args.runner == 'local':
            driver = self.job / 'pair'
            if os.name == 'nt':                       # Windows runs a program only by its .exe name
                driver = driver.with_suffix('.exe')
                shutil.copyfile(self.job / 'pair', driver)
            result = subprocess.run([str(driver), *args], cwd=self.job, stdout=subprocess.PIPE,
                                    stderr=subprocess.STDOUT, text=True, timeout=self.timeout)
            return result.stdout
        if self.args.runner == 'card_run':
            repo = Path(self.args.repo).resolve() if self.args.repo else REPO and REPO.resolve()
            if repo is None:
                sys.exit('knc-autotune: --runner card_run needs the GCC-KNC repository; give a template')
            if Path(os.path.commonpath([repo, self.job])) != repo:
                sys.exit('knc-autotune: with card_run, --work must be inside %s' % repo)
            rel = lambda p: p.relative_to(repo).as_posix()   # card_run takes repository-relative paths
            files = self.job / 'files.txt'
            listed = [p for p in self.job.iterdir() if p.name not in ('pair', 'files.txt')]
            files.write_text(''.join(rel(p) + '\n' for p in sorted(listed)), newline='\n')
            words = [sys.executable, 'tools/card_run', '--benchmark', '--threads', str(threads),
                     '--timeout', str(self.timeout), '--file-list', rel(files), rel(self.job / 'pair'), *args]
            result = subprocess.run(words, cwd=repo, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
            return result.stdout
        words = []
        for word in shlex.split(self.args.runner):
            if word == '{args}':
                words += args
            else:
                words.append(word.replace('{dir}', self.job.as_posix())
                             .replace('{args_str}', ' '.join(shlex.quote(a) for a in args))
                             .replace('{timeout}', str(self.timeout)).replace('{threads}', str(threads)))
        result = subprocess.run(words, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        return result.stdout

    # The search -----------------------------------------------------------------------------------

    def trial(self, name, b_bin, env_b, keep_unless_slower=False):
        """Compare B with the best so far; record and return whether B becomes the best."""
        a_env = self.env()
        ratios, exact, failed, info = self.run_pair(self.best['bin'], b_bin, env_b=env_b, env_a=a_env)
        v = verdict(ratios, self.args.min_gain) if ratios and not failed else 'failed'
        if failed == 'A':
            sys.exit('knc-autotune: the best-so-far build failed to run (%s); see the log' % self.best['name'])
        accepted = exact and (v == 'faster' or (keep_unless_slower and v == 'same'))
        median = statistics.median(ratios) if ratios else None
        record = dict(name=name, ratios=ratios, median=median, verdict=v, exact=exact, accepted=accepted,
                      against=self.best['name'])
        self.trials.append(record)
        self.say('%-44s %s  B/A %s  exact %s  -> %s' % (
            name, v, '%.4f' % median if median else '-', 'yes' if exact else 'no',
            'kept' if accepted else 'rejected'))
        return accepted, median

    def env(self, tpc=None):
        tpc = self.best['tpc'] if tpc is None else tpc
        return ['GOMP_KNC_THREADS_PER_CORE=%d' % tpc] if self.openmp and tpc != 4 else []

    def search(self):
        base_flags = shlex.split(self.args.base_flags)
        base = self.build(base_flags)
        if base is None:
            sys.exit('knc-autotune: the base build failed')
        self.openmp = {'auto': b'libgomp.so' in base.read_bytes(), 'yes': True, 'no': False}[self.args.openmp]
        self.pair = self.build_pair() if self.injected is None else None
        self.best = dict(name=' '.join(base_flags), flags=base_flags, huge=False, tpc=4, bin=base, ratio=1.0)
        self.say('base: %s (%s)' % (self.best['name'], 'OpenMP' if self.openmp else 'serial'))

        if self.openmp:                                   # 1. run-time density, no rebuild
            for tpc in (1, 2, 3):
                ok, median = self.trial('tpc=%d' % tpc, self.best['bin'], self.env(tpc))
                if ok:
                    self.best.update(tpc=tpc, ratio=self.best['ratio'] * median)

        huge = self.build(self.best['flags'] + ['-mknc-huge-alloc'])  # 2. 2 MiB pages
        if huge is not None:
            ok, median = self.trial('huge-alloc', huge, self.env(), keep_unless_slower=True)
            if ok:
                self.best.update(huge=True, bin=huge, ratio=self.best['ratio'] * median)

        density = self.best['tpc'] if self.openmp else 1   # 3. whole-program builds
        for opt in (['-O2', '-march=knc'], ['-mphinix']):
            for param in ([], ['--param=knc-threads-per-core=%d' % density] if density != 4 else None):
                if param is None:
                    continue
                for lto in ([], ['-flto']):
                    flags = opt + param + lto
                    if flags == self.best['flags']:
                        continue
                    binary = self.build(flags + (['-mknc-huge-alloc'] if self.best['huge'] else []))
                    name = ' '.join(flags)
                    if binary is None:
                        self.trials.append(dict(name=name, verdict='build failed', exact=False, accepted=False))
                        continue
                    if binary.read_bytes() == self.best['bin'].read_bytes():
                        self.trials.append(dict(name=name, verdict='identical binary', exact=True, accepted=False))
                        self.say('%-44s identical binary, not run' % name)
                        continue
                    ok, median = self.trial(name, binary, self.env())
                    if ok:
                        self.best.update(name=name, flags=flags, bin=binary, ratio=self.best['ratio'] * median)
        return self.report()

    def report(self):
        best = self.best
        parts = (['tpc=%d' % best['tpc']] if self.openmp and best['tpc'] != 4 else []) + \
            (['huge-alloc'] if best['huge'] else [])
        option = '-mknc-tune=' + ','.join(parts) if parts else ''
        today = (['GOMP_KNC_THREADS_PER_CORE=%d (at run time)' % best['tpc']] if 'tpc=%d' % best['tpc'] in parts else []) + \
            (['-mknc-huge-alloc (at link)'] if best['huge'] else [])
        result = dict(openmp=self.openmp, base=self.args.base_flags, reps=self.args.reps, trials=self.trials,
                      best=dict(flags=best['flags'], threads_per_core=best['tpc'] if self.openmp else None,
                                huge_alloc=best['huge'], option=option, today=today, ratio=best['ratio']))
        (self.work / 'knc-autotune.json').write_text(json.dumps(result, indent=1))
        self.say('BEST %s %s  (time %.3f of %s, product of the kept pair medians)' % (
            ' '.join(best['flags']), option, best['ratio'], self.args.base_flags))
        if today:
            self.say('until -mknc-tune is available: ' + '; '.join(today))
        return result


def main(argv=None, execute=None):
    """Command line; returns 0. EXECUTE: see Tuner (tests)."""
    p = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    p.add_argument('--build', required=True,
                   help='build command; {flags} is replaced by the flags (a word {flags} becomes one word per '
                        'flag) and {out} by the binary to write; split like a shell line, not run by a shell')
    p.add_argument('--run', default='', help="the program's arguments on the card")
    p.add_argument('--file', action='append', default=[], help='input file the run needs (repeatable)')
    p.add_argument('--keep', action='append', default=[], help='output file compared by content (repeatable)')
    p.add_argument('--ignore', action='append', default=[],
                   help='extended regex: output lines to drop before comparing, such as timings (repeatable)')
    p.add_argument('--unlink', action='append', default=[], help='file removed before every launch (repeatable)')
    p.add_argument('--reps', type=int, default=5, help='ABBA pairs per comparison (at least 2; default 5)')
    p.add_argument('--min-gain', type=float, default=0.01,
                   help='smallest change that counts, as a fraction (default 0.01: S15-28 read 1%% as no change)')
    p.add_argument('--warmup', type=int, default=1,
                   help='untimed launches of each arm before the pairs (default 1; 0 for long programs)')
    p.add_argument('--base-flags', default='-mphinix')
    p.add_argument('--openmp', choices=('auto', 'yes', 'no'), default='auto',
                   help='try run-time densities (auto: when the binary needs libgomp)')
    p.add_argument('--runner', default='card_run' if REPO else None)
    p.add_argument('--repo', help='with --runner card_run: the repository whose tools/card_run runs the jobs '
                                  '(default: the one holding this tool; give the main root from a worktree)')
    p.add_argument('--card-threads', type=int, help='CPUs to ask the runner for (default 240 OpenMP, 1 serial)')
    p.add_argument('--timeout', type=int, default=1800, help='seconds for the first job; later ones follow it')
    p.add_argument('--prefix', help='GCC-KNC install (default: KNC_PREFIX, the install holding this tool, '
                                    'or the newest install in the repository)')
    p.add_argument('--driver-cc', help='compiler for the pair driver (default: PREFIX/bin/%s-gcc -O2 -march=knc)' % TRIPLE)
    p.add_argument('--lib-dir', help='runtime libraries to stage (default PREFIX/%s/lib64; empty: none)' % TRIPLE)
    p.add_argument('--work', default='knc-autotune', help='folder for builds and the result (reused)')
    args = p.parse_args(argv)
    if args.reps < 2:
        p.error('--reps must be at least 2: the spread needs two pairs')
    if not args.runner and execute is None:
        p.error('--runner is required outside the GCC-KNC repository')
    prefix = Path(args.prefix).resolve() if args.prefix else default_prefix()
    if args.driver_cc is None and execute is None:
        if prefix is None:
            p.error('give --prefix or --driver-cc')
        args.driver_cc = '%s -O2 -march=knc' % shlex.quote((prefix / 'bin' / (TRIPLE + '-gcc')).as_posix())
    if args.lib_dir is None:
        args.lib_dir = str(prefix / TRIPLE / 'lib64') if prefix else ''
    Path(args.work).mkdir(parents=True, exist_ok=True)
    tuner = Tuner(args, execute)
    try:
        tuner.search()
    finally:
        tuner.log.close()
    return 0


if __name__ == '__main__':
    sys.exit(main())
