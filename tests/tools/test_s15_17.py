"""Host checks for S15-17: libgomp fork setup and guided schedule on KNC.

Run with KNC_GCC_SLOT set to the lane's slot (gcc4: 4) after the lane's build. No card execution.
- the built libgomp.so.1: gomp_team_start prefetches, with intent to write, the lines of the threads
  ahead of the one it sets up (vprefetche1: the 3 lines of struct gomp_thread and 4 of the implicit
  task it writes per thread, so at least 7 in the function); gomp_iter_guided_next and
  gomp_iter_ull_guided_next take their chunk with lock xadd (card, S15-17: the compare-and-swap loop
  cost about 10 us per chunk at 60-240 threads);
- tests/regress/s15_17/sched_host.c against the lane's config/linux/knc/guided.h and fork.h.
"""
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'tools'))
import storage                                          # noqa: E402

SHARED = ROOT.parent / '_shared' if ROOT.parent.name == '.work' else ROOT / '.work/_shared'
TREE, BUILD = (SHARED / name for name in storage.GCC_SLOTS[storage.gcc_slot()])
TC = SHARED / 'toolchain'
CYGWIN = TC / 'cygwin/bin'
LIBGOMP = BUILD / 'k1om-mpss-linux/libgomp/.libs/libgomp.so.1.0.0'
KNC = TREE / 'libgomp/config/linux/knc'


def env():
    return dict(os.environ, PATH=os.pathsep.join([str(CYGWIN), str(TC / 'cross/bin'), os.environ['PATH']]))


def function(disassembly, name):
    """The instructions of NAME in an objdump -d listing."""
    match = re.search(r'^[0-9a-f]+ <%s>:\n(.*?)(?=\n[0-9a-f]+ <|\Z)' % re.escape(name), disassembly, re.S | re.M)
    return match.group(1) if match else ''


class BuiltLibgomp(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        objdump = TC / 'cross/bin/k1om-mpss-linux-objdump'
        cls.dis = subprocess.run([str(objdump), '-d', str(LIBGOMP)], env=env(), text=True,
                                 stdout=subprocess.PIPE, check=True).stdout

    def test_team_start_prefetches_for_writing(self):
        body = function(self.dis, 'gomp_team_start')
        self.assertTrue(body, 'gomp_team_start not found')
        self.assertGreaterEqual(len(re.findall(r'\bvprefetche1\b', body)), 7)

    def test_guided_takes_chunks_with_fetch_and_add(self):
        for name in ('gomp_iter_guided_next', 'gomp_iter_ull_guided_next'):
            body = function(self.dis, name)
            self.assertTrue(body, name + ' not found')
            self.assertTrue(re.search(r'\block xadd\b', body), name + ': no lock xadd')


class SchedHost(unittest.TestCase):
    def test_sched_host(self):
        for header in ('guided.h', 'fork.h'):
            self.assertTrue((KNC / header).is_file(), '%s not in the lane tree (%s)' % (header, KNC))
        with tempfile.TemporaryDirectory(dir=os.environ.get('TMPDIR')) as tmp:
            exe = Path(tmp) / 'sched_host.exe'
            subprocess.run([str(CYGWIN / 'gcc'), '-O2', '-Wall', '-Werror', '-pthread', '-I', str(KNC),
                            str(ROOT / 'tests/regress/s15_17/sched_host.c'), '-o', str(exe)],
                           env=env(), check=True)
            result = subprocess.run([str(exe)], env=env(), text=True, stdout=subprocess.PIPE)
        print(result.stdout)
        self.assertEqual(result.returncode, 0, result.stdout[-2000:])


if __name__ == '__main__':
    unittest.main()
