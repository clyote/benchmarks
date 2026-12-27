import json, os, re, time, urllib.error, urllib.request
from common import *
import measure
KIT = os.path.dirname(os.path.abspath(__file__)); API = "http://localhost:8000/api/public/v1/"
disk = lambda: int(sh("sh", "-c", "df -m / | tail -1 | awk '{print $3}'").stdout)
import sys
low = attr("low", "0") == "1"; TAG = sys.argv[1]; REPEAT = int(attr("repeat", "1"))
c = re.sub(r"\x1b\[[0-9;]*m", "", sh("abctl", "local", "credentials", env=os.environ | {"HOME": "/root"}).stdout)
ID, SECRET = (re.search(k + r"\W+([\w-]+)", c, re.I).group(1) for k in ("client-id", "client-secret"))
def call(method, path, body=None, token=True):
    h = {"content-type": "application/json"} | ({"authorization": "Bearer " + call("POST", "applications/token", {"client_id": ID, "client_secret": SECRET, "grant-type": "client_credentials"}, False)["access_token"]} if token else {})
    for i in range(30):
        try:
            return json.load(urllib.request.urlopen(urllib.request.Request((API if not path.startswith('/') else 'http://localhost:8000/api/v1') + path, json.dumps(body).encode() if body is not None else None, h, method=method), timeout=120))
        except urllib.error.HTTPError as e:
            text = e.read().decode()[:800].replace(SECRET, "***")
            print(f"{method} {path}: {e.code} {text}", flush=True)
            if e.code < 500 or i == 29:
                raise RuntimeError(f"{e.code} {text}")
        except OSError:
            pass
        time.sleep(10)
ws = call("GET", "workspaces")["data"][0]["workspaceId"]
hmac = json.load(open("/var/bench/hmac.json"))
MANIFEST = json.load(open(KIT + "/airbyte/manifest.json"))
defn = call("POST", f"workspaces/{ws}/definitions/sources", {"name": f"bench-new-{int(time.time())}", "dockerRepository": "airbyte/source-declarative-manifest", "dockerImageTag": TAG})["id"]
MANIFEST["version"] = "7.0.0"
conn = {}
for delay, rows in CASES:
    name, prefix = f"{delay}x{rows}", f"airbyte/{VM}-new/{delay}x{rows}"
    s = call("POST", "sources", {"name": name, "workspaceId": ws, "definitionId": defn, "configuration": {"base_url": base_url(delay, rows), "__injected_declarative_manifest": MANIFEST}})["sourceId"]
    d = call("POST", "destinations", {"name": name, "workspaceId": ws, "configuration": {"destinationType": "gcs"} | gcs_config(prefix, hmac)})["destinationId"]
    conn[(delay, rows)] = (call("POST", "connections", {"name": name, "sourceId": s, "destinationId": d, "schedule": {"scheduleType": "manual"},
        "configurations": {"streams": [{"name": "orders", "syncMode": "full_refresh_overwrite"}]}})["connectionId"], prefix)
n = 0
for r in range(REPEAT + 1):                 # the first round only brings the images; it is saved as a warm-up
    for delay, rows in (CASES if r % 2 == 0 else CASES[::-1]):
        n += 1; cid, prefix = conn[(delay, rows)]
        with Extraction() as x, measure.Watch() as w:
            job = call("POST", "jobs", {"connectionId": cid, "jobType": "sync"}); until = time.time() + 3600
            while job["status"] in ("pending", "running", "incomplete") and time.time() < until:
                time.sleep(1); job = call("GET", f"jobs/{job['jobId']}")
        ok = job["status"] == "succeeded"; run_id = f"{VM}-new-{n}"; w.series(curve(run_id))
        save(kind="run", runtime=TAG, low=low, delay_ms=delay, rows_asked=rows, repeat=r, warmup=r == 0, exit=job["status"], reported=job, series=run_id, **w.result(), **x.result(w.t0), **(verify(prefix, rows) if ok else {"right": False}))
