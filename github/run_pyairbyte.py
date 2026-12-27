import json, os, sys, time
from common import *
import measure
if len(sys.argv) > 1:
    os.environ["AIRBYTE_ENABLE_UNSAFE_CODE"] = "true"   # the connector carries Python code; PyAirbyte asks for this
    import airbyte as ab
    h = json.load(open("/var/bench/hmac.json"))
    source = ab.get_source("source-github", config={"repositories": [sys.argv[3]], "credentials": {"option_title": "PAT Credentials", "personal_access_token": TOKEN}}, streams=[sys.argv[2]])
    dest = ab.get_destination("destination-gcs", docker_image=True, config=gcs_config(sys.argv[1], h))
    result = dest.write(source, cache=False, write_strategy="replace")
    print(result.processed_records); sys.exit(0)
for r in range(REPEAT + 1):                 # the first one installs the connector
    for stream, repo in STREAMS:
        run_id = f"{VM}-{stream}-{r}"; left = gate()
        with Extraction() as x:
            m = measure.run([sys.executable, __file__, f"pyairbyte/{run_id}", stream, repo], measure.own_group(run_id), cwd="/var/bench", series=curve(run_id))
        m |= x.result(m["started"])
        save(kind="run", case=stream, repo=repo, quota_before=left, quota_after=quota()[0], series=run_id, repeat=r, warmup=r == 0, **m, **(verify(f"pyairbyte/{run_id}", stream) if m["exit"] == 0 else {"right": False}))
save(kind="versions", pip=sh("sh", "-c", "find /var/bench -maxdepth 6 -iname 'airbyte*dist-info' | xargs -n1 basename | sort -u").stdout.split())
