import os, shutil, time
from common import *
import measure
V = attr("clyote", "0.1.4")
KIT, W = os.path.dirname(os.path.abspath(__file__)), "/var/bench/clyote"
t = time.time()
sh("curl", "-fsSLo", "/var/bench/c.tgz", f"https://github.com/clyote/clyote/releases/download/v{V}/clyote-{V}-linux-amd64.tar.gz")
os.makedirs("/var/bench/bin", exist_ok=True); sh("tar", "xzf", "/var/bench/c.tgz", "-C", "/var/bench/bin")
BIN = sh("sh", "-c", "find /var/bench/bin -type f -name clyote | head -1").stdout.strip()
save(kind="install", seconds=round(time.time() - t, 1), disk_mb=round(os.path.getsize(BIN) / 1048576, 1), version=sh(BIN, "--version").stdout.strip())
limits = [int(x) or None for x in attr("limits", "0").split(",")]
n = 0
for limit in limits:
    for r in range(REPEAT + 1):
        for delay, rows in (CASES if r % 2 == 0 else CASES[::-1]):
            n += 1; run_id = f"{VM}-{n}"
            shutil.rmtree(W, ignore_errors=True); shutil.copytree(KIT + "/clyote", W)
            p = W + "/pipelines/bench/pipeline.yaml"; s = open(p).read()
            for a, b in (("BENCH_HOST", HOST), ("BENCH_KEY", f"{KEY}~{VM}"), ("BENCH_DELAY", str(delay)), ("BENCH_ROWS", str(rows)), ("BENCH_BUCKET", BUCKET), ("BENCH_RUN", run_id)):
                s = s.replace(a, b)
            open(p, "w").write(s)
            with Extraction() as x:
                m = measure.run([BIN, "run", "bench"], measure.own_group(run_id, limit), cwd=W, env={"PATH": os.environ["PATH"], "HOME": W + "/home"}, series=curve(run_id))
            m |= x.result(m["started"])
            save(kind="run", delay_ms=delay, rows_asked=rows, limit_mb=limit, series=run_id, repeat=r, warmup=r == 0, **m, **(verify(f"clyote/{run_id}/data", rows) if m["exit"] == 0 else {"right": False}))
