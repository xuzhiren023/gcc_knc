"""S15-76: bounded host sweeps using fake compilers, never card jobs.

Run with Cygwin Python: process sessions and fork match torture_compile.py.
All generated files stay in .scratch/S15-76; no real corpus is needed.
"""
import os
from pathlib import Path
import signal
import subprocess
import sys
import tempfile
import time
import unittest


ROOT = Path(__file__).resolve().parents[2]
SCRATCH = ROOT / '.scratch/S15-76'


class SweepDeadlines(unittest.TestCase):
    def sweep(self, mode, overall=None):
        self.assertEqual(os.name, 'posix', 'run this test with Cygwin Python')
        SCRATCH.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=SCRATCH) as temporary:
            work = Path(temporary)
            (work / 'tmp').mkdir()
            corpus = work / 'compile'
            corpus.mkdir()
            count = 1 if mode == 'lint' else 256
            for index in range(count):
                (corpus / ('case%03d.c' % index)).write_text('int x;\n')
            compiler = work / 'fake-cc'
            compiler.write_text(
                '#!' + sys.executable + '\n'
                'import os, pathlib, sys, time\n'
                'root = pathlib.Path(__file__).parent\n'
                'source = next(pathlib.Path(a).name for a in sys.argv if a.endswith(".c"))\n'
                'mode = ' + repr(mode) + '\n'
                'if mode == "lint":\n'
                '    pathlib.Path(sys.argv[-1]).write_text(".text\\n")\n'
                '    sys.exit(0)\n'
                'target = "case000.c" if mode == "overall" else "case255.c"\n'
                'if source == target and mode != "exit":\n'
                '    with (root / "pids").open("a") as f:\n'
                '        f.write(str(os.getpid()) + "\\n")\n'
                '    child = os.fork()\n'
                '    if child == 0:\n'
                '        with (root / "pids").open("a") as f:\n'
                '            f.write(str(os.getpid()) + "\\n")\n'
                '        time.sleep(60)\n'
                '        os._exit(0)\n'
                '    if mode == "hang":\n'
                '        time.sleep(60)\n'
                '    if mode == "overall":\n'
                '        time.sleep(60)\n'
                'print("error: deliberate fake compiler rejection", flush=True)\n'
                'sys.exit(1)\n')
            compiler.chmod(0o755)
            if mode == 'lint':
                cross = work / 'cross/bin'
                cross.mkdir(parents=True)
                assembler = cross / 'k1om-mpss-linux-as'
                assembler.write_text('#!' + sys.executable + '\n')
                assembler.chmod(0o755)
                objdump = cross / 'k1om-mpss-linux-objdump'
                objdump.write_text(
                    '#!' + sys.executable + '\n'
                    'import os, pathlib, time\n'
                    f'pathlib.Path({str(work / "pids")!r}).write_text(str(os.getpid()))\n'
                    'time.sleep(60)\n')
                objdump.chmod(0o755)
            launcher = work / 'launch.py'
            trace = 'faulthandler.dump_traceback_later(14)\n' if mode == 'lint' else ''
            toolchain = f'sweep.TC = pathlib.Path({str(work)!r})\n' if mode == 'lint' else ''
            launcher.write_text(
                'import faulthandler, os, pathlib, sys\n'
                f'{trace}'
                f'os.environ["TMPDIR"] = {str(work / "tmp")!r}\n'
                f'sys.path.insert(0, {str(ROOT / "tools")!r})\n'
                'import torture_compile as sweep\n'
                f'sweep.CORPUS = pathlib.Path({str(corpus)!r})\n'
                f'sweep.SHARED = pathlib.Path({str(work)!r})\n'
                f'{toolchain}'
                'sys.exit(sweep.main())\n')
            summary = work / 'summary.txt'
            # The lint case starts three programs before reaching the stall.
            # Allow for Cygwin process startup while still bounding the test.
            timeout = '60' if overall else '6' if mode == 'lint' else '0.5'
            command = [sys.executable, str(launcher), '--cc', str(compiler),
                       '--level', 'O2', '--jobs', '4', '--timeout', timeout, '--retry-timeout',
                       '60' if overall else '0.5', '--output', str(work / 'output'),
                       '--summary', str(summary)]
            if overall:
                command += ['--overall-timeout', str(overall)]
            process = subprocess.Popen(command, stdout=subprocess.PIPE,
                                       stderr=subprocess.STDOUT, text=True,
                                       start_new_session=True)
            try:
                try:
                    output, _ = process.communicate(timeout=20 if mode == 'lint' else 30)
                except subprocess.TimeoutExpired as error:
                    trace = (error.output or b'').decode(errors='replace')
                    self.fail('sweep did not finish within the test watchdog deadline\n' + trace)
                self.assertTrue(summary.exists(), output)
                report = summary.read_text()
                if overall:
                    self.assertIn('Overall timeout reached:', report)
                    self.assertIn('O2\toverall timeout\tcase000.c', report)
                else:
                    self.assertIn('measurements: %d.' % count, report)
                if mode == 'exit':
                    self.assertEqual(process.returncode, 0, output)
                    self.assertIn('O2\t0\t0\t0\t0\t256\t', report)
                else:
                    self.assertEqual(process.returncode, 1, output)
                    self.assertIn('case000.c' if overall or mode == 'lint' else 'case255.c', report)
                    if mode == 'lint':
                        self.assertIn('O2 / infrastructure failure (1)', report)
                        diagnostic = (work / 'output/O2/case000.c.log').read_text()
                        self.assertRegex(diagnostic, r'(?m)^infrastructure failure: .*'
                                         r'k1om-mpss-linux-objdump.*timed out')
                    else:
                        self.assertIn('timeout' if overall else 'O2 / hang (1)', report.lower()
                                      if overall else report)
                pids = self.pids(work)
                if mode == 'lint':
                    self.assertEqual(len(pids), 1, 'expected one stalled objdump PID')
                if mode != 'exit':
                    self.assertTrue(pids, 'stall fixture did not record a PID: ' + output)
                for pid in pids:
                    deadline = time.monotonic() + 2
                    while self.alive(pid) and time.monotonic() < deadline:
                        time.sleep(0.05)
                    self.assertFalse(self.alive(pid), 'unreaped compiler/child pid %d' % pid)
            finally:
                # Test-owned processes only: never leave a broken red sweep behind.
                if process.poll() is None:
                    os.killpg(process.pid, signal.SIGKILL)
                for pid in self.pids(work):
                    if self.alive(pid):
                        os.kill(pid, signal.SIGKILL)
                process.communicate(timeout=5)

    @staticmethod
    def pids(work):
        path = work / 'pids'
        return [int(line) for line in path.read_text().splitlines()] if path.exists() else []

    @staticmethod
    def alive(pid):
        try:
            os.kill(pid, 0)
            return True
        except ProcessLookupError:
            return False

    def test_last_compiler_exits_and_summary_is_written(self):
        self.sweep('exit')

    def test_hung_compiler_and_child_are_reaped(self):
        self.sweep('hang')

    def test_exited_compiler_child_keeps_output_pipe_open(self):
        self.sweep('pipe')

    def test_overall_deadline_writes_summary_and_reaps_children(self):
        self.sweep('overall', overall=8)

    def test_post_compile_objdump_timeout_writes_summary_and_reaps_child(self):
        self.sweep('lint')


if __name__ == '__main__':
    unittest.main()
