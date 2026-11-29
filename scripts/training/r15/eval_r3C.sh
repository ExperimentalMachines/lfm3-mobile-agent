#!/bin/bash
# Round 3 evaluation of candidate C (prereg 2026-11-29 22:15), launched once C is served on EC2 localhost:18081:
#   gate A: Main (18080) and C (18081) side by side on 6 Azure emulators (fresh labels: the app list changed at 15:05)
#   AndroidWorld seed 7 guard: C on ma-pool-az2 (the host of Main's 19/116 and B's 13/116 runs)
#   gate B: AndroidControl SOP, 400 episodes, from the Mac through EC2
#   held-out 2: C on the Mac (MedTimer, Cavity, Forkful, Kayak/OSM; i0-i2, T=0, default profile), vs Main 13/69
cd /Users/alpha/lfm3-android; . logs/r15_cloud.env
K=$HOME/.ssh/ma_pool_aws.pem; AK=$HOME/.ssh/ma_pool_azure; R=results/round15/rollouts
log() { echo "[$(date +%T)] $*"; }
for i in $(seq 1 120); do
  m=$(ssh -i $K -o ConnectTimeout=10 ubuntu@$EC2_IP 'curl -s --max-time 5 127.0.0.1:18081/v1/models' < /dev/null 2>/dev/null)
  echo "$m" | grep -q "cand-Q8_0" && break; sleep 60
done
echo "$m" | grep -q "cand-Q8_0" || { log "candidate not served on 18081"; exit 1; }
log "candidate C served"
# gate A on 3 Azure hosts x 2 emulators (collection there stops: data after the cut-off is not used in round 3)
off=0
for ip in 4.154.163.111 52.237.178.62 52.238.26.186; do
  scp -q -i $AK scripts/training/r15/gate_a.sh azureuser@$ip:/home/azureuser/lfm3/scripts/training/r15/gate_a.sh < /dev/null
  ssh -i $AK azureuser@$ip "bash ~/stop_pool.sh; cd ~/lfm3; (MAIN_LABEL=gateA_main_r3 CAND_LABEL=gateA_r3C setsid nohup bash scripts/training/r15/gate_a.sh $off 6 2 > logs/gate_a_r3C.$off.log 2>&1 < /dev/null &); sleep 3" < /dev/null
  off=$((off + 2))
done
log "gate A started"
ssh -i $AK azureuser@20.172.4.118 'bash ~/stop_pool.sh; cd ~/lfm3 && (EXPECT_MODEL=cand-Q8_0 setsid nohup bash scripts/androidworld/linux_paired_aw.sh r3C_q8 7 18081 > logs/linux_aw_r3C_q8_seed7.log 2>&1 < /dev/null &); sleep 5' < /dev/null
log "AndroidWorld seed 7 started"
# Mac: stop collection/teacher runners, then held-out 2 on 4 emulators through EC2
for p in $(pgrep -f "run_teacher.py|run_recovery.py|run_pool.py --serial emulator-5"); do kill $p; done
for p in $(pgrep -f "mac_after_anki.sh"); do kill $p; done
sleep 8
ssh -i $K -f -N -o ExitOnForwardFailure=yes -L 28081:localhost:18081 -L 28080:localhost:18080 ubuntu@$EC2_IP
T=$(.venv-aw/bin/python -c "import json,glob; print(','.join(sorted({json.load(open(f))['template'] for f in glob.glob('results/round15/heldout2/main/*.json')})))")
i=0
for s in 5570 5572 5574 5580; do
  off=$(( (i+1)*100 )); [ $s = 5580 ] && off=500
  bash scripts/training/r15/simapps_up.sh $off > /dev/null 2>&1
  (SIMAPPS_PORT_OFFSET=$off POOL_SIMAPPS=1 nohup .venv-aw/bin/python eval/pool/run_pool.py --serial emulator-$s --server http://127.0.0.1:28081 --templates "$T" --instances 3 --temps 0 --shard $i/4 --label heldout2_r3C --out results/round15/heldout2/r3C > results/round15/heldout2/r3C.shard$i.log 2>&1 < /dev/null &)
  i=$((i+1)); sleep 3
done
log "held-out 2 started on the Mac"
.venv-data/bin/python -I eval/androidcontrol/sop.py --server http://127.0.0.1:28081 --name r3C_q8 --history_steps 8 --notes none \
  --episodes 400 --threads 3 --out results/round15/gate_b/sop_r3C_q8.jsonl > results/round15/gate_b/sop_r3C_q8.log 2>&1
log "SOP: $(grep ^SOP results/round15/gate_b/sop_r3C_q8.log | cut -c1-200)"
