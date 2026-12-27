import json, os, sys, time
from common import *
import measure
KIT = os.path.dirname(os.path.abspath(__file__))
if len(sys.argv) > 1:                       # the timed part, in its own process
    import airbyte as ab
    url, prefix = sys.argv[1:3]; h = json.load(open("/var/bench/hmac.json"))
    source = ab.get_source("source-bench", config={"base_url": url}, source_manifest=json.load(open(KIT + "/airbyte/manifest.json")), streams="*")
    dest = ab.get_destination("destination-gcs", docker_image=True, config=gcs_config(prefix, h))
    result = dest.write(source, cache=False, write_strategy="replace")
    print(result.processed_records); sys.exit(0)
n = 0
for r in range(REPEAT + 1):
    for delay, rows in (CASES if r % 2 == 0 else CASES[::-1]):
        n += 1; run_id = f"{VM}-{n}"
        with Extraction() as x:
            m = measure.run([sys.executable, __file__, base_url(delay, rows), f"pyairbyte/{run_id}"], measure.own_group(run_id), cwd="/var/bench", series=curve(run_id))
        m |= x.result(m["started"])
        save(kind="run", delay_ms=delay, rows_asked=rows, series=run_id, repeat=r, warmup=r == 0, **m, **(verify(f"pyairbyte/{run_id}", rows) if m["exit"] == 0 else {"right": False}))
