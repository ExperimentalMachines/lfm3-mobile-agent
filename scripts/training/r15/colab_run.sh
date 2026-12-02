#!/bin/bash
# Round 15 training on Colab (account B, `colab-b`): get an A100 (else G4), install pinned packages, upload code + rows,
# start the blocking training cell (vm_wait.py). Run the guard (colab_guard_sync.sh) as a separate tracked job.
# Usage: RUN=r15a REPLAY_ROWS=6000 REPEAT=2 bash scripts/training/r15/colab_run.sh <rows.parquet>
set -u
cd "$(dirname "$0")/../../.."
[ -f logs/r15_cloud.env ] && . logs/r15_cloud.env  # EC2_IP, EC2_SG (gitignored)
# NO_EC2=1: the EC2 pool host is stopped (its old public IP may belong to someone else now): no tunnel, no SG change
[ "${NO_EC2:-0}" = 1 ] && unset EC2_IP EC2_SG
TRAIN_SH=${TRAIN_SH:-scripts/training/r15/vm_train.sh}
ROWS=${1:-}; RUN=${RUN:-r15a}; S=${SESSION:-$RUN}
CB=${COLAB_BIN:-$HOME/.local/bin/colab-b}
C() { "$CB" "$@" < /dev/null 2>&1 | grep -v -i "new version\|colab update\|silence"; }
have() { C sessions | grep -q "\[$S\]"; }
LOG=logs/colab_${RUN}.log; mkdir -p logs
log() { echo "[$(date +%T)] $*" | tee -a "$LOG"; }
# NO_ROWS=1: the run brings no new rows (e.g. vm_train_qwen.sh trains on Main's Hub dataset only)
[ "${NO_ROWS:-0}" = 1 ] || [ -s "$ROWS" ] || { log "missing rows $ROWS"; exit 1; }
end=$(( $(date +%s) + ${WAIT_S:-7200} ))
until have; do
  for g in ${GPUS:-A100 G4}; do have && break; C new -s "$S" --gpu $g | tail -1 | sed "s/^/$g: /" | tee -a "$LOG" | cut -c1-120; have && break; sleep 20; done
  [ "$(date +%s)" -gt $end ] && { log "NO GPU after ${WAIT_S:-7200}s"; exit 1; }
done
log "session: $(C sessions | grep "\[$S\]" | cut -c1-100)"
C upload -s "$S" "$HOME/.cache/huggingface/token" /content/.hf_token | tail -1
C exec -s "$S" --timeout 1500 -f scripts/training/r15/colab_bootstrap.py | grep -E "pip rc|versions|mismatch|Error" | tail -3 | tee -a "$LOG"
# EXTRA_PIP: extra packages for this run (e.g. flash-linear-attention for Qwen3.5's linear attention); versions printed
if [ -n "${EXTRA_PIP:-}" ]; then
  printf 'import subprocess\nr=subprocess.run("pip install -q %s", shell=True, capture_output=True, text=True)\nprint("extra pip rc", r.returncode, r.stderr[-300:])\nimport torch, transformers\ntry:\n    import fla; fv = fla.__version__\nexcept Exception as e:\n    fv = "import failed: " + str(e)[:120]\nprint("versions after extra pip", torch.__version__, transformers.__version__, "fla", fv)\n' "$EXTRA_PIP" > /tmp/r15_xpip_$$.py
  C exec -s "$S" --timeout 900 -f /tmp/r15_xpip_$$.py | grep -E "extra pip|versions after" | tee -a "$LOG"
fi
printf 'import os\nos.makedirs("/content/work", exist_ok=True)\nos.makedirs("/content/out", exist_ok=True)\nos.makedirs("/content/srv", exist_ok=True)\nprint("mk ok")\n' > /tmp/r15_mk_$$.py
C exec -s "$S" --timeout 120 -f /tmp/r15_mk_$$.py | tail -1
for pair in train/sft_vlm.py:/content/work/sft_vlm.py train/agent_format.py:/content/work/agent_format.py \
            $TRAIN_SH:/content/work/vm_train.sh \
            scripts/training/r15/vm_build_llama.sh:/content/work/vm_build_llama.sh ${POST_SH:-scripts/training/r15/vm_post.sh}:/content/work/vm_post.sh \
            ${EXTRA_UPLOADS:-} ${EC2_IP:+$HOME/.ssh/r15_colab_to_ec2:/content/srv/r15_ec2_key}; do
  C upload -s "$S" "${pair%%:*}" "${pair#*:}" | grep -q -i uploaded || { log "upload failed: ${pair%%:*}"; exit 1; }
done
# rows: uploads over ~100 MB fail (2026-11-29), so send 30 MB parts and join them on the VM, checked by sha256
if [ "${NO_ROWS:-0}" != 1 ]; then
P=/tmp/r15_rows_$$; mkdir -p $P; split -b 30m "$ROWS" $P/part.
for f in $P/part.*; do C upload -s "$S" "$f" "/content/work/rows.$(basename $f)" | grep -q -i uploaded || { log "upload failed: $f"; exit 1; }; done
SHA=$(shasum -a 256 "$ROWS" | cut -c1-64)
printf 'import glob,hashlib\nps=sorted(glob.glob("/content/work/rows.part.*"))\nb=b"".join(open(p,"rb").read() for p in ps)\nopen("/content/work/rows.parquet","wb").write(b)\nprint("ROWS", len(ps), hashlib.sha256(b).hexdigest())\n' > /tmp/r15_join_$$.py
got=$(C exec -s "$S" --timeout 300 -f /tmp/r15_join_$$.py | sed -n 's/^ROWS [0-9]* \([0-9a-f]*\)$/\1/p' | tail -1)
[ "$got" = "$SHA" ] || { log "rows sha mismatch on the VM (${got:-none})"; exit 1; }
rm -rf $P
log "uploaded code + rows ($(du -h "$ROWS" | cut -f1), sha256 checked)"
else log "uploaded code (no rows: NO_ROWS=1)"; fi
# let this VM (and only it) open the restricted reverse tunnel to the EC2 pool host
printf 'import subprocess\nprint("IP", subprocess.run("curl -s --max-time 10 https://checkip.amazonaws.com", shell=True, capture_output=True, text=True).stdout.strip())\n' > /tmp/r15_ip_$$.py
VMIP=$(C exec -s "$S" --timeout 60 -f /tmp/r15_ip_$$.py | sed -n 's/^IP \([0-9.]*\)$/\1/p' | tail -1)
log "VM IP: ${VMIP:-unknown}"
if [ -n "$VMIP" ] && [ -n "${EC2_SG:-}" ]; then
  out=$(aws ec2 authorize-security-group-ingress --region us-west-2 --group-id "${EC2_SG:?}" \
    --ip-permissions "IpProtocol=tcp,FromPort=22,ToPort=22,IpRanges=[{CidrIp=$VMIP/32,Description=colab-$RUN-tunnel}]" 2>&1)
  if [ $? = 0 ] || echo "$out" | grep -q Duplicate; then log "EC2 tunnel allowed for this VM"
  else log "WARNING: EC2 security group NOT updated (the served model will be unreachable): $(echo "$out" | head -1 | cut -c1-160)"; fi
fi
# resume: the newest checkpoint the guard pulled to the Mac goes back into /content/out/$RUN (sft_vlm resumes from it)
CK=$(ls results/round15/train/$RUN/checkpoint-*.tar 2>/dev/null | sort -t- -k2 -n | tail -1)
if [ -n "$CK" ]; then
  # a checkpoint tar is far over the ~100 MB upload limit (Qwen LoRA + optimizer: 790 MB; one-piece upload failed
  # 2026-12-02), so it goes up in 30 MB parts like the rows, joined and checked by sha256 on the VM, then unpacked
  P=/tmp/r15_ck_$$; rm -rf $P; mkdir -p $P; split -b 30m "$CK" $P/ck.part.
  for f in $P/ck.part.*; do C upload -s "$S" "$f" "/content/work/$(basename $f)" | grep -q -i uploaded || { log "resume upload failed: $f"; exit 1; }; done
  CKSHA=$(shasum -a 256 "$CK" | cut -c1-64)
  printf 'import glob,hashlib,subprocess,os\nps=sorted(glob.glob("/content/work/ck.part.*"))\nh=hashlib.sha256()\nwith open("/content/resume.tar","wb") as o:\n    for p in ps:\n        b=open(p,"rb").read(); h.update(b); o.write(b); os.remove(p)\nos.makedirs("/content/out/%s",exist_ok=True)\nprint("CKSHA", len(ps), h.hexdigest())\nprint("UNTAR", subprocess.run("tar -xf /content/resume.tar -C /content/out/%s && rm /content/resume.tar",shell=True).returncode)\n' "$RUN" "$RUN" > /tmp/r15_untar_$$.py
  out=$(C exec -s "$S" --timeout 900 -f /tmp/r15_untar_$$.py)
  echo "$out" | grep -E "^CKSHA|^UNTAR" | tee -a "$LOG"
  { echo "$out" | grep -q "^CKSHA [0-9]* $CKSHA$" && echo "$out" | grep -q "^UNTAR 0$"; } || { log "resume checkpoint join/unpack failed"; exit 1; }
  rm -rf $P; log "resumed from $(basename "$CK") (uploaded in parts, sha256 checked, unpacked)"
fi
nohup "$CB" exec -s "$S" --timeout 200000 --env RUN="$RUN" --env REPEAT="${REPEAT:-2}" --env REPLAY_ROWS="${REPLAY_ROWS:?}" \
  --env LR="${LR:-1e-4}" ${MAX_STEPS:+--env MAX_STEPS=$MAX_STEPS} ${BS:+--env BS=$BS} ${GA:+--env GA=$GA} ${NO_GC:+--env NO_GC=$NO_GC} ${SERVE:+--env SERVE=$SERVE} ${TUNNEL_PORT:+--env TUNNEL_PORT=$TUNNEL_PORT} ${EC2_IP:+--env EC2_IP=$EC2_IP} -f scripts/training/r15/vm_wait.py > "logs/colab_${RUN}_cell.log" 2>&1 < /dev/null &
for _ in $(seq 1 20); do
  sleep 30
  C ls -s "$S" "/content/out/$RUN" | grep -q -E "train.log|DONE" && { log "training cell up (train.log present)"; exit 0; }
done
log "CELL NOT CONFIRMED after 10 min"; tail -5 "logs/colab_${RUN}_cell.log"; exit 1
