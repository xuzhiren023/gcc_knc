"""Host checks for S15-20: libgomp on KNC parks the threads a shrinking team no longer needs.

Run with KNC_GCC_SLOT set to the lane's slot (gcc4: 4) after the lane's build. No card execution.
- tests/regress/s15_20/park_host.c against the lane's config/linux/knc/park.h: the bookkeeping of
  parked threads by place over shrink/grow sequences, and the park word between two threads;
- the built libgomp.so.1: a pool thread that leaves the dock goes through gomp_knc_thread_park
  before it reads its next function (gomp_thread_start); gomp_team_start records the surplus
  (gomp_knc_team_park) and asks for a parked thread before it creates one (gomp_knc_team_unpark,
  ahead of the pthread_create call); gomp_free_thread and gomp_pause_host call the parked threads
  back so that they end with the pool (gomp_knc_pool_unpark).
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


def calls(body, name):
    """Offsets in BODY of the calls and tail jumps to NAME."""
    return [m.start() for m in re.finditer(r'\b(?:call|jmp)q?\s+[0-9a-f]+ <%s>' % re.escape(name), body)]


class BuiltLibgomp(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        objdump = TC / 'cross/bin/k1om-mpss-linux-objdump'
        cls.dis = subprocess.run([str(objdump), '-d', str(LIBGOMP)], env=env(), text=True,
                                 stdout=subprocess.PIPE, check=True).stdout

    def body(self, name):
        body = function(self.dis, name)
        self.assertTrue(body, name + ' not found')
        return body

    def test_idle_thread_parks_instead_of_exiting(self):
        self.assertTrue(calls(self.body('gomp_thread_start'), 'gomp_knc_thread_park'),
                        'gomp_thread_start does not call gomp_knc_thread_park')

    def test_team_start_parks_surplus_and_reuses_before_creating(self):
        body = self.body('gomp_team_start')
        self.assertTrue(calls(body, 'gomp_knc_team_park'), 'gomp_team_start does not record the surplus')
        unpark = calls(body, 'gomp_knc_team_unpark')
        create = calls(body, 'pthread_create@plt')
        self.assertTrue(unpark and create, 'no gomp_knc_team_unpark or no pthread_create call')
        self.assertLess(unpark[0], create[0], 'a thread is created before a parked one is asked for')

    def test_pool_teardown_calls_parked_threads_back(self):
        for name in ('gomp_free_thread', 'gomp_pause_host'):
            self.assertTrue(calls(self.body(name), 'gomp_knc_pool_unpark'),
                            name + ' does not call gomp_knc_pool_unpark')


class ParkHost(unittest.TestCase):
    def test_park_host(self):
        self.assertTrue((KNC / 'park.h').is_file(), 'park.h not in the lane tree (%s)' % KNC)
        with tempfile.TemporaryDirectory(dir=os.environ.get('TMPDIR')) as tmp:
            exe = Path(tmp) / 'park_host.exe'
            subprocess.run([str(CYGWIN / 'gcc'), '-O2', '-Wall', '-Werror', '-pthread', '-I', str(KNC),
                            str(ROOT / 'tests/regress/s15_20/park_host.c'), '-o', str(exe)],
                           env=env(), check=True)
            result = subprocess.run([str(exe)], env=env(), text=True, stdout=subprocess.PIPE, timeout=300)
        print(result.stdout)
        self.assertEqual(result.returncode, 0, result.stdout[-2000:])


if __name__ == '__main__':
    unittest.main()
