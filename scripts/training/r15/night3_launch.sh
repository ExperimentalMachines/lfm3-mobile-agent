#!/bin/bash
# Night 3 (pre-registered 2026-11-30 18:08): once the MAI-UI-8B teacher answers on the EC2 hub (127.0.0.1:18082, reverse
# tunnel from the Colab L4 after FB1), start recovery_host.sh on all 14 cloud emulators: EC2 (4) on its pool sources plus
# Main's app-coverage failures (blind verdicts), each Azure host (2) on its own pool sources (az5 also app coverage).
# Per-host shards (offset 0, total = the host's emulators): sources differ per host. No addresses in the log.
# DEFER_T (passed to recovery_host.sh): templates moved to a last pass. RESTART=1: stop the hosts' running correction
# runners first (finished episodes are kept and skipped on restart; only the in-progress ones are lost).
# Usage (Mac): [DEFER_T=..] [RESTART=1] AZ_IPS=<file> bash scripts/training/r15/night3_launch.sh > logs/night3_launch.log 2>&1
set -u
cd "$(dirname "$0")/../../.."
. logs/r15_cloud.env
SP=${AZ_IPS:?file with Azure lines: name power state ip}
AK=$HOME/.ssh/ma_pool_azure; EK=$HOME/.ssh/ma_pool_aws.pem
R=results/round15/rollouts
log() { echo "[$(date +%T)] $*"; }
E() { ssh -o ConnectTimeout=15 -o BatchMode=yes -i "$EK" "ubuntu@${EC2_IP}" "$@" < /dev/null; }
A() { local ip=$1; shift; ssh -o ConnectTimeout=15 -o BatchMode=yes -i "$AK" "azureuser@${ip}" "$@" < /dev/null; }

log "waiting for the teacher on the EC2 hub"
for i in $(seq 1 360); do E "curl -s --max-time 5 127.0.0.1:18082/health" 2>/dev/null | grep -q ok && break; sleep 30; done
E "curl -s --max-time 5 127.0.0.1:18082/health" 2>/dev/null | grep -q ok || { log "teacher never came up; nothing started"; exit 1; }
log "teacher up on the hub: $(E "curl -s --max-time 5 127.0.0.1:18082/v1/models" | grep -o '"id":"[^"]*"' | head -1)"

STOP=""; [ "${RESTART:-0}" = 1 ] && STOP="pkill -f 'run_recovery[.]py'; sleep 5; "
HOSTENV="DEFER_T='${DEFER_T:-}' MODES_ODD='${MODES_ODD:-}'"
SRC_EC2="$R/main_q8_ext $R/main_q8_new $R/main_q8_low $R/main_q8_v6 $R/fdroid_main"
E "${STOP}cd ~/lfm3 && $HOSTENV VERDICTS=data/round16/verdicts_ec2.json bash scripts/training/r15/recovery_host.sh 18082 0 4 '$SRC_EC2' 5570 5572 5574 5576" \
  | sed 's/^/  ec2: /'
log "EC2 started (4 emulators)"

while read -r n _ _ ip; do
  h=${n#ma-pool-}
  A "$ip" "curl -s --max-time 5 127.0.0.1:18082/health" 2>/dev/null | grep -q ok || { log "$h: teacher not reachable through its tunnel; skipped"; continue; }
  if [ "$h" = az5 ]; then
    A "$ip" "${STOP}cd ~/lfm3 && $HOSTENV VERDICTS=data/round16/verdicts_az5.json bash scripts/training/r15/recovery_host.sh 18082 0 2 '$R/main_q8_v7 $R/fdroid_main' 5570 5572" | sed "s/^/  $h: /"
  else
    A "$ip" "${STOP}cd ~/lfm3 && $HOSTENV bash scripts/training/r15/recovery_host.sh 18082 0 2 '$R/main_q8_v7' 5570 5572" | sed "s/^/  $h: /"
  fi
  log "$h started (2 emulators)"
done < "$SP"
log "launch done"
