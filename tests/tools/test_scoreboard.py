"""S15-64 host test: style assignment complete, geometric means correct, held-out rows hidden."""
import json
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'tools'))
import scoreboard
import tempfile

ROOT = Path(__file__).resolve().parents[2]
STYLES = json.loads((ROOT / 'tools/corpus/styles.json').read_text())
ROWS = [dict(program='PB-gemm', vs_gcc511=2.0, vs_o2=1.0), dict(program='STREAM', vs_gcc511=0.5, vs_o2=1.0),
        dict(program='bzip2', vs_gcc511=0.1, vs_o2=1.0), dict(program='zlib', vs_gcc511=1.0, vs_o2=1.0),
        dict(program='Q3', vs_gcc511=3.0), dict(program='Q4', vs_gcc511=4.0),
        dict(program='Q1/Q2', vs_gcc511=2.0), dict(program='Q6', vs_gcc511=2.0)]


class Scoreboard(unittest.TestCase):
    def test_every_corpus_program_has_one_known_style(self):
        import corpus
        self.assertEqual(set(STYLES) - set(corpus.PROGRAMS), {'FFTW'})  # not staged yet
        self.assertTrue(set(corpus.PROGRAMS) <= set(STYLES))
        self.assertTrue(set(STYLES.values()) <= set(scoreboard.STYLES))
        self.assertTrue(all(STYLES[p] == s for p, s in corpus.M5_STYLES.items()))

    def test_unmapped_program_rejected(self):
        with self.assertRaises(ValueError):
            scoreboard.build([dict(program='mystery', vs_gcc511=1.0)], STYLES)

    def test_geometric_means_and_worst(self):
        b = scoreboard.build(ROWS, STYLES)
        self.assertAlmostEqual(b['H']['gmean_gcc'], (0.5 * 4.0) ** (1 / 2))
        self.assertEqual(b['H']['worst'][0], ('STREAM', 0.5))
        self.assertAlmostEqual(b['H']['gmean_o2'], 1.0)
        self.assertAlmostEqual(b['equal_weight_gcc'], (b['H']['gmean_gcc'] * 2.0 * 2.0 * 2.0 * 1.0) ** (1 / 5))  # H, S, C, G, B visible

    def test_equal_weight_when_all_styles_measured(self):
        rows = [dict(program=p, vs_gcc511=v) for p, v in
                (('PB-gemm', 2.0), ('NPB-CG', 2.0), ('Q1/Q2', 2.0), ('Q6', 2.0), ('zlib', 2.0), ('Q3', 2.0), ('MilkyWay-Nbody', 2.0))]
        self.assertAlmostEqual(scoreboard.build(rows, STYLES, True)['equal_weight_gcc'], 2.0)

    def test_held_out_hidden(self):
        b = scoreboard.build(ROWS, STYLES)
        text = scoreboard.render(b)
        for name in ('bzip2', 'Q3', 'PB-adi'):
            self.assertNotIn(name, text)
        self.assertEqual(b['B']['worst'], [('zlib', 1.0)])
        self.assertEqual(b['N']['worst'], [])
        self.assertEqual(b['N']['held_out_hidden'], 1)
        self.assertIn('bzip2', scoreboard.render(scoreboard.build(ROWS, STYLES, True)))

    def test_held_out_set_pinned_to_adr_0016(self):
        import corpus
        pinned = {'Q3', 'Q5', 'FFTW', 'PB-adi', 'PB-durbin', 'bzip2'}
        self.assertEqual(corpus.HELD_OUT, pinned)
        self.assertEqual(scoreboard.HELD_OUT, pinned)
        self.assertEqual(STYLES['FFTW'], 'H')

    def test_styles_follow_amendment_2(self):
        for name in ('PB-gemm', 'PB-atax', 'PB-adi', 'PB-durbin', 'NPB-CG', 'NPB-EP', 'NPB-MG', 'NPB-IS',
                     'WRF', 'MilkyWay-Nbody'):
            self.assertEqual(STYLES[name], 'S', name)
        for name in ('Q4', 'STREAM', 'HPCG', 'FFTW'):
            self.assertEqual(STYLES[name], 'H', name)
        self.assertEqual([STYLES[n] for n in ('Q3', 'Q5', 'Q1/Q2', 'Q6', 'SQLite', 'zlib', 'bzip2')],
                         ['N', 'N', 'C', 'G', 'B', 'B', 'B'])

    def test_styles_used_counted_per_figure(self):
        rows = [dict(program='PB-gemm', vs_gcc511=2.0), dict(program='Q4', vs_gcc511=2.0, vs_o2=1.0)]
        b = scoreboard.build(rows, STYLES)
        self.assertEqual((b['styles_used_gcc'], b['styles_used_o2']), (2, 1))
        self.assertIn('2 styles', scoreboard.render(b))
        self.assertIn('1 styles', scoreboard.render(b))

    def test_reader_raw_results(self):
        def row(program, compiler, flags, run, t, check='pass'):
            return dict(program=program, compiler=compiler, flags=flags, run=run, threads=1,
                        input='x', time_seconds=t, check=check)
        lines = []
        for run, (d, k, k3) in enumerate(((10, 5, 4), (20, 10, 8), (12, 6, 5))):
            lines += [row('zlib', 'gcc-5.1.1', ['-O2'], run, d), row('zlib', 'gcc-knc', ['-O2'], run, k),
                      row('zlib', 'gcc-knc', ['-O3'], run, k3)]
        lines.append(row('zlib', 'gcc-knc', ['-O2'], 9, 999, 'fail'))  # failed runs never count
        text = chr(10).join(json.dumps(r) for r in lines)
        out = scoreboard.read_raw_results(text)
        self.assertEqual(len(out), 1)
        self.assertEqual(out[0]['program'], 'zlib')
        self.assertAlmostEqual(out[0]['vs_gcc511'], 12 / 6)  # median donor 12 / median knc -O2 6
        self.assertAlmostEqual(out[0]['vs_o2'], 6 / 5)       # median knc -O2 6 / median knc -O3 5

    def test_reader_refuses_sealed_file(self):
        with tempfile.TemporaryDirectory() as d:
            sealed = Path(d) / 'm4-sealed' / 'stage'
            sealed.mkdir(parents=True)
            (sealed / 'raw-results.jsonl').write_text('')
            with self.assertRaises(ValueError):
                scoreboard.read_raw_results_file(sealed / 'raw-results.jsonl')


if __name__ == '__main__':
    unittest.main()
