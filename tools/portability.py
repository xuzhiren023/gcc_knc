#!/usr/bin/env python3
"""ADR-0006: forward-port conflicts and x86 assembly stability.

Run through tools/run.py. No fetches. drill only writes Git objects and its report;
x86 uses separate shared worktrees/builds under Linux or Cygwin Python.
"""
import argparse
import concurrent.futures
import csv
import datetime
import difflib
import json
import os
from pathlib import Path
import re
import shlex
import subprocess
import sys
import tempfile

from gcc_build import read_stamp, write_stamp
import storage

ROOT = Path(__file__).resolve().parents[1]
PROJECT = ROOT.parent.parent if ROOT.parent.name == '.work' else ROOT
SHARED = PROJECT / '.work/_shared'
BASE = 'releases/gcc-16.2.0'
CORPUS = 'gcc/testsuite/gcc.c-torture/compile'
WINDOWS_HOST = os.name == 'nt' or sys.platform == 'cygwin'
EXE_SUFFIX = '.exe' if WINDOWS_HOST else ''
# On Linux configure detects the native build/host/target triplet.
CONFIGURE_ARGS = (['--build=x86_64-pc-cygwin', '--host=x86_64-pc-cygwin',
                   '--target=x86_64-pc-cygwin'] if WINDOWS_HOST else []) + ['--enable-languages=c',
                  '--disable-bootstrap', '--disable-multilib', '--disable-nls', '--without-isl']
# Two retained compiler builds leave less memory available for Cygwin DLLs.
# Owner 2026-12-01: use the 48-thread host. KNC_X86_JOBS sets the parallel make jobs per tree and
# the number of concurrent cc1 compiles (default 16; the two trees build at the same time).
JOBS = max(1, int(os.environ.get('KNC_X86_JOBS', '16')))
MAKE_ARGS = ['-j' + str(JOBS), 'all-gcc', 'CFLAGS=-O2 -g1', 'CXXFLAGS=-O2 -g1']


def git(repo, *args):
    return subprocess.check_output(['git', '-C', str(repo), *args], text=True,
                                   encoding='utf8', errors='replace').strip('\n')


def default_refs(repo):
    refs = git(repo, 'for-each-ref', '--format=%(refname:short)',
               'refs/remotes/upstream/releases/', 'refs/heads/upstream/releases/').splitlines()
    releases = [(tuple(map(int, ref.rsplit('gcc-', 1)[1].split('.'))), ref)
                for ref in refs if re.fullmatch(r'upstream/releases/gcc-\d+(?:\.\d+)*', ref)]
    if not releases:
        raise RuntimeError('no upstream release branch; never fetching automatically')
    return ['upstream/master', max(releases)[1]]


def conflict_hunks(text):
    hunks, current = [], None
    for line in text.splitlines():
        if re.match(r'^<{7,} ', line):
            current = []
        if current is not None:
            current.append(line)
        if current is not None and re.match(r'^>{7,} ', line):
            hunks.append('\n'.join(current))
            current = None
    return hunks


def drill(args):
    refs = args.onto or default_refs(args.repo)
    changed = git(args.repo, 'diff', '--no-renames', '--name-only', '-z', BASE, args.tree).split('\0')
    changed = [path for path in changed if path]
    lines = ['## ' + datetime.datetime.now(datetime.timezone.utc).isoformat(timespec='seconds'),
             '', 'Base: `' + BASE + '`; KNC: `' + git(args.repo, 'rev-parse', args.tree) + '`.',
             'Local refs only; no fetch, checkout, index update or ref update.', '']
    for ref in refs:
        commit = git(args.repo, 'rev-parse', '--verify', ref + '^{commit}')
        date = git(args.repo, 'show', '-s', '--format=%cI', commit)
        result = subprocess.run(['git', '-C', str(args.repo), 'merge-tree', '--write-tree',
                                 '--merge-base=' + BASE, '--name-only', '-z', '--no-messages',
                                 ref, args.tree], stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                text=True, encoding='utf8', errors='replace')
        if result.returncode not in (0, 1):
            raise RuntimeError('merge-tree ' + ref + ': ' + result.stderr.strip())
        fields = result.stdout.rstrip('\0\n').split('\0')
        tree, conflicts = fields[0], [field for field in fields[1:] if field]
        lines += ['### ' + ref, '', 'Commit: `' + commit + '`; date: ' + date + '.',
                  '', 'Conflicts: ' + str(len(conflicts)), '']
        for path in conflicts:
            lines += ['#### `' + path + '`', '']
            blob = subprocess.run(['git', '-C', str(args.repo), 'show', tree + ':' + path],
                                  stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                  text=True, encoding='utf8', errors='replace')
            hunks = conflict_hunks(blob.stdout) if blob.returncode == 0 else []
            if not hunks:
                # Delete/modify and rename conflicts need not have textual markers.
                lines += ['Structural conflict; upstream and KNC changes from the base:', '']
                hunks = [git(args.repo, 'diff', '--no-ext-diff', '--no-color', BASE, side,
                             '--', path) for side in (ref, args.tree)]
            for hunk in hunks:
                lines += ['```diff', hunk, '```', '']
        lines += ['Upstream line churn since 16.2 in files changed by KNC:', '',
                  '| File | Added | Removed |', '| --- | ---: | ---: |']
        churn = {}
        if changed:
            for record in git(args.repo, 'diff', '--no-renames', '--numstat', '-z',
                              BASE, commit, '--', *changed).split('\0'):
                if record:
                    added, removed, path = record.split('\t', 2)
                    churn[path] = (added, removed)
        for path in changed:
            added, removed = churn.get(path, ('0', '0'))
            lines.append('| `' + path + '` | +' + added + ' | -' + removed + ' |')
        lines.append('')
        print(ref + ' ' + commit + ' ' + date + ': conflicts=' + str(len(conflicts)))
        for path in conflicts:
            print('  ' + path)
    args.report.parent.mkdir(parents=True, exist_ok=True)
    with args.report.open('a', encoding='utf8', newline='\n') as report:
        report.write('\n'.join(lines) + '\n')
    print('Report: ' + str(args.report))
    return 0


def make_is_running():
    if not WINDOWS_HOST:
        try:
            processes = subprocess.check_output(['ps', '-eo', 'comm='], text=True,
                                                stderr=subprocess.STDOUT)
        except (OSError, subprocess.CalledProcessError) as error:
            raise RuntimeError('cannot inspect running builds with ps: ' + str(error)) from None
        return any(name.strip() in ('make', 'gmake') for name in processes.splitlines())
    try:
        text = subprocess.check_output(['tasklist.exe', '/FI', 'IMAGENAME eq make.exe',
                                        '/FO', 'CSV', '/NH'], text=True,
                                       stderr=subprocess.STDOUT)
    except (OSError, subprocess.CalledProcessError) as error:
        detail = getattr(error, 'output', None) or str(error)
        raise RuntimeError('cannot check running make.exe with tasklist.exe: ' +
                           detail.strip() + '; confirm no build is running before using '
                           '--skip-make-check') from None
    return any(row and row[0].casefold() == 'make.exe' for row in csv.reader(text.splitlines()))


def command(argv, cwd):
    print('+ (cd ' + shlex.quote(str(cwd)) + ' && ' + shlex.join(map(str, argv)) + ')', flush=True)
    subprocess.run(list(map(str, argv)), cwd=cwd, check=True)


def build_cc1(repo, shared, tree, slot, *, home=None, configure_args=None, make_args=None):
    commit = git(repo, 'rev-parse', '--verify', tree + '^{commit}')
    home = (Path(home) if home else shared / 'portability') / ('x86-' + slot)
    source, build = home / 'source', home / 'build'
    home.mkdir(parents=True, exist_ok=True)
    git_options = ['git', '-c', 'core.autocrlf=false', '-c', 'core.fileMode=false']
    if not source.exists():
        command([*git_options, '-C', repo, 'worktree', 'add', '--detach', source, commit], shared)
    else:
        if git(source, 'status', '--porcelain'):
            raise RuntimeError('dirty portability worktree: ' + str(source))
        if git(source, 'rev-parse', 'HEAD') != commit:
            command([*git_options, '-C', source, 'checkout', '--detach', commit], shared)
    build.mkdir(exist_ok=True)
    print('Tree ' + tree + ': ' + commit, flush=True)
    configure_args = list(CONFIGURE_ARGS if configure_args is None else configure_args)
    make_args = list(MAKE_ARGS if make_args is None else make_args)
    stamp_path = build / '.cc1-build-stamp.json'
    configure_stamp = build / '.cc1-configure-stamp.json'
    stamp = {'commit': commit, 'configure_args': configure_args,
             'make_args': [a for a in make_args if not a.startswith('-j')]}
    compiler = build / ('gcc/cc1' + EXE_SUFFIX)
    if read_stamp(stamp_path) == stamp and compiler.is_file():
        print('SKIP x86-' + slot + ': configure and make current for ' + commit, flush=True)
        return [str(compiler)]
    stamp_path.unlink(missing_ok=True)
    # Keep successful configure state across failed makes and source revisions.
    configuration = {'configure_args': configure_args}
    if (read_stamp(configure_stamp) != configuration or not (build / 'config.status').is_file()):
        configure_stamp.unlink(missing_ok=True)
        command(['bash', source / 'configure', *configure_args], build)
        write_stamp(configure_stamp, configuration)
    command(['make', *make_args], build)
    if not compiler.is_file():
        raise RuntimeError('build did not produce ' + str(compiler))
    write_stamp(stamp_path, stamp)
    return [str(compiler)]


def torture_dialect_options(source):
    # compile.exp/c-torture.exp supply -w. gcc-dg.exp also applies each
    # test's dialect directives; these are needed for legacy C under GCC 14+.
    # Only unconditional dialect options apply to this fixed assembly check;
    # this is not a replacement for DejaGNU's target selectors/options.
    options = []
    text = source.read_text(encoding='utf8', errors='replace')
    for directive in re.finditer(r'\{\s*dg-(?:additional-)?options\s+"([^"]*)"\s*\}', text):
        options.extend(flag for flag in shlex.split(directive[1])
                       if flag.startswith('-std=') or flag in ('-fpermissive', '-fno-permissive'))
    return options


def compile_jobs(jobs):
    """Compile (argv, assembly) jobs serially; return (status, diagnostics, assembly text) tuples."""
    results = []
    for argv, assembly in jobs:
        try:
            result = subprocess.run([*argv, '-o', assembly], stdout=subprocess.PIPE,
                                    stderr=subprocess.STDOUT, text=True, errors='replace', timeout=300)
            if result.returncode:
                results.append(('failed', result.stdout, ''))
            elif not Path(assembly).is_file():
                results.append(('error', result.stdout + '\nmissing assembly output', ''))
            else:
                results.append(('ok', result.stdout, Path(assembly).read_text(encoding='utf8', errors='replace')))
                Path(assembly).unlink()
        except subprocess.TimeoutExpired:
            results.append(('error', 'compiler timed out', ''))
        except OSError as error:
            results.append(('error', str(error), ''))
    return results


def compile_shard(job_file, result_file):
    """One worker process: run its share of the compiles serially (owner 2026-12-01: use the host).
    Cygwin serializes process creation inside one Python process, so parallel compiles need
    several worker processes; threads gave only 2x, separate processes about 8x."""
    Path(result_file).write_text(json.dumps(compile_jobs(json.loads(Path(job_file).read_text()))))
    return 0


def run_shards(jobs, directory):
    """Run JOBS worker processes over interleaved slices; return results in job order.
    A small job list compiles in this process: workers would cost more than they save."""
    if JOBS == 1 or len(jobs) < 4 * JOBS:
        return compile_jobs(jobs)
    shards = JOBS
    workers = []
    for shard in range(shards):
        job_file, result_file = directory / ('shard-%d.json' % shard), directory / ('shard-%d.out' % shard)
        job_file.write_text(json.dumps(jobs[shard::shards]))
        workers.append((subprocess.Popen([sys.executable, __file__, 'x86-shard', str(job_file), str(result_file)]),
                        result_file))
    results = [None] * len(jobs)
    for shard, (worker, result_file) in enumerate(workers):
        if worker.wait() or not result_file.is_file():
            raise RuntimeError('x86 compile worker %d failed' % shard)
        for offset, outcome in enumerate(json.loads(result_file.read_text())):
            results[shard + offset * shards] = tuple(outcome)
    return results


def x86(args):
    if args.skip_make_check:
        print('make check skipped', flush=True)
    elif make_is_running():
        raise RuntimeError('refusing x86 while make' + EXE_SUFFIX + ' is running')
    if len(args.tree) != 2:
        raise RuntimeError('x86 needs exactly two --tree arguments')
    corpus = args.repo / CORPUS
    if args.source:
        # Repo-relative globs instead of the torture compile corpus (S8-03:
        # the gcc.dg builtin-prefetch files at -O3 -fprefetch-loop-arrays).
        corpus = args.repo
        sources = sorted({source for pattern in args.source for source in args.repo.glob(pattern)})
        if not sources:
            raise RuntimeError('no source matches ' + ' '.join(args.source))
    else:
        sources = sorted(corpus.rglob('*.c'))
    if not sources:
        raise RuntimeError('empty torture compile corpus: ' + str(corpus))
    flag_sets = ([shlex.split(flags) for flags in args.flags] if args.flags
                 else [['-O2'], ['-O2', '-mavx512f']])
    home = args.home.resolve() if args.home else args.shared / 'portability'
    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
        compilers = list(pool.map(lambda pair: build_cc1(args.repo, args.shared, pair[0], pair[1], home=home),
                                  zip(args.tree, ('a', 'b'))))
    output = home
    output.mkdir(parents=True, exist_ok=True)
    different_total = error_total = 0
    print('Default torture options: -w', flush=True)
    dialects = {source: torture_dialect_options(source) for source in sources}
    for source, options in dialects.items():
        if options:
            print('Dialect options ' + source.relative_to(corpus).as_posix() +
                  ': ' + shlex.join(options), flush=True)
    with tempfile.TemporaryDirectory(dir=output) as temporary:
        for flag_index, flags in enumerate(flag_sets):
            identical = different = both_failed = errors = 0
            jobs = [([*compiler, '-quiet', '-w', *flags, *dialects[source], str(source)],
                     str(Path(temporary) / ('%d-%d-%s.s' % (flag_index, index, slot))))
                    for index, source in enumerate(sources)
                    for compiler, slot in zip(compilers, ('a', 'b'))]
            results = run_shards(jobs, Path(temporary))
            for index, source in enumerate(sources):
                name = source.relative_to(corpus).as_posix()
                outcomes = results[2 * index:2 * index + 2]
                statuses = [outcome[0] for outcome in outcomes]
                if 'error' in statuses:
                    errors += 1
                    label = 'TOOL-ERROR'
                elif statuses == ['failed', 'failed'] and outcomes[0][1] == outcomes[1][1]:
                    both_failed += 1
                    print('BOTH-FAILED ' + name + ' (' + ' '.join(flags) + '):\n' + outcomes[0][1])
                    continue
                elif 'failed' in statuses:
                    different += 1
                    label = 'DIFFERENT'
                elif outcomes[0][2] == outcomes[1][2]:
                    identical += 1
                    continue
                else:
                    different += 1
                    print('DIFFERENT ' + name + ' (' + ' '.join(flags) + ')')
                    print(''.join(difflib.unified_diff(outcomes[0][2].splitlines(True),
                                                     outcomes[1][2].splitlines(True),
                                                     fromfile=args.tree[0] + '/' + name,
                                                     tofile=args.tree[1] + '/' + name)), end='')
                    continue
                print(label + ' ' + name + ' (' + ' '.join(flags) + ')')
                for tree, (status, diagnostics, _) in zip(args.tree, outcomes):
                    print(tree + ' (' + status + '):\n' + (diagnostics or '<no diagnostics>'))
            print(' '.join(flags) + ': identical=' + str(identical) +
                  ' different=' + str(different) + ' both-failed=' + str(both_failed) +
                  ' errors=' + str(errors), flush=True)
            different_total += different
            error_total += errors
    return 2 if error_total else int(bool(different_total))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='action', required=True)
    drill_parser = sub.add_parser('drill')
    drill_parser.add_argument('--onto', action='append')
    drill_parser.add_argument('--tree', default='knc', help='KNC head to forward-port')
    drill_parser.add_argument('--report', type=Path, default=ROOT / 'docs/research/forward-port.md')
    x86_parser = sub.add_parser('x86')
    x86_parser.add_argument('--tree', action='append', required=True)
    x86_parser.add_argument('--shared', type=Path, default=SHARED)
    x86_parser.add_argument('--home', type=Path,
                            help='directory holding x86-a and x86-b (default: SHARED/portability)')
    x86_parser.add_argument('--skip-make-check', action='store_true',
                            help='skip process check after independently confirming no build is running')
    x86_parser.add_argument('--flags', action='append',
                            help='one flag set per use (default: "-O2" and "-O2 -mavx512f")')
    x86_parser.add_argument('--source', action='append',
                            help='repo-relative glob of sources instead of the torture compile corpus')
    for command_parser in (drill_parser, x86_parser):
        command_parser.add_argument('--repo', type=Path, default=Path(storage.gcc_tree(PROJECT)))
    args = parser.parse_args(argv)
    try:
        return drill(args) if args.action == 'drill' else x86(args)
    except (OSError, RuntimeError, subprocess.CalledProcessError) as error:
        print('ERROR: ' + str(error))
        return 2


if __name__ == '__main__':
    if sys.argv[1:2] == ['x86-shard']:
        sys.exit(compile_shard(sys.argv[2], sys.argv[3]))
    if os.name == 'nt' and sys.argv[1:2] == ['x86']:
        tc = SHARED / 'toolchain'
        env = os.environ.copy()
        env['PATH'] = os.pathsep.join(str(tc / p) for p in ('cross/bin', 'cygwin/bin')) + os.pathsep + env.get('PATH', '')
        def posix(path):
            return subprocess.check_output([str(tc / 'cygwin/bin/cygpath.exe'), '-u', str(path)],
                                           env=env, text=True).strip()
        arguments = sys.argv[1:]
        for flag in ('--repo', '--shared', '--home'):
            if flag in arguments:
                index = arguments.index(flag) + 1
                arguments[index] = posix(arguments[index])
        sys.exit(subprocess.call([str(tc / 'cygwin/bin/python3.12.exe'), posix(__file__),
                                  *arguments], env=env))
    sys.exit(main())
