#!/bin/bash
# Night 3: a second MAI-UI-8B teacher on the OTHER Colab account (plain `colab`, account A): get an L4 (the llama.cpp build
# targets sm_80/sm_89 only), install the pinned packages (colab_bootstrap.py, as on the first teacher's VM), upload
# the llama.cpp build script, vm_teacher.sh and the restricted EC2 tunnel key, allow this VM in the EC2 security group,
# start the blocking teacher cell (vm_teacher_cell.py: build -> convert -> serve -> reverse tunnel to EC2 localhost:$RPORT).
# Addresses stay out of the log. Usage: [CB=colab S=teachA RPORT=18083] bash scripts/training/r15/colab_teacher.sh
set -u
cd "$(dirname "$0")/../../.."
. logs/r15_cloud.env  # EC2_IP, EC2_SG (gitignored)
CB=${CB:-$HOME/.local/bin/colab}; S=${S:-teachA}; RPORT=${RPORT:-18083}; LPORT=${LPORT:-18093}
LOG=logs/colab_${S}.log
log() { echo "[$(date +%T)] $*" | tee -a "$LOG"; }
C() { perl -e 'alarm shift; exec @ARGV' "${T:-180}" "$CB" "$@" < /dev/null 2>&1 | grep -v -i "new version\|colab update\|silence"; }
have() { C sessions | grep -q "\[$S\]"; }
end=$(( $(date +%s) + ${WAIT_S:-3600} ))
until have; do
  for g in ${GPUS:-L4}; do have && break; C new -s "$S" --gpu $g | tail -1 | sed "s/^/$g: /" | tee -a "$LOG" | cut -c1-120; have && break; sleep 20; done
  [ "$(date +%s)" -gt $end ] && { log "NO GPU after ${WAIT_S:-3600}s"; exit 1; }
done
log "session: $(C sessions | grep "\[$S\]" | cut -c1-100)"
T=1600 C exec -s "$S" --timeout 1500 -f scripts/training/r15/colab_bootstrap.py | grep -E "pip rc|versions|mismatch|Error|L4|A100" | tail -4 | tee -a "$LOG"
printf 'import os\nos.makedirs("/content/work", exist_ok=True)\nos.makedirs("/content/srv", exist_ok=True)\nprint("mk ok")\n' > /tmp/r15_mk_$$.py
C exec -s "$S" --timeout 120 -f /tmp/r15_mk_$$.py | tail -1
for pair in scripts/training/r15/vm_build_llama.sh:/content/work/vm_build_llama.sh scripts/training/r15/vm_teacher.sh:/content/work/vm_teacher.sh \
            $HOME/.ssh/r15_colab_to_ec2:/content/srv/r15_ec2_key; do
  C upload -s "$S" "${pair%%:*}" "${pair#*:}" | grep -q -i uploaded || { log "upload failed: ${pair%%:*}"; exit 1; }
done
log "uploaded build script, teacher script, tunnel key"
printf 'import subprocess\nprint("IP", subprocess.run("curl -s --max-time 10 https://checkip.amazonaws.com", shell=True, capture_output=True, text=True).stdout.strip())\n' > /tmp/r15_ip_$$.py
VMIP=$(T=90 C exec -s "$S" --timeout 60 -f /tmp/r15_ip_$$.py | sed -n 's/^IP \([0-9.]*\)$/\1/p' | tail -1)
if [ -n "$VMIP" ]; then
  out=$(aws ec2 authorize-security-group-ingress --region us-west-2 --group-id "${EC2_SG:?}" \
    --ip-permissions "IpProtocol=tcp,FromPort=22,ToPort=22,IpRanges=[{CidrIp=$VMIP/32,Description=colab-$S-teacher}]" 2>&1)
  if [ $? = 0 ] || echo "$out" | grep -q Duplicate; then log "EC2 tunnel allowed for this VM"
  else log "WARNING: EC2 security group NOT updated: $(echo "$out" | head -1 | cut -c1-120)"; exit 1; fi
else log "VM IP unknown: EC2 security group not updated"; exit 1; fi
nohup "$CB" exec -s "$S" --timeout 200000 --env EC2_IP="$EC2_IP" --env LPORT="$LPORT" --env RPORT="$RPORT" \
  -f scripts/training/r15/vm_teacher_cell.py > "logs/colab_${S}_cell.log" 2>&1 < /dev/null &
log "teacher cell started (build, convert, serve, tunnel to EC2 localhost:$RPORT)"
