"""S16-63: host admission, accounting and transport for packed serial memory jobs."""
import io
import json
import shlex
import subprocess
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_card_run as base  # noqa: E402


JOBS = [f"job{i}|memory|driver plan{i}|" for i in range(3)]


class MemoryTransport(base.FakeTransport):
    free_mib = 7168  # The 5632 MiB footprint budget plus the exclusive margin.

    def snapshot(self, *, timeout, include_cpuinfo=True):
        snap = super().snapshot(timeout=timeout, include_cpuinfo=include_cpuinfo)
        snap["meminfo"] = f"MemFree: {self.free_mib * 1024} kB\n"
        return snap

    def stage(self, run_dir, program, *, timeout, files=(), packed=False):
        super().stage(run_dir, program, timeout=timeout)

    def execute(self, run_dir, argv, *, timeout, card_timeout=None, cpus=None, memory_mb=None):
        self.argv, self.memory_mb = list(argv), memory_mb
        self.memory_pack_at_execute = getattr(self, "memory_pack", None)
        super().execute(run_dir, argv, timeout=timeout, card_timeout=card_timeout, cpus=cpus)
        memory = argv[0] == "--memory-mib"
        for i, cpu in enumerate(argv[3:] if memory else argv[1:]):
            peak = f" peak={62000 + i}" if memory else ""
            sys.stdout.buffer.write(f"PACK begin job{i} cpu={cpu} start=100\n"
                                    f"PACK end job{i} status=0 end=130{peak}\n".encode())
        return 0


class MemoryPack(unittest.TestCase):
    setUp = base.CardRun.setUp
    run_card = base.CardRun.run_card
    ledger_rows = base.CardRun.ledger_rows

    def pack(self, lines=JOBS, slots=3, free_mib=MemoryTransport.free_mib, cap=None):
        self.transport = MemoryTransport()
        self.transport.free_mib = free_mib
        self.program = self.directory / "jobs"
        self.program.write_bytes(("\n".join(lines) + "\n").encode())
        return self.run_card(benchmark=True, pack=slots, pack_memory_mib=cap)

    def test_memory_pack_refuses_more_than_twenty_slots(self):
        result = self.pack(slots=21)
        self.assertEqual(result["result_class"], "refused")
        self.assertIn("at most 20 slots", result["detail"])
        self.assertEqual(self.transport.events, [])

    def test_memory_pack_admits_twenty_slots(self):
        jobs = [f"job{i}|memory|driver plan{i}|" for i in range(20)]
        result = self.pack(jobs, slots=20)
        self.assertEqual((result["result_class"], result["exit_code"]), ("program", 0))
        self.assertEqual(len(result["packed"]), 20)
        self.assertEqual(self.transport.argv[:3], ["--memory-mib", "281", "jobs"])
        self.assertEqual(self.ledger_rows()[0]["memoryLimitMiB"], 20 * 281)

    def test_manifest_refuses_mixed_classes(self):
        result = self.pack(JOBS[:2] + ["job2|compute|driver plan2|"])
        self.assertEqual(result["result_class"], "refused")
        self.assertIn("one class", result["detail"])
        self.assertEqual(self.transport.events, [])

    def test_default_cap_reaches_each_slot_and_is_reserved_at_admission(self):
        result = self.pack()
        self.assertEqual((result["result_class"], result["exit_code"]), ("program", 0))
        self.assertEqual(self.transport.argv, ["--memory-mib", "1877", "jobs", "1", "80", "160"])
        self.assertIsNone(self.transport.memory_mb)  # The parent shell gets no aggregate RLIMIT_AS.
        self.assertEqual(self.ledger_rows()[0]["memoryLimitMiB"], 3 * 1877)

    def test_one_slot_default_cap_stays_at_4096_mib(self):
        result = self.pack(JOBS[:1], slots=1)
        self.assertEqual((result["result_class"], result["exit_code"]), ("program", 0))
        self.assertEqual(self.transport.argv, ["--memory-mib", "4096", "jobs", "1"])

    def test_explicit_cap_reaches_each_slot_and_is_reserved_at_admission(self):
        result = self.pack(cap=1024, free_mib=4608)
        self.assertEqual((result["result_class"], result["exit_code"]), ("program", 0))
        self.assertEqual(self.transport.argv, ["--memory-mib", "1024", "jobs", "1", "80", "160"])
        self.assertEqual(self.ledger_rows()[0]["memoryLimitMiB"], 3 * 1024)
        self.assertTrue(all(child["memory_limit_mib"] == 1024 for child in result["packed"]))

    def test_explicit_caps_over_5632_mib_are_refused_before_connecting(self):
        result = self.pack(cap=1878, free_mib=13824)
        self.assertEqual(result["result_class"], "refused")
        self.assertIn("5632 MiB", result["detail"])
        self.assertEqual(self.transport.events, [])

    def test_execution_session_gets_memory_pack_flag_for_its_manifest_class(self):
        for pack_class, expected in (("memory", True), ("compute", False)):
            with self.subTest(pack_class=pack_class):
                self.ledger.write_text("", encoding="utf8")
                line = JOBS[0].replace("|memory|", f"|{pack_class}|")
                result = self.pack([line], slots=1)
                self.assertEqual((result["result_class"], result["exit_code"]), ("program", 0))
                self.assertIs(self.transport.memory_pack_at_execute, expected)

    def test_memory_pack_exceeding_the_exclusive_budget_is_refused(self):
        result = self.pack(free_mib=7166)
        self.assertEqual(result["result_class"], "refused")
        self.assertIn("memory admission", result["detail"])
        self.assertFalse(self.transport.staged)
        self.assertEqual(self.ledger_rows(), [])

    def test_memory_children_record_class_core_cap_and_peak(self):
        result = self.pack()
        self.assertEqual((result["result_class"], result["exit_code"]), ("program", 0))
        children = self.ledger_rows()[1:-1]
        self.assertEqual(len(children), 6)
        for row in children:
            i = int(row["packName"][-1])
            self.assertEqual((row["packClass"], row["cores"], row["memoryLimitMiB"], row["peakMemoryKiB"]),
                             ("packed_memory", [i * 20], 1877, 62000 + i if row["event"] == "finish" else None))
        self.assertEqual(len(result["packed"]), 3)
        for i, child in enumerate(result["packed"]):
            receipt = json.loads((self.directory / f"pack/job{i}.json").read_text(encoding="utf8"))
            self.assertEqual(receipt, child)
            self.assertEqual((receipt["pack_class"], receipt["core"], receipt["memory_limit_mib"],
                              receipt["peak_memory_kib"]), ("packed_memory", i * 20, 1877, 62000 + i))

    def test_quiet_memory_pack_downloads_only_published_output(self):
        session = object.__new__(self.runner["SSHSession"])
        session.run_dir = "/tmp/claude/claude-" + "a" * 32
        session.boot_id, session.command = "boot", ["fake-ssh", "exec sh"]
        session.transport_timeout, session.grace, session.deadlines = 10, 2.0, []
        session.memory_pack = True
        now, downloads = 0.0, []
        first = b"PACK end job0 status=0 end=1800 peak=62000\n"
        last = b"PACK end job1 status=0 end=2700 peak=62000\n"

        def sleep(seconds):
            nonlocal now
            now += seconds

        def output():
            return first + last if now >= 2700 else first if now >= 1800 else b""

        def rpc(script, timeout, *, step):
            if step == "start-job":
                return b""
            if step == "read-output-sizes":
                return b"%d\n0" % len(output())
            self.assertEqual(step, "read-status")
            return b"0" if now >= 2700 else b"running"

        def popen(command, **kwargs):
            script = shlex.split(command[-1])[-1]
            is_stdout = "dd if=stdout " in script
            downloads.append((is_stdout, len(output())))
            child = mock.Mock(returncode=0)
            if is_stdout and 1100 <= now < 1800:
                # Like the failed card run, a download of the still-empty file loses its SSH connection.
                child.communicate.side_effect = [subprocess.TimeoutExpired("fake-ssh", 10), (b"", b"")]
            else:
                child.communicate.return_value = (output() if is_stdout else b"", b"")
            return child

        session.rpc = rpc
        stdout, stderr = io.BytesIO(), io.BytesIO()
        with mock.patch.object(self.runner["time"], "monotonic", side_effect=lambda: now), \
                mock.patch.object(self.runner["time"], "sleep", side_effect=sleep), \
                mock.patch.object(self.runner["subprocess"], "Popen", side_effect=popen), \
                mock.patch("sys.stdout", mock.Mock(buffer=stdout)), \
                mock.patch("sys.stderr", mock.Mock(buffer=stderr)):
            status = session.execute(session.run_dir, [], timeout=2800, card_timeout=5605,
                                     cpus=[1], memory_mb=None)
        self.assertEqual(status, 0)
        self.assertEqual(stdout.getvalue(), first + last)
        self.assertEqual(stderr.getvalue(), b"")
        self.assertEqual(downloads, [(True, len(first)), (True, len(first + last))])


if __name__ == "__main__":
    unittest.main()
