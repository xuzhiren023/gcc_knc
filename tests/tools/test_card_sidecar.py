"""S16-225 card sidecars with fake transport and a local watchdog, without SSH."""
from datetime import datetime, timedelta, timezone
import io
import json
import math
import os
import re
from pathlib import Path
import shutil
import subprocess
import sys
import time
import unittest
from unittest import mock
import uuid

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_card_run as base


class SidecarTransport(base.FakeTransport):
    free_mib = 4096
    problem = None

    def snapshot(self, **options):
        return dict(super().snapshot(**options), meminfo=f"MemFree: {1024 * self.free_mib} kB\n")

    def stage(self, run_dir, program, *, timeout, files=(), packed=False):
        self.scoped_watchdog = getattr(self, "sidecar", False)
        self.staged_names = [Path(f).name for f in files]
        super().stage(run_dir, program, timeout=timeout)

    def execute(self, *args, memory_mb=None, **kwargs):
        self.main_memory, self.card_timeout = memory_mb, kwargs.get("card_timeout")
        return super().execute(*args, **kwargs)

    def start_sidecar(self, manifest, cpus, *, memory_mib, timeout):
        self.events.append(("sidecar", manifest))
        self.now += 0.25  # the start RPC takes fake time
        self.slots = list(cpus)
        assert self.lock.is_file() and self.lock.with_name("claude-admission.lock").is_file()
        if self.problem == "start":
            raise OSError("lost sidecar start connection")

    def read_sidecar(self, *, timeout, stop):
        self.events.append(("sidecar-output", stop))
        self.now += 0.5
        self.read_timeout = None if stop else timeout
        if self.problem in ("start", "read"):
            raise OSError("lost sidecar output connection")
        good = b"0.0 0 100 101 10\nanswer 42\n"
        return good if stop or self.problem == "expire" else good + b"0.1 9 100 101 12\nwrong answer"


class Sidecar(unittest.TestCase):
    setUp = base.CardRun.setUp
    run_card = base.CardRun.run_card
    ledger_rows = base.CardRun.ledger_rows
    other_start = base.CardRun.other_start
    names = base.CardRun.names
    advance = base.CardRun.advance

    def sidecar(self, *, problem=None, extra_jobs=0, **options):
        manifest = self.directory / "sidecars.txt"
        manifest.write_bytes(b"good|compute|answer 42|\nbad|compute|answer 0|\n")
        self.transport = SidecarTransport()
        self.transport.lock = self.lock
        self.transport.problem = problem
        self.transport.timed_out = problem == "main timeout"
        manifest.write_bytes(manifest.read_bytes() + b"more|compute|x|\n" * extra_jobs)
        return self.run_card(sidecar=manifest, **options)

    def test_one_exclusive_job_with_spare_cores_and_independent_results(self):
        result = self.sidecar(threads=232, memory_mb=768, sidecar_memory_mib=256)
        self.assertEqual((result["result_class"], result["exit_code"]), ("program", 0))
        self.assertEqual(result["overlapping"], "sidecar")
        self.assertEqual(len(set(self.transport.slots)), 2)
        self.assertTrue({cpu // 4 for cpu in self.transport.slots}.isdisjoint(
                        cpu // 4 for cpu in self.transport.cpus))
        jobs = result["sidecar"]
        self.assertEqual([(j["name"], j["exit_code"], j["stdout"]) for j in jobs],
                         [("good", 0, "answer 42\n"), ("bad", 9, "wrong answer")])
        start, finish = self.ledger_rows()
        self.assertEqual((start["event"], finish["event"], finish["jobId"]), ("start", "finish", start["jobId"]))
        self.assertTrue(self.transport.scoped_watchdog)
        self.assertEqual(start["cores"], sorted({cpu // 4 for cpu in self.transport.cpus + self.transport.slots}))
        self.assertEqual(start["logicalCpus"], sorted(self.transport.cpus + self.transport.slots))
        self.assertEqual(start["memoryLimitMiB"], 1280)
        delta = datetime.fromisoformat(start["expectedEnd"]) - datetime.fromisoformat(start["startTime"])
        self.assertEqual(delta.total_seconds(), 30 + 35)  # timeout plus one sidecar wave (30 s + 5 s)
        self.assertEqual((start["timingValid"], finish["timingValid"], finish["overlapping"]),
                         (False, False, "sidecar"))
        self.assertEqual([event[0] for event in self.transport.events].count("reap_stale"), 1)
        self.assertGreater(result["sidecar_launch_seconds"], 0)  # recorded for the card latency check
        self.assertGreater(result["sidecar_collect_seconds"], 0)

    def test_ledger_claims_only_our_cores_beside_a_foreign_row(self):
        now = datetime.now(timezone.utc)
        self.other_start(timingValid=False, startTime=now.isoformat(), expectedEnd=(now + timedelta(hours=1)).isoformat())
        result = self.sidecar(cores=[59], memory_mb=768, sidecar_memory_mib=256)
        self.assertEqual(result["result_class"], "program", result["detail"])
        ours = [row for row in self.ledger_rows() if row.get("project") == "gcc-knc" and row["event"] == "start"]
        self.assertEqual(len(ours), 1)
        self.assertFalse(set(ours[0]["cores"]) & set(range(40)))

    def test_expected_end_counts_every_sidecar_wave(self):
        self.sidecar(threads=232, memory_mb=768, extra_jobs=1)  # three jobs on two slots: two waves
        start = self.ledger_rows()[0]
        delta = datetime.fromisoformat(start["expectedEnd"]) - datetime.fromisoformat(start["startTime"])
        self.assertEqual(delta.total_seconds(), 30 + 2 * 35)

    def test_wait_expiry_keeps_finished_reports_and_says_why(self):
        result = self.sidecar(problem="expire", cores=[59], memory_mb=768)
        first, second = result["sidecar"]
        self.assertEqual((first["exit_code"], first["stdout"]), (0, "answer 42\n"))
        self.assertEqual((second["result_class"], second["detail"]), ("not-run", "sidecar wait expired"))

    def test_sidecars_finish_before_the_final_snapshot(self):
        self.sidecar(cores=[59], memory_mb=768)
        events = [event[0] for event in self.transport.events]
        self.assertLess(events.index("sidecar-output"), len(events) - 1 - events[::-1].index("snapshot"))

    def test_sidecar_end_marker_and_output_limit(self):
        stage = self.directory / "stage"
        (stage / "sidecars").mkdir(parents=True)
        (stage / "m.txt").write_bytes(b"one|compute|/bin/true|\n")
        (stage / "claude-watchdog.sh").write_bytes(b"exit 0\n")
        shutil.copy(base.ROOT / "tools/card_pack.sh", stage / "card_pack.sh")
        done = subprocess.run([shutil.which("sh"), "card_pack.sh", "slot", "m.txt", "1", "0", "0", "1", "1", "0"],
                              cwd=stage, capture_output=True, timeout=30,
                              env=dict(os.environ, CLAUDE_SIDECAR_TIMEOUT="5", CLAUDE_SIDECAR_BOOT="b",
                                       CLAUDE_SIDECAR_BLOCKS="8"))
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertTrue((stage / "sidecars/end.w.0.0.0").exists())
        # The 4096-byte output cap is in 512-byte BusyBox blocks and comes from the host's constant.
        session, sent = object.__new__(self.runner["SSHSession"]), []
        session.transport_timeout = 5
        session.sidecar_command = lambda body, timeout: sent.append(body)
        session.start_sidecar("m.txt", [1], memory_mib=256, timeout=30)
        self.assertIn("CLAUDE_SIDECAR_BLOCKS=8", sent[0])

    def test_a_sidecar_that_cannot_be_admitted_is_dropped_in_place(self):
        for options, reason in (({"threads": 240}, "spare core"), ({"cores": [59], "memory_mb": 2049}, "memory admission")):
            with self.subTest(options=options):
                result = self.sidecar(**options)
                self.assertEqual((result["result_class"], result["exit_code"]), ("program", 0))
                self.assertIn(reason, result["sidecar_dropped"])
                self.assertNotIn("sidecar", result)
                self.assertEqual(self.names().count("connect"), 1)  # one attempt, not a rerun
                self.assertNotIn(("sidecar", "sidecars.txt"), self.transport.events)
                self.assertEqual(self.transport.staged_names, [])  # no pack or card_pack.sh staged for a dropped sidecar
                outcome = json.loads((self.directory / "sidecars.txt.result.json").read_text())
                self.assertEqual((outcome["sidecar"], reason in outcome["sidecar_dropped"]), ([], True))

    def test_a_sidecar_that_does_not_fit_the_stage_budget_is_dropped_with_its_inputs(self):
        big = self.directory / "answer"  # the entries' program, staged with --file
        big.write_bytes(b"x" * (1536 * 1024))
        result = self.sidecar(sidecar_files=[big], max_stage_mib=1, cores=[59], memory_mb=768)
        self.assertEqual((result["result_class"], result["exit_code"]), ("program", 0))
        self.assertIn("maxStageMiB", result["sidecar_dropped"])
        self.assertEqual(self.names().count("connect"), 1)
        self.assertEqual(self.transport.staged_names, [])  # no pack, no card_pack.sh, no entry input
        outcome = json.loads((self.directory / "sidecars.txt.result.json").read_text())
        self.assertEqual(outcome["sidecar"], [])
        self.assertIn("maxStageMiB", outcome["sidecar_dropped"])

    def test_a_main_file_sharing_a_name_with_an_entry_input_stays_when_the_sidecar_drops(self):
        main = self.directory / "answer"  # the main job's own --file; the entries also run a program "answer"
        main.write_bytes(b"main")
        big = self.directory / "bigin"  # a sidecar-only input that does not fit
        big.write_bytes(b"x" * (1536 * 1024))
        result = self.sidecar(files=[main], sidecar_files=[big], max_stage_mib=1, cores=[59], memory_mb=768)
        self.assertEqual((result["result_class"], result["exit_code"]), ("program", 0))
        self.assertIn("maxStageMiB", result["sidecar_dropped"])
        self.assertEqual(self.transport.staged_names, ["answer"])  # the main file stays, the sidecar input goes

    def test_a_sidecar_file_with_the_name_of_a_different_main_file_drops_the_sidecar(self):
        main = self.directory / "answer"
        main.write_bytes(b"main")
        other = self.directory / "other" / "answer"
        other.parent.mkdir()
        other.write_bytes(b"entry")  # same name, different content: the entries would run against the main file
        result = self.sidecar(files=[main], sidecar_files=[other], cores=[59], memory_mb=768)
        self.assertEqual((result["result_class"], result["exit_code"]), ("program", 0))
        self.assertIn("different staged file", result["sidecar_dropped"])
        self.assertEqual(self.transport.staged_names, ["answer"])
        same = self.sidecar(files=[main], sidecar_files=[self.directory / "other" / ".." / "answer"], cores=[59], memory_mb=768)  # the same path stages once
        self.assertNotIn("sidecar_dropped", same)
        self.assertEqual(self.transport.staged_names.count("answer"), 1)

    def test_a_sidecar_file_without_a_sidecar_is_refused(self):
        extra = self.directory / "answer"
        extra.write_bytes(b"x")
        result = self.run_card(sidecar_files=[extra], cores=[59], memory_mb=768)
        self.assertEqual(result["result_class"], "refused")
        self.assertIn("--sidecar-file requires --sidecar", result["detail"])

    def test_a_main_job_the_stage_budget_refuses_alone_stays_refused(self):
        big = self.directory / "main-input"
        big.write_bytes(b"x" * (1536 * 1024))
        result = self.sidecar(files=[big], max_stage_mib=1, cores=[59], memory_mb=768)
        self.assertEqual(result["result_class"], "refused")
        self.assertNotIn("sidecar_dropped", result)

    def test_a_refusal_that_is_not_the_sidecars_happens_once(self):
        self.other_start(timingValid=False, cores=list(range(60)))
        self.transport = SidecarTransport()
        self.transport.lock = self.lock
        manifest = self.directory / "sidecars.txt"
        manifest.write_bytes(b"good|compute|answer 42|\n")
        with mock.patch("time.sleep", self.advance):
            result = self.run_card(sidecar=manifest, threads=8)
        self.assertEqual(result["result_class"], "refused")
        self.assertEqual((self.transport.now, self.names().count("connect")), (30, 1))  # one admission wait, one connect
        self.assertFalse((self.directory / "sidecars.txt.result.json").exists())  # nothing ran: the entries go back

    def test_refusals_of_the_sidecar_request_itself_stay_refusals(self):
        for options, reason in (({}, "declare"), ({"cores": [59], "sidecar_memory_mib": 3000}, "5632 MiB"),
                                ({"cores": [59], "benchmark": True}, "--benchmark")):
            with self.subTest(options=options):
                result = self.sidecar(**options)
                self.assertEqual(result["result_class"], "refused")
                self.assertIn(reason, result["detail"])
                self.assertFalse(self.transport.staged)
                self.assertEqual(self.ledger_rows(), [])

    def test_sidecar_transport_failures_preserve_main_result(self):
        for problem in ("start", "read"):
            with self.subTest(problem=problem):
                result = self.sidecar(threads=232, problem=problem)
                self.assertEqual((result["result_class"], result["exit_code"]), ("program", 0))
                self.assertTrue(all(job["result_class"] == "not-run" for job in result["sidecar"]))

    def test_main_timeout_cancels_sidecars_and_keeps_finished_results(self):
        result = self.sidecar(threads=232, problem="main timeout")
        self.assertEqual((result["result_class"], result["exit_code"]), ("timeout", self.runner["TIMEOUT_EXIT"]))
        events = [event[0] for event in self.transport.events]
        self.assertLess(events.index("signal_owned"), events.index("sidecar-output"))
        self.assertLess(events.index("sidecar-output"), events.index("cleanup"))
        self.assertIn(("sidecar-output", True), self.transport.events)
        self.assertEqual([(job["result_class"], job["exit_code"]) for job in result["sidecar"]],
                         [("program", 0), ("not-run", None)])

    def test_sidecars_do_not_cap_an_undeclared_main(self):
        self.transport = SidecarTransport()
        plain = self.run_card(threads=232)
        self.assertIsNone(self.transport.main_memory)
        attached = self.sidecar(threads=232)
        self.assertIsNone(self.transport.main_memory)
        self.assertIsNone(self.ledger_rows()[-2]["memoryLimitMiB"])  # start row of the attached run

    def watchdog_run(self, *slots, cwds=()):
        """A run dir with the generated watchdog rewritten for a temp tree; cwds get live `sleep` processes
        (the watchdog's process scan is limited to them). Returns (run, processes, script path, sh)."""
        run = self.directory / "claude" / ("claude-" + "a" * 32)
        for name in slots:
            (run / "sidecars" / name).mkdir(parents=True)
        run.mkdir(parents=True, exist_ok=True)
        (self.directory / "boot").write_bytes(b"test-boot\n")
        script = self.runner["watchdog_bytes"](sidecar=True)
        self.assertNotIn(b"\r", script)
        watchdog = (script.decode().replace("cd /tmp", 'cd "$TEST_TMP"').replace("/tmp/claude", "$TEST_TMP/claude")
                    .replace("/proc/sys/kernel/random/boot_id", '"$TEST_TMP/boot"')
                    .replace("> /proc/self/comm", "> /dev/null"))
        sh = shutil.which("sh")
        processes = [subprocess.Popen([sh, "-c", "echo $$; exec sleep 30"], cwd=cwd, stdout=subprocess.PIPE)
                     for cwd in cwds]
        self.addCleanup(lambda: [(proc.poll() is None and proc.kill(), proc.wait(timeout=5), proc.stdout.close())
                                 for proc in processes])
        pids = " ".join("/proc/" + proc.stdout.readline().decode().strip() for proc in processes)
        if pids:  # Exercise real identity checks and signals without scanning the workstation.
            watchdog = watchdog.replace("for proc in /proc/[0-9]*;", f"for proc in {pids};")
        (run / "watchdog.sh").write_bytes(('TEST_TMP=$(cd ../.. && pwd -P)\nset -- "$(pwd -P)" "$@"\n'
                                           + watchdog).encode())
        return run, processes, sh

    def test_slot_watchdog_kills_the_sidecar_and_spares_the_main(self):
        run = self.directory / "claude" / ("claude-" + "a" * 32)
        run, processes, sh = self.watchdog_run("w.0.0.0", "w.0.1.0",
                                               cwds=(run, run / "sidecars/w.0.0.0", run / "sidecars/w.0.1.0"))
        wrong_boot = subprocess.run([sh, "watchdog.sh", "different-boot", "0", "w.0.0.0"],
                                    cwd=run, capture_output=True, timeout=15)
        self.assertNotEqual(wrong_boot.returncode, 0)
        self.assertTrue(all(proc.poll() is None for proc in processes))
        script = (run / "watchdog.sh").read_text()
        marker = '    [ ! -e "end.$slot" ] || exit 0\n'
        self.assertIn(marker, script)  # stamp the end of the wait, which a watchdog that kills at launch never waits for
        (run / "watchdog.sh").write_text(script.replace(marker, '    echo waited > "$TEST_TMP/waited"\n' + marker))
        waited = self.directory / "waited"
        watcher = subprocess.Popen([sh, "watchdog.sh", "test-boot", "3", "w.0.0.0"], cwd=run,
                                   stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
        self.addCleanup(lambda: watcher.poll() is None and (watcher.kill(), watcher.wait(timeout=5)))
        time.sleep(1.5)  # half way through its wait: it is still waiting
        self.assertFalse(waited.exists())
        self.assertIsNone(processes[1].poll())
        self.assertEqual(watcher.wait(timeout=15), 0, watcher.stderr.read())
        self.assertTrue(waited.exists())
        self.assertIn(processes[1].wait(timeout=2), (-15, -9, 143, 137, 15 << 8, 9 << 8))
        self.assertIsNone(processes[0].poll())
        self.assertIsNone(processes[2].poll())

    def test_slot_watchdog_exits_when_its_sidecar_finishes(self):
        run, _, sh = self.watchdog_run("w.0.0.0")
        proc = subprocess.Popen([sh, "watchdog.sh", "test-boot", "60", "w.0.0.0"], cwd=run,
                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.addCleanup(lambda: proc.poll() is None and (proc.kill(), proc.wait(timeout=5)))
        self.assertIsNone(proc.poll())
        (run / "sidecars/end.w.0.0.0").write_bytes(b"")
        self.assertEqual(proc.wait(timeout=10), 0)

    WALL_CLOCK = 'date() { n=$(cat "$CLOCK" 2>/dev/null || echo 0); echo $((n + 1)) > "$CLOCK"; echo $(((n + 1) * 1000)); }' + chr(10)

    def test_slot_watchdog_counts_wall_time_not_iterations(self):
        run = self.directory / "claude" / ("claude-" + "a" * 32)
        run, children, sh = self.watchdog_run("w.0.0.0", cwds=(run / "sidecars/w.0.0.0",))
        script = (run / "watchdog.sh").read_bytes().decode()
        (run / "watchdog.sh").write_bytes((self.WALL_CLOCK + script).encode())
        done = subprocess.run([sh, "watchdog.sh", "test-boot", "600", "w.0.0.0"], cwd=run, capture_output=True,
                              timeout=20, env=dict(os.environ, CLOCK=str(self.directory / "clock")))
        self.assertEqual(done.returncode, 0, done.stderr)  # a 1000 s jump ends a 600 s wait at once

    def test_read_wait_counts_wall_time_not_iterations(self):
        run = self.directory / "run"
        (run / "sidecars").mkdir(parents=True)
        (run / "sidecars/rc.0.0").write_bytes(b"0 1 2\n")
        (run / "sidecars/out.0.0").write_bytes(b"hi")
        session = object.__new__(self.runner["SSHSession"])
        session.transport_timeout = 1
        session.sidecar_command = lambda body, timeout: subprocess.run(
            [shutil.which("sh"), "-c", self.WALL_CLOCK + body], cwd=run, capture_output=True, timeout=20,
            env=dict(os.environ, CLOCK=str(self.directory / "clock"))).stdout
        self.assertIn(b"hi", session.read_sidecar(timeout=200, stop=False))  # a 194 s wait ends at once

    def test_main_watchdog_is_a_dead_man_switch_for_host_loss(self):
        run = self.directory / "claude" / ("claude-" + "a" * 32)
        self.assertTrue(self.runner["watchdog_bytes"](sidecar=True).endswith(b'sleep "$3" || exit 95\ncleanup\n'))
        run, children, sh = self.watchdog_run("w.0.0.0", cwds=(run, run / "sidecars/w.0.0.0"))
        (run / "status").write_bytes(b"0\n")  # main finished; the host may still be collecting sidecars
        watcher = subprocess.Popen([sh, "watchdog.sh", "test-boot", "4"], cwd=run,
                                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.addCleanup(lambda: watcher.poll() is None and (watcher.kill(), watcher.wait(timeout=5)))
        time.sleep(3)  # one second before $3
        self.assertTrue(all(child.poll() is None for child in children) and run.exists())
        self.assertEqual(watcher.wait(timeout=30), 0)
        self.assertTrue(all(child.wait(timeout=5) is not None for child in children))
        self.assertFalse(run.exists())

    def read_bound(self, timeout, tt):
        session = object.__new__(self.runner["SSHSession"])
        session.transport_timeout, sent = tt, []
        session.sidecar_command = lambda body, limit: sent.append(body) or b""
        session.read_sidecar(timeout=timeout, stop=False)
        return int(re.search(r'-lt (\d+) \]', sent[0])[1])

    def test_sidecar_budgets_cover_a_one_wave_sidecar_that_ends_at_its_timeout(self):
        self.sidecar(cores=[59], memory_mb=768)
        grace = self.runner["GRACE_FACTOR"]
        self.assertEqual(self.transport.card_timeout, math.ceil(grace * 30 + 5.0 + 35 + 2 * 1.0 + 5))
        # The remote wait must outlast the sidecar's own watchdog (30 s + 5 s) by the transport margin.
        self.assertGreaterEqual(self.read_bound(self.transport.read_timeout, 1.0), 35 - 12 + 1.0)  # 12 s: the fake main run; +1.0: transport margin
        self.assertEqual(self.read_bound(41, 1), 35)

    def test_read_wait_is_bounded_remotely_below_the_ssh_deadline(self):
        run = self.directory / "run"
        (run / "sidecars").mkdir(parents=True)
        (run / "sidecars/rc.0.0").write_bytes(b"0 1 2\n")
        (run / "sidecars/out.0.0").write_bytes(b"hi")
        session = object.__new__(self.runner["SSHSession"])
        session.transport_timeout = 1
        session.sidecar_command = lambda body, timeout: subprocess.run(
            [shutil.which("sh"), "-c", body], cwd=run, capture_output=True, timeout=20).stdout
        started = time.monotonic()
        self.assertIn(b"hi", session.read_sidecar(timeout=8, stop=False))  # bound 8 - 1 - 5 = 2 s
        elapsed = time.monotonic() - started
        self.assertTrue(1 <= elapsed < 10, elapsed)  # no done marker: a 2 s whole-second bound takes over 1 s

    def test_sidecar_activity_does_not_extend_a_stuck_main(self):
        run = self.directory / "run"
        (run / "sidecars").mkdir(parents=True)
        fake_proc = self.directory / "proc"
        fake_proc.mkdir()
        (fake_proc / "status").write_bytes(b"PPid:\t17\n")
        remote = (base.ROOT / "tools/card_run_remote.sh").read_text(encoding="utf8")
        script = run / "probe.sh"
        script.write_bytes((remote.replace("for proc in /proc/[0-9]*;", "for proc in ../proc;")
                            .replace('pid_exe=$(readlink "/proc/$1/exe" 2>/dev/null)', 'pid_exe=$PWD/job')
                            .replace('pid_cwd=$(readlink "/proc/$1/cwd" 2>/dev/null)', 'pid_cwd=$PWD/sidecars/slot')
                            .replace('[ -L "/proc/$1/exe" ] || [ -L "/proc/$1/cwd" ] || return 1', ':')
                            .replace('"/proc/$1/', '"../proc/').replace('"/proc/$progress_pid/stat"', '"../proc/stat"') + '''
physical_run_dir=$PWD
guard_boot() { return 0; }
"$@"
''').encode())
        session = object.__new__(self.runner["SSHSession"])
        session.sidecar, session.transport_timeout = True, 5

        def sample(command, timeout, **options):
            with (run / "sidecars/stdout").open("ab") as out:
                out.write(b"sidecar output\n")
                (fake_proc / "stat").write_bytes(b"7 (slot) R " + b"0 " * 10 + str(out.tell()).encode() + b" 0\n")
            return subprocess.check_output([shutil.which("sh"), script.name, *command.split()],
                                           cwd=run, timeout=timeout).rstrip()

        session.rpc = sample
        clock = self.runner["time"]
        with mock.patch.object(clock, "monotonic", side_effect=[0, 2, 3]), mock.patch.object(clock, "sleep"), \
                mock.patch("sys.stderr", new_callable=io.StringIO):
            deadline = self.runner["Deadline"]("program", 2, session.progress, 2, [])
            self.assertTrue(deadline.expired())
        self.assertEqual(deadline.reason, "stuck")


if __name__ == "__main__":
    unittest.main()
