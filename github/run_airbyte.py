import json, os, re, time, urllib.error, urllib.request
from common import *
import measure
KIT = os.path.dirname(os.path.abspath(__file__)); API = "http://localhost:8000/api/public/v1/"
disk = lambda: int(sh("sh", "-c", "df -m / | tail -1 | awk '{print $3}'").stdout)
d0, t = disk(), time.time()
low = attr("low", "0") == "1"
import sys
AGAIN = "--again" in sys.argv
p = sh("true") if AGAIN else sh("sh", "-c", "abctl local install --no-browser --insecure-cookies" + (" --low-resource-mode" if low else ""), env=os.environ | {"HOME": "/root"})
open("/var/bench/install.txt", "w").write(p.stdout + p.stderr)
if not AGAIN: save(kind="install", low=low, exit=p.returncode, seconds=round(time.time() - t, 1), disk_mb=disk() - d0, tail=re.sub(r"\x1b\[[0-9;]*m", "", p.stdout + p.stderr)[-1200:] if p.returncode else None,
     version=re.sub(r"\x1b\[[0-9;]*m", "", sh("sh", "-c", "docker exec airbyte-abctl-control-plane kubectl get pods -A -o jsonpath='{..image}' | tr ' ' '\n' | sort -u | grep -E 'airbyte/(server|worker)'").stdout).split())
if p.returncode:
    raise SystemExit("install failed")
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
if not AGAIN:
    time.sleep(60)
    with measure.Watch() as w:
        time.sleep(120)
    save(kind="rest", low=low, **w.result())
ws = call("GET", "workspaces")["data"][0]["workspaceId"]
hmac = json.load(open("/var/bench/hmac.json"))
conn = {}
for stream, repo in STREAMS:
    s = call("POST", "sources", {"name": stream, "workspaceId": ws, "configuration": {"sourceType": "github", "repositories": [repo], "credentials": {"personal_access_token": TOKEN}}})["sourceId"]
    d = call("POST", "destinations", {"name": stream, "workspaceId": ws, "configuration": {"destinationType": "gcs"} | gcs_config(f"airbyte/{VM}/{stream}", hmac)})["destinationId"]
    conn[stream] = call("POST", "connections", {"name": stream, "sourceId": s, "destinationId": d, "schedule": {"scheduleType": "manual"},
        "configurations": {"streams": [{"name": stream, "syncMode": "full_refresh_overwrite"}]}})["connectionId"]
for r in range(REPEAT + 1):                 # the first round only brings the images; it is saved as a warm-up
    for stream, repo in STREAMS:
        left = gate()
        with Extraction() as x, measure.Watch() as w:
            job = call("POST", "jobs", {"connectionId": conn[stream], "jobType": "sync"}); until = time.time() + 3600
            while job["status"] in ("pending", "running", "incomplete") and time.time() < until:
                time.sleep(1); job = call("GET", f"jobs/{job['jobId']}")
        ok = job["status"] == "succeeded"; run_id = f"{VM}-{stream}-{r}"; w.series(curve(run_id))
        save(kind="run", case=stream, repo=repo, quota_before=left, quota_after=quota()[0], low=low, repeat=r, warmup=r == 0, exit=job["status"], reported=job, series=run_id, **w.result(), **x.result(w.t0), **(verify(f"airbyte/{VM}/{stream}", stream) if ok else {"right": False}))
save(kind="versions", images=sh("sh", "-c", "docker exec airbyte-abctl-control-plane crictl images | grep -E 'source-|destination-' | awk '{print $1\":\"$2}'").stdout.split())
