#!/bin/bash
# Mac: when control R0b (R0 at lr 2e-5) is served (EC2 :18083), stop the Main app-coverage sampling, run the held-out-2 set for R0b
# (same 23 task types x i0-i2, T=0, default profile as Main's baseline), then switch to the hydrogen teacher.
cd /Users/alpha/lfm3-android; . logs/r15_cloud.env; R=results/round15/rollouts
until ssh -o ConnectTimeout=10 -i ~/.ssh/ma_pool_aws.pem ubuntu@$EC2_IP 'curl -s --max-time 5 127.0.0.1:18083/v1/models' 2>/dev/null | grep -q r0b-Q8_0; do sleep 30; done
echo "[$(date +%T)] R0b served"
true  # the 28083 forward made for R0b is still up
for p in $(pgrep -f "run_pool.py --serial emulator-5|run_teacher.py --serial emulator-5"); do kill $p; done
sleep 10
T=$(.venv-aw/bin/python -c "import json,glob; print(','.join(sorted({json.load(open(f))['template'] for f in glob.glob('results/round15/heldout2/main/*.json')})))")
i=0
for s in 5570 5572 5574 5580; do
  off=$(( (i+1)*100 )); [ $s = 5580 ] && off=500
  SIMAPPS_PORT_OFFSET=$off POOL_SIMAPPS=1 nohup .venv-aw/bin/python eval/pool/run_pool.py --serial emulator-$s --server http://127.0.0.1:28083 --templates "$T" --instances 3 --temps 0 --shard $i/4 --label heldout2_r0b --out results/round15/heldout2/r0b > results/round15/heldout2/r0b.shard$i.log 2>&1 < /dev/null &
  i=$((i+1)); sleep 3
done
sleep 30
while pgrep -f "label heldout2_r0b" > /dev/null; do sleep 60; done
echo "[$(date +%T)] held-out 2 for R0bb done: $(ls results/round15/heldout2/r0b/*.json | wc -l) attempts"
bash scripts/training/r15/mac_fd_agy.sh
echo "[$(date +%T)] hydrogen teacher started"
