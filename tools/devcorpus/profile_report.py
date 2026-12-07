"""Collect devcorpus profile-batch stdout. Source locations are S16-148 ledger keys."""
from collections import Counter, defaultdict
import csv
from difflib import SequenceMatcher
from functools import lru_cache
import os
from pathlib import Path
import re
from statistics import median
import sys

from .profile import W, attribute_devcorpus
from .reach import cygwin_path


def local(path):
    path = re.split(r'(?i)(?:^|/)(?=[a-z]:/)', path.replace('\\', '/'))[-1]
    path = cygwin_path(path)
    if os.name == 'nt':
        path = re.sub(r'^/cygdrive/([a-zA-Z])/', r'\1:/', path)
    return Path(os.path.normcase(os.path.normpath(path)))


class Membership:
    def __init__(self, rows, program, package, wave):
        self.files = defaultdict(lambda: defaultdict(lambda: defaultdict(set)))
        for f, line, col in rows:
            normalized = local(f).as_posix()
            self.files[Path(normalized).name][normalized][line].add((program, f, line, col))
        self.roots = [wave / 'S' / program / 'build', W.SHARED / 'S16-126/src' / package]
        self.archives = []
        for archive in self.roots[-1].glob('*/'):
            entries = list(archive.iterdir())
            # Match build.sh's source_dir when it unwraps a single directory.
            source = entries[0] if len(entries) == 1 and entries[0].is_dir() else archive
            self.archives.append(local(source.relative_to(self.roots[-1]).as_posix()).as_posix())
        self.unreadable = set()

    @lru_cache(maxsize=4096)
    def source(self, path):
        actual = local(path)
        path = actual.as_posix()
        files = self.files.get(path.rsplit('/', 1)[-1], {})
        if (prefix := re.search(r'(?:^|/)gcc-knc-[^/]+/(.+)$', path)) and '<compiler>/' + prefix[1] in files:
            return files['<compiler>/' + prefix[1]], None
        matches = [f for f in files if path == f or path.endswith('/' + f)]
        if not matches and (staged := re.search(r'/build/(?:(arkode|cvode)/)?(?:source/)?(.+)$', path)):
            matches = [f for archive in self.archives if staged[1] is None or archive.startswith(staged[1] + '-')
                       if (f := archive + '/' + staged[2]) in files]
        if len(matches) != 1:
            return {}, None
        f = matches[0]
        try:
            original = next((base/f for base in self.roots if (base/f).is_file()), None)
            if original and actual.is_file():
                if original.resolve() != actual.resolve():
                    before, after = original.read_bytes().splitlines(), actual.read_bytes().splitlines()
                    if before != after:
                        same = SequenceMatcher(None, before, after).get_matching_blocks()
                        return files[f], {j+k+1: i+k+1 for i, j, n in same for k in range(n)}
            elif '/.scratch/' in path or '/corpus/serial/' in path:
                return {}, None
        except PermissionError:
            self.unreadable.add(actual)
        return files[f], None

    def lookup(self, fn, path, line):
        rows, remap = self.source(path)
        keys = rows.get(line if remap is None else remap.get(line), ())
        if keys:
            key = next(iter(keys))
            return key if len(keys) == 1 else (*key[:3], '')


def launches(text, phase):
    records = []
    for chunk in re.split(r'(?m)^LAUNCH ', text)[1:]:
        head, _, body = chunk.partition('\n')
        m = re.fullmatch(r'(plain|sample) wall_seconds=([\d.]+) cpu_seconds=([\d.]+) .* exit=0 timeout=0', head)
        if not m:
            raise ValueError(f'Invalid launch: {head}')
        targets = [(n, float(w), float(c)) for n, w, c in
                   re.findall(r'(?m)^TARGET (\S+) ([\d.]+) ([\d.]+)$', body)]
        records.append((m[1], float(m[2]), targets, body))
    expected = {'screen': ['plain']*3 + ['sample'], 'confirm': ['plain', 'sample'],
                'P': ['plain'], 'canary': ['plain']}
    if [r[0] for r in records] != expected[phase]:
        raise ValueError(f'Incomplete {phase} capture')
    plain = [r for r in records if r[0] == 'plain']
    if not plain[0][2] or any([t[0] for t in r[2]] != [t[0] for t in plain[0][2]] for r in plain):
        raise ValueError('Missing or inconsistent executable invocations')
    ref = sorted(plain, key=lambda r: r[1])[len(plain)//2]
    return [r[1] for r in plain], ref[2], records[-1][3]


def write_tsv(path, fields, rows):
    with path.open('w', encoding='utf8', newline='') as stream:
        out = csv.writer(stream, delimiter='\t', lineterminator='\n')
        out.writerow(fields.split())
        out.writerows(rows)


def collect(paths, root, ledger):
    csv.field_size_limit(2**30)
    keys = defaultdict(list)
    with ledger.open(encoding='utf8', newline='') as stream:
        for r in csv.DictReader(stream, delimiter='\t'):
            keys[r['program']].append((r['file'], int(r['line']), int(r['col'])))
    with (Path(__file__).with_name('programs.tsv')).open(encoding='utf8') as f:
        packages = {r['id']: r['program'] for r in csv.DictReader(f, delimiter='\t')}
    captures, failures = {}, {}
    for path in paths:
        raw = Path(path).read_text(encoding='utf8')
        if m := re.fullmatch(r'FAILED ATTR (\S+) ([^\n]+)\s*', raw):
            failures[m[1]] = m[2]
            continue
        blocks = list(re.finditer(r'(?ms)^BEGIN ATTR (\S+) (\S+)\n(.*?)^END ATTR \1 \2$', raw))
        if not blocks or len(blocks) != raw.count('BEGIN ATTR '):
            raise ValueError(f'Incomplete capture: {path}')
        for m in blocks:
            key = m[1], m[2]
            if key in captures:
                raise ValueError(f'Duplicate capture {key}')
            captures[key] = launches(m[3], m[2])
    order = (root/'files/order.txt').read_text().splitlines()
    excluded = {'G3'} & keys.keys()
    measured = {j.split('-')[0] for j in order if j not in failures}
    if set(keys) != {j.split('-')[0] for j in order} | excluded:
        raise ValueError('Workload inventory differs from ledger')
    regions, totals, summary, hot = [], [], defaultdict(Counter), set()
    confirmations = []
    loop_seconds = defaultdict(lambda: [0., 0.])
    syslibs = {p.name: p for d in (W.SYSROOT/'usr/lib64', W.SYSROOT/'lib64', root/'card')
               for p in d.glob('*.so*') if '__' not in p.name}
    for job in order:
        program = job.split('-')[0]
        membership = Membership(keys[program], program, packages[program], ledger.parent)
        images = dict(syslibs)
        for p in (root/'symbols').glob(job + '__*'):
            images[p.name] = p
            short = p.name.split('__')[1].removeprefix('serial-').replace('-serial.so', '.so')
            images[short] = p
        screened = {}
        for phase in ('screen', 'P', 'confirm'):
            if (job, phase) not in captures:
                if phase == 'screen' and job not in failures:
                    raise ValueError(f'Missing packed screen for {job}')
                continue
            walls, targets, body = captures[job, phase]
            cpu = sum(t[2] for t in targets)
            appwall = sum(t[1] for t in targets)
            counts, l0, samples = defaultdict(lambda: [0., 0.]), 0., 0
            if phase != 'P':
                chunks = re.split(r'(?m)^PROFILE_TARGET ', body)[1:]
                if len(chunks) != len(targets):
                    raise ValueError(f'{job}: missing sampled executable')
                for (exe, _, sec), chunk in zip(targets, chunks):
                    name, _, block = chunk.partition('\n')
                    if name != exe or block.count('PROFILE_SAMPLER_COMPLETE') != 1:
                        raise ValueError(f'{job}: incomplete sample for {exe}')
                    samples += int(re.search(r' samples=(\d+)', block)[1])
                    for row in attribute_devcorpus(program, block, images, membership, sec):
                        k = row['loop'] or (program, '', '', '')
                        pair = counts[k[1:], row['dso'], row['symbol'], row['class']]
                        pair[0] += row['exclusive_s']
                        pair[1] += row['inclusive_s']
                        if row['class'].startswith('L0'):
                            l0 += row['exclusive_s']
                            summary[program, phase][row['class']] += row['exclusive_s']
                if not samples:
                    raise ValueError(f'{job}: no profile samples across the workload')
                by_region = defaultdict(lambda: [0., 0.])
                for (loc, dso, sym, cls), (exc, inc) in counts.items():
                    regions.append((program, job, phase, *loc, dso, sym, cls, exc, inc))
                    if loc[0] and phase == 'screen':
                        joined = loop_seconds[(program, *loc)]
                        joined[0] += exc
                        joined[1] += inc
                    group = by_region[(*loc, '', '') if loc[0] else ('', '', '', dso, sym)]
                    group[0] += exc
                    group[1] += inc
                if phase == 'screen':
                    screened = {k: (exc/cpu, inc/cpu) for k, (exc, inc) in by_region.items() if max(exc, inc) > .05*cpu}
                    if screened:
                        hot.add(job)
                else:
                    for k, shares in screened.items():
                        exc, inc = by_region[k]
                        confirmations.append((program, job, *k, *shares, exc, inc, exc/cpu, inc/cpu))
                summary[program, phase]['cpu'] += cpu
                summary[program, phase]['L0'] += l0
            totals.append((program, job, phase, ','.join(map(str,walls)), median(walls), appwall,
                           cpu, samples if phase != 'P' else '', l0 if phase != 'P' else ''))
        if membership.unreadable:
            print(f'Warning: {job}: used path-only attribution for {len(membership.unreadable)} unreadable source files',
                  file=sys.stderr)
        membership.source.cache_clear()
    write_tsv(root/'regions.tsv', 'program workload phase file line col dso symbol class exclusive_cpu_s inclusive_cpu_s', regions)
    def ledger_rows():
        for program, locations in keys.items():
            columns = Counter((f, line) for f, line, col in locations)
            for loc in locations:
                key = (program, *loc)
                if program not in measured:
                    yield (*key, '', '', 'unavailable')
                elif columns[loc[:2]] > 1:
                    yield (*key, '', '', 'line ambiguous')
                else:
                    yield (*key, *loop_seconds.get(key, (0., 0.)),
                           'attributed' if key in loop_seconds else 'no sample attributed')
        for key, pair in loop_seconds.items():
            if key[-1] == '':
                yield (*key, *pair, 'line ambiguous')
    write_tsv(root/'loop-seconds.tsv', 'program file line col exclusive_cpu_s inclusive_cpu_s status', ledger_rows())
    write_tsv(root/'timings.tsv', 'program workload phase recipe_launches_s recipe_median_s target_wall_s target_cpu_s samples L0_cpu_s', totals)
    classes = ('cpu', 'L0', 'L0 str/mem', 'L0 malloc', 'L0 I/O', 'L0 libm', 'L0 library', 'L0 libc unexported')
    partial = {j.split('-')[0] for j in failures}
    rows = [(p, phase, *(s[c] for c in classes), s['L0']/s['cpu'], 'partial' if p in partial else 'measured')
            for (p, phase), s in sorted(summary.items())]
    if excluded:
        rows.append(('G3', 'screen', *(['']*9), 'unavailable: program exited 139 in xc_lda_exc with both compilers in S16-130'))
    rows.extend((j.split('-')[0], 'screen', *(['']*9), f'{j} unavailable: {status}') for j, status in failures.items())
    write_tsv(root/'programs.tsv', 'program phase target_cpu_s L0_cpu_s str_mem_s malloc_s IO_s libm_s other_library_s libc_unexported_s L0_cpu_share status', rows)
    write_tsv(root/'confirmations.tsv', 'program workload file line col dso symbol packed_exclusive_share packed_inclusive_share exclusive_run_self_s exclusive_run_inclusive_s exclusive_run_self_share exclusive_run_inclusive_share', confirmations)
    (root/'confirm.txt').write_text(''.join(j+'\n' for j in order if j in hot))
    return 0
