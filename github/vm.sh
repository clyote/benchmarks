#!/bin/bash
# vm.sh ROLE MACHINE CASES REPEAT [LIMITS] [LOW] [HOURS] : one machine that runs its round and deletes itself
B=$(gcloud config get-value project 2>/dev/null); R=us-central1; Z=${ZONE:-us-central1-a}
tar czf ~/kitgh.tgz -C ~/kitgh . && gcloud storage cp --quiet ~/kitgh.tgz gs://$B-data/kit/kit.tgz 2>/dev/null
N=$1-$(echo $2 | tr -d _)-$(date +%H%M%S)
printf '%s' "$3" > ~/m.cases; printf '%s' "${5:-0}" > ~/m.limits
gcloud compute instances create $N --zone=$Z --machine-type=$2 --image-family=ubuntu-2404-lts-amd64 --image-project=ubuntu-os-cloud --boot-disk-size=${DISK:-60}GB --boot-disk-type=pd-ssd \
  --service-account=bench-runner@$B.iam.gserviceaccount.com --scopes=cloud-platform --max-run-duration=${7:-3}h --instance-termination-action=DELETE \
  --metadata=bucket=$B-data,role=$1,streams="${STREAMS:-issues=tokio-rs/tokio;commits=rust-lang/cargo}",repeat=$4,low=${6:-0},keep=${KEEP:-0},clyote=${CLYOTE:-0.1.4} \
  --metadata-from-file=startup-script=$HOME/kitgh/startup.sh,cases=$HOME/m.cases,limits=$HOME/m.limits --format='value(name,status)' 2>&1 | tail -2
