#!/bin/bash
# FB3 after training (pre-registration 2026-12-01 14:38): pull the Q8_0 GGUF converted on the VM (vm_post.sh, llama.cpp
# cd959bae9; checked by sha256), stop the Colab session (account A) once the guard has pulled the final files, serve FB3 on
# the Mac exactly like Main and FB1 (Metal, 3 slots, same flags), then held-out 2 and the two new held-out sets.
cd /Users/alpha/lfm3-android
CB=$HOME/.local/bin/colab; S=fb3; M=models/fb3; mkdir -p $M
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
  T=5400 C download -s $S /content/srv/cand-Q8_0.gguf $M/fb3-Q8_0.gguf.part | tail -1
  [ "$(shasum -a 256 $M/fb3-Q8_0.gguf.part | cut -c1-64)" = "$SHA" ] && { mv $M/fb3-Q8_0.gguf.part $M/fb3-Q8_0.gguf; break; }
  log "sha mismatch, retry $i"
done
[ -f $M/fb3-Q8_0.gguf ] || { log "GGUF download failed"; exit 1; }
log "GGUF pulled and verified"
until [ -f results/round15/train/fb3/merged.tar ] && [ -f results/round15/train/fb3/lora.tar ]; do sleep 60; done
log "final training files on the Mac"
T=120 C stop -s $S | tail -1
log "Colab session $S stopped"
nohup llama-server -m $M/fb3-Q8_0.gguf --mmproj models/LFM3-VL-2B-GGUF/mmproj-LFM3-VL-2B-Q8_0.gguf -c 24576 --image-max-tokens 1024 \
  --reasoning-format deepseek -np 3 -ngl 99 --port 8123 --host 127.0.0.1 > logs/llama_server_fb3_8123.log 2>&1 < /dev/null &
until curl -s --max-time 2 127.0.0.1:8123/health | grep -q ok; do sleep 3; done
log "FB3 served on :8123"
T2=$(.venv-aw/bin/python -c "import json,glob; print(','.join(sorted({json.load(open(f))['template'] for f in glob.glob('results/round15/heldout2/main/*.json')})))")
i=0
for s in 5570 5572 5574; do
  off=$(( (i+1)*100 ))
  (SIMAPPS_PORT_OFFSET=$off POOL_SIMAPPS=1 nohup .venv-aw/bin/python eval/pool/run_pool.py --serial emulator-$s --server http://127.0.0.1:8123 \
     --templates "$T2" --instances 3 --temps 0 --shard $i/3 --label heldout2_fb3 --out results/round15/heldout2/fb3 > results/round15/heldout2/fb3.shard$i.log 2>&1 < /dev/null &)
  i=$((i+1)); sleep 3
done
sleep 60
while pgrep -f "label heldout2_fb3" > /dev/null; do sleep 60; done
log "held-out 2 done: $(ls results/round15/heldout2/fb3/*.json | wc -l)"
bash scripts/training/r15/mac_heldout_new.sh fb3 http://127.0.0.1:8123
log "all FB3 held-out runs done"
bash scripts/training/r15/mac_heldout_bd.sh fb3 http://127.0.0.1:8123
log "FB3 carve-out run done"
