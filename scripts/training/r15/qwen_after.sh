#!/bin/bash
# Qwen3.5-2B run after training: pull the Q8_0 GGUF and the F16 vision projector converted on the VM (vm_post_qwen.sh,
# llama.cpp cd959bae9; each checked by sha256), stop the Colab session once the guard has pulled the final files, serve
# the model on the Mac exactly like Main (Metal, 3 slots, same flags), then the four held-out sets with label "qwen".
cd /Users/alpha/lfm3-android
CB=$HOME/.local/bin/colab; S=${S:-qwen1}; M=models/qwen1; mkdir -p $M
C() { perl -e 'alarm shift; exec @ARGV' "${T:-180}" "$CB" "$@" < /dev/null 2>&1 | grep -v -i "new version\|colab update\|silence"; }
log() { echo "[$(date +%T)] $*"; }
while true; do
  T=120 C download -s $S /content/srv/post.log $M/post.log > /dev/null
  grep -q "gguf sha" $M/post.log 2>/dev/null && break
  grep -qE "(convert|mmproj|quant) rc [1-9]|build failed|RESTORE FAILED" $M/post.log 2>/dev/null && { log "VM conversion FAILED: $(tail -3 $M/post.log)"; exit 1; }
  sleep 120
done
get() {  # get <remote file> <local file> <sha>
  for i in 1 2 3; do
    T=5400 C download -s $S /content/srv/$1 $2.part | tail -1
    [ "$(shasum -a 256 $2.part | cut -c1-64)" = "$3" ] && { mv $2.part $2; return 0; }
    log "sha mismatch $1, retry $i"
  done
  return 1
}
get cand-Q8_0.gguf $M/qwen1-Q8_0.gguf "$(sed -n 's/^gguf sha \([0-9a-f]*\)$/\1/p' $M/post.log | tail -1)" || { log "GGUF download failed"; exit 1; }
get mmproj-cand-F16.gguf $M/mmproj-qwen1-F16.gguf "$(sed -n 's/^mmproj sha \([0-9a-f]*\)$/\1/p' $M/post.log | tail -1)" || { log "mmproj download failed"; exit 1; }
log "GGUF + mmproj pulled and verified"
until [ -f results/round15/train/qwen1/merged.tar ] && [ -f results/round15/train/qwen1/lora.tar ]; do sleep 60; done
log "final training files on the Mac"
T=120 C stop -s $S | tail -1
log "Colab session $S stopped"
nohup llama-server -m $M/qwen1-Q8_0.gguf --mmproj $M/mmproj-qwen1-F16.gguf -c 24576 --image-max-tokens 1024 \
  --reasoning-format deepseek -np 3 -ngl 99 --port 8123 --host 127.0.0.1 > logs/llama_server_qwen1_8123.log 2>&1 < /dev/null &
until curl -s --max-time 2 127.0.0.1:8123/health | grep -q ok; do sleep 3; done
log "Qwen served on :8123"
T2=$(.venv-aw/bin/python -c "import json,glob; print(','.join(sorted({json.load(open(f))['template'] for f in glob.glob('results/round15/heldout2/main/*.json')})))")
i=0
for s in 5570 5572 5574; do
  off=$(( (i+1)*100 ))
  (SIMAPPS_PORT_OFFSET=$off POOL_SIMAPPS=1 nohup .venv-aw/bin/python eval/pool/run_pool.py --serial emulator-$s --server http://127.0.0.1:8123 \
     --templates "$T2" --instances 3 --temps 0 --shard $i/3 --label heldout2_qwen --out results/round15/heldout2/qwen > results/round15/heldout2/qwen.shard$i.log 2>&1 < /dev/null &)
  i=$((i+1)); sleep 3
done
sleep 60
while pgrep -f "label heldout2_qwe[n]" > /dev/null; do sleep 60; done
log "held-out 2 done: $(ls results/round15/heldout2/qwen/*.json | wc -l)"
bash scripts/training/r15/mac_heldout_new.sh qwen http://127.0.0.1:8123
log "Catima/openScale + F-Droid done"
bash scripts/training/r15/mac_heldout_bd.sh qwen http://127.0.0.1:8123
log "Qwen carve-out run done"
