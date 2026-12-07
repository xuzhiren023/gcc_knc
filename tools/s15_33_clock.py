"""S15-33 (bandwidth P5): stage the clock-sensitivity card jobs and apply the decision rule.

  python tools/s15_33_clock.py stage
  python tools/s15_33_clock.py decide [--throttle-seen]   (reads .work/_shared/S15-33/out/{A1,B,A2}.{out,json})

The rule is docs/research/s15-33-clock-sensitivity.md "Decision rule"; it was written before any run.
B is the block at the toggled Turbo mode, A1/A2 the blocks at the recorded mode before and after."""
import argparse
import json
import re
import shutil
import statistics
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PROJECT = ROOT.parent.parent if ROOT.parent.name == '.work' else ROOT
SHARED = PROJECT / '.work/_shared'
STAGE = SHARED / 'S15-33'

DRIFT_MAX = 0.02    # |A2/A1 - 1| above this: that workload is unstable, no verdict
TIMING_MAX = 0.01   # host/card elapsed ratio: A1-A2 drift limit, and the change that triggers correction
DF_MIN = 0.04       # smallest effective core-clock change (C12 FMA rate) that counts as two operating points
KILL_E = 0.25       # elasticity at or below this: the core-clock explanation for that workload is killed
BOUND_E = 0.60      # elasticity at or above this: that workload is core-clock bound
GO_GAIN = 0.05      # a GO needs one release workload (GEMV int8/fp32 or FMA) this much faster at B
SLOWER_MAX = 0.02   # a GO needs every workload no more than this much slower at B
FREQ_DIP_KHZ = 50000  # a membw-phase cpufreq sample this far below the phase's modal value: possible throttle
WORKLOADS = ('read', 'write', 'gemv_int8', 'gemv_fp32', 'c12_stream', 'fma')
RELEASE = ('gemv_int8', 'gemv_fp32', 'fma')


def parse_block(text, host_seconds):
    """Rates (decimal GB/s; FMA GFLOP/s), reported cpufreq kHz per phase, card and host elapsed seconds."""
    rates, khz, fma, clock, phase = {}, {}, [], {}, None
    for line in text.splitlines():
        line = line.strip()
        if m := re.match(r'CLOCK (start|end)=([\d.]+)', line):
            clock[m.group(1)] = float(m.group(2))
        elif m := re.match(r'PHASE (\S+) start=', line):
            phase = m.group(1)
        elif line.startswith('{"kind":"result"'):
            rec = json.loads(line)
            if not rec.get('valid'):
                raise ValueError('invalid membw result in phase %s' % phase)
            name = 'gemv_' + rec['format'] if rec['workload'] == 'gemv' else rec['workload']
            rates[name] = rec['median_GBs']
        elif m := re.match(r'phase index=\d+ name=(fma|stream) .*?\bwork=([\d.]+)', line):
            if m.group(1) == 'fma':
                fma.append(float(m.group(2)))
            else:
                rates['c12_stream'] = float(m.group(2))
        elif m := re.match(r'SAMPLE \S+ phase=(\S+) khz=(\d+)', line):
            khz.setdefault(m.group(1), []).append(int(m.group(2)))
    if fma:
        rates['fma'] = statistics.mean(fma)
    if 'c12' in khz:
        for w in ('fma', 'c12_stream'):
            khz.setdefault(w, khz['c12'])
    return {'rates': rates, 'khz': khz, 'card_seconds': clock['end'] - clock['start'],
            'host_seconds': host_seconds}


def modal(values):
    return statistics.mode(values) if values else None


def decide(a1, b, a2, throttle_seen=False):
    out = {'status': 'ok', 'timing': 'valid', 'verdicts': {}, 'ratios': {}, 'go': False, 'notes': []}
    missing = [w for w in WORKLOADS if not all(w in x['rates'] for x in (a1, b, a2))]
    if missing:
        out.update(status='invalid', notes=['missing results: ' + ', '.join(missing)])
        return out
    r1, r2, rb = (x['host_seconds'] / x['card_seconds'] for x in (a1, a2, b))
    if abs(r2 / r1 - 1) > TIMING_MAX:
        out.update(status='timing-unstable', timing='unstable')
        return out
    r_rel = rb / ((r1 + r2) / 2)
    if abs(r_rel - 1) > TIMING_MAX:
        out['timing'] = 'corrected'
        out['notes'].append('card clock rate changed by %+.2f%%; B rates corrected from host time'
                            % (100 * (1 / r_rel - 1)))
    for w in WORKLOADS:
        a = (a1['rates'][w] + a2['rates'][w]) / 2
        out['ratios'][w] = b['rates'][w] / a / r_rel
    df = out['ratios']['fma'] - 1
    out['df'] = df
    if abs(df) < DF_MIN:
        out['status'] = 'no-distinct-point'
        return out
    fa, fb = modal(a1['khz'].get('fma', [])), modal(b['khz'].get('fma', []))
    tracks = bool(fa and fb and abs(fb / fa - 1 - df) <= 0.02)
    if not tracks:
        out['notes'].append('reported cpufreq does not track the FMA clock change; every workload assumed at df')
    for w in WORKLOADS:
        if abs(a2['rates'][w] / a1['rates'][w] - 1) > DRIFT_MAX:
            out['verdicts'][w] = 'unstable'
            continue
        dw = df
        if tracks and w != 'fma':
            ka, kb = modal(a1['khz'].get(w, [])), modal(b['khz'].get(w, []))
            dw = kb / ka - 1 if ka and kb else df
            if abs(dw) < DF_MIN:
                out['verdicts'][w] = 'clock-unchanged'
                continue
        e = (out['ratios'][w] - 1) / dw
        out['verdicts'][w] = 'killed' if e <= KILL_E else 'supported' if e >= BOUND_E else 'partial'
    stable = all(v != 'unstable' for v in out['verdicts'].values())
    gain = any(out['ratios'][w] - 1 >= GO_GAIN for w in RELEASE)
    slower = any(r < 1 - SLOWER_MAX for r in out['ratios'].values())
    dips = [w for x in (a1, b, a2) for w in WORKLOADS[:4]
            if len(x['khz'].get(w, [])) > 2 and min(x['khz'][w][2:]) < modal(x['khz'][w]) - FREQ_DIP_KHZ]
    out['throttle'] = 'seen' if throttle_seen else 'possible' if dips else 'none'
    if dips:
        out['notes'].append('cpufreq dipped during: ' + ', '.join(sorted(set(dips))))
    out['go'] = stable and gain and not slower and out['throttle'] == 'none'
    return out


def stage():
    STAGE.mkdir(exist_ok=True)
    (STAGE / 'out').mkdir(exist_ok=True)
    shutil.copyfile(ROOT / 'tools/s15_33_clockblock.sh', STAGE / 'clockblock.sh')
    for src in (SHARED / 'S11-05/membw.mic', SHARED / 'S14-54/knc-char.mic'):
        shutil.copyfile(src, STAGE / src.name)
    print('staged', ', '.join(sorted(p.name for p in STAGE.iterdir())), 'in', STAGE)


def main():
    p = argparse.ArgumentParser()
    p.add_argument('step', choices=('stage', 'decide'))
    p.add_argument('--throttle-seen', action='store_true',
                   help='MicSmc --pthrottle/--tthrottle showed an active state or a changed count at any block')
    a = p.parse_args()
    if a.step == 'stage':
        return stage()
    blocks = []
    for label in ('A1', 'B', 'A2'):
        host = json.loads((STAGE / 'out' / (label + '.json')).read_text())['card_minutes'] * 60
        blocks.append(parse_block((STAGE / 'out' / (label + '.out')).read_text(errors='replace'), host))
        print(label, 'card %.1f s host %.1f s' % (blocks[-1]['card_seconds'], host),
              {w: round(v, 2) for w, v in blocks[-1]['rates'].items()})
    print(json.dumps(decide(*blocks, throttle_seen=a.throttle_seen), indent=1))


if __name__ == '__main__':
    sys.exit(main())
