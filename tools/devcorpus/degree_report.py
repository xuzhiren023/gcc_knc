"""S16-292: tables for degree.py (per program, per stratum, pooled, buckets)."""
import csv
import statistics
from collections import defaultdict


def write_outputs(args, rows, all_rows):
    hot_rows = [r for r in all_rows if r[6] >= 0.01]
    for path, data in ((args.tsv, hot_rows), (args.all_tsv, all_rows)):
        if path:
            with path.open('w', encoding='utf-8', newline='') as stream:
                w = csv.writer(stream, delimiter='\t', lineterminator='\n')
                w.writerow(['program', 'stratum', 'file', 'header_line', 'symbol', 'exclusive_s', 'share', 'fate', 'evidence', 'refusal_bucket', 'pre_entry', 'previous_fate'])
                w.writerows(sorted(data, key=lambda r: (r[0], -r[5])))
    live = {p: r for p, r in rows.items() if 'total' in r}
    pc = lambda r, k: 100 * r['sec'].get(k, 0) / r['total']
    md = ['| Program | S | T s | both % | par % | vec % | mixed % | neither % | undetermined % | unlocated % | lib untouch % | libm % | located code outside loops % | reach cov % | C1 x | C2 x | new loops/s | lost loops/s |',
          '|---|---|--:|--:|--:|--:|--:|--:|--:|--:|--:|--:|--:|--:|--:|--:|--:|--:|']
    for p, r in rows.items():
        if 'total' not in r:
            md.append(f'| {p} | {r["stratum"]} | - | - | - | - | - | - | - | - | - | - | - | - | - | - | - | {r["status"]} |')
            continue
        md.append(f'| {p} | {r["stratum"]} | {r["total"]:.2f} | {pc(r, "both"):.1f} | {pc(r, "par"):.1f} | {pc(r, "vec"):.1f} | {pc(r, "mixed"):.1f} | {pc(r, "neither"):.1f} | '
                  f'{pc(r, "undetermined"):.1f} | {pc(r, "unlocated"):.1f} | {100 * r["untouch"] / r["total"]:.1f} | {100 * r["libm"] / r["total"]:.1f} | {100 * r["nonloop"] / r["total"]:.1f} | '
                  f'{100 * r["reach_share"]:.1f} | {r["c1"]:.2f} | {r["c2"]:.2f} | {r["gained"][0]}/{r["gained"][1]:.2f} | {r["lost"][0]}/{r["lost"][1]:.2f} |')
    summary = defaultdict(lambda: defaultdict(int))
    parts = defaultdict(lambda: defaultdict(float))
    shares = defaultdict(list)
    for p, r in live.items():
        for g in (r['stratum'], 'all'):
            c = summary[g]
            c['n'] += 1
            c['par50'] += r['par_share'] >= 0.5
            c['cover50'] += r['cover_share'] >= 0.5
            c['kernel'] += r['transformed'] and r['cover_share'] < 0.1
            c['mid'] += r['transformed'] and 0.1 <= r['cover_share'] < 0.5
            c['nothing'] += not r['transformed']
            for k, v in (*r['sec'].items(), ('total', r['total']), ('untouch', r['untouch']), ('libm', r['libm']), ('nonloop', r['nonloop']),
                         ('gn', r['gained'][0]), ('gs', r['gained'][1]), ('ln', r['lost'][0]), ('ls', r['lost'][1])):
                parts[g][k] += v
            shares[g].append(100 * r['cover_share'])
    md += ['', '| Stratum | programs | par >=50% | par+vec >=50% | kernel-only (<10%) | 10-50% | nothing transformed |', '|---|--:|--:|--:|--:|--:|--:|']
    order = sorted(summary, key=lambda g: (g == 'all', g))
    md += [f'| {g} | {summary[g]["n"]} | {summary[g]["par50"]} | {summary[g]["cover50"]} | {summary[g]["kernel"]} | {summary[g]["mid"]} | {summary[g]["nothing"]} |' for g in order]
    md += ['', '| Stratum | total s | both % | par-compiled % | vec % | transformed % | mixed % | neither % | undetermined % | unlocated % | lib untouch % | libm % | located code outside loops % | per-program median transformed % | mean % | new loops/s | lost loops/s |',
           '|---|--:|--:|--:|--:|--:|--:|--:|--:|--:|--:|--:|--:|--:|--:|--:|--:|']
    for g in order:
        q, t = parts[g], parts[g]['total']
        f = lambda k: f'{100 * q[k] / t:.1f}'
        md.append(f'| {g} | {t:.1f} | {f("both")} | {f("par")} | {f("vec")} | {100 * (q["both"] + q["par"] + q["vec"]) / t:.1f} | {f("mixed")} | {f("neither")} | {f("undetermined")} | {f("unlocated")} | '
                  f'{f("untouch")} | {f("libm")} | {f("nonloop")} | {statistics.median(shares[g]):.1f} | {statistics.mean(shares[g]):.1f} | '
                  f'{q["gn"]:.0f}/{q["gs"]:.2f} | {q["ln"]:.0f}/{q["ls"]:.2f} |')
    cov = sorted(((r['sec'].get('both', 0) + r['sec'].get('par', 0) + r['sec'].get('vec', 0), p) for p, r in live.items()), reverse=True)
    cs = sum(c for c, _ in cov)
    md += ['', 'Share of all transformed seconds by program: ' + ', '.join(f'{p} {100 * c / cs:.1f}%' for c, p in cov[:6]),
           f'Pooled transformed share without N2: {100 * (cs - dict((p, c) for c, p in cov)["N2"]) / (parts["all"]["total"] - live["N2"]["total"]):.1f}%']
    hot = parts['all']['hot']
    md += [f'Hot seconds (loops at or above 1% of program time): {hot:.2f}; undetermined or unlocated: {parts["all"]["hot_undetermined"]:.2f} ({100 * parts["all"]["hot_undetermined"] / hot:.1f}%).']
    md += ['', 'Hot loops only (>= 1% of program time; the headline above counts all loops):', '',
           '| Stratum | programs | with a hot transformed loop | pooled transformed % | per-program median % | mean % |', '|---|--:|--:|--:|--:|--:|']
    for g in order:
        hc = [100 * r['sec'].get('hot_cov', 0) / r['total'] for r in live.values() if g in (r['stratum'], 'all')]
        tot = sum(r['total'] for r in live.values() if g in (r['stratum'], 'all'))
        md.append(f'| {g} | {len(hc)} | {sum(x > 0 for x in hc)} | {100 * parts[g]["hot_cov"] / tot:.1f} | {statistics.median(hc):.1f} | {statistics.mean(hc):.1f} |')
    kinds = defaultdict(float)
    for r in live.values():
        for k, v in r['kinds'].items():
            kinds[k] += v
    md += ['', 'Evidence behind the loop seconds: ' + ', '.join(f'{k} {v:.1f} s' for k, v in sorted(kinds.items(), key=lambda kv: -kv[1]))]
    buckets = defaultdict(float)
    for r in hot_rows:
        if r[7] == 'neither' and r[6] >= 0.01:
            buckets[r[9] or 'none'] += r[5]
    md += ['', '| Bucket | hot seconds |', '|---|--:|'] + [f'| {k} | {v:.2f} |' for k, v in sorted(buckets.items(), key=lambda kv: -kv[1])[:12]]
    args.md.write_text('\n'.join(md) + '\n', encoding='utf-8')
    if args.changes:
        moved = sorted((r for r in hot_rows if r[11] and r[11] != r[7]), key=lambda r: -r[5])[:10]
        args.changes.write_text('\n'.join('\t'.join(map(str, r)) for r in moved) + '\n', encoding='utf-8')
