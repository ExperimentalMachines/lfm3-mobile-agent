#!/bin/bash
# End of night 3: stop the correction runners on every host, pull every host's corrections and logs to the Mac, then
# deallocate the Azure VMs, stop the EC2 pool host and stop both teacher Colab sessions (fb1 on colab-b, teachA on colab).
# Training sessions (fb2) are NOT touched. Addresses stay out of the log.
# Usage (Mac): AZ_IPS=logs/r15_azure_ips.env bash scripts/training/r15/night3_shutdown.sh > logs/night3_shutdown.log 2>&1
set -u
cd "$(dirname "$0")/../../.."
. logs/r15_cloud.env
SP=${AZ_IPS:?file with Azure lines: name power state ip}
AK=$HOME/.ssh/ma_pool_azure; EK=$HOME/.ssh/ma_pool_aws.pem; R=results/round15/rollouts
log() { echo "[$(date +%T)] $*"; }
E() { ssh -o ConnectTimeout=15 -o BatchMode=yes -i "$EK" "ubuntu@${EC2_IP}" "$@" < /dev/null; }
A() { local ip=$1; shift; ssh -o ConnectTimeout=15 -o BatchMode=yes -i "$AK" "azureuser@${ip}" "$@" < /dev/null; }
STOP="pkill -f 'run_recovery[.]py'; sleep 3; pkill -f 'qemu-syste[m]'; pkill -f 'simapp[s]/'; echo stopped"
log "ec2: $(E "$STOP")"
while read -r n _ _ ip; do log "${n#ma-pool-}: $(A "$ip" "$STOP")"; done < "$SP"
mkdir -p $R/ec2
rsync -az -e "ssh -i $EK" --exclude="*.tmp" "ubuntu@${EC2_IP}:lfm3/results/round15/rollouts/recovery_r4" $R/ec2/ && \
  rsync -az -e "ssh -i $EK" --include="recovery_r4.*.log" --exclude="*" "ubuntu@${EC2_IP}:lfm3/results/round15/rollouts/" $R/ec2/ && \
  log "ec2 synced: $(ls $R/ec2/recovery_r4 | grep -c 'json$') episodes"
while read -r n _ _ ip; do h=${n#ma-pool-}; mkdir -p $R/$h
  rsync -az -e "ssh -i $AK" --exclude="*.tmp" "azureuser@${ip}:lfm3/results/round15/rollouts/recovery_r4" $R/$h/ < /dev/null && \
    rsync -az -e "ssh -i $AK" --include="recovery_r4.*.log" --exclude="*" "azureuser@${ip}:lfm3/results/round15/rollouts/" $R/$h/ < /dev/null && \
    log "$h synced: $(ls $R/$h/recovery_r4 | grep -c 'json$') episodes"
done < "$SP"
az vm deallocate --no-wait --ids $(az vm list --query "[?starts_with(name,'ma-pool-az')].id" -o tsv) && log "Azure VMs deallocating"
ID=$(aws ec2 describe-instances --region us-west-2 --filters "Name=tag:Name,Values=ma-pool-1" "Name=instance-state-name,Values=running" \
  --query "Reservations[].Instances[].InstanceId" --output text)
[ -n "$ID" ] && aws ec2 stop-instances --region us-west-2 --instance-ids $ID > /dev/null && log "EC2 pool host stopping"
perl -e 'alarm 120; exec @ARGV' $HOME/.local/bin/colab-b stop -s fb1 < /dev/null 2>&1 | tail -1
perl -e 'alarm 120; exec @ARGV' $HOME/.local/bin/colab stop -s teachA < /dev/null 2>&1 | tail -1
log "teacher sessions stopped; shutdown done"
