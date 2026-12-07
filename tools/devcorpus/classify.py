#!/usr/bin/env python3
"""Classify a reach.py loop ledger and account for exclusive time by primary bucket.

Optional --simd-paths is a JSON map from program ID to build path ("scalar",
"simd" or "simde"). --hsf-pairs accepts the reviewed TSV schema beside this file.
"""
import argparse
from collections import defaultdict
import csv
from itertools import chain
import json
import math
from pathlib import Path
import re


HERE = Path(__file__).resolve().parent
TAXONOMY = json.loads((HERE / 'buckets.json').read_text(encoding='utf-8'))
PASS_ORDER = {name: index for index, name in enumerate(TAXONOMY['pass_order'])}
PARALLEL = {'unswitch', 'ldist', 'parloops2', 'parloops3', 'runtime'}
VECTOR = {'ifcvt', 'vect', 'slp'}
RULES = [(bucket, re.compile(pattern, re.I))
         for bucket, entry in TAXONOMY['buckets'].items() for pattern in entry['patterns']]
SEVERITY = re.compile(r'^(missed|optimized|note):\s*')
SOURCE_PREFIX = re.compile(r'^.*?:\d+:\d+:\s*')
OPTIMIZED = re.compile(r'^(?:(?:(?:outer|epilogue) )?loop vectorized|parallelizing (?:inner|outer) loop|'
                       r'loop unrolled \d+ times|loop with \d+ iterations completely unrolled)\b')
COVERED = re.compile(r'^Skipping loop \d+ as inner loop of parallelized loop\b')


def diagnostics(loop):
    """Yield classified-input records and adapt the original text-only ledger."""
    yield from loop.get('diagnostics', ())
    for arm, evidence in loop.get('arms', {}).items():
        for reason in evidence.get('reasons', ()):
            message = SOURCE_PREFIX.sub('', reason['raw'].strip(), count=1)
            pass_name = reason['pass']
            if pass_name == 'parloops' and 'deferred loop ' in message:
                pass_name = 'parloops3'
            yield {'arm': arm, 'pass': pass_name, 'message': message}
        for record in evidence.get('diagnostics', ()):
            yield ({'arm': arm, 'message': record} if isinstance(record, str)
                   else {'arm': arm, **record})


def classify_loop(loop):
    if loop.get('kind') == 'non_loop':
        return {'primary': 'L0', 'labels': []}

    optimized = eliminated = False
    candidates = []
    for record in diagnostics(loop):
        arm = record.get('arm')
        if arm not in {None, 'S', 'L', 'P'}:
            continue
        message = record['message'].strip()
        severity = SEVERITY.match(message)
        if severity:
            message = message[severity.end():]
        if (severity and severity[1] == 'optimized') or record.get('severity') == 'optimized':
            optimized |= bool(OPTIMIZED.match(message))
            eliminated |= message.startswith('loop turned into non-loop; it never loops')
            continue
        if COVERED.match(message):
            optimized = True
            continue
        if (severity and severity[1] == 'note') or record.get('severity') == 'note':
            continue
        pass_name = record.get('pass')
        if pass_name is None:
            if arm in {'L', 'P'} and message.startswith('deferred loop '):
                pass_name = 'parloops3'
            elif arm == 'S':
                pass_name = 'vect'
        for priority, (bucket, pattern) in enumerate(RULES):
            if bucket.startswith('P'):
                eligible = pass_name in PARALLEL and arm != 'S'
            else:
                eligible = pass_name in VECTOR
            if eligible and pattern.search(message):
                # Prefer the actual rejection to a prerequisite observed in the same pass.
                weight = 0 if message.startswith(('FAILED:', 'not vectorized:', 'not parallelized:')) else 1
                if message.startswith(('versioning for alias required:', 'Loop costings may')):
                    weight = 2
                candidates.append((PASS_ORDER[pass_name], weight, priority, bucket))

    if loop.get('runtime_fate') == 'priced-out':
        candidates.append((PASS_ORDER['runtime'], 0, 0, 'P10'))
    if loop.get('intrinsic_path') is True:
        candidates.append((PASS_ORDER['source'], 0, 0, 'V13'))

    ranked = dict.fromkeys(item[-1] for item in sorted(candidates))
    if optimized or eliminated:
        primary = 'optimized' if optimized else 'eliminated'
        labels = []
    else:
        primary = next(iter(ranked), 'U')
        labels = [bucket for bucket in ranked if bucket != primary]
    if loop.get('hsf') is True:
        labels.append('HSF')
    return {'primary': primary, 'labels': labels}


def load_hsf_pairs(path):
    by_key = defaultdict(set)
    with path.open(encoding='utf-8', newline='') as stream:
        for row in csv.DictReader(stream, delimiter='\t'):
            key = row['program'], int(row['compiler_line']), int(row['compiler_col'])
            by_key[key].add(row['scalar_file'].replace('\\', '/'))
    return by_key


def has_hsf(loop, pairs, paths):
    program = loop['program']
    files = pairs.get((program, loop.get('line'), loop.get('col')), ())
    file = loop.get('file', '').replace('\\', '/')
    sibling = any(file == name or file.endswith('/' + name) for name in files)
    verified = sibling or loop.get('hsf') is True
    # Each checked-in source pair records a confirmed Wave 0 scalar build.
    build_path = paths.get(program, loop.get('simd_path') or ('scalar' if verified else None))
    return build_path == 'scalar' and verified


def classify_ledger(ledger, hsf_pairs, simd_paths):
    exclusive = defaultdict(float)
    overlapping = defaultdict(float)
    source_loops = source_unclassified = 0
    loops = []
    unlocated = [{**record, 'primary': 'U', 'labels': []} for record in ledger.get('unlocated', ())]
    for loop in ledger['loops']:
        hsf = loop.get('kind') != 'non_loop' and has_hsf(loop, hsf_pairs, simd_paths)
        result = classify_loop({**loop, 'hsf': hsf})
        loops.append({**loop, **result, 'hsf': hsf})
        if result['primary'] != 'L0':
            source_loops += 1
            source_unclassified += result['primary'] == 'U'

    for row in chain(loops, unlocated):
        seconds = row.get('exclusive_seconds')
        if seconds is None:
            continue
        if seconds < 0 or not math.isfinite(seconds):
            raise ValueError(f'Invalid exclusive_seconds in {row.get("program", "ledger")}')
        exclusive[row['primary']] += seconds
        for label in row['labels']:
            overlapping[label] += seconds
    total = math.fsum(exclusive.values())
    optimized = sum(row['primary'] == 'optimized' for row in loops)
    eliminated = sum(row['primary'] == 'eliminated' for row in loops)
    missed = source_loops - optimized - eliminated
    summary = {
        'source_loops': source_loops,
        'source_unclassified': source_unclassified,
        'optimized': optimized, 'eliminated': eliminated, 'missed_located': missed,
        'unlocated': len(unlocated),
        'no_parloops_verdict': sum(row.get('arms', {}).get('L', {}).get('parloops')
                                   == 'no parloops verdict emitted' for row in loops),
        'unclassified_percent': 100 * source_unclassified / missed if missed else None,
        'source_unclassified_percent': 100 * source_unclassified / source_loops if source_loops else None,
        'total_exclusive_seconds': total,
        'exclusive_seconds': dict(exclusive),
        'exclusive_percent': {bucket: 100 * seconds / total for bucket, seconds in exclusive.items()} if total else {},
        'overlapping_seconds': dict(overlapping),
    }
    return {**ledger, 'taxonomy_version': TAXONOMY['version'], 'loops': loops,
            'unlocated': unlocated, 'classification_summary': summary}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('ledger', type=Path)
    parser.add_argument('--output', type=Path, help='Write the classified ledger here instead of stdout')
    parser.add_argument('--hsf-pairs', type=Path, default=HERE / 'hsf-pairs.tsv')
    parser.add_argument('--simd-paths', type=Path)
    args = parser.parse_args()
    ledger = json.loads(args.ledger.read_text(encoding='utf-8'))
    paths = json.loads(args.simd_paths.read_text(encoding='utf-8')) if args.simd_paths else {}
    result = classify_ledger(ledger, load_hsf_pairs(args.hsf_pairs), paths)
    if args.output:
        with args.output.open('w', encoding='utf-8') as stream:
            json.dump(result, stream, separators=(',', ':'), allow_nan=False)
            stream.write('\n')
    else:
        print(json.dumps(result, indent=2, allow_nan=False))


if __name__ == '__main__':
    main()
