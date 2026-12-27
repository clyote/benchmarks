import json, os, re, subprocess, time, urllib.error, urllib.request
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
if attr("runtime"):                         # the newer connector runtime does the runs
    raise SystemExit(subprocess.call([sys.executable, KIT + "/run_airbyte_new.py", attr("runtime")]))
ws = call("GET", "workspaces")["data"][0]["workspaceId"]
hmac = json.load(open("/var/bench/hmac.json"))
MANIFEST = json.load(open(KIT + "/airbyte/manifest.json"))
def definition():
    """The custom connector: by the public API, else as the connector builder of the interface publishes it."""
    try:
        return call("POST", f"workspaces/{ws}/definitions/declarative_sources", {"name": f"bench-{int(time.time())}", "manifest": MANIFEST})["id"]
    except RuntimeError:
        name = f"bench-b{int(time.time())}"
        project = call("POST", "/connector_builder_projects/create", {"workspaceId": ws, "builderProject": {"name": name, "draftManifest": MANIFEST}})["builderProjectId"]
        return call("POST", "/connector_builder_projects/publish", {"workspaceId": ws, "builderProjectId": project, "name": name, "initialDeclarativeManifest": {
            "description": "bench", "version": 1, "manifest": MANIFEST, "spec": {"documentationUrl": "https://example.com", "connectionSpecification": MANIFEST["spec"]["connection_specification"]}}})["sourceDefinitionId"]
defn = definition()
conn = {}
for delay, rows in CASES:
    name, prefix = f"{delay}x{rows}", f"airbyte/{VM}/{delay}x{rows}"
    s = call("POST", "sources", {"name": name, "workspaceId": ws, "definitionId": defn, "configuration": {"base_url": base_url(delay, rows)}})["sourceId"]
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
        ok = job["status"] == "succeeded"; run_id = f"{VM}-{n}"; w.series(curve(run_id))
        save(kind="run", low=low, delay_ms=delay, rows_asked=rows, repeat=r, warmup=r == 0, exit=job["status"], reported=job, series=run_id, **w.result(), **x.result(w.t0), **(verify(prefix, rows) if ok else {"right": False}))
