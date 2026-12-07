"""S16-300: STATUS.md writes are fast (cached disk and usage measures) and atomic."""
import json
import os
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

TOOLS = Path(__file__).resolve().parents[2] / 'tools'
sys.path.insert(0, str(TOOLS))
import status  # noqa: E402
import storage  # noqa: E402

POLICY = {'storage': {'project_soft_gib': 100, 'project_hard_gib': 200, 'min_drive_free_gib': 0,
                      'cache_minutes': 30}}
GIB = storage.GIB


def boom(*args, **kwargs):
    raise AssertionError('the walk must not run')


class DiskCache(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = self.tmp.name
        os.makedirs(storage.state_dir(self.root))
        self.cache = os.path.join(storage.state_dir(self.root), 'storage-cache.json')

    def tearDown(self):
        self.tmp.cleanup()

    def put(self, age_minutes, gib=10):
        with open(self.cache, 'w') as f:
            json.dump({'at': time.time() - age_minutes * 60, 'bytes': gib * GIB}, f)

    def test_fresh_cache_skips_the_walk(self):
        self.put(1)
        with mock.patch.object(storage, 'tree_size', boom):
            level, message = storage.check(self.root, POLICY)
        self.assertEqual(level, 'ok')
        self.assertIn('10.0 GiB', message)

    def test_stale_cache_fast_returns_old_value_and_measures_once(self):
        self.put(90)
        with mock.patch.object(storage, 'tree_size', boom), \
                mock.patch.object(storage.subprocess, 'Popen') as popen:
            popen.return_value.pid = os.getpid()  # a live process holds the lock
            level, message = storage.check(self.root, POLICY, fast=True)
            storage.check(self.root, POLICY, fast=True)
        self.assertEqual(level, 'ok')
        self.assertIn('10.0 GiB', message)
        self.assertIn('(measured ', message)
        self.assertEqual(popen.call_count, 1)

    def test_missing_cache_fast_says_not_measured(self):
        with mock.patch.object(storage, 'tree_size', boom), mock.patch.object(storage.subprocess, 'Popen') as popen:
            popen.return_value.pid = os.getpid()
            level, message = storage.check(self.root, POLICY, fast=True)
        self.assertIn('not measured yet', message)
        self.assertEqual(popen.call_count, 1)

    def test_stale_cache_exact_walks_and_refreshes(self):
        self.put(90)
        with mock.patch.object(storage, 'tree_size', return_value=3 * GIB) as walk:
            level, message = storage.check(self.root, POLICY)
        self.assertEqual(walk.call_count, 1)
        self.assertIn('3.0 GiB', message)
        with open(self.cache) as f:
            self.assertEqual(json.load(f)['bytes'], 3 * GIB)
        self.assertFalse(os.path.exists(self.cache + '.tmp'))

    def test_fast_level_comes_from_cached_bytes(self):
        self.put(1, gib=250)
        with mock.patch.object(storage, 'tree_size', boom):
            self.assertEqual(storage.check(self.root, POLICY, fast=True)[0], 'hard')

    def test_stale_fast_path_keeps_the_hard_and_soft_levels(self):
        for gib, level in ((250, 'hard'), (150, 'soft')):
            self.put(90, gib=gib)
            with mock.patch.object(storage, 'tree_size', boom), mock.patch.object(storage.subprocess, 'Popen') as popen:
                popen.return_value.pid = os.getpid()
                got, message = storage.check(self.root, POLICY, fast=True)
            self.assertEqual(got, level)
            self.assertIn('(measured ', message)
            if os.path.exists(storage._lock_path(self.root)):
                os.remove(storage._lock_path(self.root))


class UsageCache(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        base = Path(self.tmp.name)
        self.root = str(base / 'proj')
        os.makedirs(self.root)
        self.codex = base / 'codex'
        self.claude = base / 'claude'
        folder = self.claude / 'projects' / status.re.sub(r'[^A-Za-z0-9]', '-', os.path.normpath(self.root))
        os.makedirs(folder)
        os.makedirs(self.codex / 'sessions' / '2026')
        self.folder = folder
        for i, n in enumerate((100, 200)):
            lines = [{'message': {'id': 'm%d' % i, 'usage': {'input_tokens': n, 'cache_read_input_tokens': 5}}},
                     {'message': {'id': 'm%d' % i, 'usage': {'input_tokens': n}}},
                     {'message': {'id': 'shared', 'usage': {'input_tokens': 7}}}]
            (folder / ('s%d.jsonl' % i)).write_text('\n'.join(json.dumps(x) for x in lines))
            meta = {'payload': {'cwd': self.root}}
            tok = {'payload': {'info': {'total_token_usage': {'input_tokens': 1000 * (i + 1)}}, 'type': 'token_count'},
                   'type': 'token_count'}
            (self.codex / 'sessions' / '2026' / ('rollout-%d.jsonl' % i)).write_text(
                json.dumps(meta) + '\n' + json.dumps(tok) + '\n')
        self.env = mock.patch.dict(os.environ, {'CODEX_HOME': str(self.codex), 'CLAUDE_CONFIG_DIR': str(self.claude)})
        self.env.start()

    def tearDown(self):
        self.env.stop()
        self.tmp.cleanup()

    def test_cached_totals_equal_uncached_and_only_changed_file_is_reread(self):
        plain = status.hand_usage(self.root)
        self.assertEqual(plain['Claude'], (2, 100 + 5 + 200 + 5 + 7))
        self.assertEqual(plain['GPT'], (2, 3000))
        cache = {}
        self.assertEqual(status.hand_usage(self.root, cache), plain)
        opened = []
        real = open

        def spy(path, *a, **k):
            if str(path).endswith('.jsonl'):
                opened.append(str(path))
            return real(path, *a, **k)
        with mock.patch('builtins.open', spy):
            self.assertEqual(status.hand_usage(self.root, cache), plain)
        self.assertEqual(opened, [])
        target = self.folder / 's0.jsonl'
        target.write_text(json.dumps({'message': {'id': 'new', 'usage': {'input_tokens': 1}}}))
        os.utime(target, (time.time() + 5, time.time() + 5))
        opened.clear()
        with mock.patch('builtins.open', spy):
            again = status.hand_usage(self.root, cache)
        self.assertEqual(opened, [str(target)])
        self.assertEqual(again, status.hand_usage(self.root))

    def test_malformed_line_and_failed_read_match_uncached(self):
        bad = self.folder / 's2.jsonl'
        good = json.dumps({'message': {'id': 'g', 'usage': {'input_tokens': 9}}})
        bad.write_text(good + chr(10) + '{"usage" broken' + chr(10))
        rollout = self.codex / 'sessions' / '2026' / 'rollout-9.jsonl'
        rollout.write_text(json.dumps({'payload': {'cwd': self.root}}) + chr(10) + '{"token_count" broken' + chr(10))
        cache = {}
        plain = status.hand_usage(self.root)
        self.assertEqual(status.hand_usage(self.root, cache), plain)
        self.assertEqual(status.hand_usage(self.root, cache), plain)
        self.assertEqual(plain['Claude'][1], 100 + 5 + 200 + 5 + 7 + 9)  # tokens before the bad line count
        self.assertEqual(plain['Claude'][0], 2)  # the malformed file is not a session
        self.assertNotIn(str(rollout), cache.get('codex', {}))  # a failed read is not cached


class Wiring(unittest.TestCase):
    """The pieces that make STATUS.md fast must be used by render and usage_lines."""

    def board(self, root):
        os.makedirs(storage.state_dir(root), exist_ok=True)
        return mock.Mock(root=root, policy=POLICY, state_dir=lambda: storage.state_dir(root),
                         tickets=lambda: [])

    def test_render_never_walks_with_a_stale_cache(self):
        with tempfile.TemporaryDirectory() as root:
            board = self.board(root)
            with open(storage.cache_path(root), 'w') as f:
                json.dump({'at': time.time() - 7200, 'bytes': GIB}, f)
            with mock.patch.object(storage, 'tree_size', boom),                     mock.patch.object(storage.subprocess, 'Popen') as popen,                     mock.patch.object(status, 'next_step', return_value='next'),                     mock.patch.object(status, 'milestone_rows', return_value=[]),                     mock.patch.object(status, 'usage_lines', return_value=['u']):
                popen.return_value.pid = os.getpid()
                text = status.render(board, None)
            self.assertIn('(measured ', text)
            self.assertEqual(popen.call_count, 1)

    def test_usage_lines_saves_and_reuses_the_cache(self):
        with tempfile.TemporaryDirectory() as base:
            root = os.path.join(base, 'proj')
            os.makedirs(root)
            claude = Path(base) / 'claude'
            folder = claude / 'projects' / status.re.sub(r'[^A-Za-z0-9]', '-', os.path.normpath(root))
            os.makedirs(folder)
            (folder / 'a.jsonl').write_text(json.dumps({'message': {'id': 'x', 'usage': {'input_tokens': 5}}}))
            board = self.board(root)
            opened = []
            real = open

            def spy(path, *a, **k):
                if str(path).endswith('.jsonl'):
                    opened.append(str(path))
                return real(path, *a, **k)
            with mock.patch.dict(os.environ, {'CLAUDE_CONFIG_DIR': str(claude), 'CODEX_HOME': base}):
                first = status.usage_lines(board)
                self.assertTrue(os.path.exists(os.path.join(storage.state_dir(root), 'usage-cache.json')))
                with mock.patch('builtins.open', spy):
                    self.assertEqual(status.usage_lines(board), first)
            self.assertEqual(opened, [])


class AtomicWrite(unittest.TestCase):
    def test_failed_render_keeps_old_status(self):
        with tempfile.TemporaryDirectory() as root:
            board = mock.Mock(root=root)
            path = os.path.join(root, 'STATUS.md')
            Path(path).write_text('old\n')
            with mock.patch.object(status, 'render', side_effect=RuntimeError('killed')):
                with self.assertRaises(RuntimeError):
                    status.write(board, None)
            self.assertEqual(Path(path).read_text(), 'old\n')
            with mock.patch.object(status, 'render', return_value='new\n'):
                status.write(board, None)
            self.assertEqual(Path(path).read_text(), 'new\n')
            self.assertFalse(os.path.exists(path + '.tmp'))

    def test_failed_replace_keeps_old_status_and_leaves_no_tmp(self):
        with tempfile.TemporaryDirectory() as root:
            board = mock.Mock(root=root)
            path = os.path.join(root, 'STATUS.md')
            Path(path).write_text('old' + chr(10))
            with mock.patch.object(status, 'render', return_value='new' + chr(10)),                     mock.patch.object(status.os, 'replace', side_effect=OSError('busy')):
                with self.assertRaises(OSError):
                    status.write(board, None)
            self.assertEqual(Path(path).read_text(), 'old' + chr(10))
            self.assertFalse(os.path.exists(path + '.tmp'))

    def test_json_replace_failure_leaves_no_tmp(self):
        with tempfile.TemporaryDirectory() as root:
            path = os.path.join(root, 'c.json')
            with mock.patch.object(storage.os, 'replace', side_effect=OSError('busy')):
                with self.assertRaises(OSError):
                    storage.write_json_atomic(path, {'a': 1})
            self.assertFalse(os.path.exists(path + '.tmp'))


if __name__ == '__main__':
    unittest.main()
