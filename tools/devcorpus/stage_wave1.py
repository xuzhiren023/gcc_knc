#!/usr/bin/env python3
"""Generate the S16-146 inputs and stage linted S16-150 card arms."""
from array import array
import gzip
from pathlib import Path
from random import Random
import shutil
import struct
import sys

HERE = Path(__file__).resolve().parent
PROGRAMS = {
    "W1": ("hash.bin", "keys.bin"), "W2": ("vectors.bin",), "W3": ("bitmaps.bin",),
    "W4": ("mixed.bin",), "W5": ("images.ppm",), "W6": ("scene.yuv",),
}


def vectors(out, dim, rng):
    def vector(group):
        return [4096 * group + rng.randrange(256), *rng.randbytes(dim - 1)]

    row = struct.Struct(f"<{dim}f")
    points = [vector(i % 1000) for i in range(50000)]
    for point in points:
        out.write(row.pack(*(v / 256 for v in point)))
    for _ in range(5000):
        group = rng.randrange(1000)
        query = vector(group)
        # Groups are separated by at least 15 units in the first coordinate.
        # Within-group distances are less than sqrt(128), so this search is exact.
        nearest = sorted(range(group, len(points), 1000),
                         key=lambda i: sum((a - b)**2 for a, b in zip(points[i], query)))[:10]
        out.write(row.pack(*(v / 256 for v in query)))
        out.write(struct.pack("<10I", *nearest))


def generate(job, dest, dim):
    rng = Random(150)
    for name in PROGRAMS[job]:
        with gzip.open(dest / f"{name}.gz", "wb", compresslevel=1) as out:
            if job == "W1":
                if name == "hash.bin":
                    for _ in range(384):
                        out.write(rng.randbytes(4096) * 256)
                else:
                    for _ in range(32):
                        out.write(rng.randbytes(1 << 20))
            elif job == "W2":
                vectors(out, dim, rng)
            elif job == "W3":
                for i in range(1400):
                    base = (i % 5) << 16
                    if i % 3 == 0:
                        values = range(base + 31 * i, base + 31 * i + 16384)
                    else:
                        width = 1 << (14 if i % 3 == 1 else 20)
                        values = (base + rng.randrange(width) for _ in range(16384))
                    array("I", values).tofile(out)
            elif job == "W4":
                text = b"GCC-KNC development corpus: text and binary compression. "
                for _ in range(50 * 1024):
                    out.write((text * 64)[:3072] + rng.randbytes(1024))
            elif job == "W5":
                for _ in range(20):
                    phase = rng.randrange(256)
                    out.write(b"P6\n1024 1024\n255\n")
                    for y in range(1024):
                        out.write(bytes(c for x in range(1024) for c in
                                        ((x // 4 + phase) % 256, (y // 4 + phase) % 256,
                                         (x // 4 ^ y // 4 ^ phase) % 256)))
            elif job == "W6":
                for frame in range(32):
                    for width, height, offset in ((832, 480, 32), (416, 240, 74), (416, 240, 126)):
                        for y in range(height):
                            out.write(bytes(offset + ((x + frame * 3) // 4 ^ y // 4) % 90
                                            for x in range(width)))


def main(build, card, cases):
    for case in cases:
        job = case.split("-")[0]
        dest = card / case
        if not dest.is_dir():
            dest.mkdir(parents=True)
        generate(job, dest, int(case.split("-")[-1]) if job == "W2" else None)
        names = [f"{name}.gz" for name in PROGRAMS[job]]
        for arm in ("serial", "par60", "simde"):
            source = build / (f"{job}-simde" if arm == "simde" else job) / arm / "workload"
            if arm != "simde" or source.is_file():
                shutil.copyfile(source, dest / arm)
                names.append(arm)
        (dest / "files.txt").write_text(
            "".join(f".work/_shared/S16-150/card/{case}/{name}\n" for name in names),
            encoding="utf-8", newline="\n")
    shutil.copyfile(HERE / "wave1_card.sh", card / "wave1_card.sh")


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3:])
