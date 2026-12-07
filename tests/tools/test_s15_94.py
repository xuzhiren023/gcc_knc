"""Host check for S15-94: libgomp's start on KNC reads nothing from the card; the first use does.

Run with KNC_GCC_SLOT set to the lane's slot (gcc4: 4). No build and no card execution.
On the card (S15-94 probe, 2026-11-22) libgomp's constructor cost 26 ms in every program linked with it, 23 ms
of it the per-CPU sysfs topology files of 244 CPUs. The check reads the lane's built libgomp.so.1: the
functions the constructors reach by direct calls must not name a file of the card (the KNC topology file,
/proc/cpuinfo, /proc/meminfo, overcommit_memory, the online CPUs); the OpenMP entry points that need the
topology, the core count or the arena cap must still reach them. omp_display_env is the one place the
constructor may read them: OMP_DISPLAY_ENV prints what they give.
"""
import os
from pathlib import Path
import re
import subprocess
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'tools'))
import storage                                          # noqa: E402

SHARED = ROOT.parent / '_shared' if ROOT.parent.name == '.work' else ROOT / '.work/_shared'
TC = SHARED / 'toolchain'
LIB = SHARED / storage.GCC_SLOTS[storage.gcc_slot()][1] / 'k1om-mpss-linux/libgomp/.libs/libgomp.so.1.0.0'
CARD_FILES = ('/topology/thread_siblings_list', '/proc/cpuinfo', '/proc/meminfo',
              '/proc/sys/vm/overcommit_memory', '/sys/devices/system/cpu/online')
CONSTRUCTORS = ('initialize_env', 'gomp_knc_init_fork_prefetch', 'gomp_knc_init_park')
NEED_CARD = ('GOMP_parallel', 'omp_get_max_threads', 'omp_get_num_procs', 'omp_get_num_places',
             'omp_get_place_num_procs')
FUNC = re.compile(r'^([0-9a-f]+) <([^>]+)>:$')
CALL = re.compile(r'\s(?:callq?|jmpq?|j[a-z]+)\s+[0-9a-f]+ <([^>+]+)(?:\+0x[0-9a-f]+)?>')
REF = re.compile(r'# ([0-9a-f]+)\b')


def tool(name, *args):
    env = dict(os.environ, PATH=os.pathsep.join([str(TC / 'cygwin/bin'), str(TC / 'cross/bin'), os.environ['PATH']]))
    return subprocess.run([str(TC / 'cross/bin' / ('k1om-mpss-linux-' + name))] + list(args) + [str(LIB)],
                          env=env, check=True, text=True, stdout=subprocess.PIPE).stdout


def graph():
    """Callees per function (direct calls, and functions whose address it takes, as for pthread_once),
    referenced addresses per function, and the address of each card file name."""
    calls, refs, start, fn = {}, {}, {}, None
    for line in tool('objdump', '-d', '--no-show-raw-insn').splitlines():
        m = FUNC.match(line)
        if m:
            fn = m.group(2)
            start[int(m.group(1), 16)] = fn
            calls.setdefault(fn, set())
            refs.setdefault(fn, set())
        elif fn:
            calls[fn].update(CALL.findall(line))
            refs[fn].update(int(a, 16) for a in REF.findall(line))
    for fn in calls:
        calls[fn].update(start[a] for a in refs[fn] if a in start)
    names = {}
    for line in tool('strings', '-a', '-t', 'x').splitlines():
        off, _, text = line.strip().partition(' ')
        for f in CARD_FILES:
            if f in text and (f != CARD_FILES[0] or '%lu/topology/thread' in text):
                names.setdefault(f, set()).add(int(off, 16))
    return calls, refs, names


def card_files(calls, refs, names, roots, stop=()):
    seen, todo = set(), [r for r in roots if r in calls]
    while todo:
        fn = todo.pop()
        if fn in seen or fn in stop:
            continue
        seen.add(fn)
        todo.extend(c for c in calls.get(fn, ()) if c in calls or c + '.cold' in calls)
        todo.extend(c + '.cold' for c in calls.get(fn, ()) if c + '.cold' in calls)
    hit = set().union(*(refs[f] for f in seen)) if seen else set()
    return sorted(f for f, addrs in names.items() if addrs & hit)


class StartReadsNoCardFile(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.calls, cls.refs, cls.names = graph()

    def test_names_found(self):
        self.assertEqual(sorted(self.names), sorted(CARD_FILES))
        for fn in CONSTRUCTORS + NEED_CARD + ('omp_display_env',):
            self.assertIn(fn, self.calls)

    def test_constructors_read_no_card_file(self):
        got = card_files(self.calls, self.refs, self.names, CONSTRUCTORS, stop=('omp_display_env',))
        self.assertEqual(got, [], 'libgomp start reads %s' % got)

    def test_first_use_reads_topology_and_memory(self):
        for fn in NEED_CARD:
            got = card_files(self.calls, self.refs, self.names, [fn])
            for f in ('/topology/thread_siblings_list', '/proc/meminfo', '/sys/devices/system/cpu/online'):
                self.assertIn(f, got, fn)


if __name__ == '__main__':
    unittest.main()
