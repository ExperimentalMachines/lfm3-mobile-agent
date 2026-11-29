#!/bin/bash
# Mac: serving-path control. Main itself, served by the CUDA llama-server on the Colab L4 (EC2 :18080 -> Mac :28080),
# on the held-out-2 set (same 23 task types x i0-i2, T=0, default profile as Main's Metal baseline), then back to hydrogen.
cd /Users/alpha/lfm3-android; R=results/round15/rollouts
for p in $(pgrep -f "run_pool.py --serial emulator-5|run_teacher.py --serial emulator-5"); do kill $p; done
sleep 10
T=$(.venv-aw/bin/python -c "import json,glob; print(','.join(sorted({json.load(open(f))['template'] for f in glob.glob('results/round15/heldout2/main/*.json')})))")
i=0
for s in 5570 5572 5574 5580; do
  off=$(( (i+1)*100 )); [ $s = 5580 ] && off=500
  SIMAPPS_PORT_OFFSET=$off POOL_SIMAPPS=1 nohup .venv-aw/bin/python eval/pool/run_pool.py --serial emulator-$s --server http://127.0.0.1:28080 --templates "$T" --instances 3 --temps 0 --shard $i/4 --label heldout2_main_cuda --out results/round15/heldout2/main_cuda > results/round15/heldout2/main_cuda.shard$i.log 2>&1 < /dev/null &
  i=$((i+1)); sleep 3
done
sleep 30
while pgrep -f "label heldout2_main_cuda" > /dev/null; do sleep 60; done
echo "[$(date +%T)] held-out 2 Main@CUDA done: $(ls results/round15/heldout2/main_cuda/*.json | wc -l)"
bash scripts/training/r15/mac_fd_agy.sh
