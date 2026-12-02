#!/bin/bash
# Qwen3.5-2B run: resume the Mac evaluation after the Mac restarted (2026-12-02 ~19:57 PHT; the chain had stopped at
# 17:32 with held-out 2 at 67 / 69). Brings back what the restart killed (the 3 pool emulators from the base snapshot,
# the simulated-app servers for held-out 2, Qwen's llama-server with Main's flags), then runs the rest of qwen_after.sh:
# held-out 2 (run_pool skips finished episodes), Catima/openScale + F-Droid, the carve-out. Same settings as before.
# Run detached so a session end cannot kill it:
#   perl -e 'use POSIX qw(setsid); setsid(); exec @ARGV' caffeinate -is bash scripts/training/r15/qwen_resume.sh > logs/qwen_resume.log 2>&1 &
cd /Users/alpha/lfm3-android
log() { echo "[$(date +%T)] $*"; }
M=models/qwen1
for off in 100 200 300; do REPO=$PWD PY=$PWD/.venv-aw/bin/python bash scripts/training/r15/simapps_up.sh $off | tr '\n' ' '; echo; done
for s in 5570 5572 5574; do
  PYTHONPATH=eval/pool .venv-aw/bin/python -c "from device import Dev; d=Dev('emulator-$s'); print('$s alive' if d.alive() else ('$s booting', d.relaunch()))" &
done
wait
log "emulators: $(adb devices | grep -c 'emulator-55[67][024].*device')/3 up"
if ! curl -s --max-time 2 127.0.0.1:8123/health | grep -q ok; then
  nohup "$(command -v llama-server)" -m $M/qwen1-Q8_0.gguf --mmproj $M/mmproj-qwen1-F16.gguf -c 24576 --image-max-tokens 1024 \
    --reasoning-format deepseek -np 3 -ngl 99 --port 8123 --host 127.0.0.1 >> logs/llama_server_qwen1_8123.log 2>&1 < /dev/null &
  until curl -s --max-time 2 127.0.0.1:8123/health | grep -q ok; do sleep 3; done
fi
log "Qwen served on :8123"
T2=$(.venv-aw/bin/python -c "import json,glob; print(','.join(sorted({json.load(open(f))['template'] for f in glob.glob('results/round15/heldout2/main/*.json')})))")
P=""; i=0
for s in 5570 5572 5574; do
  off=$(( (i+1)*100 ))
  SIMAPPS_PORT_OFFSET=$off POOL_SIMAPPS=1 .venv-aw/bin/python eval/pool/run_pool.py --serial emulator-$s --server http://127.0.0.1:8123 \
     --templates "$T2" --instances 3 --temps 0 --shard $i/3 --label heldout2_qwen --out results/round15/heldout2/qwen >> results/round15/heldout2/qwen.shard$i.log 2>&1 < /dev/null &
  P="$P $!"; i=$((i+1)); sleep 3
done
wait $P  # only the runners: a bare `wait` also waits for the llama-server this script may have started (never ends)
log "held-out 2 done: $(ls results/round15/heldout2/qwen/*.json | wc -l | tr -d ' ')"
bash scripts/training/r15/mac_heldout_new.sh qwen http://127.0.0.1:8123
log "Catima/openScale + F-Droid done"
bash scripts/training/r15/mac_heldout_bd.sh qwen http://127.0.0.1:8123
log "Qwen carve-out run done"
