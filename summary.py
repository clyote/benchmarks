"""Prints the medians (lowest to highest run) of results/, one table set for each round. Warm-up runs are left out."""
import collections, glob, json, os, statistics
here = os.path.dirname(os.path.abspath(__file__))
ORDER = {"clyote": 0, "pyairbyte": 1, "airbyte": 2}

def runs(paths):
    """{(case, machine, program, limit): [runs]} of some files."""
    groups = collections.defaultdict(list)
    for line in (l for path in paths for l in open(path)):
        r = json.loads(line)
        if r["kind"] == "run" and not r.get("warmup"):
            case = r.get("case") or f"{r['rows_asked']:,} rows, {r['delay_ms']} ms"
            groups[(case, r["machine"], r["role"] + (" runtime " + r["runtime"] if r.get("runtime") else ""), r.get("limit_mb") or 0)].append(r)
    return dict(sorted(groups.items(), key=lambda g: (g[0][0], g[0][1], ORDER.get(g[0][2].split()[0], 9), g[0][3])))

def middle(values, digits=1):
    v = [x for x in values if x is not None]
    return f"{statistics.median(v):,.{digits}f} ({min(v):,.{digits}f} to {max(v):,.{digits}f})" if v else "not measured"

def table(title, columns, rows):
    print(f"\n**{title}**\n\n| " + " | ".join(columns) + " |\n|" + " --- |" * len(columns))
    for r in rows:
        print("| " + " | ".join(map(str, r)) + " |")

def report(title, paths):
    groups = runs(paths); name = lambda k: [k[0], k[1] + (f", {k[3]} MB limit" if k[3] else ""), k[2]]
    print(f"\n## {title}")
    get = lambda rs, *keys: [(lambda x: x.get(keys[1]) if len(keys) > 1 and x else x)(r.get(keys[0])) for r in rs]
    first = next(iter(groups.values()))[0]
    if "memory_mb" not in first:                # the first round kept only the peaks
        return table("Medians", ["Case", "Machine", "Program", "Right", "Seconds", "CPU seconds", "Peak memory, MB"],
                     [name(k) + [f"{sum(bool(r.get('right')) for r in rs)} of {len(rs)}", middle(get(rs, "wall_s")), middle(get(rs, "cpu_s_product")), middle(get(rs, "mem_anon_peak_mb"))] for k, rs in groups.items()])
    table("Time, in seconds", ["Case", "Machine", "Program", "Right", "First request", "End of the extraction", "End of the load", "Rows a second"],
          [name(k) + [f"{sum(bool(r.get('right')) for r in rs)} of {len(rs)}", middle(get(rs, "first_request_s")), middle(get(rs, "extraction_end_s")), middle(get(rs, "wall_s")),
                      middle([r["rows"] / r["wall_s"] if r.get("rows") else None for r in rs], 0)] for k, rs in groups.items()])
    table("Memory, in MB", ["Case", "Machine", "Program", "Lowest", "Mean", "95th percentile", "Highest"],
          [name(k) + [middle(get(rs, "memory_mb", x), 0) for x in ("min", "mean", "p95", "max")] for k, rs in groups.items()])
    table("Processors in use (1.0 is one whole processor)", ["Case", "Machine", "Program", "Lowest", "Mean", "95th percentile", "Highest", "Processor seconds"],
          [name(k) + [middle([v / 100 for v in get(rs, "cpu_percent", x) if v is not None], 2) for x in ("min", "mean", "p95", "max")] + [middle(get(rs, "cpu_s_product"))] for k, rs in groups.items()])
    table("What was moved, in MB", ["Case", "Machine", "Program", "From the API", "Requests", "All received", "Sent", "Written to the disk", "Files in the bucket"],
          [name(k) + [middle(get(rs, "from_api_mb")), middle(get(rs, "requests"), 0), middle(get(rs, "received_mb")), middle(get(rs, "sent_mb")), middle(get(rs, "disk_written_mb")),
                      middle([(r.get("bytes_written") or 0) / 1048576 for r in rs])] for k, rs in groups.items()])

if __name__ == "__main__":
    for path in sorted(glob.glob(here + "/results/2026-12-27/*.jsonl")):
        report("2026-12-27, " + os.path.basename(path), [path])
    report("2026-12-28", sorted(glob.glob(here + "/results/2026-12-28/*/results.jsonl")))
