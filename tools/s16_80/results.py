"""Recover per-width records from card stdout and compare the reductions with MPFR."""
from fractions import Fraction
from pathlib import Path
from statistics import median
import re
import struct
import subprocess
import sys

WIDTHS = (1, 15, 60, 240)


def exact_hex(word):
    """Decode binary64 or x87 hexadecimal text without narrowing through float."""
    digits, exponent = word.lower().split('p')
    whole, _, fraction = digits.partition('.')
    return Fraction(int(whole + fraction, 16)) * Fraction(2)**(int(exponent) - 4*len(fraction))


def bound(terms_abs, depth):
    u = (1 + Fraction(1, 2**64)) * (1 + Fraction(1, 2**53)) - 1
    return terms_abs * depth * u / (1 - depth*u)


def reference(directory, words):
    value = subprocess.check_output([str((directory / 'mpfr-reference.exe').resolve())],
                                    input='\n'.join(words), text=True).strip()
    return exact_hex(value)


def fields(line):
    return dict(part.split('=', 1) for part in line.split() if '=' in part)


def split_card_log(directory, target):
    log = directory / f'{target}-card.log'
    raw = log.read_bytes()
    encoding = 'utf-16' if raw.startswith((b'\xff\xfe', b'\xfe\xff')) else 'utf-8-sig'
    lines = raw.decode(encoding).splitlines()
    names = [f'claude-{target}-{width}.txt' for width in WIDTHS]
    markers = [(i, line) for i, line in enumerate(lines)
               if line.startswith(('BEGIN claude-', 'END claude-'))]
    expected = [f'{edge} {name}' for name in names for edge in ('BEGIN', 'END')]
    if [line for _, line in markers] != expected:
        raise ValueError(f'{log}: missing, duplicate or out-of-order width markers')
    blocks = []
    for i, width in enumerate(WIDTHS):
        begin = markers[2*i][0]
        end = markers[2*i+1][0]
        block = lines[begin+1:end]
        if not block or block[-1] != f'COMPLETE {target} {width}':
            raise ValueError(f'{log}: incomplete {names[i]}')
        blocks.append(block)
    for name, block in zip(names, blocks):
        (directory / name).write_text('\n'.join(block) + '\n', encoding='utf-8')


def read(directory, target):
    if (directory / f'{target}-card.log').exists():
        split_card_log(directory, target)
    runs = {}
    for width in WIDTHS:
        path = directory / f'claude-{target}-{width}.txt'
        lines = path.read_text(encoding='utf-8').splitlines()
        if not lines or lines[-1] != f'COMPLETE {target} {width}':
            raise ValueError(f'{path}: incomplete job')
        row = None
        for line in lines:
            if line.startswith('BEGIN '):
                _, case, arm, n, rep = line.split()
                if case != target or int(n) != width or row is not None:
                    raise ValueError(f'{path}: inconsistent run header')
                key = (arm, width, int(rep))
                if key in runs:
                    raise ValueError(f'{path}: duplicate {key}')
                row = runs[key] = {'output': [], 'ref': [], 'words': {}}
            elif row is None:
                continue
            elif line.startswith('END '):
                if line.split()[1:] != [target, arm, str(width), rep]:
                    raise ValueError(f'{path}: mismatched run footer')
                row = None
            elif line.startswith(('EP ', 'MW_PHASE ', 'wall_seconds=')):
                row.update(fields(line))
            elif line.startswith(('EP_REF ', 'MW_REF ')):
                row['ref'].append(line)
            elif line.startswith('I75_WORD '):
                _, i, bits = line.split()
                row['words'][int(i)] = struct.unpack('>d', bytes.fromhex(bits))[0]
            elif 'Gaussian pairs:' in line:
                row['map_fold'] = float(line.split(':')[1].split()[0])
            elif '<search_likelihood' in line:
                name, value = re.search(r'<(search_likelihood\w*)>([^<]+)</', line).groups()
                if '0x' not in value.lower():
                    raise ValueError(f'{path}: likelihood was not printed in hexadecimal')
                row['output'].append((name, float.fromhex(value).hex()))
            elif 'MW_WARNINGS_PRESENT' in line:
                row['warnings'] = True
        if row is not None:
            raise ValueError(f'{path}: missing run footer')
    return runs


def med(rows, key):
    return median(float(r[key]) for r in rows)


def ep_output(r):
    if r['words']:
        w = r['words']
        if set(w) != set(range(12)):
            raise ValueError('missing stock sum or histogram word')
        return w[0], w[1], tuple(int(w[i]) for i in range(2, 12))
    if r['verify'] != '1' or r['class'] != 'A':
        raise ValueError('EP verifier failed')
    return float.fromhex(r['sx']), float.fromhex(r['sy']), tuple(map(int, r['bins'].split(',')))


def report(directory, target):
    runs = read(directory, target)
    stock = runs['stock', 1, 1]
    output = ep_output if target == 'ep' else lambda r: tuple(r['output'])
    serial = output(stock)
    phase = 'map_fold' if target == 'ep' else 'quad'
    if target == 'ep':
        bins = [[], []]
        audit = runs['audit', 60, 1]
        if not audit['ref'] or ep_output(audit) != serial:
            raise ValueError('EP reference run differs from stock')
        for line in audit['ref']:
            _, axis, exp, coefficient = line.split()
            bins[int(axis)].append(f'0x{coefficient}p{exp}')
        sums = [reference(directory, words) for words in bins]
        accepted = sum(serial[2])
        print('EP stock errors versus MPFR', [float(Fraction(serial[i])-sums[i]) for i in range(2)])
        print('EP stock depth and absolute bounds', accepted, [float(bound(s, accepted)) for s in sums])
    else:
        audit = runs['audit', 1, 1]
        if not audit['ref'] or output(audit) != serial or len(serial) < 2:
            raise ValueError('MilkyWay reference run or likelihood components missing')
        reference_file = directory.resolve().parent / 'S16-64/card/mw-retry/expected.stderr'
        if reference_file.is_file():
            archived = dict(re.findall(r'<(search_likelihood\w*)>([^<]+)</', reference_file.read_text()))
            formatted = {k: format(float.fromhex(v), '.15f') for k, v in serial}
            print('MilkyWay stock matches frozen likelihood fields at published precision', formatted == archived)
        for line in audit['ref']:
            data = fields(line)
            words = data['terms'].split(',')
            terms = list(map(exact_hex, words))
            if len(terms) != 15:
                raise ValueError('missing Lanczos term')
            ordered, tree = (exact_hex(data[k]) for k in ('ordered', 'tree'))
            exact = reference(directory, words)
            print('gamma', data['z'], 'ordered-exact', float(ordered-exact), 'tree-exact',
                  float(tree-exact), 'tree-ordered', float(tree-ordered), 'absolute bound',
                  float(bound(sum(map(abs, terms)), 4)), 'ordered bound',
                  float(bound(sum(map(abs, terms)), 14)))
    print(target, 'stock wall/phase seconds', stock['wall_seconds'], stock[phase], 'outputs', serial)
    for arm in (('ordered', 'tree', 'binned') if target == 'ep' else ('ordered', 'tree')):
        for width in WIDTHS:
            rows = [runs[arm, width, i] for i in (1, 2)]
            if any(r['exit'] != '0' or r['timeout'] != '0' for r in rows):
                raise ValueError('failed launch')
            actual = output(rows[0])
            deterministic = all(output(r) == output(runs[arm, 1, 1]) for r in rows)
            wall, region = med(rows, 'wall_seconds'), med(rows, phase)
            print(target, arm, width, 'wall samples', [r['wall_seconds'] for r in rows],
                  'phase samples', [r[phase] for r in rows], 'whole/phase speedup',
                  float(stock['wall_seconds'])/wall, float(stock[phase])/region,
                  'identical to stock', actual == serial, 'deterministic', deterministic,
                  'observed workers', [r['workers'] for r in rows])
            if target == 'ep':
                errors = [Fraction(actual[i])-sums[i] for i in range(2)]
                print('  sums', [v.hex() for v in actual[:2]], 'delta from stock',
                      [actual[i]-serial[i] for i in range(2)], 'delta from exact',
                      list(map(float, errors)), 'bins exact', actual[2] == serial[2],
                      'fold seconds', med(rows, 'fold'))
                if arm == 'tree':
                    print('  absolute bounds', [float(bound(s, 28)) for s in sums])
                if arm == 'binned':
                    print('  correctly rounded', tuple(map(float, sums)) == actual[:2])
            else:
                print('  components', actual, 'delta from stock',
                      {k: float.fromhex(v) - float.fromhex(dict(serial)[k]) for k, v in actual},
                      'warnings', any(r.get('warnings') for r in rows))


if __name__ == '__main__':
    for name in (sys.argv[2:] or ['ep', 'mw']):
        report(Path(sys.argv[1]), name)
