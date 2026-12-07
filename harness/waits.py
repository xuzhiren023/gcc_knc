"""Lead wait ledger and supervisor (owner, 2026-11-30: stop losing track of background work).

Every piece of work the lead waits for is one ledger entry with a deadline. `watch` exits,
which notifies the lead's session, as soon as one of these happens:
  DONE     a wait's condition holds (it repeats until the lead runs `done ID`);
  OVERDUE  a wait is past its deadline (repeated every 30 minutes until `done` or `extend`);
  REQUEST  an active ticket folder .work/<T>/ has LEAD-REQUEST-N.md with no LEAD-ANSWER-*.md written after it,
           or with an answer older than the request.

Conditions are files and Windows process ids, never a search of process command lines:
  file PATH         a regular, non-empty file written after the wait was added
  grep PATH::REGEX  REGEX matches text appended to PATH after the wait was added
  pid WINPID        a Windows process id, which must be alive when added; done when it is gone

  python harness/waits.py add ID MINUTES KIND TARGET NOTE...
  python harness/waits.py done ID | extend ID MINUTES | list | watch
The ledger is .work/_state/lead-waits.json, lead-only. Times shown are local (EST).
"""
import json
import os
import re
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LEDGER = os.environ.get('WAITS_LEDGER') or os.path.join(ROOT, '.work', '_state', 'lead-waits.json')
LOCK = LEDGER + '.lock'
REALERT = 30 * 60
ACTIVE = {'doing', 'changes', 'red-review', 'review', 'ready'}


def hm(t):
    return time.strftime('%H:%M', time.localtime(t))


def winpath(p):
    """Accept /c/... or /cygdrive/c/... as well as Windows paths; return an absolute path."""
    if not p:
        sys.exit('empty path')
    m = re.match(r'^/(?:cygdrive/)?([a-zA-Z])(/.*)?$', p)
    if m:
        p = m.group(1).upper() + ':' + (m.group(2) or '/')
    elif p.startswith('/'):  # another MSYS path such as /tmp: ask the shell's cygpath
        try:
            p = subprocess.run(['cygpath', '-w', p], capture_output=True, text=True, check=True).stdout.strip()
        except (OSError, subprocess.CalledProcessError):
            sys.exit('cannot convert %s; give a Windows or /c/ path' % p)
    return os.path.abspath(p)


class Locked:
    """Serializes every ledger read-modify-write with an atomic directory create."""
    def __enter__(self):
        for _ in range(600):
            try:
                os.mkdir(LOCK)
                return self
            except FileExistsError:
                try:
                    if time.time() - os.path.getmtime(LOCK) > 60:
                        os.rmdir(LOCK)  # a holder died; locks are held for milliseconds
                        continue
                except OSError:
                    pass
                time.sleep(0.05)
        sys.exit('waits: ledger lock busy')

    def __exit__(self, *exc):
        os.rmdir(LOCK)


def load():
    try:
        with open(LEDGER, encoding='utf-8') as f:
            return json.load(f)
    except FileNotFoundError:
        return {}


def save(waits):
    tmp = '%s.%d.tmp' % (LEDGER, os.getpid())
    with open(tmp, 'w', encoding='utf-8') as f:
        json.dump(waits, f, indent=1)
    os.replace(tmp, LEDGER)


def pid_alive(pid):
    out = subprocess.run(['tasklist', '/FI', 'PID eq %d' % pid, '/NH', '/FO', 'CSV'],
                         capture_output=True, text=True)
    if out.returncode:
        return None  # unknown: never counts as gone
    return any(line.split('","')[1:2] == [str(pid)] for line in out.stdout.splitlines())


def met(w):
    kind, target = w['kind'], w['target']
    if kind == 'file':
        return os.path.isfile(target) and os.path.getsize(target) > 0 and os.path.getmtime(target) >= w['start'] - 1
    if kind == 'grep':
        path, rx = target.split('::', 1)
        try:
            with open(path, 'rb') as f:
                size = os.fstat(f.fileno()).st_size
                f.seek(w['offset'] if size >= w['offset'] else 0)
                text = f.read().decode('utf-8', 'replace')
        except OSError:
            return False
        return re.search(rx, text, re.M) is not None
    if kind == 'pid':
        return pid_alive(int(target)) is False
    return False


def pending_requests():
    out = []
    work = os.path.join(ROOT, '.work')
    for d in sorted(os.listdir(work)):
        folder = os.path.join(work, d)
        ticket = os.path.join(ROOT, 'work', 'tickets', d + '.md')
        if not os.path.isdir(folder) or not os.path.isfile(ticket):
            continue
        state = re.search(r'^state:\s*(\S+)', open(ticket, encoding='utf-8', errors='replace').read(), re.M)
        if not state or state.group(1) not in ACTIVE:
            continue
        for name in os.listdir(folder):
            m = re.fullmatch(r'LEAD-REQUEST-(\d+)\.md', name)
            if not m:
                continue
            # Any lead answer written after the request answers it: engineer and lead numbering drift apart.
            asked = os.path.getmtime(os.path.join(folder, name))
            answers = [os.path.join(folder, a) for a in os.listdir(folder) if re.fullmatch(r'LEAD-ANSWER-\d+\.md', a)]
            if not any(os.path.getmtime(a) >= asked for a in answers):
                out.append('REQUEST %s: %s' % (d, name))
    return out


def main(argv):
    if not argv:
        sys.exit(__doc__)
    cmd, args = argv[0], argv[1:]
    if cmd == 'add':
        if len(args) < 5:
            sys.exit('usage: add ID MINUTES KIND TARGET NOTE...')
        wid, minutes, kind, target, note = args[0], args[1], args[2], args[3], ' '.join(args[4:])
        if not re.fullmatch(r'[A-Za-z0-9_-]+', wid):
            sys.exit('bad id %r' % wid)
        if not re.fullmatch(r'\d{1,4}', minutes) or not 1 <= int(minutes) <= 1440:
            sys.exit('MINUTES must be 1..1440')
        note = ' '.join(note.split())
        offset = 0
        if kind == 'file':
            target = winpath(target)
        elif kind == 'grep':
            if '::' not in target:
                sys.exit('grep target is PATH::REGEX')
            path, rx = target.split('::', 1)
            if not path or not rx:
                sys.exit('grep needs a path and a regex')
            re.compile(rx)
            path = winpath(path)
            target = path + '::' + rx
            offset = os.path.getsize(path) if os.path.isfile(path) else 0
        elif kind == 'pid':
            if not target.isdigit() or pid_alive(int(target)) is not True:
                sys.exit('pid %s is not a running Windows process id (use the WINPID, not an MSYS $!)' % target)
        else:
            sys.exit('KIND is file, grep or pid')
        now = int(time.time())
        with Locked():
            waits = load()
            if wid in waits:
                sys.exit('id %s exists' % wid)
            waits[wid] = dict(start=now, due=now + int(minutes) * 60, kind=kind, target=target,
                              offset=offset, note=note, alerted=0)
            save(waits)
        print('added %s: %s, due %s' % (wid, kind, hm(now + int(minutes) * 60)))
    elif cmd == 'done':
        with Locked():
            waits = load()
            if waits.pop(args[0], None) is None:
                sys.exit('no wait %s' % args[0])
            save(waits)
        print('removed', args[0])
    elif cmd == 'extend':
        if len(args) != 2 or not re.fullmatch(r'\d{1,4}', args[1]):
            sys.exit('usage: extend ID MINUTES')
        with Locked():
            waits = load()
            if args[0] not in waits:
                sys.exit('no wait %s' % args[0])
            waits[args[0]]['due'] = int(time.time()) + int(args[1]) * 60
            waits[args[0]]['alerted'] = 0
            save(waits)
        print('extended %s to %s' % (args[0], hm(int(time.time()) + int(args[1]) * 60)))
    elif cmd == 'list':
        now = time.time()
        for wid, w in sorted(load().items(), key=lambda kv: kv[1]['due']):
            late = (now - w['due']) / 60
            print('%-22s %s started %s due %s (%s) %s' % (
                wid, 'DONE   ' if met(w) else ('OVERDUE' if late > 0 else 'waiting'), hm(w['start']),
                hm(w['due']), ('%d min late' % late) if late > 0 else ('%d min left' % -late), w['note']))
    elif cmd == 'watch':
        while True:
            now = int(time.time())
            events, alerted = [], []
            for wid, w in sorted(load().items()):
                if met(w):
                    events.append('DONE %s (%s), %d min' % (wid, w['note'], (now - w['start']) // 60))
                elif now > w['due'] and now - w.get('alerted', 0) >= REALERT:
                    events.append('OVERDUE %s (%s): due %s, now %s' % (wid, w['note'], hm(w['due']), hm(now)))
                    alerted.append(wid)
            events += pending_requests()
            if events:
                print('%s events:' % hm(now))
                print('\n'.join(events), flush=True)
                if alerted:  # recorded only after the events are out
                    with Locked():
                        waits = load()
                        for wid in alerted:
                            if wid in waits:
                                waits[wid]['alerted'] = now
                        save(waits)
                return
            time.sleep(60)
    else:
        sys.exit(__doc__)


if __name__ == '__main__':
    main(sys.argv[1:])
