#!/bin/bash
# FB1 after training (pre-registration 2026-11-30 14:31): pull the Q8_0 GGUF converted on the VM (vm_post.sh, llama.cpp
# cd959bae9; checked by sha256), stop the Colab session once the guard has pulled the final files, serve FB1 on the Mac
# exactly like Main (Metal, 3 slots, same flags), then held-out 2 (3 emulators, as Main@Metal) and the two new held-out
# sets (mac_heldout_new.sh) once Main's runs on them are done.
cd /Users/alpha/lfm3-android
CB=$HOME/.local/bin/colab-b; S=fb1; M=models/fb1; mkdir -p $M
C() { perl -e 'alarm shift; exec @ARGV' "${T:-180}" "$CB" "$@" < /dev/null 2>&1 | grep -v -i "new version\|colab update\|silence"; }
log() { echo "[$(date +%T)] $*"; }
while true; do
  T=120 C download -s $S /content/srv/post.log $M/post.log > /dev/null
  grep -q "gguf sha" $M/post.log 2>/dev/null && break
  grep -qE "(convert|quant) rc [1-9]|build failed" $M/post.log 2>/dev/null && { log "VM conversion FAILED: $(tail -2 $M/post.log)"; exit 1; }
  sleep 120
done
SHA=$(sed -n 's/^gguf sha \([0-9a-f]*\)$/\1/p' $M/post.log | tail -1); log "GGUF ready on the VM (${SHA:0:16})"
for i in 1 2 3; do
  T=5400 C download -s $S /content/srv/cand-Q8_0.gguf $M/fb1-Q8_0.gguf.part | tail -1
  [ "$(shasum -a 256 $M/fb1-Q8_0.gguf.part | cut -c1-64)" = "$SHA" ] && { mv $M/fb1-Q8_0.gguf.part $M/fb1-Q8_0.gguf; break; }
  log "sha mismatch, retry $i"
done
[ -f $M/fb1-Q8_0.gguf ] || { log "GGUF download failed"; exit 1; }
log "GGUF pulled and verified"
until [ -f results/round15/train/fb1/merged.tar ] && [ -f results/round15/train/fb1/lora.tar ]; do sleep 60; done
log "final training files on the Mac"
# night 3 (owner: corrections on all 14 cloud emulators): the session stays up and serves the MAI-UI-8B teacher, tunnelled
# to the EC2 hub. Only once EC2 answers with OUR key at the address in logs/r15_cloud.env (a stopped host's old public IP
# may belong to someone else).
( until . logs/r15_cloud.env && ssh -o ConnectTimeout=10 -o BatchMode=yes -i $HOME/.ssh/ma_pool_aws.pem ubuntu@$EC2_IP true < /dev/null 2>/dev/null; do sleep 60; done
C upload -s $S scripts/training/r15/vm_teacher_fb1.sh /content/work/vm_teacher_fb1.sh | tail -1
perl -e 'alarm 120; exec @ARGV' $CB ssh -s $S -i $HOME/.ssh/colab_r15 -- bash -lc "(EC2_IP=$EC2_IP setsid nohup bash /content/work/vm_teacher_fb1.sh > /dev/null 2>&1 < /dev/null &); echo teacher-started" < /dev/null 2>&1 | tail -1
log "MAI-UI teacher setup started on the VM (tunnel to EC2 $EC2_IP:18082)" ) &
nohup llama-server -m $M/fb1-Q8_0.gguf --mmproj models/LFM3-VL-2B-GGUF/mmproj-LFM3-VL-2B-Q8_0.gguf -c 24576 --image-max-tokens 1024 \
  --reasoning-format deepseek -np 3 -ngl 99 --port 8123 --host 127.0.0.1 > logs/llama_server_fb1_8123.log 2>&1 < /dev/null &
until curl -s --max-time 2 127.0.0.1:8123/health | grep -q ok; do sleep 3; done
log "FB1 served on :8123"
until grep -q " done:" logs/heldout_new_main.log; do sleep 60; done
log "Main's new held-out sets are done; emulators free"
T2=$(.venv-aw/bin/python -c "import json,glob; print(','.join(sorted({json.load(open(f))['template'] for f in glob.glob('results/round15/heldout2/main/*.json')})))")
i=0
for s in 5570 5572 5574; do
  off=$(( (i+1)*100 ))
  (SIMAPPS_PORT_OFFSET=$off POOL_SIMAPPS=1 nohup .venv-aw/bin/python eval/pool/run_pool.py --serial emulator-$s --server http://127.0.0.1:8123 \
     --templates "$T2" --instances 3 --temps 0 --shard $i/3 --label heldout2_fb1 --out results/round15/heldout2/fb1 > results/round15/heldout2/fb1.shard$i.log 2>&1 < /dev/null &)
  i=$((i+1)); sleep 3
done
sleep 60
while pgrep -f "label heldout2_fb1" > /dev/null; do sleep 60; done
log "held-out 2 done: $(ls results/round15/heldout2/fb1/*.json | wc -l)"
bash scripts/training/r15/mac_heldout_new.sh fb1 http://127.0.0.1:8123
log "all FB1 held-out runs done"
