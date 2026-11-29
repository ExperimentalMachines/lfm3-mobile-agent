#!/bin/bash
# Expert iteration 1 (FD1) evaluation, served on EC2 :18083 (A100). Fair comparisons: held-out 2 on the Mac through the
# CUDA path (vs Main@CUDA 11/69), AndroidWorld seed 7 on ma-pool-az2 (vs Main 19/116, CUDA), screen-checked.
cd /Users/alpha/lfm3-android; . logs/r15_cloud.env
K=$HOME/.ssh/ma_pool_aws.pem; AK=$HOME/.ssh/ma_pool_azure
log() { echo "[$(date +%T)] $*"; }
until ssh -o ConnectTimeout=10 -i $K ubuntu@$EC2_IP 'curl -s --max-time 5 127.0.0.1:18083/v1/models' < /dev/null 2>/dev/null | grep -q fd1-Q8_0; do sleep 30; done
log "FD1 served"
# AndroidWorld seed 7 on az2: pause its teacher shards, run the sealed pass, resume
ssh -i $AK azureuser@20.172.4.118 'for p in $(pgrep -f "^/home/azureuser/venv/bin/python eval/pool/run_teacher.py"); do kill $p; done; cd ~/lfm3 && (EXPECT_MODEL=fd1-Q8_0 setsid nohup bash -c "bash scripts/androidworld/linux_paired_aw.sh fd1_q8 7 18083 > logs/linux_aw_fd1_q8_seed7.log 2>&1; bash scripts/training/r15/fdroid_host.sh teacher 18082 6 8 5570 5572 > /dev/null 2>&1" > /dev/null 2>&1 < /dev/null &); sleep 3' < /dev/null
log "AndroidWorld seed 7 started on ma-pool-az2"
# held-out 2 on the Mac through CUDA (EC2 :18083 -> Mac :28083)
for p in $(pgrep -f "eval/pool/run_teacher.py --serial emulator-5"); do kill $p; done
sleep 10
T=$(.venv-aw/bin/python -c "import json,glob; print(','.join(sorted({json.load(open(f))['template'] for f in glob.glob('results/round15/heldout2/main/*.json')})))")
i=0
for s in 5570 5572 5574 5580; do
  off=$(( (i+1)*100 )); [ $s = 5580 ] && off=500
  (SIMAPPS_PORT_OFFSET=$off POOL_SIMAPPS=1 nohup .venv-aw/bin/python eval/pool/run_pool.py --serial emulator-$s --server http://127.0.0.1:28083 --templates "$T" --instances 3 --temps 0 --shard $i/4 --label heldout2_fd1 --out results/round15/heldout2/fd1 > results/round15/heldout2/fd1.shard$i.log 2>&1 < /dev/null &)
  i=$((i+1)); sleep 3
done
log "held-out 2 started on the Mac"
sleep 60
while pgrep -f "label heldout2_fd1" > /dev/null; do sleep 60; done
log "held-out 2 done: $(ls results/round15/heldout2/fd1/*.json | wc -l)"
bash scripts/training/r15/mac_fd_agy.sh
log "hydrogen teacher restarted"
