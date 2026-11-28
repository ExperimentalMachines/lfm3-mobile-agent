#!/bin/bash
# Round 15 step 0 (docs/preregistrations/round-15-verified-own-rollouts.md): is 4-bit weights part of the AndroidWorld
# failure? One full seed pass of Main (prompt v4, greedy, the sealed harness's agent flags) with a given GGUF quant, on an
# already-booted emulator whose per-task reset was verified (scripts/androidworld/verify_reset.py). Starts its own
# llama-server, guards the emulator (scripts/androidworld/aw_emu_guard.sh), never touches the shared adb server.
# Usage: bash scripts/androidworld/diag_precision_pass.sh q4|q8 <seed> <console_port> <server_port> <out_dir> [temperature]
set -u
cd "$(dirname "$0")/../.." || exit 1
Q=$1; SEED=$2; CP=$3; PORT=$4; OUT=$5; TEMP=${6:-0}
GP=$((CP + 3000))
case "$Q" in
  q4) M=models/lfm3vl2b_v4-GGUF/LFM3-VL-2B-AndroidAgent-v4-Q4_K_M.gguf ;;
  q8) M=models/main_q8/LFM3-VL-2B-MobileAgent-Q8_0.gguf ;;
  *) echo "unknown quant $Q"; exit 2 ;;
esac
MM=models/LFM3-VL-2B-GGUF/mmproj-LFM3-VL-2B-Q8_0.gguf
for f in "$M" "$MM"; do [ -s "$f" ] || { echo "missing $f"; exit 1; }; done
mkdir -p "$OUT"; LOG=$OUT/run_output.log
lsof -nP -iTCP:$PORT -sTCP:LISTEN >/dev/null 2>&1 && { echo "port $PORT already in use; refusing"; exit 1; }
nohup llama-server -m "$M" --mmproj "$MM" -c 8192 --image-max-tokens 1024 --reasoning-format deepseek \
  -np 1 -ngl 99 --port $PORT --host 127.0.0.1 > "$OUT/llama_server.log" 2>&1 < /dev/null &
SP=$!; t0=$(date +%s)
until curl -s --max-time 5 127.0.0.1:$PORT/health | grep -q ok; do
  kill -0 $SP 2>/dev/null || { echo "[$(date +%T)] llama-server exited during startup"; exit 1; }
  [ $(( $(date +%s) - t0 )) -gt 600 ] && { kill $SP; echo "[$(date +%T)] llama-server not healthy after 600 s"; exit 1; }
  sleep 3
done
echo "[$(date +%T)] server :$PORT up ($Q, T=$TEMP); seed $SEED on emulator $CP -> $OUT"
nohup bash scripts/androidworld/aw_emu_guard.sh $CP $$ >> "$OUT/emu_guard.log" 2>&1 &
LABEL=lfm3vl2b_v4_${Q}_t${TEMP}
.venv-aw/bin/python eval/androidworld/run_aw.py --console_port=$CP --grpc_port=$GP --server_url=http://127.0.0.1:$PORT \
  --task_random_seed=$SEED --n_task_combinations=1 --output_path="$OUT" --agent=lfm --enable_thinking=true \
  --prompt_version=v4 --temperature=$TEMP --agent_label=$LABEL >> "$LOG" 2>&1
RC=$?
kill $SP 2>/dev/null
echo "[$(date +%T)] run_aw exit $RC"
