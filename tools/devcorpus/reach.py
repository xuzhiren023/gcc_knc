#!/usr/bin/env python3
"""Cross-build the development corpus and compare GCC source-loop diagnostics."""
import argparse
from collections import defaultdict
from contextlib import nullcontext
from functools import lru_cache
import csv
import gzip
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
DIAGNOSTIC = re.compile(r"^(.+?):(\d+):(\d+): optimized: parallelizing (?:inner|outer) loop\b")
LOCATION = re.compile(r"^(.+?):(\d+):(\d+): (optimized|missed|note):\s*(.*)")
LOOP = re.compile(r"^(?:(?:(?:outer|epilogue) )?loop vectorized|loop not vectorized|couldn't vectorize loop|"
                  r"loop (?:turned|distributed|unrolled|versioned)|not parallelized:|"
                  r"parallelizing (?:inner|outer) loop|deferred loop|loop stays serial|loop parallelized|"
                  r"=== vect_analyze_loop_nest)", re.IGNORECASE)
KEY = ('program', 'file', 'line', 'col')
GENERIC = "couldn't vectorize loop"
PARALLEL = re.compile(r'not parallelized:|(?:parallelizing (?:inner|outer)|deferred) loop\b|loop stays serial|loop parallelized')
# S16-269: the parloops advisor record, one per loop autopar leaves serial.
ADVICE = re.compile(r'loop stays serial: why: (?P<why>[^:;]+)(?:: (?P<detail>[^;]*))?; form: (?P<form>[^;(]+?)'
                    r'(?: \((?P<form_detail>.*)\))?(?:; work: about (?P<work_ns>\d+) ns per call)?$')


def build(project, source, out, prefix, parallel=False, ledger=None):
    out.mkdir(parents=True, exist_ok=True)
    tree = out / "build"
    if tree.is_symlink() or tree.resolve() != tree:
        raise ValueError(f"Build directory resolves outside its location: {tree}")
    if tree.exists():
        shutil.rmtree(tree)
    tree.mkdir()
    tmp = tree / "tmp"
    tmp.mkdir()
    flags = "-O2 -march=knc -fopt-info-loop-optimized"
    if parallel:
        flags += " -ftree-parallelize-loops=60"
        if os.environ.get("KNC_CORPUS_ROUND2") == "1":
            flags += " -mknc-phinix-region-report"
    link = "-ftree-parallelize-loops=60" if parallel else ""
    driver_flags = os.environ.get("KNC_CORPUS_DRIVER_FLAGS", "")
    if driver_flags:
        flags += " " + driver_flags
        link = (link + " " + driver_flags).strip()
    if ledger is not None:
        reports = tree / 'reports'
        reports.mkdir()
        roots = {str(tree): '', str(source): '', str(prefix): '<compiler>/', str(HERE): '<recipe>/'}
        settings = {**ledger, 'roots': roots}
        (reports / 'settings.json').write_text(json.dumps(settings), encoding='utf-8')
        wrapper = ['-wrapper', native_path(sys.executable) + ',-S,' + str(HERE / 'reach.py') + ',--cc1']
        flags = ' '.join([ledger['optimization'], *ledger['base'], *ledger.get('flags', []), *wrapper])
        link_flags = ledger.get('link', [])
        link = ' '.join([*link_flags, *wrapper] if '-flto' in link_flags else link_flags)
    env = dict(os.environ, LC_ALL="C", TMPDIR=str(tmp), TMP=str(tmp), TEMP=str(tmp),
               GIT_CEILING_DIRECTORIES=str(out.parent),
               CC=str(prefix / "bin/k1om-mpss-linux-gcc"),
               CXX=str(prefix / "bin/k1om-mpss-linux-g++"),
               FC=str(prefix / "bin/k1om-mpss-linux-gfortran"),
               CFLAGS=flags, CXXFLAGS=flags, FFLAGS=flags, FCFLAGS=flags,
               CMAKE_FLAGS=flags, LDFLAGS=link,
               KNC_REACH_REPORTS=str(tree / 'reports') if ledger is not None else '')
    log = out / "build.log"
    with log.open("wb") as output:
        recipe = HERE / "build.sh"
        result = subprocess.run(["bash", "-c", recipe.read_text(), recipe, project, source],
                                cwd=tree, env=env, stdout=output, stderr=subprocess.STDOUT)
    if result.returncode:
        return result.returncode, set()
    if ledger is not None:
        return result.returncode, read_reports(reports, roots)
    loops = set()
    with log.open(encoding="utf-8", errors="replace") as output:
        for line in output:
            match = DIAGNOSTIC.match(line)
            if match:
                file, lineno, column = match.groups()
                file = os.path.normpath(cygwin_path(file))
                if file.startswith(str(prefix) + "/"):
                    file = "<compiler>/" + file[len(str(prefix)) + 1:]
                for root in (tree, source):
                    if file.startswith(str(root) + "/"):
                        file = file[len(str(root)) + 1:]
                        break
                loops.add((file, int(lineno), int(column)))
    return result.returncode, loops


def cygwin_path(file):
    file = file.replace("\\", "/")
    if re.match(r"^[A-Za-z]:/", file):
        return f"/cygdrive/{file[0].lower()}{file[2:]}"
    return file


def native_path(path):
    return subprocess.check_output(['cygpath', '-am', path], text=True).strip()


def local_file(file, cwd, roots):
    file = os.path.normpath(os.path.join(cwd, cygwin_path(file)))
    for root, label in roots.items():
        if file.startswith(root + '/'):
            return label + file[len(root) + 1:]
    return file


def driver_child(command):
    """GCC's -wrapper sees each frontend invocation, including multi-source links."""
    command[0] = cygwin_path(command[0])
    compiler = Path(command[0]).stem
    reports = os.environ.get('KNC_REACH_REPORTS')
    if not reports or compiler not in {'cc1', 'cc1plus', 'f951', 'lto1'} or '-E' in command:
        return subprocess.call(command)
    directory = Path(reports)
    settings = json.loads((directory / 'settings.json').read_text(encoding='utf-8'))
    command = [arg for arg in command if arg not in settings.get('remove', []) and not arg.startswith('-fopt-info')]
    sources = [arg for arg in command[1:] if re.search(r'\.(?:c|cc|cpp|cxx|c\+\+|i|ii|f\d*|for|fii)$', arg, re.I)
               and Path(cygwin_path(arg)).is_file()]
    if not sources and compiler != 'lto1':
        return subprocess.call(command)
    source = sources[-1] if sources else '<lto>'
    if '-fpreprocessed' in command:
        with open(cygwin_path(source), 'rb') as stream:
            marker = re.match(rb'#\s*[01]\s+"([^"]+)"', stream.readline())
        if marker:
            source = marker[1].decode('utf-8', errors='replace')
    name = Path(cygwin_path(source)).name
    if name.startswith(('conftest.', 'CMakeCCompilerId.', 'CMakeCXXCompilerId.')):
        return subprocess.call([*command, *settings.get('frontend', [])])
    cwd = os.getcwd()
    tu = local_file(source, cwd, settings['roots']) if sources else source
    out = Path(tempfile.mkdtemp(prefix=name[:36] + '-', dir=directory))
    metadata = {'file': tu, 'cwd': cwd}
    # GCC combines opt-info groups only when both switches name the same file.
    (out / 'loops.opt').touch()
    report = str(out / 'loops.opt')
    extra = [f'-fopt-info-{group}-all={report}' for group in ('vec', 'loop')]
    if settings['hot'] is None or tu in settings['hot']:
        extra.append('-fdump-tree-vect-details=' + str(out / 'loops.vect'))
        if settings.get('details'):
            extra.append('-fdump-tree-parloops2-details-gimple-asmname-lineno=' + str(out / 'loops.parloops2'))
    args = [*command, *settings.get('frontend', []), *extra]
    record_flags = [] if compiler == 'lto1' else ['-fsave-optimization-record', '-dumpdir', str(out) + '/']
    result = subprocess.run([*args, *record_flags], stderr=subprocess.PIPE)
    sys.stderr.buffer.write(result.stderr)
    code = result.returncode
    if code and b'error writing optimization records' in result.stderr and b'string length does not fit in int' in result.stderr:
        metadata['inline_context_status'] = 'GCC optimization record exceeded its size limit'
        for report_path in out.iterdir():
            report_path.unlink()
        code = subprocess.call(args)
    (out / 'tu.json').write_text(json.dumps(metadata), encoding='utf-8')
    if code == 0:
        vect = out / 'loops.vect'
        if vect.exists():
            with vect.open('rb') as src, gzip.open(vect.with_suffix('.vect.gz'), 'wb', compresslevel=1) as dst:
                shutil.copyfileobj(src, dst)
            vect.unlink()
        for record in out.glob('*.opt-record.json.gz'):
            compact_record(record)
    return code


def records(entries):
    for entry in entries:
        yield entry
        yield from records(entry.get('children', []))


def message_text(entry):
    return ''.join(part if isinstance(part, str) else next(iter(part.values()), '')
                   for part in entry['message']).strip()


def loop_event(entry):
    return entry.get('location') and LOOP.match(message_text(entry))


def compact_record(record):
    # Filter while make workers are still active. The collector only reads these fields.
    with gzip.open(record, 'rt', encoding='utf-8', errors='replace') as stream:
        format_info, _, entries = json.load(stream)
    fields = ('location', 'message', 'function', 'inlining_chain')
    loops = [{key: entry[key] for key in fields if key in entry}
             for entry in records(entries) if loop_event(entry)]
    with gzip.open(record, 'wt', encoding='utf-8') as stream:
        json.dump([format_info, [], loops], stream)


def vector_refusals(stream):
    pending, header = set(), None
    for line in stream:
        if line.startswith(('Analyzing loop at ', ';; Function ')):
            if header:
                for raw in pending:
                    yield header, raw
            pending.clear()
            header = None
        elif ': missed:' in line or '=== analyze_loop_nest ===' in line:
            match = LOCATION.match(line)
            if not match:
                continue
            if match[5].strip() == '=== analyze_loop_nest ===':
                header = match.group(1, 2, 3)
            elif match[4] == 'missed':
                raw = line.rstrip('\n')
                pending.add(raw)
                if match[5].strip() == GENERIC:
                    for reason in pending:
                        yield match.group(1, 2, 3), reason
                    pending.clear()
                    header = None
    if header:
        for raw in pending:
            yield header, raw


def parallel_verdicts(stream, location, anchors):
    # Decisions precede GIMPLE's numbered headers. Debug and PHI operand
    # locations can refer to incoming edges instead of the header itself.
    pending, controls, matches, named = [], {}, defaultdict(set), defaultdict(set)
    candidate = header = function = None
    in_body = False
    block = re.compile(r'  __BB\(\d+(?:,loop_header\((\d+)\))?')
    statement = re.compile(r'  \[(.+?):(\d+):(\d+)(?: discrim \d+)?\] (?!# DEBUG|.* = __PHI \()(.*)')
    for line in stream:
        raw = line.rstrip('\n')
        if raw == '}' and in_body:
            for loop, site, reason in pending:
                choices = named[loop] or matches[loop]
                key = controls.get(loop)
                if choices and key not in choices:
                    key = next(iter(choices)) if len(choices) == 1 else None
                yield site or key, function, loop, reason
            pending.clear()
            controls.clear()
            matches.clear()
            named.clear()
            candidate = header = function = None
            in_body = False
        elif raw.startswith(';; Function '):
            function = raw.partition(', funcdef_no=')[0].rsplit(' (', 1)[-1]
        elif ' __GIMPLE (' in raw:
            function = next(stream, '').partition(' (')[0]
        elif raw == '{':
            in_body = True
        elif raw.startswith(('Trying loop ', 'Skipping loop ')):
            candidate = int(raw.split()[2])
            if raw.startswith('Skipping loop '):
                pending.append((candidate, None, raw))
        elif raw.startswith('  __BB('):
            match = block.match(raw)
            header = int(match[1]) if match and match[1] else None
        elif header is not None and (match := statement.match(raw)):
            key = location(*match.group(1, 2, 3))
            if key in anchors:
                matches[header].add(key)
            if match[4].startswith(('if (', 'switch (')):
                controls[header] = key
        elif not in_body and ('FAILED' in raw or raw.startswith('loop is !') or
                              ': missed:' in raw or ': optimized:' in raw or 'deferred loop ' in raw):
            match = LOCATION.match(raw)
            if match and PARALLEL.match(match[5]):
                number = re.match(r'(?:parallelizing (?:inner|outer)|deferred) loop (\d+)\b', match[5])
                loop = int(number[1]) if number else candidate
                site = location(*match.group(1, 2, 3))
                if loop is not None:
                    named[loop].add(site)
                pending.append((loop, site, raw))
            else:
                inline = re.match(r'^(.+?):(\d+):(\d+):\s*(?:(?:missed|note|optimized):\s*)?FAILED:', raw)
                if (inline or raw.lstrip().startswith(('FAILED:', 'loop is !', 'entry/exit not ok: FAILED'))
                    or (match and match[4] == 'missed')):
                    pending.append((candidate, location(*inline.groups()) if inline else None, raw))
    for loop, site, reason in pending:
        yield site, function, loop, reason


def read_reports(directory, roots, *, consume_records=True):
    rows, unlocated = {}, []
    units = sorted(directory.glob('*/tu.json'))
    if not units:
        raise ValueError(f'No compiler frontends were recorded in {directory}')
    for unit in units:
        metadata = json.loads(unit.read_text(encoding='utf-8'))
        cwd = metadata['cwd']

        @lru_cache(maxsize=4096)
        def location(file, line, col):
            return local_file(file, cwd, roots), int(line), int(col)

        def evidence(key):
            return rows.setdefault(key, {'diagnostics': set(), 'inline_context': set(),
                                         'templates': set(), 'tus': set(), 'reasons': set(), 'advice': set(),
                                         'details': True})

        opt = unit.with_name('loops.opt')
        diagnostics, reasons, anchors = defaultdict(set), defaultdict(set), set()
        previous = None
        with (opt.open(encoding='utf-8', errors='replace') if opt.exists() else nullcontext(())) as stream:
            for line in stream:
                match = LOCATION.match(line)
                if previous and match and match[4] == 'missed' and match[5].strip() != GENERIC:
                    reasons[previous].add(('vect', '', 0, line.rstrip('\n')))
                previous = None
                if not match:
                    continue
                message = match[5].strip()
                if LOOP.match(message) or message.startswith('not vectorized:'):
                    key = location(*match.group(1, 2, 3))
                    diagnostics[key].add(f'{match[4]}: {message}')
                    if LOOP.match(message):
                        anchors.add(key)
                    if message == GENERIC:
                        previous = key
                    if message == GENERIC or message.startswith(('not vectorized:', 'loop not vectorized')):
                        reasons[key].add(('vect', '', 0, line.rstrip('\n')))
                    elif PARALLEL.match(message):
                        reasons[key].add(('parloops', '', 0, line.rstrip('\n')))
        vect = unit.with_name('loops.vect.gz')
        has_details = vect.exists()
        if has_details:
            with gzip.open(vect, 'rt', encoding='utf-8', errors='replace') as stream:
                for site, raw in vector_refusals(stream):
                    key = location(*site)
                    reasons[key].add(('vect', '', 0, raw))
                    anchors.add(key)
        par = unit.with_name('loops.parloops2')
        if par.exists():
            with par.open(encoding='utf-8', errors='replace') as stream:
                for key, function, loop, raw in parallel_verdicts(stream, location, frozenset(anchors)):
                    if key:
                        reasons[key].add(('parloops2', function or '', loop or 0, raw))
                        anchors.add(key)
                    else:
                        unlocated.append({'tu': metadata['file'], 'function': function, 'loop': loop,
                                          'pass': 'parloops2', 'raw': raw})
        for key in anchors:
            row = evidence(key)
            row['diagnostics'].update(diagnostics[key])
            row['tus'].add(metadata['file'])
            row['reasons'].update(reasons[key])
            row['details'] &= has_details
        for record in unit.parent.glob('*.opt-record.json.gz'):
            with gzip.open(record, 'rt', encoding='utf-8', errors='replace') as stream:
                _, _, entries = json.load(stream)
            for entry in records(entries):
                if not loop_event(entry):
                    continue
                loc = entry['location']
                row = rows.get(location(loc['file'], loc['line'], loc['column']))
                if row is None:
                    continue
                if ADVICE.match(message_text(entry)):
                    row['advice'].add(message_text(entry))
                chain = entry.get('inlining_chain', [])
                context = []
                for frame in chain:
                    site = frame.get('site')
                    context.append(frame['fndecl'] + (' at %s:%d:%d' % location(
                        site['file'], site['line'], site['column']) if site else ''))
                if context:
                    row['inline_context'].add(tuple(context))
                origin = chain[0]['fndecl'] if chain else entry.get('function', '')
                if 'with ' in origin or re.search(r'<.+>|^_Z.*I.+E', origin):
                    row['templates'].add(origin)
            if consume_records:
                record.unlink()
    return rows, unlocated


def frozen_commit(prefix, stage):
    if prefix.name != f'gcc-knc-16.2.0-s17b-{stage}':
        raise ValueError(f'Expected frozen S17B {stage} prefix, got {prefix}')
    match = re.match(r'knc ([0-9a-f]{10,40})\b', (prefix / 'VERSION').read_text(encoding='utf-8'))
    if not match:
        raise ValueError(f'No knc commit in {prefix}/VERSION')
    return match[1]


def selected_tus(timings, program):
    if timings is None:
        return None
    timing = timings.get(program)
    if not timing or timing['total_seconds'] <= 0:
        return []
    threshold = 0.01 * timing['total_seconds']
    return sorted(tu for tu, seconds in timing['tus'].items() if seconds >= threshold)


def read_json(file):
    return json.loads(file.read_text(encoding='utf-8'))


def run_ledger(args, sources, work, projects):
    config = read_json(args.config)
    product = args.product_prefix is not None
    prefix = (args.product_prefix or args.baseline).resolve()
    stage = 'product' if product else 'entry' if args.entry else 'pre-entry'
    if product:  # S16-292: today's driver at -O2 -mphinix; identity is the VERSION line, not a frozen name
        match = re.match(r'knc ([0-9a-f]{10,40})\b', (prefix / 'VERSION').read_text(encoding='utf-8'))
        if not match or args.entry or args.compare_ledger:
            raise ValueError('--product-prefix needs a VERSION line "knc <hash>" and excludes --entry/--compare-ledger')
        commit = match[1]
    else:
        commit = frozen_commit(prefix, stage)
    arms = [arm.strip() for arm in args.arms.split(',')] if args.arms else ['PROD'] if product else config[stage]
    if set(arms) - config['arms'].keys() or len(arms) != len(set(arms)):
        raise ValueError('Select distinct ledger arms from the config')
    for compiler in ('gcc', 'g++', 'gfortran'):
        if not (prefix / 'bin' / f'k1om-mpss-linux-{compiler}.exe').is_file():
            raise ValueError(f'Missing {compiler} in {prefix}/bin')
    if 'P' in arms and not args.entry:
        raise ValueError('P requires the frozen S17B entry prefix')
    programs = args.programs or config['wave0_programs']
    timings = read_json(args.tu_times) if args.tu_times else None
    labels = {tuple(row[k] for k in KEY): row for row in read_json(args.labels)} if args.labels else {}
    old = {}
    if args.compare_ledger:
        previous = read_json(args.compare_ledger)
        if previous['header']['stage'] != 'pre-entry' or not args.entry or not {'S', 'L'} <= set(arms):
            raise ValueError('Entry differences require the pre-entry ledger and both S and L arms')
        if any(previous['header']['builds'].get(program, {}).get(arm) != 0
               for program in programs for arm in ('S', 'L')):
            raise ValueError('Pre-entry comparison requires successful S and L builds of every selected program')
        old = {tuple(row[k] for k in KEY): row for row in previous['loops'] if row['program'] in programs}
    rows, builds, unlocated = {}, {}, []
    for project in programs:
        name, stratum, domain = projects[project]
        builds[project] = {}
        for arm in arms:
            optimization = config['optimization'].get(project, config['optimization']['default'])
            settings = {**config['arms'][arm], 'base': config['base'], 'optimization': optimization,
                        'hot': selected_tus(timings, project)}
            code, result = build(project, sources / name, work / arm / project, prefix, ledger=settings)
            sites, missing = ({}, []) if code else result
            unlocated.extend(dict(program=project, arm=arm, **r) for r in missing)
            builds[project][arm] = code
            print(f'{project} {name} {arm}: exit {code}, {len(sites)} loop sites', flush=True)
            if code:
                continue
            for loc, evidence in sites.items():
                key = (project, *loc)
                row = rows.setdefault(key, {**dict(zip(KEY, key)), 'stratum': stratum, 'domain': domain,
                                            'arms': {}, 'category_b': {}, 'context': set(), 'templates': set(),
                                            'simd_path': labels.get(key, {}).get('simd_path'),
                                            'hsf': labels.get(key, {}).get('hsf')})
                group = 'category_b' if settings.get('category') == 'B' else 'arms'
                info = row[group][arm] = {k: sorted(evidence[k]) for k in ('diagnostics', 'tus')}
                advice = [ADVICE.match(text).groupdict() for text in sorted(evidence['advice'])]
                if advice:
                    info['advice'] = advice[0]
                info['reasons'] = [{'pass': p, 'raw': raw,
                                    **({'function': fn or None, 'loop': n or None} if p == 'parloops2' else {})}
                                   for p, fn, n, raw in sorted(evidence['reasons'])]
                if any(p == 'vect' and raw.partition(': missed:')[2].strip() != GENERIC
                       for p, _, _, raw in evidence['reasons']):
                    info['vectorizer'] = 'specific reason'
                elif info['diagnostics'] == ['missed: ' + GENERIC]:
                    info['vectorizer'] = 'generic only' if evidence['details'] else 'details unavailable'
                if arm == 'L':
                    info['parloops'] = ('verdict emitted' if any(r['pass'].startswith('parloops') for r in info['reasons'])
                                        else 'no parloops verdict emitted')
                if group == 'arms':
                    row['context'].update(evidence['inline_context'])
                    row['templates'].update(evidence['templates'])
    for key, row in rows.items():
        row['inline_context'] = sorted(row.pop('context'))
        row['template_instantiations'] = len(row.pop('templates'))
        if args.compare_ledger and not any(builds[key[0]][arm] for arm in ('S', 'L')):
            before = old.pop(key, {}).get('arms', {})
            # Preserve the existing entry comparison, independent of raw dump paths.
            row['prefix_changed'] = any(row['arms'].get(arm, {}).get(k) != before.get(arm, {}).get(k)
                                        for arm in ('S', 'L') for k in ('diagnostics', 'tus'))
    for key, row in old.items():
        if key not in rows and set(row['arms']) & {'S', 'L'} and not any(builds[key[0]][arm] for arm in ('S', 'L')):
            rows[key] = {**row, 'arms': {}, 'category_b': {}, 'prefix_changed': True,
                         'inline_context': [], 'template_instantiations': 0}
    loops = [rows[key] for key in sorted(rows)]
    header = {'compiler_commit': commit, 'stage': stage, 'arms': arms, 'builds': builds,
              'runtime_env': {arm: config['arms'][arm]['runtime_env'] for arm in arms
                              if 'runtime_env' in config['arms'][arm]},
              'details': 'all TUs' if timings is None else 'TUs with at least 1% of program time'}
    with (work / 'ledger.json').open('w', encoding='utf-8') as stream:
        json.dump({'header': header, 'loops': loops, 'unlocated': unlocated}, stream, indent=2)
        stream.write('\n')
    fields = (*KEY, 'stratum', 'domain', 'inline_context', 'template_instantiations', 'simd_path',
              'hsf', 'prefix_changed', 'arms', 'category_b')
    with (work / 'ledger.tsv').open('w', encoding='utf-8', newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=fields, delimiter='\t', lineterminator='\n')
        writer.writeheader()
        for row in loops:
            writer.writerow({k: json.dumps(v) if isinstance(v, (dict, list, bool)) else v for k, v in row.items()})
    return int(any(code for results in builds.values() for code in results.values()))


def advice_report(ledger, seconds, arm):
    """S16-269: loops per advisor category and stratum, with S16-149 exclusive seconds."""
    spent = defaultdict(float)
    with seconds.open(encoding='utf-8', newline='') as stream:
        for row in csv.DictReader(stream, delimiter='\t'):
            if row['exclusive_cpu_s']:
                spent[row['program'], row['file'], int(row['line'])] += float(row['exclusive_cpu_s'])
    totals, hot, counted = defaultdict(lambda: [0, 0.0]), defaultdict(list), set()
    for row in read_json(ledger)['loops']:
        advice = row['arms'].get(arm, {}).get('advice')
        line = (row['program'], row['file'], row['line'])
        if not advice or line in counted:
            continue
        counted.add(line)  # seconds are per source line; count a line once
        for kind in ('why', 'form'):
            cell = totals[kind, advice[kind], row['stratum']]
            cell[0] += 1
            cell[1] += spent.get(line, 0.0)
        hot[advice['form']].append((spent.get(line, 0.0), '%s %s:%d' % line, advice['why']))
    strata = sorted({stratum for _, _, stratum in totals})
    for kind in ('why', 'form'):
        print(f'\n{kind}\t' + '\t'.join(strata) + '\t(loops / exclusive s)')
        for name in sorted({n for k, n, _ in totals if k == kind}):
            print(name + '\t' + '\t'.join('%d / %.1f' % tuple(totals[kind, name, s]) for s in strata))
    for form, sites in sorted(hot.items()):
        print(f'\n10 largest-seconds loops: {form}')
        for secs, site, why in sorted(sites, reverse=True)[:10]:
            print(f'  {secs:7.2f} s  {site}  ({why})')
    return 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sources", type=Path, required=True)
    parser.add_argument("--work", type=Path, required=True)
    parser.add_argument("--baseline", type=Path, required=True)
    parser.add_argument("--candidate", type=Path, help="Second compiler prefix. Omit for serial vs par60.")
    parser.add_argument('--ledger', action='store_true', help='Collect the Sprint 17B source-loop ledger')
    parser.add_argument('--config', type=Path, default=HERE / 'reach.json')
    parser.add_argument('--arms', help='Comma-separated ledger arm names, overriding the stage defaults')
    parser.add_argument('--product-prefix', type=Path, help='Driver-only prefix for the PROD arm (-mphinix); VERSION names the commit')
    parser.add_argument('--entry', action='store_true', help='Use the frozen S17B entry compiler')
    parser.add_argument('--tu-times', type=Path, help='Limit details dumps to hot translation units')
    parser.add_argument('--labels', type=Path, help='Per-site SIMD path and HSF labels')
    parser.add_argument('--compare-ledger', type=Path, help='Mark changes from this pre-entry ledger on entry')
    parser.add_argument("programs", nargs="*", help="Corpus IDs. Default is every recipe.")
    if sys.argv[1:2] == ['--advice-report']:
        report = argparse.ArgumentParser(description=advice_report.__doc__)
        report.add_argument('--advice-report', type=Path, required=True, metavar='LEDGER')
        report.add_argument('--seconds', type=Path, required=True, help='S16-149 loop-seconds.tsv')
        report.add_argument('--arm', default='P')
        options = report.parse_args()
        return advice_report(options.advice_report, options.seconds, options.arm)
    args = parser.parse_args()
    with (HERE / 'programs.tsv').open(encoding='utf-8', newline='') as stream:
        projects = {row['id']: (row['program'], row['stratum'], row['domain'])
                    for row in csv.DictReader(stream, delimiter='\t')}
    invalid = set(args.programs) - projects.keys()
    if invalid:
        parser.error("Unknown corpus IDs: " + ", ".join(sorted(invalid)))
    sources = args.sources.resolve()
    work = args.work.resolve()
    if not sources.is_dir() or work == sources or sources in work.parents or work in sources.parents:
        parser.error("Supply existing sources and a separate work directory")
    if args.ledger:
        if args.candidate:
            parser.error('Use --compare-ledger for compiler comparisons in ledger mode')
        try:
            return run_ledger(args, sources, work, projects)
        except (OSError, ValueError, KeyError) as error:
            parser.error(str(error))
    arms = (("baseline", args.baseline, True), ("candidate", args.candidate, True)) if args.candidate else (
        ("serial", args.baseline, False), ("parallel", args.baseline, True))
    for _, prefix, _ in arms:
        for compiler in ("gcc", "g++", "gfortran"):
            if not (prefix / "bin" / f"k1om-mpss-linux-{compiler}.exe").is_file():
                parser.error(f"Missing {compiler} in {prefix}/bin")
    totals = defaultdict(lambda: [0, 0, 0, 0])
    for project in args.programs or projects:
        name = projects[project][0]
        source = sources / name
        first, second = [build(project, source, work / arm / project, prefix.resolve(), parallel)
                         for arm, prefix, parallel in arms]
        counts = totals[projects[project][1]]
        counts[0] += 1
        if first[0] or second[0]:
            print(f"{project} {name}: build exits {first[0]}/{second[0]}", flush=True)
            continue
        gained, lost = second[1] - first[1], first[1] - second[1]
        counts[1] += 1
        counts[2] += len(gained)
        counts[3] += len(lost)
        print(f"{project} {name}: {len(first[1])} -> {len(second[1])}; +{len(gained)} -{len(lost)}")
        for sign, locations in (("+", gained), ("-", lost)):
            for file, line, column in sorted(locations):
                print(f"  {sign} {file}:{line}:{column}")
    for stratum, (attempted, compared, gained, lost) in totals.items():
        print(f"{stratum}: {compared}/{attempted} compared; +{gained} -{lost}")
    return 0 if any(counts[1] for counts in totals.values()) else 1


if __name__ == "__main__":
    raise SystemExit(driver_child(sys.argv[2:]) if sys.argv[1:2] == ['--cc1'] else main())
