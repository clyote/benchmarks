import json, os, subprocess, sys, threading, time, urllib.error, urllib.request
META = "http://metadata.google.internal/computeMetadata/v1/"
def meta(path, default=None):
    try:
        return urllib.request.urlopen(urllib.request.Request(META + path, headers={"Metadata-Flavor": "Google"}), timeout=5).read().decode()
    except Exception:
        return default
def attr(name, default=None):
    return meta("instance/attributes/" + name, default)
BUCKET, ROLE, HOST, KEY = attr("bucket"), attr("role"), attr("api-host"), attr("api-key")
MACHINE, VM = meta("instance/machine-type", "?").split("/")[-1], meta("instance/name", "vm")
STREAMS = [x.split(":") for x in attr("streams", "issues=tokio-rs/tokio").replace("=", ":").split(";")]   # stream, repository
IDS = {"issues": "id", "commits": "sha"}
TOKEN = open("/var/bench/gh.token").read().strip() if os.path.exists("/var/bench/gh.token") else ""
CASES = [tuple(int(x) for x in c.split("x")) for c in attr("cases", "50x10000").split(",")]
REPEAT = int(attr("repeat", "1"))
OUT = "/var/bench/results.jsonl"
def base_url(delay, rows):
    return f"https://{HOST}/{KEY}/{delay}/{rows}/"
def sh(*args, **kw):
    return subprocess.run(args, capture_output=True, text=True, **kw)
def upload():
    for name in ("results.jsonl", "log.txt"):
        if os.path.exists("/var/bench/" + name):
            sh("gcloud", "storage", "cp", "--quiet", "/var/bench/" + name, f"gs://{BUCKET}/results/{VM}/{name}")
    if os.path.isdir("/var/bench/series"):
        sh("gcloud", "storage", "rsync", "--quiet", "/var/bench/series", f"gs://{BUCKET}/results/{VM}/series")
def curve(name):
    """Where the samples of one run are kept."""
    os.makedirs("/var/bench/series", exist_ok=True)
    return f"/var/bench/series/{name}.csv.gz"
def save(**row):
    row = {"at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "role": ROLE, "machine": MACHINE, "vm": VM} | row
    os.makedirs("/var/bench", exist_ok=True)
    with open(OUT, "a") as f:
        f.write(json.dumps(row).replace(TOKEN or "\0", "***") + "\n")
    print(json.dumps(row).replace(TOKEN or "\0", "***"), flush=True); upload()
def quota():
    """What is left of the token's 5,000 requests an hour, from the headers of a real request."""
    q = urllib.request.Request("https://api.github.com/repos/tokio-rs/tokio/issues?per_page=1", headers={"Authorization": "Bearer " + TOKEN, "User-Agent": "clyote-bench"})
    try:
        r = urllib.request.urlopen(q, timeout=30)
    except urllib.error.HTTPError as e:
        r = e
    return int(r.headers["x-ratelimit-remaining"]), int(r.headers["x-ratelimit-reset"])
class Extraction:
    """When GitHub's API sent its first and its last bytes, and how many: a counter of the packets from its addresses."""
    def __init__(self):
        table = lambda *a: sh("iptables", "-w", "-t", "raw", *a)
        table("-F", "PREROUTING")
        for r in json.load(urllib.request.urlopen("https://api.github.com/meta", timeout=30))["api"]:
            if ":" not in r:
                table("-A", "PREROUTING", "-s", r)
    def count(self):
        return sum(int(l.split()[1]) for l in sh("iptables", "-w", "-t", "raw", "-nvxL", "PREROUTING").stdout.splitlines()[2:])
    def loop(self):
        while not self.stop:
            n = self.count()
            if n - self.n > 2000:                   # less is only the talk of closing a connection
                self.first = self.first or time.time(); self.last, self.n = time.time(), n
            time.sleep(0.5)
    def __enter__(self):
        self.stop, self.first, self.last = False, None, None
        self.n = self.n0 = self.count()
        self.thread = threading.Thread(target=self.loop, daemon=True); self.thread.start(); return self
    def __exit__(self, *_):
        self.stop = True; self.thread.join()
    def result(self, started):
        if not self.first:
            return {}
        return {"first_request_s": round(self.first - started, 1), "extraction_end_s": round(self.last - started, 1), "from_api_mb": round((self.n - self.n0) / 1048576, 1)}
def gate(need=2500):
    """Waits until the hour has requests enough, so that no run waits for GitHub's limit."""
    while True:
        left, reset = quota()
        if left >= need:
            return left
        print(f"quota {left}: waiting", flush=True); time.sleep(max(30, min(600, reset - time.time() + 15)))
def verify(prefix, stream):
    """Checks the bucket. A program may still be removing the files of its previous load: then the list is read again."""
    for i in range(12):
        try:
            return verify_once(prefix, stream)
        except FileNotFoundError as e:
            print(f"the files changed while they were read: {e}", flush=True); time.sleep(10)
    return {"right": False, "check": "the files kept changing"}
def verify_once(prefix, stream):
    """Rows and distinct ids of the Parquet objects under a prefix, and their size."""
    import pyarrow.parquet as pq, shutil
    d = "/var/bench/check"; shutil.rmtree(d, ignore_errors=True); os.makedirs(d)
    names = [n for n in sh("gcloud", "storage", "ls", f"gs://{BUCKET}/{prefix}/**").stdout.split() if n.endswith(".parquet")]
    ids, size, codec = [], 0, set()
    for i, name in enumerate(names):
        p = f"{d}/{i}.parquet"; sh("gcloud", "storage", "cp", "--quiet", name, p); size += os.path.getsize(p)
        f = pq.ParquetFile(p)
        if f.metadata.num_row_groups:
            codec.add(f.metadata.row_group(0).column(0).compression)
        for b in f.iter_batches(columns=[IDS[stream.rstrip("0123456789")]], batch_size=65536):
            ids += b.column(0).to_pylist()
        os.remove(p)
    distinct = len(set(ids))
    return {"objects": len(names), "rows": len(ids), "distinct_ids": distinct, "right": len(ids) > 0 and len(ids) == distinct,
            "bytes_written": size, "codec": sorted(codec)}
def gcs_config(prefix, h):
    return {"gcs_bucket_name": BUCKET, "gcs_bucket_path": prefix, "gcs_bucket_region": "us-central1",
            "credential": {"credential_type": "HMAC_KEY", "hmac_key_access_id": h["id"], "hmac_key_secret": h["secret"]},
            "format": {"format_type": "Parquet", "compression_codec": "ZSTD"}}
