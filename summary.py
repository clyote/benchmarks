"""Prints the medians (lowest to highest) of the runs in results/*.jsonl. Warm-up runs are left out."""
import collections, glob, json, os, statistics
here = os.path.dirname(os.path.abspath(__file__))
for path in sorted(glob.glob(here + "/results/*.jsonl")):
    groups = collections.defaultdict(list)
    for line in open(path):
        r = json.loads(line)
        if r["kind"] == "run" and not r.get("warmup"):
            case = r.get("case") or f"{r['rows_asked']} rows, {r['delay_ms']} ms"
            groups[(case, r["machine"], r["role"] + (" runtime " + r["runtime"] if r.get("runtime") else ""), r.get("limit_mb") or 0)].append(r)
    print(f"\n{os.path.basename(path)}\n| Case | Machine | Program | Limit MB | Right | Seconds | CPU seconds | Peak memory MB |\n|---|---|---|---|---|---|---|---|")
    for key, runs in sorted(groups.items()):
        f = lambda k: (lambda v: f"{statistics.median(v):.1f} ({min(v):.1f} to {max(v):.1f})")([r[k] for r in runs])
        print("| " + " | ".join(map(str, key)), "|", f"{sum(bool(r.get('right')) for r in runs)} of {len(runs)}", "|", f("wall_s"), "|", f("cpu_s_product"), "|", f("mem_anon_peak_mb"), "|")
