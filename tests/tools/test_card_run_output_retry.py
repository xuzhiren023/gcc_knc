"""S16-236: exercise the SSH output loop with a fake child and clock."""
import io
from pathlib import Path
import re
import runpy
import subprocess
import tempfile
import unittest
from unittest import mock

import test_card_run as fixtures


class OutputRetry(unittest.TestCase):
    def run_with_stalls(self, stall, timeout=30.0):
        runner = runpy.run_path(str(fixtures.ROOT / "tools/card_run"))
        session = object.__new__(runner["SSHSession"])
        card = fixtures.FakeTransport()
        card.deadlines = session.deadlines = []
        session.boot_id = card.boot
        session.command = ["fake-ssh", "control"]
        session.transport_timeout = 1.0
        session.rpc = mock.Mock(side_effect=[b"", b"0"])

        def execute(run_dir, *args, **kwargs):
            session.run_dir = run_dir
            return session.execute(run_dir, *args, **kwargs)

        card.execute = execute
        expected = {"stdout": bytes(range(256)) * 256 + bytes(reversed(range(256))) * 256,
                    "stderr": b""}
        reads = []

        def advance(seconds):
            card.now += seconds

        def ssh_child(command, **kwargs):
            name, block, count = re.search(r"dd if=(\w+) bs=65536 skip=(\d+) count=(\d+)",
                                           command[-1]).groups()
            offset = int(block) * 65536
            read = name, offset
            should_stall = stall(read, reads.count(read))
            reads.append(read)
            data = expected[name][offset:offset + int(count) * 65536]
            child = mock.Mock(returncode=0)

            def communicate(timeout=None):
                if should_stall and timeout is not None:
                    advance(timeout)
                    raise subprocess.TimeoutExpired(command, timeout, output=data[:4])
                if should_stall:
                    child.kill.assert_called_once()
                    return data[:4], b""
                return data, b""

            child.communicate.side_effect = communicate
            return child

        stdout = mock.Mock(buffer=io.BytesIO())
        stderr = io.TextIOWrapper(io.BytesIO(), encoding="utf8", write_through=True)
        scratch = fixtures.ROOT / ".scratch"
        scratch.mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(dir=scratch) as tmp:
            directory = Path(tmp)
            program = directory / "program.mic"
            program.write_bytes(b"fake executable")
            ledger = directory / "jobs.jsonl"
            ledger.write_text("", encoding="utf8")
            with mock.patch.dict(runner["run"].__globals__, RECEIPT_DIR=directory / "receipts"), \
                    mock.patch.dict("os.environ", {"USERNAME": "fixture", "PM_ROLE": "test"}), \
                    mock.patch.object(runner["sys"], "stdout", stdout), \
                    mock.patch.object(runner["sys"], "stderr", stderr), \
                    mock.patch.object(runner["time"], "monotonic", card.monotonic), \
                    mock.patch.object(runner["time"], "sleep", advance), \
                    mock.patch.object(runner["subprocess"], "Popen", side_effect=ssh_child):
                result = runner["run"](
                    program, [], lock_path=directory / "card.lock", external_locks=[],
                    baseline_names={"sshd"}, timeout=timeout, transport_timeout=1.0,
                    receipt_path=directory / "result.json", transport=card,
                    ledger_path=ledger, monotonic=card.monotonic)
        return result, reads, stdout.buffer.getvalue(), stderr.buffer.getvalue(), expected["stdout"]

    def test_stalled_stdout_retries_same_offset_without_losing_bytes(self):
        target = ("stdout", 65536)
        result, reads, stdout, stderr, expected = self.run_with_stalls(
            lambda read, prior: read == target and prior == 0)
        self.assertEqual((result["result_class"], result["exit_code"]), ("program", 0), result)
        self.assertEqual(stdout, expected)
        self.assertEqual([read for read in reads if read[0] == "stdout"],
                         [("stdout", 0), target, target, ("stdout", 131072)])
        self.assertEqual([(event["step"], event["event"]) for event in result["deadlines"]],
                         [("read-stdout", "retry")])
        self.assertRegex(stderr, rb"read-stdout[^\n]*retry")

    def test_persistently_stalled_stderr_exhausts_retries(self):
        result, reads, _, stderr, _ = self.run_with_stalls(
            lambda read, prior: read[0] == "stderr", timeout=3.75)
        self.assertEqual((result["result_class"], result["exit_code"]), ("infrastructure", 126), result)
        self.assertIn("read-stderr: SSH download deadline", result["detail"])
        self.assertEqual(reads, [("stdout", 0)] + [("stderr", 0)] * 3)
        self.assertAlmostEqual(result["card_minutes"] * 60, 3.75)
        self.assertEqual([(event["step"], event["event"]) for event in result["deadlines"]],
                         [("read-stderr", "retry")] * 2)
        self.assertEqual(len(re.findall(rb"read-stderr[^\n]*retry", stderr)), 2)
