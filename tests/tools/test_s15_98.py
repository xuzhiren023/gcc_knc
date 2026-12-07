"""S15-98: the exactness comparison of the temporal-blocking experiment must be able to fail.

Host only (Cygwin gcc; the two rounding classes of KNC code, vector double and x87 tail, are emulated): no card job.
  1. the kernel self-check (stock nest against the tiled arm, every byte of both buffers) passes for the three
     programs, with sizes off the vector width, both parities of the step count and T = 1, 2, 4, 8; overlapping
     buffers take the fallback;
  2. the same self-check rejects one planted byte;
  3. the card's dump comparison rejects one planted byte, a missing dump and an empty one;
  4. the collector lists an arm whose dump differs as BUG and an arm without a dump verdict as UNVERIFIED, first,
     and gives neither a time ratio;
  5. the card driver is LF only.
"""
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
TOOL = ROOT / 'tools/s15_98.py'
DRIVER = ROOT / 'tools/s15_98/driver.sh'


def tool(*args):
    return subprocess.run([sys.executable, str(TOOL), *map(str, args)], capture_output=True, text=True)


def launch(arm, rep, seconds, verdict, out='sum=1.5'):
    lines = ['S98B key=demo arm=%s rep=%d' % (arm, rep), 'S98T wall_ns=%d cpu_ns=1 rss_kb=1 exit=0 timeout=0' % (seconds * 1e9),
             'S98O ' + out, 'S98E prog=demo region_s=%.3f' % (seconds / 2)]
    return '\n'.join(lines + (['S98V ' + verdict] if verdict else []) + ['S98X']) + '\n'


class Oracle(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        built = tool('host')
        assert built.returncode == 0, 'host build failed: ' + built.stdout[-800:] + built.stderr[-800:]

    def test_tiles_equal_the_stock_nest_and_overlap_takes_the_fallback(self):
        done = tool('selfcheck')
        self.assertEqual(done.returncode, 0, done.stdout[-1500:] + done.stderr[-500:])
        rows = [dict(f.split('=', 1) for f in line.split()[1:]) for line in done.stdout.splitlines() if line.startswith('CHECK ')]
        self.assertEqual({r['prog'] for r in rows}, {'grid2', 'jacobi', 'heat'})
        self.assertEqual({r['differ'] for r in rows}, {'0'})
        for prog in ('grid2', 'jacobi', 'heat'):
            mine = [r for r in rows if r['prog'] == prog]
            self.assertEqual({r['mask'] for r in mine}, {'0', '4'}, 'both epilogue rules (masked tail; x87 tail under 4)')
            self.assertTrue([r for r in mine if (int(r['n']) - 2) % 8 in (1, 2, 3)], 'no size with a scalar tail')
            self.assertTrue(all(int(r['fast']) > 0 and int(r['fallback']) > 0 for r in mine), prog)
            self.assertTrue(all({'1', '2', '4', '8'} <= set(r['T'].split(',')) for r in mine), prog)
        steps = {int(s) for r in rows if r['prog'] == 'grid2' for s in r['steps'].split(',')}
        self.assertTrue({s % 2 for s in steps} == {0, 1} and {0, 1} <= steps, steps)

    def test_selfcheck_rejects_a_planted_byte(self):
        done = tool('selfcheck', '--plant')
        self.assertNotEqual(done.returncode, 0)
        rows = [line for line in done.stdout.splitlines() if line.startswith('CHECK ')]
        self.assertTrue(rows and not [r for r in rows if ' differ=0 ' in r], done.stdout[-500:])

    def test_dump_comparison_rejects_a_planted_byte_a_missing_and_an_empty_dump(self):
        with tempfile.TemporaryDirectory() as tmp:
            a, b, empty = Path(tmp, 'a.bin'), Path(tmp, 'b.bin'), Path(tmp, 'empty.bin')
            data = bytes(range(256)) * 64
            a.write_bytes(data)
            b.write_bytes(data)
            empty.write_bytes(b'')
            same = tool('cmp', a, b)
            self.assertEqual((same.returncode, same.stdout.strip()), (0, 'S98V same bytes=%d' % len(data)), same.stderr)
            b.write_bytes(data[:9000] + bytes([data[9000] ^ 1]) + data[9001:])
            for other, word in ((b, 'differ at=9000'), (Path(tmp, 'missing.bin'), 'missing'), (empty, 'missing')):
                diff = tool('cmp', a, other)
                self.assertNotEqual(diff.returncode, 0, other)
                self.assertEqual(diff.stdout.strip(), 'S98V ' + word)

    def test_collect_gives_no_ratio_to_a_differing_or_unverified_arm(self):
        text = launch('ser', 0, 9, 'same bytes=64')
        for arm, seconds, verdict in (('t1w1', 2, 'same bytes=64'), ('t2w1', 1, 'same bytes=64'), ('t4w1', 0.5, 'differ at=8'),
                                      ('t8w1', 0.5, None)):
            text += launch(arm, 0, seconds, verdict) + launch(arm, 1, seconds, None)
        text += launch('t1w2', 0, 2, 'same bytes=64') + launch('t2w2', 0, 1, 'same bytes=64', out='sum=1.25')
        with tempfile.TemporaryDirectory() as tmp:
            Path(tmp, 'demo.txt').write_text(text)
            out = tool('collect', Path(tmp, 'demo.txt')).stdout
        lines = out.splitlines()
        table = next(i for i, line in enumerate(lines) if line.startswith('|'))
        problems = '\n'.join(lines[:table])
        self.assertRegex(problems, r'(?m)^BUG demo t4w1: .*dump differs')
        self.assertRegex(problems, r'(?m)^BUG demo t2w2: .*output differs')
        self.assertRegex(problems, r'(?m)^UNVERIFIED demo t8w1: ')
        self.assertRegex(out, r'(?m)^\| demo \| t2w1 \| 1\.0000 \| 2\.00 \|')
        for arm, word in (('t4w1', 'BUG'), ('t2w2', 'BUG'), ('t8w1', 'UNVERIFIED')):
            self.assertRegex(out, r'(?m)^\| demo \| %s \| %s \| - \|' % (arm, word))

    def test_card_driver_is_lf_only(self):
        self.assertNotIn(b'\r', DRIVER.read_bytes())


if __name__ == '__main__':
    unittest.main()
