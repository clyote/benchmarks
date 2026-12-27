#!/bin/bash
# Prepares the machine for its role, runs it, uploads the results and deletes itself.
exec >> /var/bench-log.txt 2>&1; set -x
A(){ curl -sf -H 'Metadata-Flavor: Google' "http://metadata.google.internal/computeMetadata/v1/instance/$1"; }
[ -e /var/bench/started ] && exit 0
mkdir -p /var/bench/kit; touch /var/bench/started; ln -s /var/bench-log.txt /var/bench/log.txt
B=$(A attributes/bucket); R=$(A attributes/role)
command -v gcloud || { snap install google-cloud-cli --classic; }
gcloud storage cp --quiet gs://$B/kit/kit.tgz /var/bench/ && tar xzf /var/bench/kit.tgz -C /var/bench/kit
export DEBIAN_FRONTEND=noninteractive
set +x; gcloud storage cat gs://$B/private/gh.token > /var/bench/gh.token; chmod 600 /var/bench/gh.token; set -x
apt-get update -q; apt-get install -qy python3-venv iptables
python3 -m venv /var/bench/venv; /var/bench/venv/bin/pip -q install pyarrow
if [ $R != clyote ]; then
  set +x; gcloud storage cat gs://$B/private/hmac.json > /var/bench/hmac.json; chmod 600 /var/bench/hmac.json; set -x
  apt-get install -qy docker.io
fi
if [ $R = pyairbyte ]; then
  T=$(date +%s); /var/bench/venv/bin/pip -q install airbyte; docker pull -q airbyte/destination-gcs:latest
  echo "pyairbyte installed in $(( $(date +%s) - T )) s"; /var/bench/venv/bin/pip list 2>/dev/null | grep -i airbyte; docker images
fi
[ $R = airbyte ] && { curl -LsfS https://get.airbyte.com | bash -; abctl version; }
sleep 20
cd /var/bench/kit && PYTHONUNBUFFERED=1 /var/bench/venv/bin/python run_$R.py; echo "finished rc=$?"
gcloud storage cp --quiet /var/bench-log.txt gs://$B/results/$(A name)/log.txt
[ "$(A attributes/keep)" = 1 ] || gcloud compute instances delete $(A name) --zone=$(A zone | sed 's|.*/||') --quiet
