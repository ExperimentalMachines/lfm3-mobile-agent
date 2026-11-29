#!/bin/bash
# Round 15 gate A (prereg step 5): Main (EC2/tunnel port 18080) vs the candidate (18081), greedy, on the held-out pool:
# the 9 heldout_template templates on the training apps + the 6 templates of the 2 held-out apps, instances 0..5.
# Each emulator runs its share of instances for BOTH models (Main first, then the candidate), so conditions are paired.
# Usage (on a pool host): [MAIN_LABEL=.. CAND_LABEL=..] bash scripts/training/r15/gate_a.sh <shard_offset> <shard_total> <n_emulators>
set -u
cd ~/lfm3
OFF=$1; TOT=$2; N=$3
MAIN_LABEL=${MAIN_LABEL:-gateA_main}; CAND_LABEL=${CAND_LABEL:-gateA_cand}  # new labels = a fresh paired run (run_pool
# skips attempts already in its output folder, so an old label would silently reuse old results)
export ANDROID_HOME=$HOME/android ADB=$HOME/android/platform-tools/adb PATH=$HOME/android/platform-tools:$HOME/android/emulator:$PATH
mkdir -p results/round15/gate_a
T=$(~/venv/bin/python -c "import sys; sys.path.insert(0,'eval/pool'); from tasks import TEMPLATES; print(','.join(t.name for t in TEMPLATES if t.split != 'train'))")
for p in 18080 18081; do curl -s --max-time 5 127.0.0.1:$p/health | grep -q ok || { echo "server $p not reachable"; exit 1; }; done
for i in $(seq 0 $((N - 1))); do
  e=$((5570 + 2 * i)); s=$((OFF + i))
  ( for spec in "18080 $MAIN_LABEL" "18081 $CAND_LABEL"; do set -- $spec
      ~/venv/bin/python eval/pool/run_pool.py --serial emulator-$e --server http://127.0.0.1:$1 --templates "$T" \
        --instances 6 --temps 0 --shard $s/$TOT --label $2 --out results/round15/gate_a/$2 >> results/round15/gate_a/$2.shard$s.log 2>&1
    done ) &
  sleep 15
done
wait
echo "gate A shards $OFF..$((OFF + N - 1)) of $TOT done"
