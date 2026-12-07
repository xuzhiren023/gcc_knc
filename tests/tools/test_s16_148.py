#!/usr/bin/env python3
"""Exercise the ledger and same-prefix control on llama2.c and FastGaussianBlur."""
import csv
import gzip
import json
from pathlib import Path
import re
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from tools.devcorpus.reach import local_file


def check_reasons(out, ledger, program, arm):
    directory = out / arm / program
    rows = {(r['file'], r['line'], r['col']): r['arms'][arm] for r in ledger['loops']
            if r['program'] == program and arm in r['arms']}
    reports = directory / 'build/reports'
    roots = json.loads((reports / 'settings.json').read_text())['roots']
    unit, = reports.glob('*/tu.json')
    cwd = Path(json.loads(unit.read_text())['cwd'])
    diagnostic = re.compile(r'^(.+?):(\d+):(\d+):\s*missed:\s*(.*)')

    def key(match):
        return local_file(match[1], cwd, roots), int(match[2]), int(match[3])

    def expect(site, raw):
        assert any(r['pass'] == 'vect' and r['raw'] == raw
                   for r in rows[site].get('reasons', [])), (site, raw)

    # The final refusal identifies the loop for earlier statement diagnostics.
    with gzip.open(unit.with_name('loops.vect.gz'), 'rt', encoding='utf-8', errors='replace') as stream:
        blocks = re.split(r'^Analyzing loop at |^;; Function ', stream.read(), flags=re.M)
    checked = 0
    for block in blocks:
        misses = [(m, line) for line in block.splitlines() if (m := diagnostic.match(line))]
        for i, (match, _) in enumerate(misses):
            if match[4] != "couldn't vectorize loop":
                continue
            site = key(match)
            for _, raw in misses[:i]:
                expect(site, raw)
                checked += 1
    assert checked, (program, arm)
    previous = None
    for raw in unit.with_name('loops.opt').read_text(encoding='utf-8', errors='replace').splitlines():
        match = diagnostic.match(raw)
        if previous and previous[4] == "couldn't vectorize loop" and match and match[4] != previous[4]:
            expect(key(previous), raw)
        previous = match
    if arm == 'L':
        unlocated = [r for r in ledger['unlocated'] if (r['program'], r['arm']) == (program, arm)]
        records = [r for row in rows.values() for r in row['reasons']] + unlocated
        failures = {(r['function'], r['loop'], r['raw']) for r in records if r['pass'] == 'parloops2'}
        for dump in directory.rglob('*.parloops2'):
            for body in dump.read_text(encoding='utf-8', errors='replace').split('\n}\n'):
                signature = re.search(r' __GIMPLE [^\n]+\n(.+?) \(', body)
                loop = None
                for raw in body.splitlines():
                    if match := re.match(r'(?:Trying|Skipping) loop (\d+) ', raw):
                        loop = int(match[1])
                    if raw.lstrip().startswith(('FAILED:', 'Skipping loop ')) or (diagnostic.match(raw) and 'FAILED:' in raw):
                        assert (signature[1], loop, raw) in failures, (program, signature[1], loop, raw)
                    elif match := re.match(r'^(.+?):(\d+):(\d+): (?:missed:\s*not parallelized:|'
                                           r'optimized:\s*parallelizing (?:inner|outer) loop)', raw):
                        site = key(match)
                        assert any(r['pass'] == 'parloops2' and r['raw'] == raw
                                   for r in rows[site]['reasons']), (site, raw)
        for site, row in rows.items():
            emitted = any(r['pass'] in ('parloops', 'parloops2') for r in row['reasons'])
            assert row['parloops'] == ('verdict emitted' if emitted else 'no parloops verdict emitted'), site
        if program == 'N11':
            reduction = rows[(json.loads(unit.read_text())['file'], 185, 23)]
            assert any(r['pass'] == 'parloops2' and r['function'] == 'rmsnorm' and r['loop'] == 1
                       and 'FAILED: it is not a part of reduction.' in r['raw'] for r in reduction['reasons'])


def main(sources, prefix, work):
    reach = Path(__file__).resolve().parents[2] / 'tools/devcorpus/reach.py'
    programs = ['N11', 'N7']
    command = [sys.executable, str(reach), '--sources', sources, '--baseline', prefix]
    work = Path(work)
    out = work / 'ledger'
    subprocess.run([*command, '--work', str(out), '--ledger', *programs], check=True)
    ledger = json.loads((out / 'ledger.json').read_text(encoding='utf-8'))
    assert ledger['header']['compiler_commit'] in (Path(prefix) / 'VERSION').read_text()
    rows = ledger['loops']
    key = ('program', 'file', 'line', 'col')
    keys = {tuple(row[column] for column in key) for row in rows}
    assert len(keys) == len(rows), 'duplicate source loop'
    assert {row['program'] for row in rows} == set(programs)
    assert all({'inline_context', 'template_instantiations', 'simd_path', 'hsf'} <= row.keys()
               for row in rows)
    with (out / 'ledger.tsv').open(encoding='utf-8', newline='') as stream:
        table = csv.DictReader(stream, delimiter='\t')
        tsv_keys = {(row['program'], row['file'], int(row['line']), int(row['col'])) for row in table}
    assert tsv_keys == keys
    for program in programs:
        for arm in ('S', 'L'):
            assert any((out / arm / program).rglob('*.opt')), (arm, program)
            check_reasons(out, ledger, program, arm)
        assert any((out / 'L' / program).rglob('*.parloops2')), program

    control = subprocess.run([*command, '--candidate', prefix, '--work', str(work / 'control'),
                              *programs], check=True, capture_output=True, text=True)
    stratum = [line for line in control.stdout.splitlines() if line.startswith('N:')]
    assert stratum == ['N: 2/2 compared; +0 -0'], control.stdout
    print('Ledger and same-prefix control passed for N11 and N7')


if __name__ == '__main__':
    main(*sys.argv[1:])
