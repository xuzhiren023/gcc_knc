"""S2-11 retained runner safety contract; no SSH, configuration, or card needed."""
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
import re
import runpy
import shutil
import subprocess
import tempfile
import unittest
from unittest import mock


ROOT = Path(__file__).resolve().parents[2]
BOOT = "00000000-0000-0000-0000-000000000001"
REBOOT = "00000000-0000-0000-0000-000000000002"
RUN_DIR = re.compile(r"/tmp/claude/claude-[0-9a-f]{32}\Z")
DAEMON = {"pid": 1, "ppid": 0, "name": "sshd", "exe": "/usr/sbin/sshd", "cwd": "/"}
FOREIGN = {"pid": 42, "name": "other-job", "exe": "/opt/other/job", "cwd": "/opt/other"}
UNKNOWN = {"pid": 43, "name": None, "exe": None, "cwd": None}


class FakeTransport:
    """Record every operation and reject unsafe mutation requests immediately."""

    def __init__(self):
        self.events = []
        self.now = 0.0
        self.boot = BOOT
        self.run_dir = None
        self.staged = False
        self.processes = []
        self.late_processes = []
        self.foreign_path = None
        self.unreachable = False
        self.link_broken = False
        self.stage_failure = False
        self.stage_seconds = 0.0
        self.timed_out = False
        self.reboot = False
        self.status = 0

    def monotonic(self):
        return self.now

    def connect(self, run_dir, *, timeout):
        self._directory(run_dir)
        self.events.append(("connect", run_dir, timeout))
        if self.unreachable is True:
            raise OSError("fake card unreachable")
        self.run_dir = run_dir
        return self

    def snapshot(self, *, timeout, include_cpuinfo=True):
        self.events.append(("snapshot", timeout))
        if self.link_broken:
            raise ConnectionError("fake SSH link broken")
        processes = [DAEMON] + self.processes
        if self.staged:
            processes += self.late_processes
        if self.run_dir:
            if self.foreign_path == "prefix-cwd":
                processes += [{"pid": 44, "name": "other-job", "exe": "/opt/other/job",
                               "cwd": self.run_dir + "0"}]
            elif self.foreign_path == "other-run-exe":
                other_dir = self.run_dir[:-1] + ("0" if self.run_dir[-1] != "0" else "1")
                processes += [{"pid": 45, "name": "other-job", "exe": other_dir + "/job",
                               "cwd": "/opt/other"}]
            # A runner helper is owned by cwd, even though its exe is /bin/sh.
            processes += [{"pid": 80, "name": "sh", "exe": "/bin/sh", "cwd": self.run_dir}]
        return {"boot_id": self.boot, "processes": processes, "pinning": True,
                "cpuinfo": "\n\n".join("processor : %d\ncore id : %d" % (core * 4 + thread, core)
                                         for core in range(61) for thread in range(4)),
                "meminfo": "MemFree: 4000000 kB\n"}

    def stage(self, run_dir, program, *, timeout):
        self._owned(run_dir, BOOT)
        if self.staged:
            raise AssertionError("must not restage/retry")
        self.staged = True
        self.events.append(("stage", run_dir, Path(program), timeout))
        self.now += self.stage_seconds
        if self.stage_failure:
            raise OSError("fake partial staging failure")

    def reap_stale(self, boot_id, *, timeout):
        self._owned(self.run_dir, boot_id)
        self.events.append(("reap_stale", boot_id))
        return dict(reaped=[], stale_kept=[])

    def execute(self, run_dir, argv, *, timeout, card_timeout=None, cpus=None, memory_mb=None):
        self._owned(run_dir, BOOT)
        self.events.append(("execute", run_dir, list(argv), timeout, card_timeout))
        self.cpus = cpus
        self.now += timeout if self.timed_out else 12.0
        if self.unreachable == "execute":
            self.link_broken = True
            raise OSError("fake SSH link broken during execute")
        if self.reboot:
            self.boot = REBOOT
        if self.timed_out:
            raise TimeoutError("fake program deadline")
        return self.status

    def signal_owned(self, run_dir, boot_id, *, timeout):
        self._owned(run_dir, boot_id)
        self.events.append(("signal_owned", run_dir, boot_id, timeout))

    def cleanup(self, run_dir, boot_id, *, timeout):
        self._owned(run_dir, boot_id)
        self.events.append(("cleanup", run_dir, boot_id, timeout))

    def close(self):
        self.events.append(("close",))

    @staticmethod
    def _directory(run_dir):
        if not isinstance(run_dir, str) or not RUN_DIR.fullmatch(run_dir):
            raise AssertionError("action outside exact private directory: %r" % (run_dir,))

    def _owned(self, run_dir, boot_id):
        self._directory(run_dir)
        if run_dir != self.run_dir or boot_id != self.boot:
            raise AssertionError("action outside this run or across a reboot")


class CardRun(unittest.TestCase):
    def setUp(self):
        runner_path = ROOT / "tools/card_run"
        self.assertTrue(runner_path.is_file(), "S0-04 RED: tools/card_run is not implemented")
        self.runner = runpy.run_path(str(runner_path))
        temporary = tempfile.TemporaryDirectory(dir=ROOT)
        self.addCleanup(temporary.cleanup)
        self.directory = Path(temporary.name)
        receipt_patch = mock.patch.dict(self.runner["run"].__globals__,
                                       RECEIPT_DIR=self.directory / "receipts")
        receipt_patch.start()
        self.addCleanup(receipt_patch.stop)
        self.program = self.directory / "hello.mic"
        self.program.write_bytes(b"fake executable; never run on host")
        self.lock = self.directory / "card.lock"
        self.external = self.directory / "foreign.lock"
        self.receipt = self.directory / "result.json"
        self.ledger = self.directory / "jobs.jsonl"
        self.ledger.write_text("", encoding="utf8")
        self.transport = FakeTransport()

    def run_card(self, **options):
        result = self.runner["run"](
            self.program, ["argument with spaces"], lock_path=self.lock,
            external_locks=[self.external], baseline_names={"sshd"},
            timeout=30.0, transport_timeout=1.0, receipt_path=self.receipt,
            transport=self.transport, ledger_path=self.ledger, monotonic=self.transport.monotonic,
            **options)
        self.assertEqual(json.loads(self.receipt.read_text(encoding="utf8")), result)
        codes = [self.runner[name] for name in ("REFUSED_EXIT", "TIMEOUT_EXIT", "INFRA_EXIT")]
        self.assertEqual(len(set(codes)), 3)
        self.assertTrue(all(isinstance(code, int) and code != 0 for code in codes))
        return result

    def names(self):
        return [event[0] for event in self.transport.events]

    def assert_result(self, result, kind, code, before=BOOT, after=BOOT, seconds=0.0,
                      program_status=None):
        self.assertEqual(result["result_class"], kind)
        self.assertEqual(result["exit_code"], code)
        self.assertEqual(result["program_exit_code"], program_status)
        self.assertEqual(result["boot_id_before"], before)
        self.assertEqual(result["boot_id_after"], after)
        self.assertAlmostEqual(result["card_minutes"], seconds / 60.0)

    def assert_released(self, connections=1):
        self.assertFalse(self.lock.exists(), "release our acquired local lock")
        self.assertEqual(self.names().count("connect"), connections)
        self.assertEqual(self.names().count("close"), connections)

    def assert_cleaned(self):
        cleanups = [event for event in self.transport.events if event[0] == "cleanup"]
        self.assertEqual(cleanups, [("cleanup", self.transport.run_dir, BOOT, 1.0)])
        self.assert_released()

    def test_lock_present_refuses_without_touching_owner(self):
        for lock in (self.lock,):
            with self.subTest(lock=lock.name):
                lock.write_text("foreign-or-stale-owner", encoding="utf8")
                try:
                    result = self.run_card()
                    self.assert_result(result, "refused", self.runner["REFUSED_EXIT"],
                                       before=None, after=None)
                    self.assertEqual(lock.read_text(encoding="utf8"), "foreign-or-stale-owner")
                    self.assertEqual(self.transport.events, [])
                    self.assertIn(str(lock), result["detail"])
                    if lock == self.external:
                        self.assertFalse(self.lock.exists())
                finally:
                    # Test fixture teardown only; the runner may not remove it.
                    lock.unlink()

    def test_codex_sandbox_user_refuses_before_lock_receipt_or_ledger(self):
        with mock.patch.dict(self.runner["run"].__globals__["os"].environ,
                             {"USERNAME": "CodexSandboxOffline"}), \
             mock.patch.object(self.runner["run"].__globals__["getpass"], "getuser",
                               return_value="CodexSandboxOffline"):
            receipts = self.runner["run"].__globals__["RECEIPT_DIR"]
            result = self.runner["run"](
                self.program, [], lock_path=self.lock, external_locks=[self.external],
                baseline_names=set(), timeout=30.0, transport_timeout=1.0,
                receipt_path=self.receipt, transport=self.transport, ledger_path=self.ledger,
                monotonic=self.transport.monotonic)
        self.assertEqual(result["result_class"], "refused")
        self.assertIn("card jobs are lead-only", result["detail"])
        self.assertIn("leave the binaries for the lead", result["detail"])
        self.assertEqual(self.transport.events, [])
        self.assertFalse(self.lock.exists())
        self.assertFalse(self.external.exists())
        self.assertEqual(self.ledger.read_text(encoding="utf8"), "")
        self.assertFalse(self.receipt.exists())
        self.assertFalse(receipts.exists())

    def test_worktree_roots_share_default_lock(self):
        main = self.directory / "project"
        expected = main / ".work/_state/card.lock"
        roots = (main, main / ".work/S0-04", main / ".work/another-ticket")
        for root in roots:
            with self.subTest(root=root):
                self.assertEqual(self.runner["default_lock"](root), expected)

    def test_foreign_or_unknown_process_is_reported_and_untouched(self):
        cases = ((False, FOREIGN, None), (False, UNKNOWN, None), (True, FOREIGN, None),
                 (False, {"pid": 46, "ppid": 1, "name": "kworker/0:1",
                          "exe": None, "cwd": None}, None),
                 (False, {"pid": 44}, "prefix-cwd"),
                 (False, {"pid": 45}, "other-run-exe"))
        for late, process, foreign_path in cases:
            with self.subTest(late=late, pid=process["pid"], foreign_path=foreign_path):
                self.transport = FakeTransport()
                self.transport.foreign_path = foreign_path
                if foreign_path is None:
                    if late:
                        self.transport.late_processes = [process]
                    else:
                        self.transport.processes = [process]
                result = self.run_card()
                self.assert_result(result, "program", 0, seconds=12.0, program_status=0)
                self.assertIn(process["pid"], [p["pid"] for p in result["foreign_processes"]])
                self.assertIn("execute", self.names())
                self.assertNotIn("signal_owned", self.names())
                if late:
                    self.assert_cleaned()
                    names = self.names()
                    stage = names.index("stage")
                    self.assertIn("snapshot", names[:stage])
                    self.assertIn("snapshot", names[stage + 1:names.index("cleanup")])
                else:
                    self.assertIn("stage", self.names())
                    self.assert_cleaned()

    def test_kernel_threads_are_allowed_by_parent_not_name(self):
        self.transport.processes = [
            {"pid": 2, "ppid": 0, "name": "kthreadd", "exe": None, "cwd": None},
            {"pid": 47, "ppid": 2, "name": "kworker/0:1", "exe": None, "cwd": None}]
        result = self.run_card()
        self.assert_result(result, "program", 0, seconds=12.0, program_status=0)
        self.assert_cleaned()

    def test_timeout_signals_only_owned_directory_then_cleans_up(self):
        self.transport.timed_out = True
        result = self.run_card()
        self.assert_result(result, "timeout", self.runner["TIMEOUT_EXIT"], seconds=30.0)
        names = self.names()
        self.assertLess(names.index("stage"), names.index("execute"))
        self.assertIn("snapshot", names[names.index("stage") + 1:names.index("execute")])
        self.assertIn("snapshot", names[names.index("execute") + 1:names.index("signal_owned")])
        self.assertLess(names.index("signal_owned"), names.index("cleanup"))
        self.assertEqual([e for e in self.transport.events if e[0] == "signal_owned"],
                         [("signal_owned", self.transport.run_dir, BOOT, 1.0)])
        execute = next(e for e in self.transport.events if e[0] == "execute")
        self.assertIsInstance(execute[4], int, "card sleep requires whole seconds")
        self.assertEqual([e for e in self.transport.events if e[0] == "execute"],
                         [("execute", self.transport.run_dir, ["argument with spaces"], 30.0, 65)])  # S15-82: 2x cap
        self.assert_cleaned()

        # S2-12 schedules output from its own initial clock reading, every 10 s.
        # A late control poll still gets its full transport budget before timeout.
        session = object.__new__(self.runner["SSHSession"])
        session.run_dir = self.transport.run_dir
        session.boot_id = BOOT
        session.transport_timeout = 1.0
        session.rpc = mock.Mock(side_effect=[b"", b"running"])
        session.read_output = mock.Mock(return_value=b"")
        with mock.patch.object(self.runner["time"], "monotonic",
                               side_effect=[0.0, 0.0, 29.9, 29.9, 29.9, 30.0, 30.0]), \
                mock.patch.object(self.runner["time"], "sleep"):
            with self.assertRaises(TimeoutError):
                session.execute(session.run_dir, [], timeout=30.0, card_timeout=35, cpus=[91], memory_mb=128)
        self.assertTrue(all(call.args[1] == 1.0 for call in session.rpc.call_args_list))
        self.assertEqual([call.args[2] for call in session.read_output.call_args_list], [1.0, 1.0])
        self.assertIn("start_job 35 ", session.rpc.call_args_list[0].args[0])

    def test_unreachable_is_infrastructure_with_one_cleanup_reconnect(self):
        for phase in (True, "execute"):
            with self.subTest(phase=phase):
                self.transport = FakeTransport()
                self.transport.unreachable = phase
                result = self.run_card()
                self.assertEqual(result["result_class"], "infrastructure")
                self.assertEqual(result["exit_code"], self.runner["INFRA_EXIT"])
                self.assertFalse(self.lock.exists())
                self.assertEqual(self.names().count("connect"), 1 if phase is True else 2)
                self.assertNotIn("signal_owned", self.names())
                self.assertNotIn("cleanup", self.names())
                if phase is True:
                    self.assert_result(result, "infrastructure", self.runner["INFRA_EXIT"],
                                       before=None, after=None)
                    self.assertEqual(self.names(), ["connect"])
                    self.assertEqual(self.transport.events[0][2], 1.0)
                    self.assertIn("unreachable", result["detail"].lower())
                else:
                    self.assert_result(result, "infrastructure", self.runner["INFRA_EXIT"], seconds=12.0)
                    execute = next(e for e in self.transport.events if e[0] == "execute")
                    self.assertEqual(execute[4], 65.0, "watchdog armed before a link can break")
                    self.assertIn("link broken", result["detail"])
                    self.assert_released(connections=2)

    def test_reboot_during_run_is_infrastructure_and_forbids_cleanup(self):
        self.transport.reboot = True
        result = self.run_card()
        self.assert_result(result, "infrastructure", self.runner["INFRA_EXIT"],
                           after=REBOOT, seconds=12.0, program_status=0)
        self.assertEqual(self.names().count("execute"), 1)
        self.assertNotIn("signal_owned", self.names())
        self.assertNotIn("cleanup", self.names())
        self.assertIn("boot", result["detail"].lower())
        self.assert_released()

    def test_nonzero_exit_is_preserved_with_boot_ids_and_card_minutes(self):
        self.transport.status = 23
        result = self.run_card()
        self.assert_result(result, "program", 23, seconds=12.0, program_status=23)
        names = self.names()
        self.assertIn("snapshot", names[names.index("stage") + 1:names.index("execute")])
        self.assertIn("snapshot", names[names.index("execute") + 1:names.index("cleanup")])
        self.assertNotIn("signal_owned", names)
        self.assert_cleaned()

    def test_partial_staging_failure_cleans_owned_directory_and_releases_lock(self):
        self.transport.stage_failure = True
        result = self.run_card()
        self.assert_result(result, "infrastructure", self.runner["INFRA_EXIT"])
        self.assertNotIn("execute", self.names())
        self.assertNotIn("signal_owned", self.names())
        self.assertIn("snapshot", self.names()[self.names().index("stage") + 1:
                                               self.names().index("cleanup")])
        self.assert_cleaned()


    def ledger_rows(self):
        return [json.loads(line) for line in self.ledger.read_text(encoding="utf8").splitlines()]

    def other_start(self, **fields):
        row = dict(agent="claude", project="PhiWeather", jobId="claude-mentor-1", event="start",
                   cores=list(range(40)), memoryLimitMiB=7168,
                   startTime="2026-11-05T10:00:00+00:00",
                   expectedEnd="2026-11-05T12:00:00+00:00", timingValid=True)
        row.update(fields)
        with self.ledger.open("a", encoding="utf8") as f:
            f.write(json.dumps(row) + "\n")
        return row

    def test_start_and_finish_rows_carry_our_project_tag(self):
        self.run_card()
        rows = self.ledger_rows()
        self.assertEqual([row["event"] for row in rows], ["start", "finish"])
        self.assertEqual([row.get("project") for row in rows], ["gcc-knc", "gcc-knc"])

    def advance(self, seconds):
        self.transport.now += seconds

    def queued_other(self, **fields):
        return self.other_start(event="queued", timingValid=fields.pop("timingValid", True), cores=list(range(60)),
                                queuedTime=(datetime.now(timezone.utc) -
                                            timedelta(seconds=fields.pop("age", 0))).isoformat(), **fields)

    def test_compact_threads_and_explicit_layout_pin_exact_claim(self):
        for options, expected in (({}, [59]), ({"threads": 4}, [59]),
                                  ({"threads": 5}, [58, 59]), ({"cores": [3, 17]}, [3, 17])):
            with self.subTest(options=options):
                self.ledger.write_text("", encoding="utf8")
                self.transport = FakeTransport()
                result = self.run_card(**options)
                self.assertEqual(result["result_class"], "program")
                start = self.ledger_rows()[0]
                cpus = [core * 4 + thread for core in expected for thread in range(4)]
                self.assertEqual(start["cores"], expected)
                self.assertEqual(start["logicalCpus"], cpus)
                self.assertEqual(self.transport.cpus, cpus)

    def test_core_claims_include_every_project_and_release_on_finish(self):
        self.other_start(timingValid=False, cores=[59])
        self.other_start(project="gcc-knc", jobId="ours", timingValid=False, cores=[58])
        self.other_start(jobId="ended", timingValid=False, cores=[57])
        self.other_start(jobId="ended", event="finish", timingValid=False)
        result = self.run_card(threads=8)
        self.assertEqual(result["result_class"], "program")
        self.assertEqual(self.ledger_rows()[-2]["cores"], [56, 57])

    def test_core_shortage_waits_and_refuses_without_row(self):
        self.other_start(timingValid=False, cores=list(range(60)))
        with mock.patch("time.sleep", self.advance):
            result = self.run_card()
        self.assertEqual(result["result_class"], "refused")
        self.assertEqual(self.transport.now, 30)
        self.assertEqual(len(self.ledger_rows()), 1)
        self.assertNotIn("stage", self.names())

    def test_core_wait_reloads_ledger_and_explicit_layout_never_overlaps(self):
        row = self.other_start(timingValid=False, cores=[59])
        def release(seconds):
            self.advance(seconds)
            self.other_start(**dict(row, event="finish"))
        with mock.patch("time.sleep", release):
            result = self.run_card(cores=[59])
        self.assertEqual(result["result_class"], "program")
        self.assertEqual(self.transport.now, 13)
        self.assertEqual(self.ledger_rows()[-2]["cores"], [59])

    def test_benchmark_exclusive_all_cores_and_timed(self):
        result = self.run_card(benchmark=True)
        self.assertEqual(result["result_class"], "program")
        for row in self.ledger_rows():
            self.assertEqual(row["cores"], list(range(60)))
            self.assertEqual(row["logicalCpus"], list(range(240)))
            self.assertIs(row["timingValid"], True)

    def test_benchmark_refuses_foreign_workload_but_allows_mpss_daemons(self):
        daemons = [
            {"pid": 1, "name": "init", "exe": "/sbin/init", "cwd": "/"},
            {"pid": 2, "name": "sshd", "exe": "/usr/sbin/sshd", "cwd": "/"},
            {"pid": 3, "name": "udevd", "exe": "/sbin/udevd", "cwd": "/"},
            {"pid": 4, "name": "getty", "exe": "/sbin/getty", "cwd": "/"},
            {"pid": 5, "name": "klogd", "exe": "/sbin/klogd", "cwd": "/"},
            {"pid": 6, "name": "syslogd", "exe": "/sbin/syslogd", "cwd": "/"},
            {"pid": 7, "name": "portmap", "exe": "/sbin/portmap", "cwd": "/"},
            {"pid": 8, "name": "coi_daemon", "exe": "/usr/sbin/coi_daemon", "cwd": "/"},
        ]
        self.transport.processes = daemons + [
            {"pid": 77, "name": "wrf.mic", "exe": "/opt/wrf.mic", "cwd": "/opt"},
            {"pid": 78, "name": "mpiexec.mic", "exe": "/opt/mpiexec.mic", "cwd": "/opt"},
        ]
        result = self.run_card(benchmark=True)
        self.assertEqual(result["result_class"], "refused")
        self.assertIn("foreign workload running", result["detail"])
        self.assertIn("wrf.mic", result["detail"])
        self.assertIn("mpiexec.mic", result["detail"])
        self.assertFalse(any(row["event"] == "start" for row in self.ledger_rows()))
        self.assertNotIn("stage", self.names())

        self.ledger.write_text("", encoding="utf8")
        self.transport = FakeTransport()
        self.transport.processes = daemons
        result = self.run_card(benchmark=True)
        self.assertEqual(result["result_class"], "program")

    def test_benchmark_wait_queues_and_closes_queue_on_start_or_timeout(self):
        for release in (True, False):
            with self.subTest(release=release):
                self.ledger.write_text("", encoding="utf8")
                self.transport = FakeTransport()
                row = self.other_start(timingValid=False, cores=[0])
                def wait(seconds):
                    self.advance(seconds)
                    queued = self.ledger_rows()[-1]
                    self.assertEqual(queued["event"], "queued")
                    self.assertIs(queued["timingValid"], True)
                    self.assertIn("queuedTime", queued)
                    self.assertEqual(queued["cores"], list(range(60)))
                    if release:
                        self.other_start(**dict(row, event="finish"))
                with mock.patch("time.sleep", wait):
                    result = self.run_card(benchmark=True)
                own = [r for r in self.ledger_rows() if r["jobId"] == result["job_id"]]
                self.assertEqual(own[0]["event"], "queued")
                self.assertEqual(own[1]["event"], "start" if release else "superseded")
                self.assertNotIn(result["job_id"], self.runner["active_jobs"](self.ledger_rows()))
                self.assertEqual(result["result_class"], "program" if release else "refused")

    def test_both_benchmarks_queued_follow_last_timed_finish(self):
        for last_project in ("PhiWeather", "gcc-knc"):
            with self.subTest(last_project=last_project):
                self.ledger.write_text("", encoding="utf8")
                self.transport = FakeTransport()
                self.other_start(project=last_project, event="finish", jobId="last-timed")
                self.queued_other(jobId="their-queue")
                blocker = self.other_start(jobId="running", timingValid=False, cores=[0])

                def wait(seconds):
                    self.advance(seconds)
                    active = self.runner["active_jobs"](self.ledger_rows())
                    self.assertEqual(sum(row["event"] == "queued" for row in active.values()), 2)
                    if self.transport.now == 1:
                        self.other_start(**dict(blocker, event="finish"))

                with mock.patch("time.sleep", wait):
                    result = self.run_card(benchmark=True)
                own = [row for row in self.ledger_rows() if row["jobId"] == result["job_id"]]
                self.assertEqual(own[0]["event"], "queued")
                if last_project == "PhiWeather":
                    self.assertEqual(result["result_class"], "program")
                    self.assertEqual(own[1]["event"], "start")
                    self.assertEqual(own[1]["cores"], list(range(60)))
                    self.assertEqual(self.transport.cpus, list(range(240)))
                else:
                    self.assertEqual(result["result_class"], "refused")
                    self.assertIn("their turn", result["detail"])
                    self.assertEqual(own[1]["event"], "superseded")
                    self.assertNotIn("stage", self.names())

    def test_round_robin_yields_to_other_project(self):
        self.other_start(project="gcc-knc", event="finish")
        self.queued_other()
        with mock.patch("time.sleep", self.advance):
            result = self.run_card(benchmark=True)
        self.assertEqual(result["result_class"], "refused")
        self.assertIn("their turn", result["detail"])
        self.assertNotIn("stage", self.names())
        self.assertFalse(any(self.runner["is_ours"](r) for r in
                             self.runner["active_jobs"](self.ledger_rows()).values()))

    def test_fresh_queue_blocks_nonbenchmark_until_closed(self):
        for closing in (None, "start", "finish", "superseded"):
            with self.subTest(closing=closing):
                self.ledger.write_text("", encoding="utf8")
                self.transport = FakeTransport()
                self.queued_other()
                def wait(seconds):
                    self.advance(seconds)
                    if closing:
                        self.other_start(event=closing, timingValid=False, outcome="cancelled", cores=[0])
                with mock.patch("time.sleep", wait):
                    result = self.run_card()
                self.assertEqual(result["result_class"], "program" if closing else "refused")
                self.assertEqual(self.transport.now, 13 if closing else 30)

    def test_legacy_stale_or_untimed_queues_do_not_block(self):
        self.other_start(event="queued", jobId="gpt61-legacy", timingValid=False)
        self.other_start(event="queued", jobId="missing-time", timingValid=True)
        self.queued_other(jobId="stale", age=10801)
        self.queued_other(jobId="untimed", timingValid=False)
        self.assertEqual(self.run_card()["result_class"], "program")

    def test_invalid_layout_refuses_before_connection(self):
        for options in ({"threads": 0}, {"threads": 241}, {"cores": [60]}, {"cores": []}):
            with self.subTest(options=options):
                result = self.run_card(**options)
                self.assertEqual(result["result_class"], "refused")
                self.assertEqual(self.transport.events, [])

    def test_memory_admission_counts_only_our_own_rows(self):
        # 9000 MiB held by another project must not push a 2048 MiB job over our 10240 MiB budget.
        self.other_start(timingValid=False, memoryLimitMiB=9000)
        with mock.patch("time.sleep", lambda seconds: setattr(self.transport, "now",
                                                              self.transport.now + seconds)):
            result = self.run_card(memory_mb=2048)
        self.assert_result(result, "program", 0, seconds=12.0, program_status=0)
        # Our own rows, tagged or legacy, still count: 9000 + 2048 > 10240.
        for ours in (dict(project="gcc-knc", jobId="claude-mentor-1"),
                     dict(project=None, jobId="claude-" + "ab" * 16)):
            with self.subTest(ours=ours):
                self.ledger.write_text("", encoding="utf8")
                row = self.other_start(timingValid=False, memoryLimitMiB=9000, **ours)
                if row["project"] is None:
                    del row["project"]
                    self.ledger.write_text(json.dumps(row) + "\n", encoding="utf8")
                self.transport = FakeTransport()
                with mock.patch("time.sleep", lambda seconds: setattr(self.transport, "now",
                                                                      self.transport.now + seconds)):
                    result = self.run_card(memory_mb=2048)
                self.assertEqual(result["result_class"], "refused")
                self.assertIn("memory admission", result["detail"])

    def test_open_timed_job_of_another_project_refuses_before_connecting(self):
        for fields in (dict(), dict(project=None, agent="gpt", jobId="gpt-1")):
            with self.subTest(fields=fields):
                self.ledger.write_text("", encoding="utf8")
                self.transport = FakeTransport()
                row = self.other_start(**fields)
                if row["project"] is None:
                    del row["project"]
                    self.ledger.write_text(json.dumps(row) + "\n", encoding="utf8")
                before = self.ledger.read_text(encoding="utf8")
                result = self.run_card()
                self.assert_result(result, "refused", self.runner["REFUSED_EXIT"], before=None, after=None)
                self.assertEqual(self.transport.events, [])
                self.assertIn(row["jobId"], result["detail"])
                self.assertIn(row["expectedEnd"], result["detail"])
                self.assertEqual(self.ledger.read_text(encoding="utf8"), before)
                self.assertFalse(self.lock.exists())
                self.assertFalse((self.ledger.parent / "claude-admission.lock").exists())

    def test_timed_job_appearing_during_an_admission_wait_refuses_without_a_start_row(self):
        ours = dict(agent="claude", project="gcc-knc", jobId="claude-" + "ab" * 16, event="start",
                    memoryLimitMiB=9000, timingValid=False)
        self.ledger.write_text(json.dumps(ours) + "\n", encoding="utf8")

        def sleep(seconds):
            self.transport.now += seconds
            if not any(row["jobId"] == "claude-mentor-1" for row in self.ledger_rows()):
                self.other_start()  # Their chain starts while we wait for memory.
                with self.ledger.open("a", encoding="utf8") as f:
                    f.write(json.dumps(dict(ours, event="finish")) + "\n")
        with mock.patch("time.sleep", sleep):
            result = self.run_card(memory_mb=2048)
        self.assertEqual(result["result_class"], "refused")
        self.assertIn("claude-mentor-1", result["detail"])
        self.assertNotIn("stage", self.names())
        self.assertEqual([row for row in self.ledger_rows() if row["jobId"] == result["job_id"]], [])

    def test_untimed_or_ended_jobs_of_another_project_do_not_refuse(self):
        self.other_start(timingValid=False)
        self.other_start(jobId="claude-mentor-2")
        self.other_start(jobId="claude-mentor-2", event="finish")
        self.assert_result(self.run_card(), "program", 0, seconds=12.0, program_status=0)

    def test_queued_turn_row_is_not_an_overlap_but_a_running_foreign_job_is(self):
        # S13-01: our own turn reservation made every M4 receipt report an overlap.
        self.other_start(project="gcc-knc", jobId="claude-turn-s13-m4", event="queued", cores=[],
                         queuedTime=datetime.now(timezone.utc).isoformat())
        self.other_start(jobId="wrf-running", timingValid=False, cores=[0])
        result = self.run_card()
        self.assert_result(result, "program", 0, seconds=12.0, program_status=0)
        self.assertEqual(result["overlapping_jobs"], ["wrf-running"])

    def test_descendants_of_our_helpers_are_ours_but_a_foreign_sleep_is_not(self):
        run_dir = "/tmp/claude/claude-" + "a" * 32
        process = lambda pid, ppid, name, exe="", cwd="": dict(pid=pid, ppid=ppid, name=name,
                                                               exe=exe, cwd=cwd)
        snapshot = {"own_pids": ["500", "501"], "processes": [
            process("516", "500", "sleep"),  # The watchdog's sleep shows no exe or cwd.
            process("601", "501", "awk"), process("602", "601", "sh"), process("603", "602", "sleep"),
            process("610", "501", "claude-program", run_dir + "/claude-program", run_dir),
            process("611", "610", "worker", "/bin/busybox", "/"),
            process("699", "1", "sh", "/bin/busybox", "/root"),
            process("700", "699", "sleep", "/bin/busybox", "/root"),
            process("701", "1", "sleep")]}
        foreign = self.runner["foreign_processes"](snapshot, run_dir, set())
        self.assertEqual([p["pid"] for p in foreign], ["699", "700", "701"])

    @unittest.skipUnless(shutil.which("sh"), "needs a POSIX shell")
    def test_card_listing_reports_control_shell_children_so_their_sleep_is_ours(self):
        proc = self.directory / "proc"
        (proc / "sys/kernel/random").mkdir(parents=True)
        (proc / "sys/kernel/random/boot_id").write_text(BOOT + "\n")
        (proc / "cpuinfo").write_text("processor : 0\ncore id : 0\n\n")
        (proc / "meminfo").write_text("MemFree: 4000000 kB\n")
        # No exe or cwd links: like the card's listing, ownership cannot come from paths.
        for pid, ppid, name in ((51, 50, "sleep"), (60, 1, "sh"), (61, 60, "sleep")):
            (proc / str(pid)).mkdir()
            (proc / str(pid) / "status").write_bytes(b"Name:\t%s\nPPid:\t%d\n" % (name.encode(), ppid))
            (proc / str(pid) / "comm").write_bytes(name.encode() + b"\n")
        (proc / "50").mkdir()
        (proc / "50/comm").write_bytes(b"claude-watchdog\n")
        remote = (ROOT / "tools/card_run_remote.sh").read_text(encoding="utf8")
        script = remote.replace("/proc/", proc.as_posix() + "/") + (
            # The watchdog is a child of the control shell, which only the shell itself knows.
            "\nprintf 'Name:\\tclaude-watchdog\\nPPid:\\t%%s\\n' \"$$\" > '%s/50/status'\n"
            "run_dir=/tmp/claude/claude-%s\nsnapshot\n" % (proc.as_posix(), "a" * 32))
        answer = subprocess.run([shutil.which("sh")], input=script.encode("utf8"), capture_output=True,
                                timeout=60)
        self.assertEqual(answer.returncode, 0, answer.stderr)
        session = object.__new__(self.runner["SSHSession"])
        session.boot_id = None
        session.rpc = mock.Mock(return_value=answer.stdout.rstrip(b"\n"))
        snapshot = session.snapshot(timeout=1)
        foreign = self.runner["foreign_processes"](snapshot, "/tmp/claude/claude-" + "a" * 32, set())
        self.assertEqual(sorted(p["pid"] for p in foreign), ["60", "61"])

    def test_slow_staging_is_an_infrastructure_failure_and_closes_our_row(self):
        self.transport.stage_seconds = 130.0  # Past the 120 s default.
        result = self.run_card()
        self.assert_result(result, "infrastructure", self.runner["INFRA_EXIT"], seconds=0.0)
        self.assertIn("staging", result["detail"])
        self.assertNotIn("execute", self.names())
        self.assert_cleaned()
        self.assertEqual([row["event"] for row in self.ledger_rows()], ["start", "finish"])
        self.assertEqual(self.ledger_rows()[-1]["outcome"], "infrastructure-failure")

    def test_stage_timeout_is_a_parameter(self):
        self.transport.stage_seconds = 130.0
        self.assert_result(self.run_card(stage_timeout=300.0), "program", 0, seconds=12.0,
                           program_status=0)

    def test_s3_10_stages_the_torture_row_with_one_file_list(self):
        script = runpy.run_path(str(ROOT / "tools/run_s3_10.py"))
        out = self.directory / "S3-10"
        out.mkdir()
        (out / "claude-torture.list").write_text("claude-t-a.mic a.c\nclaude-t-b.mic b.c\n", encoding="utf8")
        listed = script["file_list_for"](out, "claude-torture.list")
        self.assertEqual(listed.read_text(encoding="utf8").split("\n")[:-1],
                         [str(out / name) for name in ("claude-torture.list", "claude-t-a.mic", "claude-t-b.mic")])
        argv = script["card_argv"](out / "card-job.json", out / "claude-torture", ["-j", "30"], listed)
        self.assertEqual(argv.count("--file-list"), 1)
        self.assertNotIn("--file", argv)
        self.assertEqual(argv[argv.index("--file-list") + 1], str(listed))
        self.assertEqual(argv[-3:], [str(out / "claude-torture"), "-j", "30"])


if __name__ == "__main__":
    unittest.main()
