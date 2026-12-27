#!/bin/bash
# job.sh CPU MEMORY DELAYxROWS REPEAT : Clyote as a Cloud Run job, from the published image; one line of numbers a run
B=$(gcloud config get-value project 2>/dev/null); R=us-central1; BK=$B-data; J=clyote-job; ROWS=${3#*x}; DELAY=${3%x*}
gcloud artifacts repositories describe ghcr --location=$R >/dev/null 2>&1 || gcloud artifacts repositories create ghcr --location=$R --repository-format=docker --mode=remote-repository --remote-docker-repo=https://ghcr.io --quiet 2>&1 | tail -1
H=$(gcloud run services describe api-clyote --region=$R --format='value(status.url)')
for i in $(seq 1 $4); do
  ID=job-$1-$2-$3-$i-$(date +%H%M%S); W=$(mktemp -d); cp -r ~/kit/clyote/. $W
  sed -i "s|BENCH_HOST|${H#https://}|;s|BENCH_KEY|$(cat ~/api.key)|;s|BENCH_DELAY|$DELAY|;s|BENCH_ROWS|$ROWS|;s|BENCH_BUCKET|$BK|;s|BENCH_RUN|$ID|" $W/pipelines/bench/pipeline.yaml
  gcloud storage cp --quiet -r $W/* gs://$BK/jobs/$ID/ 2>/dev/null; rm -rf $W
  gcloud run jobs deploy $J --region=$R --image=$R-docker.pkg.dev/$B/ghcr/clyote/clyote:${CLYOTE:-0.1.4} --cpu=$1 --memory=$2 --max-retries=0 --task-timeout=3600 \
    --service-account=bench-runner@$B.iam.gserviceaccount.com --args=run,--pipeline,/work/pipelines/bench/pipeline.yaml \
    --clear-volumes --clear-volume-mounts --add-volume=name=work,type=cloud-storage,bucket=$BK,readonly=true,mount-options="only-dir=jobs/$ID" --add-volume-mount=volume=work,mount-path=/work --quiet >/tmp/j 2>&1 || tail -5 /tmp/j
  E=$(gcloud run jobs execute $J --region=$R --wait --format='value(metadata.name)' 2>/tmp/j) || tail -6 /tmp/j
  [ -n "$E" ] || E=$(gcloud run jobs executions list --job=$J --region=$R --limit=1 --format='value(metadata.name)')
  gcloud run jobs executions describe $E --region=$R --format=json | python3 -c "
import json,sys,datetime as d
s=json.load(sys.stdin);t=s['status'];p=lambda x:d.datetime.fromisoformat(t[x].replace('Z','+00:00')) if x in t else None
c=json.dumps({'kind':'job','cpu':'$1','memory':'$2','case':'$3','run':'$ID','ok':t.get('succeededCount',0)==1,'execution_s':(p('completionTime')-p('startTime')).total_seconds() if p('completionTime') else None,'created':s['metadata']['creationTimestamp'],'done':t.get('completionTime')});print(c)" | tee -a ~/jobs.jsonl
done
gcloud storage ls "gs://$BK/clyote/job-$1-$2-$3-*/data/**" 2>/dev/null | wc -l
gcloud storage cp --quiet ~/jobs.jsonl gs://$BK/results/jobs.jsonl 2>/dev/null
