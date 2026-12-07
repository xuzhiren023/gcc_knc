"""S16-227 sidecar queue attachment: the main line is never lost or changed except by --sidecar."""
import json
import shlex
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest
from unittest import mock

TOOL = Path(__file__).resolve().parents[2] / "tools/card_sidecar_attach.py"
MAIN = "python tools/card_run --config {cfg} --threads 8 --file {d}/a.bin {d}/prog arg > log.txt 2>&1"


# The tool refuses Cygwin Python (msvcrt queue lock), so approve's Cygwin card step skips this
# class; tools/check t0 runs it under the Windows Python.
@unittest.skipIf(sys.platform == "cygwin", "card_sidecar_attach runs under the Windows Python only")
class Attach(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp())
        self.addCleanup(__import__("shutil").rmtree, self.dir, True)
        self.queue = self.dir / "q"
        (self.dir / "q.files").mkdir()
        self.cfg = self.dir / "card.json"
        helpers = {key: str(self.dir / key) for key in ("pinHelper", "unpackHelper", "transferHelper")}
        for path in helpers.values():
            Path(path).write_bytes(b"h" * 1000)  # small helpers, so the stage budget is the test's own
        self.helpers = helpers
        self.cfg.write_text(json.dumps({"memoryMB": 1024, **helpers}))
        self.receipt = self.dir / "receipt.json"
        (self.dir / "a.bin").write_bytes(b"main")
        (self.dir / "prog").write_bytes(b"main")

    def tool(self, *args):
        done = self.run_tool(*args)
        done.stdout, done.stderr = done.stdout.decode("utf8"), done.stderr.decode("utf8", "replace")
        return done

    def run_tool(self, *args):
        return subprocess.run([sys.executable, str(TOOL), str(self.queue), *args], capture_output=True,
                              timeout=60, cwd=self.dir)

    def line(self, extra=""):
        return MAIN.format(cfg=self.cfg.as_posix(), d=self.dir.as_posix()).replace("--threads", extra + "--receipt %s --threads" % self.receipt.as_posix())

    def entry(self, name, program=None):
        (self.dir / "q.files" / (program or name)).write_bytes(b"x")
        return "%s|compute|%s 1|" % (name, program or name)

    def add(self, *names):
        for n in names:
            done = self.tool(self.entry(n), "--append")
            self.assertEqual(done.returncode, 0, done.stderr)

    def rows(self, suffix=""):
        p = self.dir / ("q" + suffix)
        rows = p.read_bytes().split(b"\n")[:-1] if p.exists() else []
        return rows if suffix else [r.split(b"\t", 1)[1] for r in rows]  # queue rows are ID<TAB>ENTRY

    def finish(self, sidecar, pack=None):
        """What the card_run that carried the pack writes beside it."""
        pack = pack or next((self.dir / "q.claims").glob("*.pack"))
        Path(str(pack) + ".result.json").write_text(json.dumps({"pack": pack.name, "sidecar": sidecar}))

    def test_attaches_entries_byte_exact_and_leaves_the_rest(self):
        self.add(*"abcdefghij")
        line = self.line()
        out = self.tool(line).stdout.strip()
        self.assertTrue(out.startswith("python tools/card_run --sidecar "), out)
        self.assertTrue(out.endswith(line[len("python tools/card_run "):]))
        pack = next((self.dir / "q.claims").glob("*.pack")).read_bytes()
        self.assertNotIn(b"\r", pack)
        self.assertEqual(len(pack.splitlines()) + len(self.rows()), 10)
        self.assertIn(b"a|compute|a 1|\n", pack)

    def test_exception_path_prints_the_line_unchanged(self):
        self.add("a")
        for line in (self.line().replace("--threads 8", "--bogus 1 --threads 8"),
                     MAIN.format(cfg=(self.dir / "missing.json").as_posix(), d=self.dir.as_posix())):
            done = self.tool(line)
            self.assertEqual((done.returncode, done.stdout.strip()), (0, line))
        self.assertEqual(self.rows(), [b"a|compute|a 1|"])
        self.queue.unlink()
        self.queue.mkdir()  # an unreadable queue
        self.assertEqual(self.tool(self.line()).stdout.strip(), self.line())

    def test_bad_entry_is_refused_at_append_and_rejected_later_without_blocking(self):
        self.assertNotEqual(self.tool("x|compute|missing 1|", "--append").returncode, 0)
        self.assertNotEqual(self.tool("x|compute\r|y|", "--append").returncode, 0)
        self.assertEqual(self.rows(), [])
        self.add("a")
        (self.dir / "q.files/a").unlink()  # fails validation after it was queued
        self.add("b")
        out = self.tool(self.line()).stdout
        self.assertIn("--sidecar", out)
        self.assertIn(b"missing input", self.rows(".rejects")[0])
        self.assertEqual(len(list((self.dir / "q.claims").glob("*.pack"))), 1)

    def test_refused_pack_is_requeued_once_then_rejected(self):
        self.add("a")
        self.assertIn("--sidecar", self.tool(self.line()).stdout)  # card_run never wrote a result: it was refused
        self.assertIn("--sidecar", self.tool(self.line()).stdout)  # settled and requeued once, attached again
        self.assertEqual(self.tool(self.line()).stdout.strip(), self.line())  # not run again: rejected
        self.assertEqual(self.rows(), [])
        self.assertEqual(self.rows(".rejects")[0].split(b"	")[0], b"a|compute|a 1|")
        self.assertEqual(list((self.dir / "q.claims").glob("*")), [])

    def test_ran_entries_are_settled_from_the_receipt(self):
        self.add("a", "b")
        self.tool(self.line())
        self.finish([{"name": "a", "exit_code": 0}, {"name": "b", "exit_code": None}])
        self.tool("--settle")
        self.assertEqual(self.rows(), [b"b|compute|b 1|"])

    def test_lock_timeout_leaves_the_line_and_no_marker(self):
        self.add("a")
        sys.path.insert(0, str(TOOL.parent))
        import card_sidecar_attach as tool
        with tool.locked(self.dir / "q.lock", 1):
            done = self.tool(self.line(), "--lock-timeout", "0.3")
            self.assertEqual((done.returncode, done.stdout.strip()), (0, self.line()))
        self.assertEqual(self.rows(), [b"a|compute|a 1|"])
        self.assertFalse((self.dir / "q.claims").exists())
        self.assertEqual(self.tool(self.line()).returncode, 0)  # the lock is free again

    def test_nothing_attaches_to_timing_empty_or_full_lines(self):
        self.assertEqual(self.tool(self.line()).stdout.strip(), self.line())  # empty queue
        self.add("a")
        for line in (self.line("--benchmark "), self.line().replace("--threads 8", "--threads 240")):
            self.assertEqual(self.tool(line).stdout.strip(), line)
        self.assertEqual(self.rows(), [b"a|compute|a 1|"])

    def test_entry_files_that_collide_with_the_main_job_stay_queued(self):
        self.add("a")
        (self.dir / "q.files/a.bin").write_bytes(b"x")
        self.assertEqual(self.tool("a2|compute|a.bin 1|", "--append").returncode, 0)
        out = self.tool(self.line()).stdout
        self.assertEqual(self.rows(), [b"a2|compute|a.bin 1|"])
        self.assertIn("--sidecar", out)

    def test_skips_pack_profile_and_undeclared_cores_and_adds_entry_files(self):
        self.add("a")
        for line in (self.line("--pack 2 "), self.line("--profile 3100 "),
                     self.line().replace("--threads 8 ", "")):
            self.assertEqual(self.tool(line).stdout.strip(), line)
        out = shlex.split(self.tool(self.line()).stdout)
        files = [out[i + 1] for i, t in enumerate(out) if t == "--sidecar-file"]
        self.assertIn((self.dir / "q.files/a").as_posix(), files)
        self.assertEqual([t for t in out if t == "--file"], ["--file"])  # the main job's own --file stays alone

    def test_settle_runs_inside_attach_and_ignores_the_shared_receipt(self):
        self.add("a")
        self.tool(self.line())
        # A shared receipt that says a ran must not matter: only this pack's own result file counts.
        self.receipt.write_text(json.dumps({"sidecar_pack": "x", "sidecar": [{"name": "a", "exit_code": 0}]}))
        out = self.tool(self.line()).stdout  # settle inside attach requeues a, which attaches again
        self.assertIn("--sidecar", out)
        self.assertEqual(len(list((self.dir / "q.claims").glob("*.pack"))), 1)

    def test_hand_settle_skips_a_claim_that_may_still_be_running(self):
        self.add("a")
        self.tool(self.line())
        self.tool("--settle")
        self.assertEqual(self.rows(), [])
        self.assertEqual(len(list((self.dir / "q.claims").glob("*.pack"))), 1)
        self.finish([{"name": "a", "exit_code": 0}])
        self.tool("--settle")
        self.assertEqual(list((self.dir / "q.claims").glob("*")), [])

    def test_main_line_cannot_be_refused_for_size_or_reserved_names(self):
        self.assertNotEqual(self.tool(self.entry("r", "card_pack.sh"), "--append").returncode, 0)
        self.assertNotEqual(self.tool(self.entry("r", "claude-unpack"), "--append").returncode, 0)
        self.cfg.write_text(json.dumps({"memoryMB": 1024, "maxStageMiB": 2, **self.helpers}))
        self.add("small")
        (self.dir / "q.files/big").write_bytes(b"x" * (3 << 20))
        self.assertEqual(self.tool("big|compute|big 1|", "--append").returncode, 0)
        out = self.tool(self.line()).stdout
        self.assertIn("--sidecar", out)
        self.assertEqual(self.rows(), [b"big|compute|big 1|"])  # too big to stage beside the main job: stays queued

    def faulty(self, tool, fail):
        real = tool.publish

        def publish(path, data):
            if fail(path):
                raise OSError("held open by another process")
            return real(path, data)
        return mock.patch.object(tool, "publish", publish)

    def test_crash_in_attach_after_the_claim_loses_no_row(self):
        self.add("a", "b")
        sys.path.insert(0, str(TOOL.parent))
        import card_sidecar_attach as tool
        seen = []

        def at_commit(path):  # the committed rewrite of the claim, after the queue lost the rows
            seen.append(path.name)
            return path.suffix == ".json" and len(seen) > 0 and self.rows() == [] and path.exists()
        with self.faulty(tool, at_commit), mock.patch.object(tool, "readd", side_effect=OSError("down too")):
            with self.assertRaises(OSError):
                tool.attach(self.queue, self.line())
        self.assertEqual(len(list((self.dir / "q.claims").glob("*.pack"))), 1)  # the claim survived the crash
        self.assertEqual(self.rows(), [])
        self.assertIn("--sidecar", self.tool(self.line()).stdout)  # the next attach restores, then attaches again
        self.tool("--settle")
        self.assertEqual(self.rows().count(b"a|compute|a 1|") + self.rows().count(b"b|compute|b 1|"), 0)
        self.assertEqual(sorted(json.loads(c.read_text())["rows"][0][1] for c in (self.dir / "q.claims").glob("*.json")
                                if not c.name.endswith("result.json")), ["a|compute|a 1|"])

    def test_queue_publish_failure_in_attach_keeps_every_row_once(self):
        self.add("a", "b")
        sys.path.insert(0, str(TOOL.parent))
        import card_sidecar_attach as tool
        with self.faulty(tool, lambda path: path == self.queue):
            with self.assertRaises(OSError):
                tool.attach(self.queue, self.line())
        self.assertEqual(self.rows(), [b"a|compute|a 1|", b"b|compute|b 1|"])
        self.assertEqual(list((self.dir / "q.claims").glob("*")), [])

    def test_crash_in_settle_neither_loses_nor_doubles_a_row(self):
        self.add("a")
        self.tool(self.line())
        sys.path.insert(0, str(TOOL.parent))
        import card_sidecar_attach as tool
        with self.faulty(tool, lambda path: path == self.queue):
            with self.assertRaises(OSError):
                tool.settle(self.queue)
        self.assertEqual(self.rows(), [])
        tool.settle(self.queue)
        tool.settle(self.queue)
        self.assertEqual(self.rows(), [b"a|compute|a 1|"])

    def test_replay_after_the_requeue_but_before_the_settling_file_goes_adds_no_second_row(self):
        self.add("a")
        self.tool(self.line())
        sys.path.insert(0, str(TOOL.parent))
        import card_sidecar_attach as tool
        settling = next((self.dir / "q.claims").glob("*.json")).with_suffix(".settling")
        real = Path.unlink

        def crash(path, *args, **kwargs):
            if path.suffix == ".settling":
                raise OSError("crash")
            return real(path, *args, **kwargs)
        with mock.patch.object(Path, "unlink", crash):
            with self.assertRaises(OSError):
                tool.settle(self.queue)
        self.assertEqual(self.rows(), [b"a|compute|a 1|"])  # requeued, the plan still on disk
        self.assertTrue(settling.exists())
        tool.settle(self.queue)
        self.assertEqual(self.rows(), [b"a|compute|a 1|"])

    def test_line_breaks_other_than_newline_are_refused_at_append_anywhere_in_the_entry(self):
        (self.dir / "q.files/x").write_bytes(b"x")
        for char in "\x0b\x0c\x1c\x1d\x1e\x85\u2028\u2029\t":
            for entry in ("x|compute|x 1%s2|", "x|compute|x 1|x%s:y", "x|compute|x 1|x:y%s"):
                with self.subTest(char=repr(char), entry=entry):
                    self.assertNotEqual(self.tool(entry % char, "--append").returncode, 0)
        self.assertEqual(self.rows(), [])

    def test_a_requeued_row_survives_another_row_still_queued(self):
        self.add("a")
        (self.dir / "q.files/m").write_bytes(b"x")
        self.assertEqual(self.tool("m|memory|m 1|", "--append").returncode, 0)
        self.tool(self.line())  # a is attached, m (another class) stays queued
        self.finish([])
        self.tool("--settle")
        self.assertEqual(sorted(self.rows()), [b"a|compute|a 1|", b"m|memory|m 1|"])

    def test_legacy_rows_without_ids_get_fresh_ids_in_attach(self):
        self.entry("a")
        self.queue.write_bytes(b"a|compute|a 1|\na|compute|a 1|\n")  # two identical rows from before ids
        self.tool(self.line())  # attaches one of them
        self.assertEqual(len(self.rows()), 1)
        self.finish([])
        self.tool("--settle")
        self.assertEqual(self.rows(), [b"a|compute|a 1|"] * 2)  # the requeued row is not taken for the queued one

    def test_legacy_rows_without_ids_get_fresh_ids_in_a_hand_settle(self):
        row = "a|compute|a 1|"
        claims = self.dir / "q.claims"
        claims.mkdir()
        (claims / "sidecar-x.json").write_text(json.dumps(dict(time=0, committed=True, rows=[[row, row]])))  # an old claim
        (claims / "sidecar-x.pack").write_bytes(b"")
        self.finish([], claims / "sidecar-x.pack")
        self.queue.write_bytes(b"a|compute|a 1|\n")  # an identical legacy row still queued
        self.tool("--settle")
        self.assertEqual(self.rows(), [b"a|compute|a 1|"] * 2)

    def test_the_claim_is_durable_before_the_queue_loses_the_rows(self):
        self.add("a")
        sys.path.insert(0, str(TOOL.parent))
        import card_sidecar_attach as tool
        order = []
        real = tool.publish

        def publish(path, data):
            order.append("queue" if path == self.queue else path.suffix)
            return real(path, data)
        with mock.patch.object(tool, "publish", publish):
            tool.attach(self.queue, self.line())
        self.assertLess(order.index(".json"), order.index("queue"))

    def test_the_stage_overhead_decides_how_much_fits(self):
        for key in ("pinHelper", "transferHelper"):
            Path(self.helpers[key]).write_bytes(b"h" * (300 * 1024))  # overhead at least 0.3 MiB of the 2 MiB
        self.cfg.write_text(json.dumps({"memoryMB": 1024, "maxStageMiB": 2, **self.helpers}))
        for size, fits in ((1200 * 1024, True), (1900 * 1024, False)):  # over 1 MiB, and over 2 MiB less the overhead
            with self.subTest(size=size):
                (self.dir / "q.files/big").write_bytes(b"x" * size)
                self.assertEqual(self.tool("big|compute|big 1|", "--append").returncode, 0)
                self.assertEqual("--sidecar" in self.tool(self.line()).stdout, fits)
                self.queue.write_bytes(b"")
                __import__("shutil").rmtree(self.dir / "q.claims", True)

    def test_non_ascii_line_is_printed_unchanged(self):
        line = self.line() + " --unknown-é"
        self.assertEqual(self.run_tool(line).stdout.decode("utf8").strip(), line)


if __name__ == "__main__":
    unittest.main()
