#!/usr/bin/env python3
"""S15-83: serial code into a KNC shape. Which loops of ordinary serial programs GCC-KNC's automatic parallelization
takes, why it refuses the others, and what each lever gains on the card with exact results (no -ffast-math, no
-fassociative-math: an arm whose output differs from the serial arm is a bug, listed first by collect).
Programs and build recipes: tools/s15_77.py (never the held-out units). Staging and tables: .work/_shared/S15-83.
  build-wp | build-m5 --arm A [--units U,U] (Cygwin python3) | census | stage | collect CAPTURE...
  S16-64: build-a1, census-a1, count-a1, guards-a1, stage-a1, collect-a1 --output-root ../_shared/S16-64
  Devcorpus: --ledger LEDGER.tsv --output-root STAGE collect CAPTURE...
  Exclusive CPU seconds sum to the plain target CPU time. Inclusive seconds also credit a unique static caller.
"""
import argparse, json, os, re, shlex, shutil, statistics, subprocess, sys  # noqa: E401
from collections import Counter, defaultdict
from pathlib import Path

TOOLS = Path(__file__).resolve().parent
sys.path.insert(0, str(TOOLS))
import s15_77 as S  # noqa: E402
from devcorpus.profile import attribute_devcorpus
W = S.W

OUT = W.SHARED / 'S15-83'
CARD = OUT / 'card'
BASE, THREADS = ['-O3', '-march=knc'], (60, 120, 240)
REFERENCE, CENSUS, PROFILE = 'knc-ser', 'knc-census', 'knc-prof'


def par(n, *more):  # -fopt-info only reports: the build log then names every loop that was parallelized
    return 'knc', BASE + ['-ftree-parallelize-loops=%d' % n, '-fopt-info-loop-optimized'] + list(more)


# knc-ser keeps -g: the timing reference and, unstripped on the host, the address map of the card profile.
# knc-census (host only): 2 threads, lowest per-thread minimum, so its dump shows legality without the cost model.
# -ftree-loop-distribution is already on at -O3, so "forced" builds the same code: no arm.
ARMS = {REFERENCE: ('knc', BASE + ['-g']),
        CENSUS: par(2, '--param=parloops-min-per-thread=2', '-fdump-tree-parloops2-details-blocks-lineno'),
        **{'knc-par%d' % n: par(n) for n in THREADS},
        **{'knc-gra%d' % n: par(n, '-floop-parallelize-all') for n in THREADS}}
programs = S.programs

CLASSES = ('parallel', 'fp_reduction', 'alias', 'call', 'indirect', 'exit', 'outer', 'cost', 'other')
RULES = [  # (class, dump line that names the reason, line that must also be in the block); first match wins
    ('parallel', r'parallelizing (inner|outer) loop|Skipping loop \d+ as inner loop of parallelized', None),
    ('exit', r'loop is !single_dom_exit|FAILED: number of iterations not known', None),
    ('call', r'statement clobbers memory', None),
    ('fp_reduction', r'FAILED: it is not a part of reduction', r'detected reduction'),  # in-order fold kept
    ('fp_reduction', r'reduction used in loop', None),  # the same, when the sum went through memory (a[i] += ...)
    ('indirect', r'evolution of (base|offset) is not affine', r'FAILED: data dependencies exist'),  # a[b[i]]: proxy only
    ('alias', r"\(don't know\)|dependence analysis failed", r'FAILED: (data dependencies exist|cannot analyze)'),
    ('outer', r'FAILED: data dependencies exist', r'loop NOT innermost'),
    ('other', r'FAILED', None),
]
LOC = r'((?:[A-Za-z]:)?[^:\[\]\s]+):(\d+):(\d+)'
TAKEN = re.compile(r'(?m)^' + LOC + r': optimized: parallelizing (?:inner|outer) loop')


def classify(block):
    """One 'Trying loop N as candidate' block of -fdump-tree-parloops-details -> (class, the dump line quoted)."""
    find = lambda p: next((l.strip() for l in block.splitlines() if re.search(p, l)), None)
    for cls, pattern, also in RULES:
        line = find(pattern)
        if line and (also is None or find(also)):
            return cls, re.sub(r'^.*?(missed|optimized): ', '', line)
    return 'cost', ''  # no verdict line: the iteration-count threshold, or a cold loop


def exact(ref, out, program, mask=None):
    """Result lines (timing lines dropped as in S15-77) must be the same bytes as the serial arm's."""
    # The launcher's process record cuts an overlong /proc maps line; its tail arrives as a line of its own: no result.
    noise = re.compile(S.NOT_RESULT.pattern + r'|[0-9a-f]{8} [0-9a-f]{2}:[0-9a-f]{2} \d+\s|^\S*/[\w.+-]+\.so[.\d]*$')
    keep = lambda text: [l for l in text.split('\n') if not (mask and re.search(mask, l))
                         and not (program not in W.PROGRAMS and noise.search(l))]
    a, b = keep(ref), keep(out)
    if len(a) != len(b):
        return dict(ok=False, why='output length differs (%d / %d lines)' % (len(a), len(b)))
    bad = [(x, y) for x, y in zip(a, b) if x != y]
    return dict(ok=not bad, why='%d lines differ, first %r / %r' % ((len(bad),) + bad[0]) if bad else '')


def key(f, l, c=None):
    return (Path(f).name, int(l)) + (() if c is None else (int(c),))


def parse_dump(text, classify_candidate=classify):
    """Loops of one parloops2 details-blocks-lineno dump: natural loops rebuilt from the block list, each given the
    class of the candidate block that talks about its blocks (data-reference bb numbers, SSA names, statement
    locations). The dump's own notes carry only the function's location, so a block cannot be matched by it."""
    loops = []
    for part in re.split(r'(?m)^;; Function ', text)[1:]:
        func = re.search(r'\((\S+), funcdef_no', part).group(1)
        head, _, body = part.partition('\n;;   basic block ')
        bbs, defs, where, cur, mode = {}, {}, defaultdict(set), None, None
        for line in ('basic block ' + body).splitlines():
            m = re.match(r'(?:;;   )?basic block (\d+),', line)
            if m:
                cur, mode = int(m[1]), None
                bbs[cur] = (set(), [])
            elif line.startswith(';;'):
                mode = 'succ' if 'succ:' in line else 'pred' if 'pred:' in line else mode
                m = re.match(r';;\s+(?:succ:\s+)?(\d+) ', line)
                if mode == 'succ' and m:
                    bbs[cur][1].append((int(m[1]), 'DFS_BACK' in line))
            elif cur is not None:
                mode = None
                for t in re.findall(r'\[' + LOC, line):
                    bbs[cur][0].add(key(*t))
                    where[key(*t)].add(cur)
                m = re.match(r'\s+(?:# |\[[^\]]*\] )*([\w.]+) = ', line)
                if m:
                    defs[m[1]] = cur
        preds, bodies = defaultdict(set), defaultdict(set)
        for b, (_, succ) in bbs.items():
            for t, _ in succ:
                preds[t].add(b)
        for b, (_, succ) in bbs.items():
            for t, back in succ:
                if back and t in bbs:  # natural loop of the back edge b -> t
                    todo = [b]
                    bodies[t].add(t)
                    while todo:
                        x = todo.pop()
                        if x not in bodies[t]:
                            bodies[t].add(x)
                            todo += preds[x]
        mine = [dict(func=func, body=body, trip=set().union(*(bbs[b][0] for b in body)), cls=None, why='',
                     exits=sum(t not in body for b in body for t, _ in bbs[b][1]), at=min(bbs[h][0] or {('?', 0, 0)}))
                for h, body in bodies.items() if bbs[h][0]]  # a header without a source line: compiler-made
        for l in mine:
            l['inner'] = not any(o['body'] < l['body'] for o in mine)
        floating = {True: [], False: []}  # blocks that name no statement, by "is innermost"
        for block in re.split(r'(?m)^(?=Trying loop \d+ as candidate)', head)[1:]:
            cls, why = classify_candidate(block)
            seen = {int(b) for b in re.findall(r'#  bb: (\d+)', block)}
            seen.update(map(int, re.findall(r'using as main loop exit: (\d+) ->', block)))
            seen |= {defs[n] for n in re.findall(r'(?:detected reduction|clobbers memory): ([\w.]+) = ', block) if n in defs}
            for t in re.findall(r'(?m)^(?:analyze_innermost: )?' + LOC + ': (?:missed|optimized)', block):
                seen |= where.get(key(*t), set())
            innermost = 'is innermost' in block
            cands = [l for l in mine if l['cls'] is None and l['inner'] == innermost and l['body'] & seen
                     and (innermost or l['exits'] == 1)]
            if cands:  # an inner loop: the smallest; an outer loop is tried before its inner loops: the largest
                (min if innermost else max)(cands, key=lambda l: len(l['body'])).update(cls=cls, why=why)
            else:
                floating[innermost].append((cls, why))
        for l in mine:  # legacy census used the modal verdict when the evidence was ambiguous
            if l['cls'] is None:
                if classify_candidate is not classify:
                    choices = set(floating[l['inner']])
                    if len(choices) == 1 and sum(o['cls'] is None and o['inner'] == l['inner'] for o in mine) == 1:
                        l['cls'], l['why'] = choices.pop()
                    else:
                        l['cls'], l['why'] = 'unresolved', 'candidate block could not be uniquely matched'
                    continue
                left = [x for x in floating[l['inner']] if (x[0] == 'exit') == (l['exits'] != 1)] or floating[l['inner']]
                l['cls'], l['why'] = ('parallel', 'outlined body') if '._loopfn.' in func else \
                    Counter(left).most_common(1)[0][0] if left else \
                    ('exit', 'more than one exit') if l['exits'] != 1 else ('other', 'no parloops line for this loop')
        for l in sorted(mine, key=lambda l: -len(l['body'])):  # inside a parallelized loop: runs in parallel
            if classify_candidate is classify and any(o['cls'] == 'parallel' and l['body'] < o['body'] for o in mine):
                l.update(cls='parallel', why='inside a parallelized loop')
        loops += mine
    return loops


def census_program(program):
    """Legality classes from the census arm's dumps, and per N-thread arm the loops its build log says it took."""
    root = lambda arm: OUT / 'build' / arm / S.W_slug(program)
    took = {arm: {key(*t) for f in root(arm).rglob('*.log') for t in TAKEN.findall(f.read_text(errors='replace'))}
            for arm in ARMS if arm != REFERENCE}
    rows = []
    for dump in sorted(root(CENSUS).rglob('*.parloops2')):
        loops = parse_dump(dump.read_text(errors='replace'))
        for l in loops:  # the "parallelizing" message sits on the loop's exit test; inner loops take their parent's
            l['par'] = l['trip'] & took[CENSUS] if l['cls'] == 'parallel' else set()
        for l in loops:
            par = l['par'] or set().union(*(o['par'] for o in loops if o['func'] == l['func'] and o['body'] > l['body']))
            rows.append(dict(func=l['func'], file=l['at'][0], line=l['at'][1], nbb=len(l['body']), cls=l['cls'],
                             why=l['why'], lines=sorted({t[:2] for t in l['trip']}),
                             taken=[a for a in took if a != CENSUS and par & took[a]]))
    return dict(loops=rows, messages={a: len(t) for a, t in took.items()})


def census():
    table = {p: census_program(p) for p in programs()}
    (OUT / 'census.json').write_text(json.dumps(table) + '\n')
    arms = [a for a in ARMS if a not in (REFERENCE, CENSUS)]
    lines = ['| program | loops | ' + ' | '.join(CLASSES) + ' | ' + ' | '.join('taken ' + a[4:] for a in arms) + ' |',
             '|---' * (2 + len(CLASSES) + len(arms)) + '|']
    for p, t in table.items():
        n = Counter(l['cls'] for l in t['loops'])
        lines.append('| %s | %d | %s | %s |' % (p, len(t['loops']), ' | '.join(str(n[c]) for c in CLASSES),
                                               ' | '.join(str(t['messages'][a]) for a in arms)))
    (OUT / 'census.md').write_text('\n'.join(lines) + '\n')
    print('\n'.join(lines))


def frames_at(binary, addresses, location=key):
    text = subprocess.run([W.posix(W.CYGWIN_BIN / 'addr2line'), '-a', '-f', '-i', '-e', W.posix(binary)],
                          input='\n'.join('%x' % p for p in addresses), capture_output=True, text=True, env=W.env(), check=True)
    for chunk in re.split(r'(?m)^0x', text.stdout)[1:]:
        rows = chunk.splitlines()
        yield int(rows[0], 16), [(fn, location(m[1], m[2])) for fn, loc in zip(rows[1::2], rows[2::2])
                                 if (m := re.match(r'([^?].*):([1-9]\d*)', loc))]


def dispatch_scopes(binary, rows):
    sites = {r['child']: r for r in rows if 'child' in r}
    if not sites:
        return
    asm = subprocess.check_output([W.DONOR_BIN / 'k1om-mpss-linux-objdump', '-d', '--no-show-raw-insn', binary], text=True)
    entries = {int(a, 16): sites[f] for a, f in re.findall(r'(?m)^(\w+) <([^>]+)>:', asm) if f in sites}
    operands = {int(a, 16): entries[int(v, 16)] for a, v in re.findall(r'(?m)^ +([\da-f]+):\s+mov\s+\$0x([\da-f]+),%edi', asm) if int(v, 16) in entries}
    for pc, frames in frames_at(binary, operands):
        operands[pc]['dispatch_frames'] = frames


def attribute(binary, pcs, loops, transfers=None):
    """Charge each PC once per view. A transfer replaces its outer charge."""
    index, share = defaultdict(list), Counter()
    for i, row in enumerate(loops):
        for line in row['lines']:
            index[row['func'], tuple(line)].append(i)
    for pc, frames in frames_at(binary, pcs):
        cands = next((index[k] for k in reversed(frames) if k in index), [])
        best = max(cands, key=lambda i: loops[i]['nbb']) if cands else 'noloop' if frames else 'outside'
        share[best] += pcs[pc]
        if transfers is None:
            continue
        for depth in reversed(range(len(frames))):
            owner = frames[depth][0]
            hits = Counter(i for _, loc in frames[:depth+1] for i in index.get((owner, loc), ()) if 'child' in loops[i])
            if hits:
                parents = set()
                for i in hits:
                    while (i := loops[i].get('parent')) is not None:
                        parents.add(i)
                def rank(i):
                    context = sum((fn, tuple(loc)) in frames for fn, loc in loops[i].get('dispatch_frames', ()))
                    return (i not in parents, hits[i], context, -loops[i]['nbb'])
                highest = max(map(rank, hits))
                matches = tuple(i for i in hits if rank(i) == highest)
                inner = matches[0] if len(matches) == 1 else matches
                if inner != best:
                    transfers[best, inner] += pcs[pc]
                break
    return {k: v / sum(pcs.values()) for k, v in share.items()}


def collect(paths):
    slugs, table = {S.W_slug(p): p for p in programs()}, json.loads((OUT / 'census.json').read_text())
    builds, bugs, out, weight = S.load_builds(), [], [], defaultdict(Counter)
    for path in paths:
        program, cap = slugs[Path(path).stem], S.parse_capture(Path(path).read_bytes().decode('latin-1'))
        loops, sec, bad, plan = table[program]['loops'], defaultdict(dict), set(), CARD / S.W_slug(program) / 'plan'
        ran = {l.split('|')[2] for l in plan.read_text().splitlines() if l.startswith('run|')} if plan.is_file() else set(ARMS)
        pick = lambda r: '\n'.join(r['stdout'] + ([] if program in W.PROGRAMS else r['stderr']))  # the shown launch
        for w in S.workloads(program):
            ref = cap['runs'].get((w['id'], REFERENCE), [])
            for arm in [a for a in ARMS if a in ran and a != CENSUS]:  # every staged arm must show verified output
                runs, arrays = cap['runs'].get((w['id'], arm), []), cap['arrays'].get((w['id'], arm))
                fail = ['launch failed or timed out'] if any(r['exit'] != 0 or r['timeout'] for r in runs) else []
                gap = [] if runs else ['no launch']
                if runs and arm != REFERENCE:
                    a, b = pick(ref[0]) if ref else '', pick(runs[0])
                    if a and not b:
                        gap.append('no output shown')
                    elif a or b:
                        fail.append(exact(a, b, program, w.get('mask'))['why'])
                    fail += ['arrays: ' + v for v in (arrays or {}).get('verdicts', []) if 'identical' not in v]
                    if not arrays and (program.startswith(S.ARRAYS) or not a):
                        gap.append('no array verdict' if a else 'no output and no array verdict')
                fail = [x for x in fail if x]
                if fail or gap:
                    bugs.append('%s %s %s %s: %s' % ('BUG' if fail else 'UNVERIFIED', program, w['id'], arm, '; '.join(fail + gap)))
                    bad.add(arm)
                elif w['timed']:
                    sec[arm][w['id']] = [r['ns'] / 1e9 for r in runs]
            pcs = Counter()
            for r in cap['runs'].get((w['id'], PROFILE), []):
                for n, pc in re.findall(r'(?m)^S83P (\d+) ([0-9a-f]+)$', '\n'.join(r['stderr'])):
                    pcs[int(pc, 16)] += int(n)
            if pcs:
                share = attribute(OUT / builds[program][REFERENCE]['binary'], pcs, loops)
                for i, s in sorted(share.items(), key=lambda x: -x[1]):
                    l = loops[i] if isinstance(i, int) else dict(cls=i, taken=[], file='-', line=0, func='-', why='')
                    cls = 'parallel' if 'knc-par60' in l['taken'] else 'cost' if l['cls'] == 'parallel' else l['cls']
                    weight[program][cls] += s / sum(1 for x in S.workloads(program) if x['timed'])
                    if s >= 0.02:
                        out.append('| %s | %s:%d %s | %.1f%% | %s | %s | %s |' % (
                            w['id'], l['file'], l['line'], l['func'][:40], 100 * s, cls,
                            ' '.join(a[4:] for a in l['taken']) or '-', l['why'][:90]))
        speed = {a: S.ratio(sec[REFERENCE], sec[a]) for a in sec if not {a, REFERENCE} & bad and a != REFERENCE}
        out.append('| %s | share by class | %s |' % (program, ' '.join('%s %.0f%%' % (c, 100 * s) for c, s in weight.get(program, Counter()).most_common())))
        out.append('| %s | speedup over serial | %s |' % (program, ' '.join('%s %.3f' % (a[4:], v) for a, v in speed.items() if v)))
    classes = list(CLASSES) + ['noloop', 'outside']
    mean = {c: statistics.fmean(w[c] for w in weight.values()) for c in classes} if weight else {}
    text = '\n'.join(sorted(bugs) + ['%d output mismatches or unverified arms' % len(bugs), '',
                             '| workload | loop | share | class at 60 | taken by | dump reason |', '|---' * 6 + '|'] + out +
                     ['', 'Run-time share by class, each program counted once (%d profiled): ' % len(weight) +
                      ', '.join('%s %.1f%%' % (c, 100 * mean[c]) for c in classes if mean)])
    (OUT / 'report.md').write_text(text + '\n')
    print(text)


def stage():
    builds, T, took = S.load_builds(), S.recipes(), json.loads((OUT / 'census.json').read_text())
    gcc = lambda donor: W.posix((W.DONOR_BIN if donor else W.KNC_BIN) / 'k1om-mpss-linux-gcc')
    shutil.rmtree(CARD, ignore_errors=True)
    (CARD / 'tools').mkdir(parents=True)
    for src, name, flags in (('s15tool.c', 's15tool', ['-s']), ('loxtest.c', 'loxtest', ['-s']),
                             ('../corpus/profile-sigprof.c', 'prof.so', ['-march=knc', '-fPIC', '-shared', '-lrt'])):
        subprocess.run([gcc(name != 'prof.so'), '-O2', W.posix(W.HERE / src)] + flags +
                       W.LINK + ['-lm', '-o', W.posix(CARD / 'tools' / name)], check=True, env=W.env())
    driver = (TOOLS / 's15_77/driver.sh').read_text()
    old = 'dd if=err.txt bs=1024 count=64 2>/dev/null; echo;'  # samples leave as one "S83P count pc" line per address
    assert driver.count(old) == 1
    W.write_lf(CARD / 'driver.sh', driver.replace('echo "S15J start', 'chmod 700 prof.sh\necho "S15J start').replace(old, "grep -v '^PROFILE_PC' err.txt | dd bs=1024 count=64 2>/dev/null; "
               "echo; grep '^PROFILE_PC' err.txt | cut -d' ' -f2 | sort | uniq -c | sed 's/^ */S83P /';"))
    W.write_lf(CARD / 'tools/prof.sh', '#!/bin/sh\nLD_PRELOAD=$PWD/prof.so exec "$@"\n')
    root = W.ROOT.parent.parent if W.ROOT.parent.name == '.work' else W.ROOT
    rel = lambda p: Path(p).resolve().relative_to(root).as_posix()
    strip = lambda f: subprocess.run([W.posix(W.DONOR_BIN / 'k1om-mpss-linux-strip'), W.posix(f)], check=True, env=W.env())
    gomp = Path(subprocess.check_output([gcc(False), '-print-file-name=libgomp.so.1'], text=True, env=W.env()).strip())
    commands, notes, total = [], [], 0
    for program in programs():
        b, job = builds.get(program, {}), CARD / S.W_slug(program)
        missing = [a for a in ARMS if b.get(a, {}).get('status') != 'built']
        if missing:
            notes.append('%s: not staged, %s' % (program, {a: b.get(a, {}).get('cause', 'not built') for a in missing}))
            continue
        # Not run: an arm that parallelized no loop and has the serial arm's instructions (addresses and symbols aside).
        code = {a: re.sub(r'0x[0-9a-f]+|\b[0-9a-f]{4,}\b|#.*|<[^>]*>', '', T.code(OUT / b[a]['binary']))
                for a in ARMS if a != CENSUS}
        arms = [a for a in code if a == REFERENCE or took[program]['messages'][a] or code[a] != code[REFERENCE]]
        notes.append('%s: arms %s' % (program, ' '.join(arms)))
        job.mkdir()
        for arm in arms:
            strip(shutil.copyfile(OUT / b[arm]['binary'], job / ('bin.' + arm)))
            for f in [OUT / f for f in b[arm]['files']] + [gomp]:  # runtimes: one stripped set (stage limit)
                lib = f.name.startswith('lib') and '.so' in f.name
                target = job / ('knc@' + f.name if lib else f.name)
                if not target.exists():
                    shutil.copyfile(f, target)
                    if lib:
                        strip(target)
        for name in ('s15tool', 'prof.so', 'prof.sh'):
            shutil.copyfile(CARD / 'tools' / name, job / name)
        if program in W.PROGRAMS:
            for w in S.workloads(program):
                for i in w['inputs']:
                    shutil.copyfile(i, job / Path(i).name)
                if w.get('kind') == 'lox':
                    shutil.copyfile(CARD / 'tools/loxtest', job / 'loxtest')
        else:
            T.S.inputs(program, job)
        reps, S.ARMS = S.M5_REPS.get(program, S.REPS), {a: ARMS[a] for a in arms}
        plan, seconds = [], 0
        for line in S.plan(program, b[REFERENCE]['args'], reps):
            f = line.split('|')
            w = next((w for w in S.workloads(program) if f[0] == 'run' and w['id'] == f[1]), None)
            if w and f[2] != REFERENCE:  # a parallel arm more than 3 times slower than serial is cut and reported
                f[4] = str(int(max(60, 3 * w['est'])))
            seconds += w['est'] if w else 0
            plan.append('|'.join(f))
            if w and w['timed'] and f[2:4] == [REFERENCE, '1']:  # one sampled serial launch per timed workload
                plan.append('|'.join(f[:2] + [PROFILE, '1', f[4], f[5], 'prof.sh', './bin.%s %s' % (REFERENCE, f[7])]))
                seconds += w['est']
        W.write_lf(job / 'plan', '\n'.join(plan) + '\n')
        names = sorted(p for p in job.iterdir() if p.name != 'files.txt')
        (job / 'files.txt').write_text(''.join(rel(p) + '\n' for p in names))
        limit = sum(int(l.split('|')[4]) for l in plan if l.startswith('run|')) if len(arms) > 1 else 2 * seconds
        total += seconds
        commands.append('python tools/card_run --benchmark --threads %d --timeout %d --file-list %s %s plan > %s/out/%s.txt 2>&1'
                        '  # est %.0f min, %.1f MiB' % (240 if len(arms) > 1 else 1, limit + 600, rel(job / 'files.txt'),
                                                         rel(CARD / 'driver.sh'), rel(CARD), S.W_slug(program), seconds / 60,
                                                         sum(p.stat().st_size for p in names) / 2 ** 20))
    W.write_lf(CARD / 'lead.sh', '#!/bin/sh\n# S15-83 card jobs (tools/s15_83.py stage), lead only, from the main checkout root; '
               'estimate %.1f h if no parallel arm is slower than serial.\n# Then: python tools/s15_83.py collect %s/out/*.txt\n'
               'mkdir -p %s/out\n' % (total / 3600, rel(CARD), rel(CARD)) + '\n'.join(commands + ['# ' + n for n in notes]) + '\n')
    print('%d jobs, %.1f h estimated; %s' % (len(commands), total / 3600, CARD / 'lead.sh'))


FIXED, COUNT, TRACE = 'knc-par60', 'knc-count', 'knc-guards'
SIZES = ('small', 'large')
PROBE_SOURCES = W.SHARED / 'S16-64/native-probes'


def a1_build_key(unit, size):
    # These recipes fix their size at compile time.
    return unit + '-' + size if unit.startswith(('PB-', 'NPB-')) or unit in ('STREAM', 'zlib', 'bullet') else unit


def refusal(block):
    if success := TAKEN.search(block):  # successful loops may still have missed data-reference diagnostics
        return 'parallel', block[success.start():].splitlines()[0]
    reason = re.search(r'(?m)^.*?(not parallelized: [^\n]+|loop is !single_dom_exit|FAILED:[^\n]+)', block)
    why = reason[1].strip() if reason else 'no explicit verdict in candidate block'
    if 'excess precision' in block:
        return 'x87 rounding requirement', why
    cls, evidence = classify(block)
    labels = {'exit': 'control flow or early exit', 'call': 'unknown call effects',
              'outer': 'unsupported nest shape', 'alias': 'conservative alias',
              'indirect': 'unresolved dependence', 'fp_reduction': 'reduction (inspect type)',
              'cost': 'unresolved silent refusal', 'other': 'unresolved dependence'}
    return labels.get(cls, cls), why if not evidence or evidence in why else why + ' / ' + evidence


def functions_in_dump(path):
    import mmap
    if path.stat().st_size:
        with path.open('rb') as f, mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ) as data:
            for m in re.finditer(rb'(?ms)^;; Function .*?(?=^;; Function |\Z)', data):
                yield m[0].decode(errors='replace')


def census_a1(units):
    for name in dict.fromkeys(a1_build_key(u, s) for u in units for s in SIZES):
        dest = OUT / 'build' / FIXED / name / 'obj'
        rows, sites = [], []
        for dump in sorted(dest.glob('*.parloops2')):
            for text in functions_in_dump(dump):
                sig = re.search(r'^;; Function .*? \((\S+), funcdef_no', text, re.M)
                if not sig or '._loopfn.' in sig[1]:
                    continue
                start = len(rows)
                forest = parse_dump(text, refusal)
                for i, loop in enumerate(forest, start):
                    file, line, _ = loop['at']
                    lines = sorted({loc[:2] for loc in loop['trip']})
                    parents = [(len(o['body']), j) for j, o in enumerate(forest, start) if loop['body'] < o['body']]
                    rows.append(dict(func=sig[1], file=file, line=line, lines=lines, cls=loop['cls'],
                                     why=loop['why'], nbb=len(loop['body']), region=i, parent=min(parents)[1] if parents else None))
                for m in re.finditer(r'\[' + LOC + r'[^\]]*\] #pragma omp parallel [^\n]*?\[child fn: ([^ (]+)', text):
                    f, n, c, child = m.groups()
                    site = dict(func=sig[1], file=Path(f).name, path=f, line=int(n), column=int(c), child=child)
                    sites.append(site)
                    loc = (site['file'], site['line'])
                    bb = int(text[text.rindex(';;   basic block ', 0, m.start()) + 17:].split(',', 1)[0])
                    enclosing = {j for j, o in enumerate(forest, start) if bb in o['body']}
                    candidates = [l for l in rows[start:] if loc in l['lines'] and l['region'] not in enclosing and 'child' not in l]
                    matched = [l for l in candidates if l['why'].startswith(site['path'] + ':' + str(site['line']) + ':')]
                    row = min(matched or candidates, key=lambda l: l['nbb'], default=None)
                    if row is None:
                        row = dict(func=sig[1], lines=[loc], nbb=1, region=len(rows), parent=min(enclosing, key=lambda j: rows[j]['nbb'], default=None))
                        rows.append(row)
                    site.update(region=row['region'], parent=row['parent'])
                    row.update(site, cls='parallel', why=f'parallelizing loop at {f}:{n}')
        expected = len(TAKEN.findall((dest / 'build.log').read_text(errors='replace')))
        if len(sites) != expected:
            raise ValueError(f'{name}: found {len(sites)} outlined sites for {expected} optimization messages')
        dispatch_scopes(OUT / S.load_builds()[name][FIXED]['binary'], rows)
        (dest / 'regions.json').write_text(json.dumps(dict(loops=rows, sites=sites)))
        print(name, len(rows), 'loops,', len(sites), 'accepted', flush=True)


def a1_inputs(unit, size, job, panel):
    small = size == 'small'
    if unit not in W.PROGRAMS:
        return [(unit, panel.recipe_inputs(unit, {}, small, job))]
    if unit != 'clox':
        args = {'nbody': ('1000', '1000000'), 'fannkuch-redux': ('7', '10'),
                'spectral-norm': ('100', '1000'), 'bullet': ('', ''),
                'tramp3d-v4': (W.TRAMP_ARGS.replace('-n 10', '-n 2').replace('32 32 32', '16 16 16'), W.TRAMP_ARGS)}
        return [(unit, shlex.split(args[unit][not small]))]
    changes = {'binary_trees': ('maxDepth = 14', 'maxDepth = 8'), 'fib': ('fib(35) == 9227465', 'fib(25) == 75025'),
               'method_call': ('n = 100000', 'n = 10000'), 'trees': ('i < 100;', 'i < 10;'),
               'equality': ('i < 10000000', 'i < 1000000'), 'zoo': ('sum < 10000000', 'sum < 1000000')}
    for bench in W.LOX_BENCH:
        path = W.LOX / 'test/benchmark' / (bench + '.lox')
        content = path.read_text()
        if small:
            old, new = changes.get(bench, ('i < 500000', 'i < 50000'))
            if old not in content:
                raise ValueError(f'{path}: missing workload bound {old}')
            content = content.replace(old, new)
        W.write_lf(job / path.name, content)
    return [(bench, [bench + '.lox']) for bench in W.LOX_BENCH]


def stage_a1(units):
    import s15_90 as panel
    builds = S.load_builds()
    rel = lambda path: path.relative_to(panel.ROOT).as_posix()
    shared = CARD / 'tools'
    shared.mkdir(parents=True, exist_ok=True)
    (CARD / 'out').mkdir(exist_ok=True)
    cc = W.SHARED / 'gcc-knc-16.2.0-s16base/bin/k1om-mpss-linux-gcc'
    sampler = shared / 'profile.c'
    source = (TOOLS / 'corpus/profile-sigprof.c').read_text()
    old = '{{0, 10000}, {0, 10000}}'
    if source.count(old) != 1:
        raise ValueError('unexpected sampler timer definition')
    sampler.write_text(source.replace(old, '{{0, 1000}, {0, 50}}').replace('interval_us=10000 ', 'interval_us=1000 ')
                       .replace('SIGPROF', 'SIGALRM').replace('ITIMER_PROF', 'ITIMER_REAL'))
    with (shared / 'build.log').open('w') as log:
        for src, name, flags in [(W.HERE / 's15tool.c', 'launch', []),
                                 (sampler, 'profile.so', ['-shared', '-fPIC', '-lrt']),
                                 (PROBE_SOURCES / 'dispatch.c', 'dispatch.so', ['-shared', '-fPIC', '-ldl', '-lpthread'])]:
            binary = shared / name
            panel.C.execute([cc, *BASE, src, *flags, *W.LINK, '-lm', '-o', binary], shared, log)
            panel.C.execute([sys.executable, TOOLS / 'knc_lint', binary], shared, log)
    W.write_lf(CARD / 'driver.sh', (TOOLS / 's15_83/a1.sh').read_text())
    commands, copied = [], set()
    for unit in units:
        for size in SIZES:
            key = a1_build_key(unit, size)
            meta = builds[key]
            folder = CARD / 'bins' / key
            folder.mkdir(parents=True, exist_ok=True)
            copies = {shared / 'libgomp.so.1': cc.parents[1] / 'k1om-mpss-linux/lib64/libgomp.so.1.0.0'}
            sites = json.loads((OUT / 'build' / FIXED / key / 'obj/regions.json').read_bytes())['sites']
            for arm, tag in [(REFERENCE,'one'), (FIXED,'par')] + ([(COUNT,'count'), (TRACE,'guards')] if sites else []):
                copies[folder / ('bin.' + tag)] = OUT / meta[arm]['binary']
                copies.update((shared / Path(lib).name, OUT / lib) for lib in meta[arm]['files'])
            for target in copies.keys() - copied:
                shutil.copyfile(copies[target], target)
                subprocess.run([W.DONOR_BIN / 'k1om-mpss-linux-strip', target], check=True)
            copied.update(copies)
            job = CARD / (unit + '-' + size)
            job.mkdir(exist_ok=True)
            cases = a1_inputs(unit, size, job, panel)
            if unit in W.PROGRAMS:
                oracle = ('stdout', 'drop', r'^-?[0-9]+\.[0-9]+$' if unit == 'clox' else '^$', '', [])
            else:
                oracle = panel.oracle(unit, {})
            source, mode, pattern, check, outputs = oracle
            if unit in ('NPB-CG', 'NPB-MG', 'NPB-EP'):
                pattern = r'^[[:space:]]*(Initialization time|CPU Time|Time in seconds|Mop/s total|Compile date|FFLAGS|FLINKFLAGS)[[:space:]]*[:=]'
            limit = max(90, 4 * S.SECONDS.get(unit, 120))
            settings = dict(source=source, mode=mode, pattern=pattern, check=check, outputs=' '.join(outputs),
                            empty_ok=str(int(unit == 'clox')), limit=str(limit))
            plan = [k + '=' + shlex.quote(v) for k, v in settings.items()]
            plan.extend(shlex.join(['workload', label, *args]) for label, args in cases)
            W.write_lf(job / 'plan', '\n'.join(plan) + '\n')
            files = [p for p in job.iterdir() if p.name != 'files.txt'] + list(copies)
            files.extend(shared / f for f in ('launch', 'profile.so', 'dispatch.so'))
            if sum(p.stat().st_size for p in files) >= 64 * 1024**2:
                raise ValueError(f'{job.name}: files exceed card_run staging limit')
            W.write_lf(job / 'files.txt', ''.join(rel(f) + '\n' for f in files))
            commands.append(f'python tools/card_run --benchmark --threads 60 --timeout {limit * 10 * len(cases) + 180} '
                            f'--file-list {rel(job / "files.txt")} {rel(CARD / "driver.sh")} plan '
                            f'> {rel(CARD / "out" / (job.name + ".txt"))} 2>&1')
    W.write_lf(CARD / 'lead.sh', '\n'.join(commands) + '\n')
    print(f'{len(commands)} individual card jobs in {CARD / "lead.sh"}')


def reachable(seeds, successors, stop):
    seen, pending = set(stop), list(seeds)
    while pending:
        node = pending.pop()
        if node not in seen:
            seen.add(node)
            pending.extend(successors(node))
    return seen - stop


def coverage_loops(notes, payload, wanted, executions):
    """Use the matching gcov to solve arc counts; locate source loops in its notes CFG."""
    gcov = W.SHARED / 'gcc-knc-16.2.0-s16base/bin/k1om-mpss-linux-gcov'
    raw = subprocess.check_output([str(gcov) + '-dump', '-l', notes], text=True)
    if 'FUNCTION ident=' not in raw:
        return
    dat = notes.with_suffix('.gcda')
    dat.write_bytes(payload[dat.name])
    run = subprocess.run([gcov, '-jbtD', notes], text=True, capture_output=True, check=True)
    hits, branches = defaultdict(dict), defaultdict(dict)
    for fn, debug in re.findall(r'function_info: (\S+)\n((?:    block_info[^\n]*\n)+)', run.stderr):
        hits[fn].update((int(b), int(n)) for b, n in re.findall(r'id=(\d+), count=(\d+)', debug))
    for file in json.loads(run.stdout)['files']:
        for fn in file['functions']:
            executions[fn['name']] += fn['execution_count']
        for line in file['lines']:
            for e in line['branches']:
                branches[line.get('function_name')][e['source_block_id'], e['destination_block_id']] = e['count']
    for block in re.split(r'\bFUNCTION ident=', raw)[1:]:
        fn = block.splitlines()[0].split(", `", 1)[1].split("'", 1)[0]
        locs = defaultdict(set)
        for m in re.finditer(r"block (\d+):`([^'\n]+)':([\d, ]+)", block):
            locs[int(m[1])].update((Path(m[2]).name, int(n)) for n in m[3].split(','))
        if not any(wanted & lines for lines in locs.values()):
            continue
        preds, succs = defaultdict(set), defaultdict(set)
        for m in re.finditer(r'block (\d+): ([^\n]+)', block):
            a = int(m[1])
            for b, flags in re.findall(r'(\d+):([0-9a-f]{4})', m[2]):
                b, flags = int(b), int(flags, 16)
                if not flags & 2:  # ignore fake exception/exit edges in the loop forest
                    preds[b].add(a)
                    succs[a].add(b)
        def edge(v, h):
            if (v, h) in branches[fn]:
                return branches[fn][v, h]
            return hits[fn].get(h) if len(preds[h]) == 1 else hits[fn].get(v) if len(succs[v]) == 1 else None
        # Source-level cycles, before parloops and vectorization. Reject irreducible entries.
        active, visited, tails = set(), set(), defaultdict(set)
        def visit(v):
            visited.add(v)
            active.add(v)
            for w in succs[v]:
                if w in active:
                    tails[w].add(v)
                elif w not in visited:
                    visit(w)
            active.remove(v)
        visit(0)
        for h, latches in tails.items():
            body = {h} | reachable(latches, preds.__getitem__, {h})
            exits = [v for v in body if succs[v] - body]
            loc = wanted & (locs[h] | (locs[exits[0]] if len(exits) == 1 else set()))
            if not loc or 0 in body:
                continue
            back = [edge(v, h) for v in latches]
            visits = hits[fn].get(h)
            if visits is None or None in back:
                continue
            calls, backs = visits - sum(back), sum(back)
            # A latch-tested loop executes its body once on initial entry.
            post = not (succs[h] - body) or h in latches
            for file, line in loc:
                yield dict(func=fn, file=file, line=line, calls=calls, trips=backs + calls * post)


def guard_blocks(obj, sites):
    """Find a guard whose alternative path contains the serial copy before the join."""
    locations = {s['child']: (s['file'], s['line']) for s in sites}
    guards = {}
    for asm in obj.glob('guards-*.asm'):
        unit = asm.name[7:-4]
        parts = re.split(r'(?m)^\s*\.type\s+([^,]+),\s*@function', asm.read_text(errors='replace'))
        for fn, body in zip(parts[1::2], parts[2::2]):
            parts_bb = re.split(r'(?m)^# BLOCK (\d+)[^\n]*\n', body)
            blocks = dict(zip(parts_bb[1::2], parts_bb[2::2]))
            def edges(bb, which):
                line = re.search(r'^# ' + which + r': (.*)', blocks.get(bb, ''), re.M)
                return set(re.findall(r'(?:^| )(\d+) \[', line[1])) if line else set()
            for start, code in blocks.items():
                site = next((m for m in re.finditer(r'\$([^,\s]+),\s*%edi', code) if m[1] in locations), None)
                if not site or 'GOMP_parallel' not in code:
                    continue
                guards.setdefault(site[1], (unit, fn, None))
                file, line = locations[site[1]]
                join, seen = start, set()
                while join not in seen and len(edges(join, 'SUCC')) == 1:
                    seen.add(join)
                    join, = edges(join, 'SUCC')
                    if len(edges(join, 'PRED')) != 1:
                        break
                node, seen = start, set()
                while node not in seen and len(edges(node, 'PRED')) == 1:
                    seen.add(node)
                    pred, = edges(node, 'PRED')
                    other = reachable(edges(pred, 'SUCC') - {node}, lambda v: edges(v, 'SUCC'), {join, pred, start})
                    alt = '\n'.join(blocks.get(v, '') for v in other)
                    if other:
                        if 'DFS_BACK' not in alt or f'/{file}:{line}:' not in alt:
                            break
                        guards[site[1]] = (unit, fn, int(pred))
                    node = pred
    return guards


def phase(unit, row):
    """Static phase of the enclosing function; source-line splits for inlined drivers."""
    fn, file, line = row.get('func', ''), row.get('file', ''), row.get('line', 0)
    if re.search('TestCG|TestSymmetry|verify|checkSTREAMresults|print_array', fn, re.I):
        return 'verify'
    if ('ReportResults' in fn or (unit, line) in {('STREAM', 287), ('Q2', 19), ('Q2', 26)}
        or unit == 'Q4' and (file == 'stl_algobase.h' or file == 'q4.cpp' and line in (23, 38))):
        return 'harness'
    if unit.startswith('PB-') and (line < 65 and file.endswith('.c') or 'init_array' in fn):
        return 'setup'
    if ((unit == 'NPB-CG' and fn in ('MAIN__', 'sparse_')) or unit in ('NPB-IS', 'NPB-EP') and line in (115, 506)
        or unit == 'NPB-MG' and fn in ('zran3_', 'MAIN__') or (unit, line) in
        {('spectral-norm', 41), ('STREAM', 268), ('fannkuch-redux', 28)}
        or re.search('Generate|Initialize|initPhysics|createCollisionShape', fn)
        or unit == 'MilkyWay-Nbody' and file in ('popt.c', 'llex.c', 'ldo.c', 'lgc.c', 'lvm.c', 'milkyway_util.c')):
        return 'setup'
    return 'kernel'


def collect_a1(units):
    from s9_18_pgo import parse_gcda
    builds = S.load_builds()
    # Guard and single-entry passing edge in both frozen MG assembly listings.
    hoisted = {'mg._loopfn.14': (13,14), 'mg._loopfn.13': (22,23), 'mg3p._loopfn.12': (10,11),
               'mg3p._loopfn.11': (20,21), 'zran3._loopfn.10': (15,16), 'zran3._loopfn.9': (82,83), 'zero3._loopfn.0': (6,7)}
    result = OUT / 'detail-a1.json'
    saved = json.loads(result.read_bytes())['runs'] if result.exists() else []
    jobs = {(u, s) for u in units for s in SIZES}
    jobs.update((r['unit'], r['size']) for r in saved if 'transfers' not in r)
    all_runs = [r for r in saved if (r['unit'], r['size']) not in jobs]
    for unit, size in sorted(jobs):
        name = a1_build_key(unit, size)
        job = CARD / (unit + '-' + size)
        text = (CARD / 'out' / (job.name + '.txt')).read_text(errors='replace')
        end = 'END' if 'S64 COMPLETE' in text.splitlines() else 'NO SAMPLES'
        if job.name == 'HPCG-small' and end != 'END':
            report = CARD / 'out/diagnosis.HPCG-small.txt'
            if report.is_file() and 'S64 VALIDITY CHECK FAILED reference' in report.read_text().splitlines():
                print('Excluded HPCG-small: the serial reference failed native validation')
                continue
        if end == 'NO SAMPLES' and (job.name not in ('Q6-small', 'nbody-small') or re.findall(r'^S64 .*$', text, re.M)[-1:] != [f'S64 NO SAMPLES {unit}']):
            raise ValueError(f'{job.name}: incomplete capture or output mismatch')
        table = json.loads((OUT / 'build' / FIXED / name / 'obj/regions.json').read_text())
        loops, sites = table['loops'], table['sites']
        if sites and not any('dispatch_frames' in row for row in loops):
            dispatch_scopes(OUT / builds[name][FIXED]['binary'], loops)
        guards = guard_blocks(OUT / 'build' / TRACE / name / 'obj', sites)
        def symbols(arm):
            lines = subprocess.check_output([W.DONOR_BIN / 'k1om-mpss-linux-nm', '-n',
                                             OUT / builds[name][arm]['binary']], text=True)
            return {int(m[1], 16): m[2] for m in re.finditer(r'(?m)^([0-9a-f]+) [tT] (.+)$', lines)}
        outlined = symbols(FIXED)
        replay = symbols(TRACE) if sites else {}
        cases = re.findall(r'(?ms)^S64 BEGIN (\S+)\n(.*?)^S64 ' + end + r' \1$', text)
        expected = [shlex.split(l)[1] for l in (job / 'plan').read_text().splitlines() if l.startswith('workload ')]
        if [k for k, _ in cases] != expected:
            raise ValueError(f'{job.name}: missing or duplicate workload')
        for key, capture in cases:
            if 'S64 EXACT ' + key not in capture.splitlines():
                raise ValueError(f'{key}: missing exact-output gate')
            times = {m[1]: float(m[2]) for m in re.finditer(r'^S64 TIME (\w+) wall_seconds=([\d.]+)', capture, re.M)}
            pcs = Counter()
            for count, pc in re.findall(r'^S83P (\d+) ([0-9a-f]+)$', capture, re.M):
                pcs[int(pc, 16)] += int(count)
            samples = re.findall(r'^PROFILE_ACCOUNT .* samples=(\d+) overflow=0$', capture, re.M)
            insufficient = end == 'NO SAMPLES' or f'S64 NO SAMPLES {key}' in capture.splitlines()
            if bool(pcs) == insufficient or sum(pcs.values()) != sum(map(int, samples)):
                raise ValueError(f'{key}: missing or incomplete serial profile')
            transfers = Counter()
            shares = attribute(OUT / builds[name][REFERENCE]['binary'], pcs, loops, transfers) if pcs else {'insufficient samples': 1.0}
            if abs(sum(shares.values()) - 1) > 1e-10:
                raise ValueError(f'{key}: unmapped samples lost')
            counts, executions, regions = [], Counter(), defaultdict(lambda: defaultdict(Counter))
            if sites:
                obj = OUT / 'build' / COUNT / name / 'obj'
                payload = parse_gcda(capture)
                mg = defaultdict(Counter)
                for child, calls, n in re.findall(r'^S64M (\S+) (\d+) (\d+)$', capture, re.M):
                    mg[child].update(calls=int(calls), trips=int(n))
                for note in (() if mg else obj.glob('*.gcno')):
                    counts.extend(coverage_loops(note, payload, {(s['file'], s['line']) for s in sites}, executions))
                for kind, block in re.findall(r'(?m)^S64 (REGIONS \w+|GUARDS)\n((?:S64R [^\n]+\n)*)', capture):
                    arm = kind.split()[-1]
                    syms = replay if arm == 'GUARDS' else outlined
                    for pc, calls, ns in re.findall(r'S64R (0x[0-9a-f]+) (\d+) (\d+)', block):
                        regions[syms[int(pc, 16)]][arm].update(calls=int(calls), ns=int(ns))
            trips = []
            hits = {(u, f, int(b)): int(n) for u, f, b, n in re.findall(r'^S64B (\S+) (\S+) (\d+) (\d+)$', capture, re.M)}
            active = {k[:2] for k in hits}
            extra = CARD / 'out' / ('gaps.' + job.name + '.txt')
            timing = extra.read_text() if extra.is_file() else ''
            timing = timing.split(f'S64 BEGIN {key}\n', 1)[1].split(f'S64 END {key}\n', 1)[0] if 'S64 COMPLETE' in timing.splitlines() else capture
            dispatch = re.search(r'(?m)^S64 REGIONS dispatch\n((?:S64R [^\n]+\n)*)', timing)
            events = sorted((int(t), int(e), outlined[int(pc, 16)]) for pc, t, e in re.findall(
                r'(?m)^S64R (0x[0-9a-f]+) 1 \d+ (\d+) (\d+)$', dispatch[1] if dispatch else ''))
            gaps, starts, previous = defaultdict(list), defaultdict(list), None
            for start, finish, child in events:
                starts[child].append(start)
                if previous is not None:
                    gaps[child].append(max(0, start - previous))
                previous = max(previous or 0, finish)
            for site in sites:
                detail = regions[site['child']]
                passes = detail['dispatch']['calls'] if end == 'END' else None
                if passes is not None and passes != detail['direct']['calls']:
                    raise ValueError(f'{key}: direct and dispatch invocation counts differ for {site}')
                ns = detail['dispatch']['ns']
                guard = guards.get(site['child'])
                guard_calls = hits.get(guard, 0) if guard and (guard[2] is not None or guard[:2] not in active) and detail['GUARDS']['calls'] == passes else None
                candidates = [r for r in counts if (r['file'], r['line']) == (site['file'], site['line'])]
                local = [r for r in candidates if r['func'] == site['func']]
                candidates = local or [r for r in candidates if r['calls'] == guard_calls or
                                       (unit.startswith('PB-') and r['func'] == 'init_array' and r['calls'] == passes)]
                matched = [r for r in candidates if r['calls'] == guard_calls] or candidates
                count = dict(calls=0, trips=0) if passes == 0 and (executions.get(site['func']) == 0 or guard and guard[:2] not in active) else matched[0] if len(matched) == 1 else {}
                if mg:
                    count = dict(calls=mg[site['child']]['calls'], trips=mg[site['child']]['trips'])
                if passes and count.get('calls', passes) < passes:
                    count = {}
                if guard_calls is not None and guard_calls < passes:
                    guard_calls = None
                guard_passes = passes if guard_calls is not None else None
                if unit == 'NPB-MG' and site['child'] in hoisted and detail['GUARDS']['calls'] == passes:
                    check, taken = hoisted[site['child']]
                    guard_calls, guard_passes = (hits.get(('mg.f90', site['func'], b), 0) for b in (check, taken))
                    if not 0 <= guard_passes <= min(guard_calls, passes):
                        raise ValueError(f'{key}: inconsistent hoisted guard for {site}')
                fallback = guard_calls - guard_passes if guard_calls is not None else None
                ratio = detail['direct']['ns'] / ns if ns else None
                if ratio:
                    cls = 'accepted and accelerated' if ratio > 1/0.97 else 'accepted and slower' if ratio < 1/1.03 else 'accepted, no gain'
                else:
                    cls = 'accepted, guard never passed' if passes == 0 else 'regional timing unavailable'
                gap = gaps[site['child']]
                stamps = starts[site['child']]
                if events and (events[0][0] == 0 or len(stamps) != passes):
                    raise ValueError(f'{key}: timestamp count differs from dispatch count for {site}')
                trips.append(dict(**site, phase=phase(unit, site), median_gap_ns=statistics.median(gap) if gap else None,
                                  median_start_interval_ns=statistics.median(b-a for a, b in zip(stamps, stamps[1:])) if len(stamps)>1 else None,
                                  source_calls=count.get('calls'), iterations=count.get('trips'),
                                  passes=passes, guard_calls=guard_calls, guard_passes=guard_passes, fallback=fallback, speedup=ratio, cls=cls))
            by_child = {s['child']: s['cls'] for s in trips}
            weighted = []
            for i, share in shares.items():
                row = loops[i] if isinstance(i, int) else dict(cls={'noloop': 'not a loop', 'outside': 'unresolved PC'}.get(i, i))
                cls = by_child.get(row.get('child'), row['cls'])
                seconds = times['one'] * share
                weighted.append(dict({k: v for k, v in row.items() if k not in ('lines', 'taken')}, cls=cls,
                                     phase=phase(unit, row) if 'func' in row else None, seconds=seconds))
            all_runs.append(dict(unit=unit, size=size, workload=key, times=times, samples=sum(pcs.values()),
                                 regions=weighted, trips=trips, transfers=[(*pair, n) for pair, n in transfers.items()]))
    summarize_a1(result, all_runs)


def summarize_a1(result, all_runs):
    # Source adjudications are keyed by the frozen build, size and region in regions.json.
    reviews = result.parent / 'source-review-7fabe5e308c.json'
    reviewed = json.loads(reviews.read_bytes()) if reviews.is_file() else {}
    totals, priority = defaultdict(Counter), defaultdict(Counter)
    for run in all_runs:
        key = run['unit'], run['size']
        for site in run['trips']:
            site.setdefault('guard_passes', site['guard_calls'] - site['fallback'] if site['fallback'] is not None else None)
        decisions = reviewed.get('-'.join(key), {})
        for row in run['regions']:
            raw = row.setdefault('dump_class', row['cls'])
            cls = 'unresolved' if raw == 'parallel' and 'child' not in row else raw
            row['cls'], row['phase'] = decisions.get(str(row.get('region')), (cls, row.setdefault('dump_phase', row['phase'])))
            totals[key][row['cls']] += row['seconds']
            priority[key][row['cls']] += row['seconds']
        outer = {r['region']: r['cls'] for r in run['regions'] if 'region' in r}
        outer.update(noloop='not a loop', outside='unresolved PC')
        inner = {r['region']: r['cls'] for r in run['trips']}
        for source, target, samples in run['transfers']:
            seconds = run['times']['one'] * samples / run['samples']
            priority[key][outer[source]] -= seconds
            outcomes = {inner[i] for i in target} if isinstance(target, (list, tuple)) else {inner[target]}
            label = outcomes.pop() if len(outcomes) == 1 else 'accepted, regional outcome unresolved'
            priority[key][label] += seconds
    summaries = {}
    for view, tallies in [('outermost', totals), ('innermost accepted', priority)]:
        sizes_by_unit = defaultdict(list)
        for (unit, _), tally in tallies.items():
            sizes_by_unit[unit].append(tally)
        seconds = sum(t.total() for t in tallies.values())
        summaries[view] = {
            c: dict(program_mean=statistics.fmean(statistics.fmean(t[c] / t.total() for t in sizes) for sizes in sizes_by_unit.values()),
                    seconds_share=sum(t[c] for t in tallies.values()) / seconds)
            for c in sorted({c for t in tallies.values() for c in t})}
    with (result.parent / 'accepted-views.tsv').open('w') as table:
        print('program', 'size', 'view', 'class', 'exclusive_seconds', 'share_pct', sep='\t', file=table)
        for key, outer in sorted(totals.items()):
            for view, tally in [('outermost', outer), ('innermost accepted', priority[key])]:
                if abs(tally.total() - outer.total()) > 1e-8 or min(tally.values()) < -1e-8:
                    raise ValueError(f'{key}: invalid sample transfer')
                for label, seconds in sorted(tally.items()):
                    print(*key, view, label, seconds, 100 * seconds / outer.total(), sep='\t', file=table)
    result.write_text(json.dumps(dict(classes=summaries['outermost'], views=summaries, runs=all_runs)))
    print(f'{len(all_runs)} exact workloads; weighted region seconds and individual runs in detail-a1.json')


def main(argv=None):
    global OUT, CARD
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('command', choices=['build-wp', 'build-m5', 'build-a1', 'count-a1', 'guards-a1', 'census', 'stage', 'collect',
                                       'census-a1', 'stage-a1', 'collect-a1'])
    p.add_argument('captures', nargs='*')
    p.add_argument('--arm', choices=list(ARMS), help='build-m5: the arm (one process per arm)')
    p.add_argument('--units', help='build-m5: comma list (default: every development unit)')
    p.add_argument('--output-root', type=Path)
    p.add_argument('--ledger', type=Path, help='collect devcorpus profiles against S16-148 ledger.tsv')
    a = p.parse_args(argv)
    if a.ledger:
        if a.command != 'collect' or not a.output_root or not a.captures:
            p.error('--ledger requires collect, captures and --output-root')
        from devcorpus.profile_report import collect as collect_devcorpus
        return collect_devcorpus(a.captures, a.output_root, a.ledger)
    OUT = (a.output_root or (W.SHARED / 'S16-64' if a.command.endswith('-a1') else OUT)).resolve()
    CARD = OUT / 'card'
    OUT.mkdir(parents=True, exist_ok=True)
    S.OUT, S.ARMS, S.REFERENCE, S.BASELINE, S.ABSTOL, S.RELTOL = OUT, ARMS, REFERENCE, None, 0, 0  # S15-77's recipes, our arms
    cc = W.compile_commands  # whole programs: keep symbols (S15-63 links with -s); stage strips the card copies
    W.compile_commands = lambda *x: (lambda c, b: (c[:-1] + [[w for w in c[-1] if w != '-s']], b))(*cc(*x))
    if a.command.endswith('-a1'):
        units = a.units.split(',') if a.units else programs()
        if set(units) - set(programs()):
            p.error('only S15-83 development units may be built')
        if a.command in ('build-a1', 'count-a1', 'guards-a1'):
            sys.path.insert(0, str(PROBE_SOURCES))
            from frozen_build import build_a1
            return build_a1(units, {'count-a1': COUNT, 'guards-a1': TRACE}.get(a.command), OUT, SIZES)
        return {'census-a1': census_a1, 'stage-a1': stage_a1, 'collect-a1': collect_a1}[a.command](units)
    {'build-wp': S.build_wp, 'census': census, 'stage': stage, 'collect': lambda: collect(a.captures),
     'build-m5': lambda: S.build_m5(a.arm, a.units.split(',') if a.units else S.M5)}[a.command]()


if __name__ == '__main__':
    if sys.argv[1:2] == ['asm-a1']:
        os.execv(sys.executable, [sys.executable, PROBE_SOURCES / 'guard_assembler.py', *sys.argv[2:]])
    main()
