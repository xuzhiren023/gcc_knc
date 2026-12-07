"""Replay the frozen SQLite profile through the devcorpus report entry point."""
import csv
from bisect import bisect_right
from pathlib import Path
import re
import shutil
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
import s15_83
from devcorpus.profile import attribute_devcorpus, graph, natural_loops
from devcorpus.profile_report import Membership, local


class DevcorpusAttribution(unittest.TestCase):
    def test_frozen_capture(self):
        archive = s15_83.W.SHARED / "S16-64"
        raw = (archive / "card/out/SQLite-small.txt").read_text(encoding="latin1")
        timing = re.search(r"(?m)^S64 TIME one (.*)$", raw)[1]
        block = re.search(r"(?ms)^PROFILE_ACCOUNT .*?(?=^S64 )", raw)[0]
        exe = "B1__sqlite.mic"
        tick = 1.75 / 163
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for directory in ("files", "symbols"):
                (root/directory).mkdir()
            shutil.copyfile(archive/"build/knc-ser/SQLite/obj/workload", root/"symbols"/exe)
            (root/"files/order.txt").write_text("B1\n")
            ledger = root/"ledger.tsv"
            source = "sqlite-amalgamation-3460100/src/../sqlite3.c"
            locations = [(79570, 5), (79683, 1), (79683, 4)]
            ledger.write_text("program\tfile\tline\tcol\n" + "".join(
                f"B1\t{source}\t{line}\t{col}\n" for line, col in locations))
            # Adapt the archived one-launch timing to the screen envelope. All PCs are original.
            wall, cpu = (field.split('=')[1] for field in timing.split()[:2])
            plain = f"LAUNCH plain {timing}\nTARGET {exe} {wall} {cpu}\n"
            capture = root/"screen.log"
            capture.write_text("BEGIN ATTR B1 screen\n" + plain*3 + f"LAUNCH sample {timing}\nPROFILE_TARGET {exe}\n"
                               + block.replace("/bin.one", "/"+exe) + "PROFILE_SAMPLER_COMPLETE\nEND ATTR B1 screen\n")
            s15_83.main(["--ledger", str(ledger), "--output-root", str(root), "collect", str(capture)])
            with (root/"regions.tsv").open() as f:
                rows = list(csv.DictReader(f, delimiter="\t"))
            with (root/"loop-seconds.tsv").open() as f:
                loops = list(csv.DictReader(f, delimiter="\t"))
        self.assertAlmostEqual(sum(float(r["exclusive_cpu_s"]) for r in rows), 1.75)
        # Each ledger key survives. Only the extra line-level row owns the shared tick.
        self.assertCountEqual([(r["program"], r["file"], r["line"], r["col"]) for r in loops],
                              [("B1", source, str(line), str(col)) for line, col in locations] +
                              [("B1", source, "79683", "")])
        for r in loops:
            if r["line"] == "79683":
                self.assertEqual(r["status"], "line ambiguous")
                for field in ("exclusive_cpu_s", "inclusive_cpu_s"):
                    if r["col"]:
                        self.assertEqual(r[field], "")
                    else:
                        self.assertAlmostEqual(float(r[field]), tick)
        for field in ("exclusive_cpu_s", "inclusive_cpu_s"):
            self.assertAlmostEqual(sum(float(r[field] or 0) for r in loops),
                                   sum(float(r[field]) for r in rows if r["file"]))
        libc = {r["symbol"]: r for r in rows if r["dso"] == "libc-2.21.so"}
        # Five hidden copy ticks join the 13 exported str/mem ticks; two are allocator internals.
        for cls, n in (("L0 str/mem", 18), ("L0 malloc", 2), ("L0 I/O", 1), ("L0 libc unexported", 0)):
            with self.subTest(libc_class=cls):
                self.assertAlmostEqual(sum(float(r["exclusive_cpu_s"]) for r in rows
                                           if r["dso"] == "libc-2.21.so" and r["class"] == cls), n*tick)
        for symbol, n in (("memcpy", 4), ("memmove", 5), ("memset", 2), ("memcmp", 2)):
            self.assertEqual(libc[symbol]["class"], "L0 str/mem")
            self.assertAlmostEqual(float(libc[symbol]["exclusive_cpu_s"]), n*tick)
        caller, = [r for r in rows if r["symbol"] == "balance" and r["line"] == "79570"]
        self.assertAlmostEqual(float(caller["inclusive_cpu_s"]) - float(caller["exclusive_cpu_s"]), 5*tick)
        # sqlite3LocateCollSeq has four direct callers. None sampled or earned unique-caller credit.
        self.assertFalse({"analyzeOneTable", "sqlite3CreateIndex", "sqlite3GenerateConstraintChecks", "yy_reduce.isra.0"}
                         & {r["symbol"] for r in rows})

    def test_frozen_control_flow(self):
        # S3 enters at the multiply, skipping fxch on its first iteration.
        # B4 can return directly to the opcode load despite its switch at 0x41d1da.
        cases = [("S3", "__mathfunc_MOD_poly", 0x422c92, 0x422c90, 0x422ca2),
                 ("B4", "_pcre2_find_bracket_8", 0x41d1c8, 0x41d21a, 0x41d248)]
        for job, fn, header, inside, outside in cases:
            with self.subTest(function=fn):
                image = s15_83.W.SHARED/"S16-149/symbols"/f"{job}__{job}-serial.mic"
                starts, names, _, branches, sizes, _ = graph(image)
                start = starts[names.index(fn)]
                loops = [(body, bounds) for h, _, body, bounds in natural_loops(start, start+sizes[start], branches[fn])
                         if h == header]
                self.assertTrue(any(bounds[bisect_right(bounds, inside)-1] in body for body, bounds in loops))
                self.assertFalse(any(bounds[bisect_right(bounds, outside)-1] in body for body, bounds in loops))

    def test_b7_find_greater_or_equal(self):
        name = "B7__B7-serial.mic"
        image = s15_83.W.SHARED/"S16-149/symbols"/name
        fn = "_ZNK7leveldb8SkipListIPKcNS_8MemTable13KeyComparatorEE18FindGreaterOrEqualERKS2_PPNS5_4NodeE"
        # Two bins from the frozen B7 screen. 0x418825 is in the enclosed multi-entry
        # component; 0x418851 is also in the smaller natural loop headed by 0x418843.
        capture = (f"PROFILE_ACCOUNT samples=16 overflow=0\n00400000-0044a000 r-xp 00000000 00:0c 1 /{name}\n"
                   "S83P 12 418825\nS83P 4 418851\n")
        # Distinct fixture keys for the DWARF source lines at the two loop headers.
        outer = ("B7", "skiplist.h", 267, 5)
        inner = ("B7", "skiplist.h", 272, 7)
        keys = {(fn, "skiplist.h", k[2]): k for k in (outer, inner)}
        rows = attribute_devcorpus("B7", capture, {name: image}, keys, 1.0)
        self.assertEqual({(r["symbol"], r["loop"]): r["exclusive_s"] for r in rows if r["exclusive_s"]},
                         {(fn, outer): 0.75, (fn, inner): 0.25})

    def test_b8_wc_switch_loop(self):
        stage = s15_83.W.SHARED/"S16-149"
        name = "B8__B8-wc-serial.mic"
        screen = (stage/"results/B8.screen").read_text(encoding="latin1")
        capture = screen.split(f"PROFILE_TARGET {name}\n", 1)[1].split("PROFILE_SAMPLER_COMPLETE", 1)[0]
        key = ("B8", "coreutils-9.12/coreutils-9.12/src/wc.c", 671, 18)
        rows = attribute_devcorpus("B8", capture, {name: stage/"symbols"/name},
                                   {("wc", "wc.c", 671): key}, 1.0)
        # Of 103 ticks, 91 are in the header through the latch, nine in the switch cases, three in libc.
        keyed = sum(r["exclusive_s"] for r in rows if r["symbol"] == "wc" and r["loop"] == key)
        self.assertAlmostEqual(keyed, 100 / 103)

    def test_head_and_latch_keys(self):
        image = s15_83.W.SHARED/"S16-64/build/knc-ser/SQLite/obj/workload"
        # One PC at the archived balance_nonroot call in balance, between the two anchors.
        capture = "PROFILE_ACCOUNT samples=1 overflow=0\n00400000-0057e000 r-xp 00000000 00:0c 1 /bin.one\nS83P 1 4d9a8e\n"
        for head_col, latch_col, expected in [("", 5, (79681, 5)), (5, "", (79570, 5)), (5, 7, None)]:
            with self.subTest(head=head_col, latch=latch_col):
                keys = {("balance", "sqlite3.c", line): ("B1", "sqlite3.c", line, col)
                        for line, col in [(79570, head_col), (79681, latch_col)]}
                rows = attribute_devcorpus("B1", capture, {"bin.one": image}, keys, 1.0)
                sample, = [r for r in rows if r["exclusive_s"]]
                self.assertEqual(sample["symbol"], "balance")
                self.assertEqual(sample["loop"], ("B1", "sqlite3.c", *expected) if expected else None)

    def test_staged_paths(self):
        with self.subTest(path="doubled drive"):
            path = "C:/staged/build/source/src/io/tree.cpp"
            self.assertEqual(local("/old/build/" + path), local(path))
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for source, path in (
                ("<compiler>/k1om-mpss-linux/include/c++/vector",
                 "/staged/gcc-knc-16.2.0-s17b-pre-entry/k1om-mpss-linux/include/c++/vector"),
                ("LightGBM-complete_source_code_tar_gz/src/io/tree.cpp", "/staged/build/source/src/io/tree.cpp"),
            ):
                with self.subTest(path=path):
                    membership = Membership([(source, 7, 2)], "C6", "lightgbm", root)
                    self.assertEqual(membership.lookup("loop", path, 7), ("C6", source, 7, 2))
            tail = "src/nvector/serial/nvector_serial.c"
            arkode = f"arkode-6.9.0/arkode-6.9.0/{tail}"
            cvode = f"cvode-7.9.0/cvode-7.9.0/{tail}"
            membership = Membership([(arkode, 7, 2), (cvode, 7, 2)], "S7", "sundials", root)
            self.assertEqual(membership.lookup("loop", f"/staged/build/arkode/source/{tail}", 7),
                             ("S7", arkode, 7, 2))

    def test_unreadable_source(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = "source/examples/ex1.cpp"
            original = root/"S/S6/build"/source
            staged = root/"staged"/source
            for path in (original, staged):
                path.parent.mkdir(parents=True)
                path.touch()
            membership = Membership([(source, 7, 2)], "S6", "mfem", root)
            with patch.object(Path, "read_bytes", side_effect=PermissionError(original)):
                self.assertEqual(membership.lookup("loop", staged.as_posix(), 7), ("S6", source, 7, 2))
            self.assertEqual(len(membership.unreadable), 1)


if __name__ == "__main__":
    unittest.main()
