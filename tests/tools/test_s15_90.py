"""ADR-0017: only launches with exact, present output may report speedup."""
import sys
import subprocess
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'tools'))
import s15_90 as T  # noqa: E402

GOOD = b'result = 1.00\n'

class ExactPanel(unittest.TestCase):
    def evaluate(self, candidate, reference=(GOOD,), donor=(GOOD,)):
        runs = {}
        for name, outputs, wall in [('one', reference, 2.0), ('choice', candidate, 1.0), ('donor', donor, 4.0)]:
            runs[name] = [dict(output=b, wall_seconds=wall, cpu_seconds=wall, peak_memory_kib=1024,
                               workers=1, exit=0, timeout=False) for b in outputs]
        row = T.evaluate(runs)['choice']
        return row['output_status'], row['speedup_vs_one'], row['speedup_vs_donor']

    def test_planted_difference_is_rejected(self):
        for output in (b'result = 1.01\n', b'result = 1.0\n', b'result  = 1.00\n', b'result = 1.00\r\n'):
            self.assertEqual(self.evaluate([output]), ('different', None, None), output)

    def test_npb_initialization_time_is_ignored_but_zeta_is_compared(self):
        _, _, pattern, _, _ = T.oracle('NPB-CG', {})

        def filtered(seconds, zeta):
            output = (f' Initialization time = {seconds}\n'
                      f' Zeta is     {zeta}\n'
                      ' Verification    =               SUCCESSFUL\n').encode('ascii')
            return subprocess.check_output([str(T.W.CYGWIN_BIN / 'grep.exe'), '-Ev', pattern],
                                           input=output)

        reference = [filtered('0.10', '8.5971775078648')]
        changed_zeta = [filtered('0.10', '8.5971775078649')]
        changed_time = [filtered('0.20', '8.5971775078648')]
        self.assertEqual(self.evaluate(changed_zeta, reference, reference)[0], 'different')
        self.assertEqual(self.evaluate(changed_time, reference, reference)[0], 'exact')

    def test_npb_split_corpus_environment_is_ignored(self):
        _, _, pattern, _, _ = T.oracle('NPB-EP', {})
        result = (b'\n NAS Parallel Benchmarks (NPB3.4-OMP) - EP Benchmark\n'
                  b'Sums =     1.051299420395176D+07    1.051517131857528D+07\n'
                  b' Verification    =               SUCCESSFUL\n')
        split = (b'CORPUS_\n' + result
                 + b'ENV linked 2b129b676000-2b129b677000 r--p 00002000 00:0c 46606 /lib64/libdl-2.21.so\n'
                 + b'3135466d1684fa7aa81d294eaa547ef/rt.one/libgfortran.so.5\n')

        def filtered(output):
            return [subprocess.check_output([str(T.W.CYGWIN_BIN / 'grep.exe'), '-Ev', pattern],
                                            input=output)]

        reference = filtered(result)
        changed_sum = filtered(split.replace(b'1.051299420395176D+07', b'1.051299420395177D+07'))
        self.assertEqual(self.evaluate(changed_sum, reference, reference)[0], 'different')
        self.assertEqual(self.evaluate(filtered(split), reference, reference)[0], 'exact')

    def test_missing_output_is_unverified(self):
        cases = [([b''], [GOOD]), ([], [GOOD]), ([GOOD], [b'']), ([b''], [b'']), ([GOOD, b''], [GOOD])]
        for candidate, reference in cases:
            self.assertEqual(self.evaluate(candidate, reference), ('unverified', None, None), (candidate, reference))

    def test_speedup_needs_exact_output_on_every_launch(self):
        self.assertEqual(self.evaluate([GOOD]), ('exact', 2.0, 4.0))
        self.assertEqual(self.evaluate([b'result = 1.01\n', GOOD]), ('different', None, None))
        self.assertEqual(self.evaluate([GOOD], donor=[b'']), ('exact', 2.0, None))
def launch(wall, output=b'result\n'):
    return [dict(output=output, wall_seconds=wall, cpu_seconds=wall,
                 peak_memory_kib=1024, workers=1, exit=0, timeout=False)]


class Headline(unittest.TestCase):
    def test_best_exact_mode_faces_faster_donor(self):
        runs = dict(one=launch(4), donor=launch(8), one_o3=launch(2), donor_o3=launch(6),
                    choice=launch(0.5, b'wrong\n'), fixed60=launch(1), hand=launch(0.25))
        self.assertEqual(T.headline(T.evaluate(runs)), dict(
            knc_arm='fixed60', knc_wall_seconds=1, donor_arm='donor_o3', donor_wall_seconds=6,
            speedup=6, matched_o2=2, matched_o3=3))

    def test_missing_or_wrong_donor_o3_leaves_headline_unverified(self):
        for donor_o3 in ([], launch(1, b'wrong\n')):
            runs = dict(one=launch(4), donor=launch(8), one_o3=launch(2),
                        donor_o3=donor_o3, choice=launch(1))
            row = T.headline(T.evaluate(runs))
            self.assertEqual(row['matched_o2'], 2)
            self.assertIsNone(row['matched_o3'])
            self.assertIsNone(row['speedup'])


class CardDriver(unittest.TestCase):
    def test_program_output_does_not_replace_transport_capture(self):
        root = Path(__file__).resolve().parents[2]
        scratch = root / '.scratch'
        scratch.mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(dir=scratch) as folder:
            job = Path(folder)
            (job / 'claude-program').write_bytes((root / 'tools/s15_90/driver.sh').read_bytes())
            T.W.write_lf(job / 'plan', "source=stdout\nmode=drop\npattern='^$'\ncheck=\noutputs=\nretain=1\n"
                         "run one 1 30 one\nrun choice auto 30 one\n")
            T.W.write_lf(job / 'launch', """#!/bin/sh
if [ "$1" = filter ]; then cat "$4"; exit; fi
printf '00000000000000000000000000000000\\000\\377\n' > "$5"
: > "$6"
echo 'wall_seconds=1 cpu_seconds=1 peak_memory_kib=1024 workers=1 exit=0 timeout=0'
""")
            (job / 'launch').chmod(0o700)
            with (job / 'stdout').open('wb') as out, (job / 'stderr').open('wb') as err:
                subprocess.run([str(T.W.CYGWIN_BIN / 'sh.exe'), './claude-program', 'plan'],
                               cwd=job, env=T.T.F.env(), stdout=out, stderr=err, check=True)
            capture = (job / 'stdout').read_text()
            for arm in ('one', 'choice'):
                self.assertRegex(capture, rf'(?m)^S90 arm={arm} .* output_status=exact$')
            expected = b'0' * 32 + b'\x00\xff\n'
            self.assertEqual(list(T.compared_payloads(capture)),
                             [('one', 'result', expected), ('choice', 'result', expected)])
