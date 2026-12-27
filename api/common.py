import json, os, subprocess, sys, time, urllib.request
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
CASES = [tuple(int(x) for x in c.split("x")) for c in attr("cases", "50x10000").split(",")]
REPEAT = int(attr("repeat", "1"))
OUT = "/var/bench/results.jsonl"
def base_url(delay, rows):
    return f"https://{HOST}/{KEY}~{VM}/{delay}/{rows}/"
class Extraction:
    """When the API was asked first and when it gave its last answer, told by the API itself."""
    def ask(self):
        return json.load(urllib.request.urlopen(f"https://{HOST}/{KEY}~{VM}/seen", timeout=30))
    def __enter__(self):
        self.ask(); return self                  # forgets what came before
    def __exit__(self, *_):
        now, seen = self.ask(); self.seen, self.skew = seen, time.time() - now
    def result(self, started):
        if not self.seen:
            return {}
        first, last, n, size = self.seen
        return {"first_request_s": round(first + self.skew - started, 2), "extraction_end_s": round(last + self.skew - started, 2), "requests": n, "from_api_mb": round(size / 1048576, 1)}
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
        f.write(json.dumps(row) + "\n")
    print(json.dumps(row), flush=True); upload()
def verify(prefix, rows):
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
        for b in f.iter_batches(columns=["id"], batch_size=65536):
            ids += b.column(0).to_pylist()
        os.remove(p)
    distinct = len(set(ids))
    return {"objects": len(names), "rows": len(ids), "distinct_ids": distinct, "right": len(ids) == rows == distinct and sum(map(int, ids)) == rows * (rows + 1) // 2,
            "bytes_written": size, "codec": sorted(codec)}
def gcs_config(prefix, h):
    return {"gcs_bucket_name": BUCKET, "gcs_bucket_path": prefix, "gcs_bucket_region": "us-central1",
            "credential": {"credential_type": "HMAC_KEY", "hmac_key_access_id": h["id"], "hmac_key_secret": h["secret"]},
            "format": {"format_type": "Parquet", "compression_codec": "ZSTD"}}
