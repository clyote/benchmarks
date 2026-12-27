#!/bin/bash
# Once: bucket, service account, HMAC key (never printed). The token is put in the bucket apart.
B=$(gcloud config get-value project 2>/dev/null); BK=$B-data; SA=bench-runner@$B.iam.gserviceaccount.com
gcloud storage buckets create gs://$BK --location=us-central1 --uniform-bucket-level-access --public-access-prevention 2>&1 | tail -1
gcloud iam service-accounts create bench-runner 2>&1 | tail -1; sleep 10
gcloud storage buckets add-iam-policy-binding gs://$BK --member=serviceAccount:$SA --role=roles/storage.admin >/dev/null
gcloud projects add-iam-policy-binding $B --member=serviceAccount:$SA --role=roles/compute.instanceAdmin.v1 --condition=None >/dev/null
umask 077; gcloud storage hmac create $SA --format=json > ~/h.json
python3 -c 'import json,os;e=os.path.expanduser;d=json.load(open(e("~/h.json")));m=d.get("metadata",d);json.dump({"id":m.get("accessId") or m.get("access_id"),"secret":d["secret"]},open(e("~/hmac.json"),"w"))'
gcloud storage cp --quiet ~/hmac.json gs://$BK/private/hmac.json 2>/dev/null && echo hmac-ok; rm -f ~/h.json ~/hmac.json
