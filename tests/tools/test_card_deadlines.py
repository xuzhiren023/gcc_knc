"""S15-82: at a deadline card_run checks progress before stopping (fake upload process and fake card; no SSH)."""
from collections import deque
import io
import queue
import runpy
import subprocess
import threading
import time
import unittest
import uuid
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]


class Card:
    """Fake clock and card. The progress fingerprint changes only while moving(now) is true."""

    def __init__(self, moving, done_at=float("inf")):
        self.now, self.moving, self.done_at = 0.0, moving, done_at

    def sleep(self, seconds):
        self.now += seconds

    def rpc(self, script, timeout, *, step="", grace=False):
        if step == "progress":
            return b".\n%d 100" % (int(self.now) if self.moving(self.now) else 0)
        if step == "read-status":
            return b"0" if self.now >= self.done_at else b"running"
        return b""


class Upload:
    """The SSH upload process: it ends at card.done_at; until then each wait takes its whole timeout.
    On a hung link (blocked) its stdin accepts nothing until it is killed."""

    def __init__(self, card, blocked=False):
        self.card, self.returncode, self.sent, self.gate = card, None, [], threading.Event()
        self.stderr = io.BytesIO(b"")
        self.stdin = mock.Mock(write=self.write, close=lambda: None)
        if not blocked:
            self.gate.set()

    def write(self, data):
        self.gate.wait()
        self.sent.append(bytes(data))

    def poll(self):
        if self.returncode is None and self.card.now >= self.card.done_at:
            self.returncode = 0
        return self.returncode

    def wait(self, timeout=None):
        if self.poll() is None and timeout is not None:
            self.card.now = min(self.card.now + timeout, self.card.done_at)
            if self.poll() is None:
                raise subprocess.TimeoutExpired("ssh", timeout)
        return self.returncode

    def communicate(self, input=None, timeout=None):  # Windows Python writes all input before any timeout
        if input:
            self.write(input)
        self.wait(timeout)
        return b"", b""

    def kill(self):
        self.returncode = -9
        self.gate.set()


class Deadlines(unittest.TestCase):
    def setUp(self):
        self.runner = runpy.run_path(str(ROOT / "tools/card_run"))

    def session(self, card=None):
        session = object.__new__(self.runner["SSHSession"])
        session.run_dir = "/tmp/claude/claude-" + uuid.uuid4().hex
        session.boot_id, session.transport_timeout, session.command = "boot", 10, ["fake-ssh", "exec sh"]
        session.grace, session.deadlines = 2.0, []
        if card is not None:
            session.rpc = card.rpc
        return session

    def drive(self, card, call):
        """Run call() on the fake clock; return (its result or error, what card_run printed to stderr)."""
        err = mock.Mock(buffer=io.BytesIO())
        with mock.patch.object(self.runner["time"], "monotonic", lambda: card.now), \
                mock.patch.object(self.runner["time"], "sleep", card.sleep), \
                mock.patch.object(self.runner["subprocess"], "Popen", lambda *args, **kwargs: card.upload), \
                mock.patch("sys.stderr", err), mock.patch("sys.stdout", mock.Mock(buffer=io.BytesIO())):
            try:
                answer = call()
            except (OSError, TimeoutError) as error:
                answer = error
        return answer, "".join(str(c.args[0]) for c in err.write.call_args_list)

    def upload(self, card, blocked=False):
        card.upload = Upload(card, blocked)
        self.addCleanup(card.upload.gate.set)
        session, answer = self.session(card), []
        worker = threading.Thread(daemon=True, target=lambda: answer.append(self.drive(
            card, lambda: session.upload("upload-pack", "./claude-unpack 3", b"abc"))))
        worker.start()
        worker.join(10)
        self.assertFalse(worker.is_alive(), "the upload blocked in a stdin write; no deadline ran")
        return (session,) + answer[0]

    def test_ssh_keeps_the_link_alive(self):
        commands = []
        transport = self.runner["SSHTransport"]({"host": "card", "identity": "id", "knownHosts": "kh"}, 10,
                                                transfer="ssh")
        with mock.patch.dict(self.runner["run"].__globals__,
                             SSHSession=lambda command, *args: commands.append(command) or 1 / 0):
            with self.assertRaises(ZeroDivisionError):
                transport.connect("/tmp/claude/claude-" + "a" * 32, timeout=1)
        self.assertIn("ServerAliveInterval=5", commands[0])
        self.assertIn("ServerAliveCountMax=3", commands[0])

    def test_upload_or_program_that_ends_during_the_probe_is_not_stuck(self):
        card = Card(lambda now: False, done_at=65.0)  # ends inside the probe window after the 60 s limit
        session, answer, err = self.upload(card)
        self.assertIsNone(answer)
        self.assertEqual(card.upload.returncode, 0)
        card = Card(lambda now: False, done_at=35.0)
        session, status, err = self.execute(card)
        self.assertEqual(status, 0)
        self.assertNotIn("stuck", [row["event"] for row in session.deadlines])

    def test_upload_limit_follows_the_payload_size_with_a_floor(self):
        limit = self.runner["upload_limit"]
        self.assertEqual(limit(3), 60.0)
        self.assertEqual(limit(64 << 20), 128.0)  # 64 MiB at half the slowest measured rate (1.16 MiB/s)

    def test_slow_but_progressing_upload_completes_and_reports_its_rate(self):
        card = Card(lambda now: True, done_at=100.0)  # past the 60 s floor, inside twice that
        session, answer, err = self.upload(card)
        self.assertIsNone(answer)
        self.assertEqual(card.upload.returncode, 0)
        self.assertEqual(card.upload.sent, [b"abc"])  # input is sent once
        self.assertIn("extended", [row["event"] for row in session.deadlines])
        done = session.deadlines[-1]
        self.assertEqual((done["step"], done["event"], done["bytes"], done["limit_seconds"]),
                         ("upload-pack", "upload", 3, 60.0))
        self.assertGreater(done["mib_per_second"], 0)
        self.assertIn("upload-pack", err)

    def test_stuck_upload_is_cut_with_reason_stuck(self):
        card = Card(lambda now: False)
        session, error, err = self.upload(card, blocked=True)  # a hung link: stdin takes nothing
        self.assertIsInstance(error, self.runner["TransportError"])
        self.assertIn("SSH upload deadline", str(error))
        self.assertIn("stuck", str(error))
        self.assertEqual(card.upload.returncode, -9)
        self.assertEqual(session.deadlines[-1]["event"], "stuck")
        self.assertLessEqual(card.now, 60.0 + 15.0)
        self.assertIn("stuck", err)

    def test_progressing_upload_that_never_ends_stops_at_the_cap(self):
        card = Card(lambda now: True)
        session, error, err = self.upload(card)
        self.assertIn("cap", str(error))
        self.assertEqual(card.upload.returncode, -9)
        self.assertLessEqual(card.now, 120.0)

    def execute(self, card):
        session = self.session(card)
        session.read_output = lambda *args: b""
        return (session,) + self.drive(card, lambda: session.execute(
            session.run_dir, [], timeout=30, card_timeout=65, cpus=[1], memory_mb=None))

    def test_progressing_program_gets_grace_and_finishes(self):
        card = Card(lambda now: True, done_at=45.0)
        session, status, err = self.execute(card)
        self.assertEqual(status, 0)
        self.assertEqual([row["event"] for row in session.deadlines], ["extended"])
        self.assertEqual(session.deadlines[0]["step"], "program")
        self.assertIn("program", err)

    def test_stuck_program_is_stopped(self):
        card = Card(lambda now: now < 30)  # its CPU time and output stop changing before the limit
        session, error, err = self.execute(card)
        self.assertIsInstance(error, TimeoutError)
        self.assertIn("stuck", str(error))
        self.assertLessEqual(card.now, 30.0 + 15.0)

    def test_cap_holds_for_a_program_that_keeps_progressing(self):
        card = Card(lambda now: True)
        session, error, err = self.execute(card)
        self.assertIsInstance(error, TimeoutError)
        self.assertIn("cap", str(error))
        self.assertLessEqual(card.now, 60.0)
        self.assertEqual(session.deadlines[-1]["event"], "cap")

    def test_finalization_waits_while_cleanup_reports_progress_and_stops_when_stuck(self):
        for beats, expected in ((12, None), (0, "stuck")):
            with self.subTest(beats=beats):
                session = self.session()
                session.broken, session.token, session.ssh_errors = False, b"t" * 32, deque()
                session.lines, session.process = queue.Queue(), mock.Mock()
                session.rpc = self.runner["SSHSession"].rpc.__get__(session)

                def feed(lines=session.lines, beats=beats):  # stop_owned beats while it scans; 0.6 s in all
                    for _ in range(beats):
                        time.sleep(0.05)
                        lines.put(b".\n")
                    if beats:
                        lines.put(b"t" * 32 + b":0\n")

                threading.Thread(target=feed, daemon=True).start()
                with mock.patch("sys.stderr", mock.Mock()):
                    try:
                        session.signal_owned(session.run_dir, "boot", timeout=0.4)
                        error = None
                    except OSError as failure:
                        error = failure
                if expected is None:
                    self.assertIsNone(error)
                    self.assertEqual(session.deadlines[0]["step"], "stop_owned")
                else:
                    self.assertIn(expected, str(error))


if __name__ == "__main__":
    unittest.main()
