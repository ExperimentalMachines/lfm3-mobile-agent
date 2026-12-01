#!/bin/bash
# Batch d: once Main's runs are done, spread the teacher's REMAINING tasks over all 14 emulators. Teacher 1 (L4, hub
# 18082) serves az1, az2, az5; teacher 2 (A100, hub 18083) serves az3, az4 (tunnels already mapped) and EC2 (local 18083).
# Steps: union of finished teacher episodes on every host -> tasks_d_rem.json; stop the teacher runners (in-progress
# episodes are lost); restart run_teacher shards 0..13 over the remainder. No addresses logged.
# Usage (Mac): AZ_IPS=<file> bash scripts/training/r15/batch_d_respread.sh
set -u
cd "$(dirname "$0")/../../.."
. logs/r15_cloud.env
SP=${AZ_IPS:?}; AK=$HOME/.ssh/ma_pool_azure; EK=$HOME/.ssh/ma_pool_aws.pem; R=results/round15/rollouts
log() { echo "[$(date +%T)] $*"; }
E() { ssh -o ConnectTimeout=15 -i "$EK" "ubuntu@${EC2_IP}" "$@" < /dev/null; }
A() { local ip=$1; shift; ssh -o ConnectTimeout=15 -i "$AK" "azureuser@${ip}" "$@" < /dev/null; }
ip_of() { awk -v n="ma-pool-$1" '$1==n{print $4}' "$SP"; }
# 1. stop teacher runners on az1-az4 first, so nothing finishes between listing and restart
for h in az1 az2 az3 az4; do A "$(ip_of $h)" "pkill -f 'run_teacher[.]py'; sleep 2; echo stopped" > /dev/null; done
log "teacher runners stopped"
# 2. finished teacher episodes (batch d) on every host
: > /tmp/bd_done.txt
for h in az1 az2 az3 az4; do A "$(ip_of $h)" "ls ~/lfm3/$R/fdroid_teacher/ 2>/dev/null | grep 'json$'" >> /tmp/bd_done.txt; done
python3 - <<'EOF'
import json
done = {l.split("__")[0] for l in open("/tmp/bd_done.txt") if l.strip()}
tasks = json.load(open("data/fdroid/tasks_d.json"))
rem = [t for t in tasks if t["name"] not in done]
json.dump(rem, open("data/fdroid/tasks_d_rem.json", "w"), indent=1)
print(f"teacher done {len(tasks) - len(rem)}, remaining {len(rem)}")
EOF
log "remainder written"
# 3. restart over the remainder on 14 emulators (global shards 0..13)
P="default,default,small,dense,large_font,dark,small_dark,dialogs,launcher_murine,launcher_milki,launcher_pie"
rsync -az -e "ssh -i $EK" --relative data/fdroid/tasks_d_rem.json "ubuntu@${EC2_IP}:lfm3/" < /dev/null
E "cd ~/lfm3 && FDROID_TASKS=\$HOME/lfm3/data/fdroid/tasks_d_rem.json PROF=$P bash scripts/training/r15/fdroid_host.sh teacher 18083 10 14 5570 5572 5574 5576 | grep -c attempts" | sed 's/^/  ec2 shards: /'
off=0
for h in az1 az2 az3 az4 az5; do
  ip=$(ip_of $h); rsync -az -e "ssh -i $AK" --relative data/fdroid/tasks_d_rem.json "azureuser@${ip}:lfm3/" < /dev/null
  A "$ip" "cd ~/lfm3 && FDROID_TASKS=\$HOME/lfm3/data/fdroid/tasks_d_rem.json PROF=$P bash scripts/training/r15/fdroid_host.sh teacher 18082 $off 14 5570 5572 | grep -c attempts" | sed "s/^/  $h shards: /"
  off=$((off + 2))
done
log "respread done"
