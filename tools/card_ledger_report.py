#!/usr/bin/env python3
"""Report GCC-KNC card occupancy and queue wait from the shared JSONL ledger.

Only tickets with a started card job enter the outcome counts. Card time is
start through finish (including staging and cleanup), summed once per runner
invocation. Queue wait sums the interval from ledger submission or reservation
to runner start where both timestamps are known. Time waiting in the lead
queue file is not recorded.
"""
import argparse
from collections import Counter, defaultdict
from datetime import datetime
import json
from pathlib import Path
import re


ROOT = Path(__file__).resolve().parents[1]
MAIN = ROOT.parent.parent if ROOT.parent.name == '.work' else ROOT
TICKET = re.compile(r'\bS\d+-\d+\b', re.I)
LEGACY_JOB = re.compile(r'claude-[0-9a-f]{32}')
CATEGORIES = ('successful-measurement', 'failed-infrastructure', 'repeated-diagnosis',
              'calibration', 'acceptance', 'unclassified')


def ticket_outcomes(directory):
    tickets = {}
    for path in directory.glob('*.md'):
        if not TICKET.fullmatch(path.stem):
            continue
        with path.open(encoding='utf8') as source:
            if source.readline().strip() != '---':
                raise ValueError(f'{path}: missing ticket front matter')
            fields = {}
            for line in source:
                if line.strip() == '---':
                    break
                key, _, value = line.partition(':')
                fields[key.strip()] = value.strip()
        state = fields.get('state')
        outcome = {'done': 'approved', 'approved': 'approved', 'rejected': 'rejected'}.get(state, 'open')
        tickets[path.stem.upper()] = (fields['sprint'].upper(), outcome)
    return tickets


def read_jobs(path):
    jobs = {}
    turns = {}
    with path.open(encoding='utf8') as source:
        for number, line in enumerate(source, 1):
            if not line.strip():
                continue
            try:
                row = json.loads(line)
            except ValueError as error:
                raise ValueError(f'{path}:{number}: {error}') from error
            job = row.get('jobId', row.get('job_id', ''))
            if row.get('project', 'gcc-knc' if LEGACY_JOB.fullmatch(job) else None) != 'gcc-knc':
                continue
            event = row.get('event')
            if job.startswith('claude-turn-'):
                if event == 'queued':
                    turns[job] = row
                elif event in ('finish', 'end', 'superseded'):
                    turns.pop(job, None)
                continue
            if not job or row.get('parentJobId'):
                continue
            if event == 'start':
                # Lead queue reservations bracket the runner's own start/finish.
                active = [turn for turn in turns.values() if turn.get('agent') == row.get('agent')]
                if len(active) == 1:
                    jobs[job] = {**active[0], **jobs.get(job, {}), **row}
                    continue
            if event in ('queued', 'start', 'finish', 'end', 'superseded'):
                jobs.setdefault(job, {}).update(row)
    return {job: row for job, row in jobs.items() if row.get('startTime')}


def timestamp(value):
    if not value:
        return None
    date = datetime.fromisoformat(value.replace('Z', '+00:00'))
    return date if date.tzinfo is not None else None


def elapsed(start, end):
    if start is None or end is None or end < start:
        return None
    return (end - start).total_seconds()


def category(row):
    if row.get('result_class') == 'infrastructure' or row.get('outcome') == 'infrastructure-failure':
        return 'failed-infrastructure'
    if row.get('category') in CATEGORIES:
        return row['category']
    purpose = row.get('purpose') or ''
    for pattern, label in ((r'\b(?:diag|diagnosis)\b', 'repeated-diagnosis'),
                           (r'\bcalibrat(?:ion|e)\b', 'calibration'),
                           (r'\bacceptance\b', 'acceptance')):
        if re.search(pattern, purpose, re.I):
            return label
    if row.get('timingValid') is True and row.get('outcome') == 'success':
        return 'successful-measurement'
    return 'unclassified'


def occupancy(records):
    known = sum(seconds is not None for seconds, _, _ in records)
    coverage = f' ({known}/{len(records)} durations known)' if known < len(records) else ''
    return f'jobs={len(records)} card-s={sum(seconds or 0 for seconds, _, _ in records):.3f}{coverage}'


def metrics(records):
    waits = [wait for _, wait, _ in records if wait is not None]
    wait = f'{sum(waits):.3f}' if waits else 'n/a'
    return f'{occupancy(records)} wait-s={wait} ({len(waits)}/{len(records)} known)'


def print_categories(records):
    by_category = defaultdict(list)
    for seconds, _, label in records:
        by_category[label].append(seconds)
    for label in CATEGORIES:
        times = by_category[label]
        if times:
            missing = times.count(None)
            coverage = f' ({len(times) - missing}/{len(times)} durations known)' if missing else ''
            print(f'  {label} jobs={len(times)} card-s={sum(seconds or 0 for seconds in times):.3f}{coverage}')


def report(jobs, tickets, sprint_filter, overrides):
    by_ticket = defaultdict(list)
    sprint_starts = []
    unattributed_starts = []
    for job, row in jobs.items():
        names = TICKET.findall(row.get('ticket') or row.get('ticketId') or row.get('purpose') or '')
        ids = {name.upper() for name in names}
        ticket = ids.pop() if len(ids) == 1 else None
        start = timestamp(row.get('startTime'))
        finish = timestamp(row.get('endTime')) if row.get('event') in ('finish', 'end') else None
        submit = timestamp(row.get('submitTime') or row.get('queuedTime'))
        record = (elapsed(start, finish), elapsed(submit, start), overrides.get(job) or category(row))
        if ticket not in tickets:
            ticket = None
            if start is not None:
                unattributed_starts.append((start, record))
        elif start is not None and tickets[ticket][0] == sprint_filter:
            sprint_starts.append(start)
        by_ticket[ticket].append(record)

    by_sprint = defaultdict(list)
    for ticket in sorted(key for key in by_ticket if key is not None):
        sprint, outcome = tickets[ticket]
        if not sprint_filter or sprint == sprint_filter:
            by_sprint[sprint].append((ticket, outcome, by_ticket[ticket]))
    if sprint_filter:
        by_sprint[sprint_filter]

    all_seconds = approved_seconds = approved_count = 0
    for sprint, entries in sorted(by_sprint.items()):
        records = []
        counts = Counter()
        for ticket, outcome, runs in entries:
            print(f'{ticket} {outcome} {metrics(runs)}')
            print_categories(runs)
            records.extend(runs)
            counts[outcome] += 1
            if outcome == 'approved':
                approved_seconds += sum(seconds or 0 for seconds, _, _ in runs)
        print(f'{sprint} approved={counts["approved"]} rejected={counts["rejected"]} '
              f'open={counts["open"]} {metrics(records)}')
        print_categories(records)
        all_seconds += sum(seconds or 0 for seconds, _, _ in records)
        approved_count += counts['approved']

    ratio = f'{all_seconds / 60 / approved_count:.3f}' if approved_count else 'n/a'
    print(f'Approved tickets={approved_count} approved-card-min={approved_seconds / 60:.3f} '
          f'card-min-per-approved-ticket={ratio}')
    if sprint_filter:
        window = 'n/a (no attributed start times)'
        if sprint_starts:
            first, last = min(sprint_starts), max(sprint_starts)
            window = occupancy([record for start, record in unattributed_starts if first <= start <= last])
        print(f'Unattributed ({sprint_filter} window) {window}')
    if by_ticket[None]:
        print(f'Unattributed (all sprints) {metrics(by_ticket[None])}')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--ledger', type=Path, help='shared JSONL path (default from config/card.local.json)')
    parser.add_argument('--tickets', type=Path, default=MAIN / 'work/tickets')
    parser.add_argument('--sprint', type=str.upper, help='show a single sprint, e.g. S16')
    parser.add_argument('--classify', action='append', default=[], metavar='JOB_ID=CATEGORY',
                        help='apply a documented classification to a job; categories: ' + ', '.join(CATEGORIES))
    args = parser.parse_args()
    try:
        ledger = args.ledger
        if ledger is None:
            config = json.loads((MAIN / 'config/card.local.json').read_text(encoding='utf8'))
            ledger = Path(config['ledger'])
        jobs = read_jobs(ledger)
        overrides = {}
        for entry in args.classify:
            job, _, label = entry.partition('=')
            if job not in jobs or label not in CATEGORIES or job in overrides:
                raise ValueError(f'invalid or duplicate classification: {entry}')
            overrides[job] = label
        if not args.tickets.is_dir():
            raise ValueError(f'{args.tickets}: ticket directory not found')
        report(jobs, ticket_outcomes(args.tickets), args.sprint, overrides)
    except (OSError, ValueError, KeyError) as error:
        parser.exit(1, f'{error}\n')


if __name__ == '__main__':
    main()
