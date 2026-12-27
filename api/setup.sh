#!/bin/bash
# Once: bucket, service account, HMAC key (never printed), the test API.
set -e; cd ~/kit; B=$(gcloud config get-value project 2>/dev/null); R=us-central1; BK=$B-data; SA=bench-runner@$B.iam.gserviceaccount.com
gcloud storage buckets create gs://$BK --location=$R --uniform-bucket-level-access --public-access-prevention 2>&1 | tail -1 || true
gcloud iam service-accounts create bench-runner 2>&1 | tail -1 || true; sleep 8
gcloud storage buckets add-iam-policy-binding gs://$BK --member=serviceAccount:$SA --role=roles/storage.admin >/dev/null
gcloud projects add-iam-policy-binding $B --member=serviceAccount:$SA --role=roles/compute.instanceAdmin.v1 --condition=None >/dev/null
gcloud storage hmac create $SA --format=json > ~/h.json
python3 -c 'import json;d=json.load(open("/root/h.json" if 0 else __import__("os").path.expanduser("~/h.json")));m=d.get("metadata",d);json.dump({"id":m.get("accessId") or m.get("access_id"),"secret":d["secret"]},open(__import__("os").path.expanduser("~/hmac.json"),"w"))'
gcloud storage cp --quiet ~/hmac.json gs://$BK/private/hmac.json; rm -f ~/h.json ~/hmac.json
[ -s ~/api.key ] || (umask 077; openssl rand -hex 16 > ~/api.key)
python3 - <<'P'
import json,os
h=os.path.expanduser("~/")
json.dump({"APP":open(h+"kit/api.py").read(),"KEY":open(h+"api.key").read().strip()},open(h+"env.yaml","w"))
P
for r in clyote pyairbyte airbyte; do
  gcloud run deploy api-$r --image=docker.io/library/python:3.12-slim --region=$R --command=python "--args=-c,import os;exec(os.environ['APP'])" --env-vars-file=$HOME/env.yaml \
    --allow-unauthenticated --min-instances=1 --max-instances=1 --no-cpu-throttling --cpu=1 --memory=512Mi --quiet 2>&1 | tail -1
done
for r in clyote pyairbyte airbyte; do H=$(gcloud run services describe api-$r --region=$R --format='value(status.url)'); curl -s "$H/$(cat ~/api.key)/50/10000/orders?offset=9990&limit=1000" | python3 -c 'import json,sys;d=json.load(sys.stdin)["data"];print(len(d),d[-1]["id"])'; done
echo SETUP-OK
