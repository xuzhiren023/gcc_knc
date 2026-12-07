"""Print per-result times from both card logs; retain raw worker samples in the logs."""
from collections import defaultdict
from pathlib import Path
from statistics import median
import sys

for workers, filename in enumerate(sys.argv[1:], 1):
    samples = defaultdict(dict)
    for line in Path(filename).read_text(encoding="utf-8-sig").splitlines():
        if not line.startswith("T "):
            continue
        _, rep, worker, cpu, arm, size, width, rounds, calls, ticks = line.split()
        key = (arm, int(size), int(width), int(rounds), int(rep))
        times = samples[key]
        if int(worker) in times:
            raise ValueError(f"duplicate worker at {key}")
        times[int(worker)] = int(ticks) / int(calls)
    if not samples:
        raise ValueError(f"no timing records in {filename}")
    groups = defaultdict(dict)
    for (arm,size,width,rounds,rep), times in samples.items():
        if set(times)!=set(range(workers)):
            raise ValueError(f"incomplete worker group for {arm} trial {rep}")
        groups[arm,size,width,rounds][rep] = max(times.values()) / (width*workers)
    print("workers arm bytes outputs rounds ticks/result_median min max marginal_ticks/update")
    for (arm,size,width,rounds), trials in sorted(groups.items()):
        if set(trials)!=set(range(7)):
            raise ValueError(f"incomplete trials for {arm} width {width}")
        slope = "-"
        if rounds==65:
            short = groups[arm,size,width,1]
            slope = "%.4f" % median((t-short[r])/64 for r,t in trials.items())
        ts = list(trials.values())
        print(workers,arm,size,width,rounds,"%.4f %.4f %.4f" %
              (median(ts),min(ts),max(ts)),slope)

