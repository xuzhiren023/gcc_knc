"""S15-81: card_run --pack runs compute-bound serial jobs side by side, one per core (fake transport, no card)."""
import json
import os
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_card_run as base  # noqa: E402  (FakeTransport and the CardRun fixture, not its tests)

JOBS = ["fannkuch|compute|ab 31 ./w.A ./w.B 10|fk.A:w.A fk.B:w.B",
        "clox|compute|ab -d 3 ./clox.A ./clox.B fib.lox|",
        "nbody|compute|ab 5 ./nb.A ./nb.B 1000000|",
        "fasta|compute|ab 9 ./fa.A ./fa.B|",
        "spectral|compute|ab 9 ./sp.A ./sp.B|"]


class PackTransport(base.FakeTransport):
    """Prints what tools/card_pack.sh prints: per job a begin line, its output and an end line."""
    statuses = {"fannkuch": 0, "clox": 0, "nbody": 3, "fasta": 0}  # spectral never reports

    def stage(self, run_dir, program, *, timeout, files=(), packed=False):
        super().stage(run_dir, program, timeout=timeout)
        self.files = [Path(f).name for f in files]

    def execute(self, run_dir, argv, *, timeout, card_timeout=None, cpus=None, memory_mb=None):
        if getattr(self, "interrupt", False):
            raise KeyboardInterrupt
        status = super().execute(run_dir, argv, timeout=timeout, card_timeout=card_timeout, cpus=cpus)
        self.argv, slots = list(argv), argv[1:]
        for j, line in enumerate(JOBS):
            name = line.split("|")[0]
            if name in self.statuses:
                sys.stdout.buffer.write(b"PACK begin %s cpu=%s start=100\nRUN A 0 1.5 (%s)\n"
                                        b"PACK end %s status=%d end=130\n"
                                        % (name.encode(), slots[j % len(slots)].encode(), name.encode(),
                                           name.encode(), self.statuses[name]))
        return status


class PackMode(unittest.TestCase):
    setUp = base.CardRun.setUp
    run_card = base.CardRun.run_card
    ledger_rows = base.CardRun.ledger_rows

    def pack(self, lines, mode=None, **options):
        self.transport = PackTransport()
        if mode:
            setattr(self.transport, mode, True)
        self.program = self.directory / "jobs"
        self.program.write_text("\n".join(lines) + "\n", encoding="utf8")
        return self.run_card(**dict(dict(benchmark=True, pack=4), **options))

    def test_packed_jobs_get_disjoint_cores_and_one_ledger_row_each(self):
        result = self.pack(JOBS)
        self.assertEqual(result["result_class"], "program")
        stage = next(e for e in self.transport.events if e[0] == "stage")
        self.assertEqual(stage[2].name, "card_pack.sh")  # the driver is the program
        self.assertIn("jobs", self.transport.files)
        rows = self.ledger_rows()
        parent = rows[0]
        self.assertEqual((parent["event"], parent["cores"], parent["timingValid"]), ("start", list(range(60)), True))
        self.assertEqual((rows[-1]["event"], rows[-1]["jobId"]), ("finish", parent["jobId"]))
        children = rows[1:-1]
        starts = [r for r in children if r["event"] == "start"]
        finishes = {r["packName"]: r for r in children if r["event"] == "finish"}
        self.assertEqual([r["packName"] for r in starts], [line.split("|")[0] for line in JOBS])
        self.assertEqual(set(finishes), {r["packName"] for r in starts})
        for row in children:
            self.assertEqual(row["parentJobId"], parent["jobId"])
            self.assertIs(row["timingValid"], True)
        # K = 4 disjoint slots on cores i*60/K; the fifth job waits for the second wave, on slot 0.
        self.assertEqual([r["cores"] for r in starts], [[0], [15], [30], [45], [0]])
        cpus = [r["logicalCpus"] for r in starts]
        self.assertTrue(all(len(c) == 1 and c[0] != 0 for c in cpus))  # never the card OS's CPU 0
        self.assertEqual(self.transport.argv, ["jobs"] + [str(c[0]) for c in cpus[:4]])
        self.assertEqual([finishes[n]["exit_code"] for n in ("fannkuch", "clox", "nbody")], [0, 0, 3])
        self.assertEqual(finishes["nbody"]["outcome"], "program-failure")
        self.assertEqual(finishes["spectral"]["result_class"], "infrastructure")
        self.assertEqual(result["overlapping_jobs"], [])
        out = (self.directory / "pack/clox.txt").read_text(encoding="utf8")
        self.assertIn("RUN A 0 1.5 (clox)", out)
        self.assertNotIn("fannkuch", out)
        receipt = json.loads((self.directory / "pack/clox.json").read_text())
        self.assertEqual((receipt["job_id"], receipt["parent_job_id"], receipt["core"]),
                         (starts[1]["jobId"], parent["jobId"], 15))
        self.assertEqual(len(list((self.directory / "receipts").glob("*.json"))), 1)  # only the parent's

    def assert_children_finish_first(self):
        rows = self.ledger_rows()
        starts = [r["jobId"] for r in rows if r["event"] == "start" and "parentJobId" in r]
        finishes = [r["jobId"] for r in rows if r["event"] == "finish" and "parentJobId" in r]
        self.assertEqual(sorted(finishes), sorted(starts))
        self.assertEqual(len(starts), len(JOBS))
        self.assertEqual((rows[-1]["event"], rows[-1].get("parentJobId")), ("finish", None))
        return rows

    def test_every_child_row_finishes_before_the_parent_even_when_an_output_write_fails(self):
        (self.directory / "pack/clox.txt").mkdir(parents=True)  # its output cannot be replaced
        result = self.pack(JOBS)
        self.assert_children_finish_first()
        self.assertEqual(result["result_class"], "infrastructure")
        self.assertIn("clox", result["detail"])
        self.assertTrue((self.directory / "pack/fasta.txt").is_file())

    def test_timeout_and_interrupt_finish_every_child(self):
        for mode in ("timed_out", "interrupt"):
            with self.subTest(mode=mode):
                self.ledger.write_text("", encoding="utf8")
                result = self.pack(JOBS, mode=mode)
                self.assertIn(result["result_class"], ("timeout", "infrastructure"))
                rows = self.assert_children_finish_first()
                self.assertTrue(all(r["result_class"] == "infrastructure" for r in rows[:-1] if r["event"] == "finish"))

    def test_interrupt_during_finalization_still_finishes_every_row(self):
        # S15-82: grace makes finalization longer, so a host interrupt there is likelier.
        self.transport = PackTransport()
        self.transport.cleanup = mock.Mock(side_effect=KeyboardInterrupt)
        self.program = self.directory / "jobs"
        self.program.write_text("\n".join(JOBS) + "\n", encoding="utf8")
        result = self.run_card(benchmark=True, pack=4)
        self.assertEqual(result["result_class"], "infrastructure")
        self.assertIn("interrupted", result["detail"])
        self.assert_children_finish_first()

    def test_job_not_marked_compute_bound_is_refused_before_connecting(self):
        for line in ("STREAM|memory|ab 7 ./s.A ./s.B|", "plain|ab 1 ./a ./b|", "bad name|compute|ab|"):
            with self.subTest(line=line):
                self.ledger.write_text("", encoding="utf8")
                result = self.pack(JOBS[:2] + [line])
                self.assertEqual(result["result_class"], "refused")
                self.assertEqual(self.transport.events, [])
                self.assertEqual(self.ledger_rows(), [])

    def test_pack_needs_benchmark_at_most_30_slots_and_120_jobs(self):
        cases = [(JOBS, o) for o in ({"benchmark": False}, {"pack": 31}, {"pack": 0}, {"profile": "5100"})]
        for lines, options in cases + [(["j%d|compute|ab 1|" % i for i in range(121)], {})]:
            with self.subTest(options=options, jobs=len(lines)):
                result = self.pack(lines, **options)
                self.assertEqual(result["result_class"], "refused")
                self.assertEqual(self.transport.events, [])

    def test_only_shared_paths_fall_back_to_the_main_checkout(self):
        main = self.directory.resolve()
        root = main / ".work/S15-81"
        for checkout in (main, root):  # the worktree's own copy wins
            (checkout / "tools").mkdir(parents=True)
            (checkout / "tools/own.mic").write_bytes(b"x")
        listing = self.directory / "files.txt"
        listing.write_bytes(b".work/_shared/S15-81/card/ab\r\n\r\ntools/own.mic\ntools/missing.mic\n"
                            + str(self.program).encode() + b"\n")
        here = Path(os.path.relpath(self.program))  # a relative --file in the working directory is kept
        self.assertEqual(self.runner["staged_files"]([here, Path("gone.mic")], listing, root),
                         [here, Path("gone.mic"), main / ".work/_shared/S15-81/card/ab", root / "tools/own.mic",
                          root / "tools/missing.mic", self.program])

    def test_exclusive_benchmark_mode_is_unchanged(self):
        result = self.run_card(benchmark=True)
        self.assertEqual(result["result_class"], "program")
        self.assertNotIn("packed", result)
        stage = next(e for e in self.transport.events if e[0] == "stage")
        self.assertEqual(stage[2], self.program)
        self.assertEqual(next(e for e in self.transport.events if e[0] == "execute")[2], ["argument with spaces"])
        rows = self.ledger_rows()
        self.assertEqual([r["event"] for r in rows], ["start", "finish"])
        for row in rows:
            self.assertEqual((row["cores"], row["timingValid"]), (list(range(60)), True))
            self.assertNotIn("parentJobId", row)


if __name__ == "__main__":
    unittest.main()
