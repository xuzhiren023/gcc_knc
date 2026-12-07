"""S2-11 native-review regressions; local shells and fake transport only."""
from pathlib import Path
import runpy
import shutil
import subprocess
import tempfile
import time
import unittest
from unittest import mock

import test_card_shared as shared
from test_card_shared import BOOT, REBOOT, SharedTransport

ROOT = Path(__file__).resolve().parents[2]


class CardRecovery(unittest.TestCase):
    setUp = shared.SharedCardRules.setUp
    invoke = shared.SharedCardRules.invoke
    own_lines = shared.SharedCardRules.own_lines

    def test_remote_error_on_same_boot_is_not_card_fault(self):
        snapshot = self.transport.snapshot
        calls = 0

        def transient(**kwargs):
            nonlocal calls
            calls += 1
            if calls == 2:
                raise OSError("snapshot failed (status 1): diagnostic")
            return snapshot(**kwargs)

        self.transport.snapshot = transient
        result = self.invoke()
        self.assertEqual(result["result_class"], "infrastructure")
        self.assertEqual(result["boot_id_after"], BOOT)
        self.assertEqual([line["event"] for line in self.own_lines()], ["start", "finish"])
        self.assertEqual(self.own_lines()[-1]["outcome"], "infrastructure-failure")

    def lost_session(self, recovery):
        old = self.transport
        fresh = SharedTransport()
        fresh.ledger = self.ledger
        connect = old.connect
        attempts = []
        transport_error = self.runner.get("TransportError", OSError)

        def reconnect(run_dir, **kwargs):
            attempts.append(run_dir)
            if len(attempts) == 1:
                return connect(run_dir, **kwargs)
            if recovery == "unreachable":
                raise transport_error("reconnect: card unreachable")
            fresh.boot = REBOOT if recovery == "reboot" else BOOT
            return fresh.connect(run_dir, **kwargs)

        def execute(*args, **kwargs):
            old.unreachable = True
            raise transport_error("execute: SSH session ended")

        old.connect = reconnect
        old.execute = execute
        return fresh, attempts

    def test_reconnect_once_same_boot_cleans_without_replaying_job(self):
        fresh, attempts = self.lost_session("same")
        result = self.invoke()
        self.assertEqual(len(attempts), 2, result)
        self.assertEqual(attempts[0], attempts[1])
        self.assertEqual(result["result_class"], "infrastructure")
        self.assertEqual(result["boot_id_after"], BOOT)
        self.assertIn(("cleanup", result["run_dir"]), fresh.events)
        self.assertFalse(any(e[0] in ("stage", "execute") for e in fresh.events))
        self.assertEqual([line["event"] for line in self.own_lines()], ["start", "finish"])

    def test_deadline_after_reconnect_same_boot_is_not_card_fault(self):
        for step in ("signal_owned", "cleanup"):
            with self.subTest(step=step):
                self.transport = SharedTransport()
                self.transport.ledger = self.ledger
                fresh, attempts = self.lost_session("same")
                original = getattr(fresh, step)

                def deadline(*args, **kwargs):
                    original(*args, **kwargs)
                    raise self.runner["TransportError"](step + ": deadline exceeded")

                setattr(fresh, step, deadline)
                offset = len(self.own_lines())
                result = self.invoke()
                self.assertEqual(len(attempts), 2, result)
                self.assertEqual(result["boot_id_after"], BOOT)
                self.assertEqual(result["result_class"], "infrastructure")
                self.assertIn(step + ": deadline exceeded", result["detail"])
                self.assertIn((step, result["run_dir"]), fresh.events)
                lines = self.own_lines()[offset:]
                self.assertEqual([line["event"] for line in lines], ["start", "finish"])
                self.assertEqual(lines[-1]["outcome"], "infrastructure-failure")

    def test_failed_reconnect_or_changed_boot_faults_without_mutation(self):
        for recovery in ("unreachable", "reboot"):
            with self.subTest(recovery=recovery):
                self.transport = SharedTransport()
                self.transport.ledger = self.ledger
                fresh, attempts = self.lost_session(recovery)
                offset = len(self.own_lines())
                result = self.invoke()
                self.assertEqual(len(attempts), 2, result)
                self.assertEqual(result["result_class"], "infrastructure")
                self.assertEqual([line["event"] for line in self.own_lines()[offset:]],
                                 ["start", "card-fault", "finish"])
                self.assertFalse(any(e[0] in ("cleanup", "signal_owned") for e in fresh.events))

    def test_session_lost_during_cleanup_also_reconnects_once(self):
        fresh, attempts = self.lost_session("same")
        self.transport.execute = SharedTransport.execute.__get__(self.transport)

        def disconnect(*args, **kwargs):
            self.transport.unreachable = True
            raise self.runner["TransportError"]("cleanup: SSH session ended")

        self.transport.cleanup = disconnect
        result = self.invoke()
        self.assertEqual(len(attempts), 2, result)
        self.assertEqual(result["result_class"], "infrastructure")
        self.assertIn(("cleanup", result["run_dir"]), fresh.events)
        self.assertFalse(any(e[0] in ("stage", "execute") for e in fresh.events))
        self.assertEqual([line["event"] for line in self.own_lines()], ["start", "finish"])

    def test_admission_reaps_stale_dirs_before_staging(self):
        self.transport.reap_stale = mock.Mock(return_value=dict(reaped=[], stale_kept=[]))
        result = self.invoke()
        self.assertEqual(result["result_class"], "program", result)
        self.transport.reap_stale.assert_called_once_with(BOOT, timeout=1)

    def test_result_lists_reaped_and_live_stale_directories(self):
        reaped = ["/tmp/claude/claude-" + "a" * 32]
        kept = ["/tmp/claude/claude-" + "b" * 32]
        self.transport.reap_stale = mock.Mock(return_value=dict(reaped=reaped, stale_kept=kept))
        result = self.invoke()
        self.assertEqual(result["result_class"], "program", result)
        self.assertEqual(result.get("reaped"), reaped)
        self.assertEqual(result.get("stale_kept"), kept)

    def test_cpuinfo_read_once_including_waits_and_reconnect(self):
        for reconnect in (False, True):
            with self.subTest(reconnect=reconnect):
                self.transport = SharedTransport()
                self.transport.ledger = self.ledger
                self.transport.free_kb = [1_000_000, 4_000_000]
                requests = []
                sessions = [self.transport]
                if reconnect:
                    fresh, attempts = self.lost_session("same")
                    sessions.append(fresh)
                for session in sessions:
                    original = session.snapshot

                    def snapshot(*, timeout, include_cpuinfo=True, original=original):
                        requests.append(include_cpuinfo)
                        return original(timeout=timeout, include_cpuinfo=include_cpuinfo)

                    session.snapshot = snapshot
                result = self.invoke()
                self.assertEqual(result["result_class"], "infrastructure" if reconnect else "program", result)
                self.assertEqual(result["cpus"], [9, 10, 11, 12])
                self.assertGreaterEqual(len(requests), 4)
                self.assertEqual(requests, [True] + [False] * (len(requests) - 1))
                if reconnect:
                    self.assertEqual(len(attempts), 2)


class RemoteReview(unittest.TestCase):
    def setUp(self):
        self.runner = runpy.run_path(str(ROOT / "tools/card_run"))
        self.remote = (ROOT / "tools/card_run_remote.sh").read_text()
        temporary = tempfile.TemporaryDirectory(dir=ROOT)
        self.addCleanup(temporary.cleanup)
        self.directory = Path(temporary.name)
        receipt_patch = mock.patch.dict(self.runner["run"].__globals__,
                                       RECEIPT_DIR=self.directory / "receipts")
        receipt_patch.start()
        self.addCleanup(receipt_patch.stop)
        self.proc = self.directory / "proc"
        (self.proc / "sys/kernel/random").mkdir(parents=True)
        (self.proc / "sys/kernel/random/boot_id").write_text(BOOT + "\n")
        (self.proc / "cpuinfo").write_text(shared.CPUINFO)
        (self.proc / "meminfo").write_text("MemFree: 4000000 kB\n")

    def process(self, pid, ppid, cwd="/outside", exe="/bin/sh"):
        directory = self.proc / str(pid)
        directory.mkdir()
        (directory / "status").write_text("Name:\tworker\nPPid:\t%d\n" % ppid)
        (directory / "comm").write_text("worker\n")
        # Linux kernel threads still have links visible to lstat/-L, but their
        # targets cannot be followed. Model that rather than omitting the links.
        kernel = pid == 2 or ppid == 2
        (directory / "exe").symlink_to("/missing-kernel-exe" if kernel else exe)
        (directory / "cwd").symlink_to("/missing-kernel-cwd" if kernel else cwd)

    def shell(self, script, timeout=60):
        return subprocess.run([shutil.which("sh"), "-c", script],
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=timeout)

    def symlink_tmp(self):
        physical = self.directory / "var/volatile/tmp"
        physical.mkdir(parents=True)
        logical = self.directory / "tmp"
        logical.symlink_to(physical, target_is_directory=True)
        remote = self.remote.replace("/tmp", str(logical)).replace(
            "/proc/", str(self.proc) + "/")
        return logical, physical, remote

    def test_snapshot_physical_run_dir_excludes_our_watchdog_and_program(self):
        logical, physical, remote = self.symlink_tmp()
        job = "claude-" + "a" * 32
        run_dir = logical / "claude" / job
        physical_dir = physical / "claude" / job
        # Snapshot must work before staging creates the directory too.
        self.process(42, 1, cwd=str(physical_dir), exe="/bin/sleep")
        self.process(43, 1, exe=str(physical_dir / "claude-program"))
        self.process(44, 1, cwd=str(physical_dir) + "-foreign")
        self.process(45, 1, exe=str(run_dir / "claude-program"))
        answer = self.shell(remote + '\nrun_dir="%s"\nsnapshot\n' % run_dir)
        self.assertEqual(answer.returncode, 0, answer.stderr)
        session = object.__new__(self.runner["SSHSession"])
        session.boot_id = None
        session.rpc = mock.Mock(return_value=answer.stdout.rstrip(b"\n"))
        snapshot = session.snapshot(timeout=1)
        foreign = self.runner["foreign_processes"](snapshot, str(run_dir), set())
        self.assertEqual([p["pid"] for p in foreign], ["44"], foreign)
        self.assertEqual(snapshot.get("physical_run_dir"), str(physical_dir))

    def test_snapshot_kernel_parent_comes_from_admitting_status_read(self):
        self.process(44, 2)
        (self.proc / "44/comm").write_text("kworker/u:7\n")
        # A user process can have the same name: only its parent identifies it.
        self.process(45, 1)
        (self.proc / "45/comm").write_text("kworker/u:7\n")
        script = self.remote.replace("/proc/", str(self.proc) + "/")
        script += '''
run_dir=/tmp/claude/claude-aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa
read() {
    # Fail just the shell's first status read; awk still sees PPid: 2.
    if [ "${proc_pid:-}" = 44 ] && [ "${2:-}" = proc_key ]; then
        return 1
    fi
    command read "$@"
}
snapshot
'''
        answer = self.shell(script)
        self.assertEqual(answer.returncode, 0, answer.stderr)
        parser = object.__new__(self.runner["SSHSession"])
        parser.boot_id = None
        parser.rpc = mock.Mock(return_value=answer.stdout.rstrip(b"\n"))
        transport = SharedTransport()
        transport.snapshot = parser.snapshot
        transport.ledger = self.directory / "jobs.jsonl"
        transport.ledger.write_text("")
        program = self.directory / "hello.mic"
        program.write_bytes(b"fake program; never executed")
        result = self.runner["run"](
            program, [], lock_path=self.directory / "card.lock", external_locks=[],
            baseline_names=set(), timeout=30, transport_timeout=1,
            receipt_path=self.directory / "result.json", transport=transport,
            ledger_path=transport.ledger, monotonic=lambda: transport.now)
        self.assertEqual((result["result_class"], result["exit_code"]),
                         ("program", 0), result["detail"])
        self.assertIn("execute", [event[0] for event in transport.events])
        self.assertEqual([p["pid"] for p in result["foreign_processes"]], ["45"])
        self.assertNotIn(b"\t44\t", answer.stdout)

    def test_snapshot_skips_unreadable_or_missing_parent_status(self):
        for pid in (43, 44):
            directory = self.proc / str(pid)
            directory.mkdir()
            (directory / "comm").write_text("worker\n")
        # Missing status is unreadable even when the test runs as root.
        (self.proc / "44/status").write_text("Name:\tworker\n")
        script = self.remote.replace("/proc/", str(self.proc) + "/")
        answer = self.shell(script +
                            "\nrun_dir=/tmp/claude/claude-aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa\nsnapshot\n")
        self.assertEqual(answer.returncode, 0, answer.stderr)
        for pid in (43, 44):
            self.assertIn(("SKIP\t%d\t" % pid).encode(), answer.stdout)

    def test_disappearing_process_does_not_refuse_job(self):
        directory = self.proc / "43"
        directory.mkdir()
        (directory / "status").write_text("PPid: 1\n")
        script = self.remote.replace("/proc/", str(self.proc) + "/")
        # The glob has expanded, but the shell has not opened status yet.
        marker = '        [ "$proc_pid" != "$$" ] || continue\n'
        self.assertEqual(script.count(marker), 1)
        script = script.replace(marker, marker + '        rm -- "$proc/status"\n')
        answer = self.shell(script +
                            "\nrun_dir=/tmp/claude/claude-aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa\nsnapshot\n")
        self.assertEqual(answer.returncode, 0, answer.stderr)
        self.assertFalse((directory / "status").exists())
        parser = object.__new__(self.runner["SSHSession"])
        parser.boot_id = None
        # The persistent SSH control stream merges shell stderr into the RPC.
        parser.rpc = mock.Mock(return_value=answer.stdout + answer.stderr)
        transport = SharedTransport()
        transport.snapshot = parser.snapshot
        transport.ledger = self.directory / "jobs.jsonl"
        transport.ledger.write_text("")
        program = self.directory / "hello.mic"
        program.write_bytes(b"fake program; never executed")
        result = self.runner["run"](
            program, [], lock_path=self.directory / "card.lock", external_locks=[],
            baseline_names=set(), timeout=30, transport_timeout=1,
            receipt_path=self.directory / "result.json", transport=transport,
            ledger_path=transport.ledger, monotonic=lambda: transport.now)
        self.assertEqual((result["result_class"], result["exit_code"]),
                         ("program", 0), result["detail"])
        self.assertIn("execute", [event[0] for event in transport.events])

    def test_tmp_symlink_guard_owned_identity_and_cleanup(self):
        logical, physical, remote = self.symlink_tmp()
        job = "claude-" + "a" * 32
        run_dir = logical / "claude" / job
        run_dir.mkdir(parents=True)
        self.process(42, 1, cwd=str(physical / "claude" / job))
        script = remote + '\nrun_dir="%s"\nboot_id="%s"\n' % (run_dir, BOOT)
        # Resolve /tmp once in this shell, even across repeated guards.
        script += ('cd() { if [ "$*" = "%s" ]; then echo resolve-tmp >&2; fi; '
                   'command cd "$@"; }\n' % logical)
        script += ('cd -- "$run_dir" && guard_boot && guard_boot && owned_pid 42\n'
                   'identity=$?\n[ "$identity" = 0 ] || exit "$identity"\n'
                   'rm -rf "%s/42"\nsleep() { :; }\ncleanup\n' % self.proc)
        answer = self.shell(script)
        self.assertEqual(answer.returncode, 0, answer.stderr)
        self.assertEqual(answer.stderr.count(b"resolve-tmp"), 1, answer.stderr)
        self.assertFalse(run_dir.exists())
        self.assertFalse((physical / "claude").exists())

    def test_tmp_symlink_reaper_removes_old_dirs_preserves_live_and_foreign(self):
        logical, physical, remote = self.symlink_tmp()
        parent = logical / "claude"
        parent.mkdir()
        stale = [parent / ("claude-" + digit * 32) for digit in "ab"]
        live = parent / ("claude-" + "c" * 32)
        foreign = parent / "gpt61-job"
        malformed = parent / "claude-short"
        for directory in stale + [live, foreign, malformed]:
            directory.mkdir()
            (directory / "output").write_text("keep")
        link = parent / ("claude-" + "d" * 32)
        link.symlink_to(foreign, target_is_directory=True)
        self.process(42, 1, cwd=str(physical / "claude" / live.name))
        answer = self.shell(remote + '\nrun_dir="%s/claude-%s"\nboot_id="%s"\n'
                            'cd "%s"\nreap_stale\n' %
                            (parent, "e" * 32, BOOT, self.directory))
        self.assertEqual(answer.returncode, 0, answer.stderr)
        self.assertTrue(all(not directory.exists() for directory in stale))
        for directory in (live, foreign, malformed):
            self.assertEqual((directory / "output").read_text(), "keep")
        self.assertTrue(link.is_symlink())

    def test_directory_and_boot_guards_name_each_failed_check(self):
        logical, physical, remote = self.symlink_tmp()
        run_dir = logical / "claude" / ("claude-" + "a" * 32)
        run_dir.mkdir(parents=True)
        link = run_dir.parent / ("claude-" + "b" * 32)
        link.symlink_to(run_dir, target_is_directory=True)
        cases = (
            (str(run_dir) + "x", "", "guard_dir", "directory shape"),
            (str(run_dir)[:-1] + "z", "", "guard_dir", "lowercase hex"),
            (str(link), "", "guard_dir", "symlink"),
            (str(run_dir)[:-1] + "c", "", "guard_dir", "directory missing"),
            (str(run_dir), 'cd "%s"' % physical, "guard_dir", "physical cwd"),
            (str(run_dir), 'id() { echo -1; }', "guard_dir", "owner"),
            (str(run_dir), 'boot_id=', "check_boot", "boot ID missing"),
            (str(run_dir), 'boot_id=changed', "check_boot", "boot ID mismatch"),
            (str(run_dir), 'cat() { return 1; }', "check_boot", "boot ID unreadable"),
        )
        for path, setup, operation, diagnostic in cases:
            with self.subTest(check=diagnostic):
                answer = self.shell(remote + '\nrun_dir="%s"\nboot_id="%s"\n'
                                    'cd "%s"\n%s\n%s\n' %
                                    (path, BOOT, run_dir, setup, operation))
                self.assertNotEqual(answer.returncode, 0)
                self.assertIn(diagnostic.encode(), answer.stderr)

    def test_snapshot_has_constant_external_command_count(self):
        # Match the native 240-CPU /proc file, including 23 unused lines/block.
        cpuinfo = "\n\n".join(
            "processor : %d\ncore id : %d\n" % (cpu, cpu // 4 + 1) +
            "\n".join("unused%d : ignored" % field for field in range(23))
            for cpu in range(240)) + "\n\n"
        (self.proc / "cpuinfo").write_text(cpuinfo)
        (self.proc / "meminfo").write_text(
            "MemTotal: 16000000 kB\nMemFree: 4000000 kB\nCached: 2000000 kB\n")
        self.process(42, 1, cwd="/other work\twith\ncontrols", exe="/bin/a\tb\nc")
        (self.proc / "42/comm").write_text("worker\twith\ncontrols\n")
        self.process(43, 1)
        for pid in range(100, 400):
            self.process(pid, 2)
        counter = self.directory / "commands"
        wrappers = "\n".join(
            '%s() { printf "%s\\n" >> "%s"; command %s "$@"; }' %
            (tool, tool, counter, tool)
            for tool in ("readlink", "cat", "ls", "awk", "read", "printf"))
        # Count shell builtins too: per-line read/printf caused the native deadline.
        wrappers = wrappers.replace('printf "', 'command printf "')
        script = self.remote.replace("/proc/", str(self.proc) + "/")
        # End a process after enumeration, just before its links are read.
        script += '\nls() { rm -rf "%s/43"; command ls "$@"; }\n' % self.proc
        wrappers = wrappers.replace('command ls "$@"',
                                    'rm -rf "%s/43"; command ls "$@"' % self.proc)
        script += "\nrun_dir=/tmp/claude/claude-aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa\n"
        answer = self.shell(script + "\n" + wrappers + "\nsnapshot\n")
        self.assertEqual(answer.returncode, 0, answer.stderr)
        commands = counter.read_text().splitlines()
        self.assertLessEqual(len(commands), 1000, commands[:12])
        self.assertLessEqual(sum(c not in ("read", "printf") for c in commands), 5)
        self.assertNotIn("readlink", commands)
        session = object.__new__(self.runner["SSHSession"])
        session.boot_id = None
        session.rpc = mock.Mock(return_value=answer.stdout.rstrip(b"\n"))
        snapshot = session.snapshot(timeout=1)
        self.assertEqual([p["pid"] for p in snapshot["processes"]], ["42"])
        process = snapshot["processes"][0]
        self.assertEqual(process["cwd"], "/other work?with?controls")
        self.assertEqual(process["exe"], "/bin/a?b?c")
        self.assertEqual(process["name"], "worker?with?controls")
        self.assertIn("43", str(snapshot["skipped_processes"]))
        self.assertEqual(self.runner["cpu_binding"](snapshot["cpuinfo"]),
                         self.runner["cpu_binding"](cpuinfo))
        self.assertNotIn("unused", snapshot["cpuinfo"])
        self.assertEqual(snapshot["meminfo"], "MemFree: 4000000 kB")
        # Subsequent snapshots must still refresh memory/process/boot data.
        answer = self.shell(script + "\n" + wrappers + "\nsnapshot skip-cpu\n")
        self.assertEqual(answer.returncode, 0, answer.stderr)
        self.assertNotIn(b"CPU\t", answer.stdout)
        self.assertIn(b"MEM\tMemFree: 4000000 kB", answer.stdout)
        session.rpc.return_value = answer.stdout.rstrip(b"\n")
        snapshot = session.snapshot(timeout=1, include_cpuinfo=False)
        session.rpc.assert_called_with("snapshot skip-cpu", 1, step="snapshot")
        self.assertEqual(snapshot["cpuinfo"], "")
        self.assertEqual(snapshot["meminfo"], "MemFree: 4000000 kB")

    def test_remote_failure_names_snapshot_and_captures_stderr(self):
        session = self.runner["SSHSession"]([shutil.which("sh")], "/unused", 1)
        self.addCleanup(session.close)
        session.rpc("snapshot() { echo snapshot-diagnostic >&2; return 1; }", 1)
        with self.assertRaises(OSError) as raised:
            session.snapshot(timeout=1)
        self.assertIn("snapshot", str(raised.exception))
        self.assertIn("snapshot-diagnostic", str(raised.exception))
        self.assertIn("status 1", str(raised.exception))

    def test_cleanup_and_reaper_skip_kernel_threads_without_commands(self):
        self.process(42, 1)
        self.process(2, 0)
        for pid in range(100, 400):
            self.process(pid, 2)
        for operation in ("stop_owned", "cleanup", "reap_stale"):
            with self.subTest(operation=operation):
                parent = self.directory / "claude"
                run_dir = parent / ("claude-" + "a" * 32)
                run_dir.mkdir(parents=True)
                foreign = parent / "gpt61-job"
                foreign.mkdir(exist_ok=True)
                (foreign / "output").write_text("keep")
                counter = self.directory / "commands"
                counter.write_text("")
                wrappers = "\n".join(
                    '%s() { printf "%s\\n" >> "%s"; command %s "$@"; }' %
                    (tool, tool, counter, tool)
                    for tool in ("readlink", "cat", "ls", "awk", "id", "rm", "rmdir"))
                # No wait or signal is needed with no live owned process.
                wrappers += '\nsleep() { :; }\nkill() { echo unexpected-signal >&2; return 99; }'
                script = self.remote.replace("/tmp", str(self.directory)).replace(
                    "/proc/", str(self.proc) + "/")
                cwd = self.directory if operation == "reap_stale" else run_dir
                try:
                    answer = self.shell(script + "\n" + wrappers +
                                        '\nrun_dir="%s"\nboot_id="%s"\ncd -- "%s"\n%s\n' %
                                        (run_dir, BOOT, cwd, operation), timeout=10)
                except subprocess.TimeoutExpired:
                    answer = None
                commands = counter.read_text().splitlines()
                remaining = run_dir.exists()
                # Keep the next subcase independent even when stop_owned keeps cwd.
                if run_dir.exists():
                    run_dir.rmdir()
                self.assertLessEqual(len(commands), 24, commands[:12])
                self.assertLessEqual(commands.count("readlink"), 6)
                self.assertIsNotNone(answer, "cleanup exceeded deadline despite bounded commands")
                self.assertEqual(answer.returncode, 0, answer.stderr)
                self.assertNotIn(b"unexpected-signal", answer.stderr)
                self.assertEqual((foreign / "output").read_text(), "keep")
                self.assertEqual(remaining, operation == "stop_owned")

    def test_remote_deadline_names_snapshot(self):
        session = self.runner["SSHSession"]([shutil.which("sh")], "/unused", 1)
        self.addCleanup(session.close)
        session.rpc("snapshot() { sleep 1; }", 1)
        with self.assertRaises(OSError) as raised:
            session.snapshot(timeout=0.02)
        self.assertIn("snapshot", str(raised.exception))
        self.assertIn("deadline", str(raised.exception))

    def test_stale_reaper_preserves_live_foreign_symlink_and_bad_names(self):
        parent = self.directory / "claude"
        parent.mkdir()
        stale = parent / ("claude-" + "a" * 32)
        live = parent / ("claude-" + "b" * 32)
        foreign = parent / "gpt61-job"
        malformed = parent / "claude-short"
        for directory in (stale, live, foreign, malformed):
            directory.mkdir()
            (directory / "output").write_text("keep")
        link = parent / ("claude-" + "c" * 32)
        link.symlink_to(foreign, target_is_directory=True)
        self.process(42, 1, cwd=str(live))
        self.process(2, 0)
        for pid in range(100, 400):
            self.process(pid, 2)
        session = object.__new__(self.runner["SSHSession"])
        session.run_dir = "/tmp/claude/claude-" + "d" * 32
        session.boot_id = BOOT
        method = getattr(session, "reap_stale", None)
        self.assertTrue(callable(method), "admission needs guarded stale-directory recovery")
        for boot in (REBOOT, BOOT):
            with self.subTest(boot=boot):
                def rpc(script, timeout, **kwargs):
                    script = (self.remote + "\n" + script).replace(
                        "/tmp", str(self.directory)).replace("/proc/", str(self.proc) + "/")
                    answer = self.shell(script)
                    if answer.returncode:
                        raise OSError(answer.stderr.decode())
                    return answer.stdout
                session.rpc = rpc
                if boot == REBOOT:
                    with self.assertRaises(OSError):
                        method(boot, timeout=1)
                    self.assertTrue(stale.exists())
                else:
                    report = method(boot, timeout=1)
                    self.assertFalse(stale.exists())
                    self.assertEqual(report, dict(reaped=[str(stale)], stale_kept=[str(live)]))
                for directory in (live, foreign, malformed):
                    self.assertEqual((directory / "output").read_text(), "keep")
                self.assertTrue(link.is_symlink())

    def escape(self, child="sleep 1"):
        """S16-286: S16-280's run-prof.sh worked in its own mktemp -d folder with exe /bin/sh, so stop_owned
        killed each staged target while the driver survived and started the next one. Real processes."""
        tmp, outside = self.directory / "tmp", self.directory / "outside"
        run_dir = tmp / "claude" / ("claude-" + "a" * 32)
        run_dir.mkdir(parents=True)
        outside.mkdir()
        boot = self.directory / "boot_id"
        boot.write_text(BOOT + "\n")
        (run_dir / "claude-program").write_text(
            'w=$(mktemp -d "%s/w.XXXXXX") && cd "$w" || exit 1\necho $$ > ../driver\n'
            "while :; do sh -c '%s'; done\n" % (outside, child))
        remote = self.remote.replace("/tmp", str(tmp)).replace("/proc/sys/kernel/random/boot_id", str(boot))
        return remote + '\nrun_dir="%s"\nboot_id="%s"\ncd -- "$run_dir" || exit 1\n' % (run_dir, BOOT), outside

    def wait_driver(self, outside):
        marker = outside / "driver"
        for _ in range(100):
            if marker.exists() and marker.read_text().strip():
                break
            time.sleep(0.1)
        driver = int(marker.read_text())
        self.addCleanup(lambda: subprocess.run(["kill", "-9", str(driver)], stderr=subprocess.DEVNULL))
        return driver

    def assert_gone(self, pid, what):
        for _ in range(50):
            if not Path("/proc/%d" % pid).exists():
                break
            time.sleep(0.1)
        self.assertFalse(Path("/proc/%d" % pid).exists(), what + " survived stop_owned")

    @unittest.skipUnless(Path("/proc/self/status").exists(), "needs a real /proc (Linux or Cygwin)")
    def test_stop_owned_kills_launched_driver_working_outside_run_dir(self):
        script, outside = self.escape()
        # The launch shell stays in the run dir and waits, as start_job's does.
        launch = subprocess.Popen([shutil.which("sh"), "-c", "sh ./claude-program; echo $? > status"],
                                  cwd=outside.parent / "tmp" / "claude" / ("claude-" + "a" * 32),
                                  start_new_session=True)
        self.addCleanup(lambda: launch.poll() is not None or launch.kill())
        driver = self.wait_driver(outside)
        answer = self.shell(script + "stop_owned\n", timeout=60)
        self.assertEqual(answer.returncode, 0, answer.stderr)
        self.assert_gone(driver, "driver outside the run dir")

    @unittest.skipUnless(Path("/proc/self/status").exists(), "needs a real /proc (Linux or Cygwin)")
    def test_stop_owned_from_the_launching_control_shell(self):
        """S16-286 card proof P1: card_run's one persistent control shell runs start_job and later stop_owned,
        so the launch and the watchdog are children of the stopping shell's $$. They and the driver must die,
        and the stopping shell must not kill itself."""
        script, outside = self.escape()
        script += ("(trap '' HUP; sh ./claude-program; echo $? > status) > /dev/null 2>&1 < /dev/null &\n"
                   "echo $! > ../launch\n"
                   "while [ ! -s %s/driver ]; do sleep 1; done\n"
                   "stop_owned; echo \"stop=$?\"\n" % outside)
        answer = self.shell(script, timeout=90)
        self.assertIn(b"stop=0", answer.stdout, answer.stderr)
        self.assert_gone(self.wait_driver(outside), "driver outside the run dir")
        self.assert_gone(int((outside.parent / "tmp" / "claude" / "launch").read_text()), "launch shell")

    @unittest.skipUnless(Path("/proc/self/status").exists(), "needs a real /proc (Linux or Cygwin)")
    def test_progress_counts_driver_working_outside_run_dir(self):
        """S16-286 card proof P1 ended "stuck": progress counted only exe/cwd-owned processes, and the driver's
        short-lived children burn CPU outside the run dir."""
        script, outside = self.escape("i=0; while [ $i -lt 30000 ]; do i=$((i+1)); done")
        script += ("(trap '' HUP; sh ./claude-program; echo $? > status) > /dev/null 2>&1 < /dev/null &\n"
                   "while [ ! -s %s/driver ]; do sleep 1; done\n"
                   "sleep 1; progress; sleep 4; progress; stop_owned\n" % outside)
        answer = self.shell(script, timeout=120)
        self.wait_driver(outside)
        ticks = [line.split()[0] for line in answer.stdout.decode().splitlines() if line[:1].isdigit()]
        self.assertEqual(len(ticks), 2, answer.stdout + answer.stderr)
        self.assertNotEqual(ticks[0], ticks[1], "the driver's work did not count as progress")


if __name__ == "__main__":
    unittest.main()
