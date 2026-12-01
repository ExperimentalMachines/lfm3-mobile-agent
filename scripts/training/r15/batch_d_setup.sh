#!/bin/bash
# App expansion batch d (2026-12-01): prepare every pool host for the new-app rollouts. Per host: sync code and the batch
# files, fetch the APKs of the apps that got tasks (sha256-checked), copy the launcher APKs (profiles launcher_*), and on
# Azure hosts point the tunnel at EC2 (local 18080 = Main from the Mac, 18082 = the MAI-UI teacher). No addresses logged.
# Usage (Mac): AZ_IPS=<file> LAUNCHERS=<dir with launcher apks> bash scripts/training/r15/batch_d_setup.sh
set -u
cd "$(dirname "$0")/../../.."
. logs/r15_cloud.env
SP=${AZ_IPS:?}; L=${LAUNCHERS:?}; AK=$HOME/.ssh/ma_pool_azure; EK=$HOME/.ssh/ma_pool_aws.pem
log() { echo "[$(date +%T)] $*"; }
python3 - > /tmp/batch_d_fetch.tsv <<'EOF'
import json
need = {t["pkg"] for t in json.load(open("data/fdroid/tasks_d.json"))}
for x in json.load(open("data/fdroid/apps250c.json")):
    if x["pkg"] in need:
        print(f'{x["pkg"]}\t{x["file"].lstrip("/")}\t{x["sha256"]}')
EOF
log "APKs to fetch per host: $(wc -l < /tmp/batch_d_fetch.tsv)"
FILES="eval/pool scripts/training/r15 train/agent_format.py train/agent_guards.py train/screen_change.py eval/androidworld/lfm_agent.py
  eval/androidworld/maiui_agent.py eval/androidworld/app_resolver.py data/fdroid/tasks.json data/fdroid/tasks_d.json
  data/fdroid/apps250c.json data/fdroid/heldout_apps.json"
prep() {  # $1 = ssh target, $2 = key, $3 = label
  rsync -az -e "ssh -i $2" --relative $FILES "$1:lfm3/" < /dev/null
  scp -q -i "$2" /tmp/batch_d_fetch.tsv "$1:batch_d_fetch.tsv" < /dev/null
  ssh -i "$2" "$1" "mkdir -p ~/launchers" < /dev/null; scp -q -i "$2" "$L"/*.apk "$1:launchers/" < /dev/null
  log "$3: $(ssh -i "$2" "$1" "cd ~/lfm3 && bash scripts/training/r15/fdroid_fetch.sh ~/batch_d_fetch.tsv; ls ~/launchers/*.apk | wc -l" < /dev/null | tr '\n' ' ') launcher apks"
}
for i in $(seq 1 30); do ssh -o ConnectTimeout=10 -o BatchMode=yes -o StrictHostKeyChecking=accept-new -i $EK "ubuntu@${EC2_IP}" true < /dev/null 2>/dev/null && break; sleep 10; done
prep "ubuntu@${EC2_IP}" $EK ec2 &
while read -r n _ _ ip; do (
  for i in $(seq 1 30); do ssh -o ConnectTimeout=10 -o BatchMode=yes -i $AK "azureuser@${ip}" true < /dev/null 2>/dev/null && break; sleep 10; done
  prep "azureuser@${ip}" $AK "${n#ma-pool-}"
  scp -q -i $AK /tmp/fix_tunnel_remote.sh "azureuser@${ip}:fix_tunnel.sh" < /dev/null
  log "${n#ma-pool-}: $(ssh -i $AK "azureuser@${ip}" "bash ~/fix_tunnel.sh $EC2_IP 18082" < /dev/null 2>&1 | sed -E 's/[0-9]{1,3}(\.[0-9]{1,3}){3}/<ip>/g')"
) &
done < "$SP"
wait
log "setup done"
