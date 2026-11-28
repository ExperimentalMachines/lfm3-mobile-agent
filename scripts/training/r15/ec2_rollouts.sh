#!/bin/bash
# Round 15 rollouts on the EC2 pool host: N -read-only instances of the ma-pool AVD (each reset = relaunch from
# pool_base), one run_pool.py shard per emulator, the model served from Colab through the reverse tunnel (127.0.0.1:18080).
# Usage (on EC2): [SHARD_OFFSET=0 SHARD_TOTAL=N] bash scripts/training/r15/ec2_rollouts.sh <out_dir> <n_emulators> [run_pool args...]
set -u
cd ~/lfm3
OUT=$1; N=$2; shift 2
export ANDROID_HOME=$HOME/android ADB=$HOME/android/platform-tools/adb PATH=$HOME/android/platform-tools:$HOME/android/emulator:$PATH
curl -s --max-time 5 127.0.0.1:18080/health | grep -q ok || { echo "model server not reachable through the tunnel"; exit 1; }
mkdir -p "$OUT" logs
for i in $(seq 0 $((N - 1))); do
  p=$((5570 + 2 * i))
  setsid nohup ~/venv/bin/python eval/pool/run_pool.py --serial emulator-$p --server http://127.0.0.1:18080 \
    --shard $((i + ${SHARD_OFFSET:-0}))/${SHARD_TOTAL:-$N} --out "$OUT" "$@" > "$OUT.shard$i.log" 2>&1 < /dev/null &
  sleep 20   # stagger the first boots
done
echo "started $N shards -> $OUT"
