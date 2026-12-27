import os, shutil, time
from common import *
import measure
W = "/var/bench/clyote"; V = attr("clyote", "0.1.4")
t = time.time()
sh("curl", "-fsSLo", "/var/bench/c.tgz", f"https://github.com/clyote/clyote/releases/download/v{V}/clyote-{V}-linux-amd64.tar.gz")
os.makedirs("/var/bench/bin", exist_ok=True); sh("tar", "xzf", "/var/bench/c.tgz", "-C", "/var/bench/bin")
BIN = sh("sh", "-c", "find /var/bench/bin -type f -name clyote | head -1").stdout.strip()
save(kind="install", seconds=round(time.time() - t, 1), disk_mb=round(os.path.getsize(BIN) / 1048576, 1), version=sh(BIN, "--version").stdout.strip())
ENV = {"PATH": os.environ["PATH"], "HOME": W + "/home", "GH_TOKEN": TOKEN}
os.makedirs(W + "/home", exist_ok=True)
def base(stream, repo):
    shutil.rmtree(W + "/" + stream, ignore_errors=True); os.makedirs(W + "/" + stream); owner, name = repo.split("/")
    table = stream.rstrip("0123456789"); size = stream[len(table):]; source = "github"      # issues10: the same source, asking for 10 a page
    if size:
        source = "github" + size; print(sh(BIN, "create", "manifest", source, "--from", "official:github", "--dir", W + "/" + stream, env=ENV).stderr, flush=True)
        p = f"{W}/{stream}/manifests/{source}/manifest.yaml"; s = open(p).read(); assert 'per_page: "100"' in s
        open(p, "w").write(s.replace('per_page: "100"', f'per_page: "{size}"'))
    c = sh(BIN, "create", "pipeline", "bench", "--source", source, "--source-value", "owner=" + owner, "--source-value", f'repositories=["{name}"]', "--source-value", "auth_mode=token",
       "--source-secret", "token=env:GH_TOKEN", "--stream", table, "--destination", "gcs", "--destination-value", "bucket=" + BUCKET, "--destination-value", "format=parquet", "--yes", cwd=W + "/" + stream, env=ENV)
    print(c.stdout, c.stderr, flush=True)
    t = open(f"{W}/{stream}/pipelines/bench/pipeline.yaml").read()
    assert t.count("      format: parquet\n") == 1 and t.count("  output:\n") == 1
    return t
BASE = {stream: base(stream, repo) for stream, repo in STREAMS}
n = 0
for limit in [int(x) or None for x in attr("limits", "0").split(",")]:
    for r in range(REPEAT + 1):
        for stream, repo in STREAMS:
            n += 1; run_id = f"{VM}-{n}"
            s = BASE[stream].replace("      format: parquet\n", "      format: parquet\n      layout: flat_parts\n").replace("  output:\n", f"  output:\n    prefix: clyote/{run_id}\n")
            s = s.rstrip("\n") + "\n  limits:\n    max_requests: 2000\n    max_pages: 2000\n    max_records: 1000000\n    max_total_bytes: 1073741824\n    deadline_seconds: 3600\n"
            open(f"{W}/{stream}/pipelines/bench/pipeline.yaml", "w").write(s)
            left = gate()
            with Extraction() as x:
                m = measure.run([BIN, "run", "bench"], measure.own_group(run_id, limit), cwd=W + "/" + stream, env=ENV, series=curve(run_id))
            m |= x.result(m["started"])
            save(kind="run", case=stream, repo=repo, quota_before=left, quota_after=quota()[0], limit_mb=limit, series=run_id, repeat=r, warmup=r == 0, **m, **(verify(f"clyote/{run_id}/data", stream) if m["exit"] == 0 else {"right": False}))
