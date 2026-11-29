#!/bin/bash
# Round 3 evaluation of candidate C2 (prereg 2026-11-30 02:39), served on EC2 localhost:18083; queued behind C's runs.
# Gate A: C2 only (label gateA_r3C2), paired with Main's fresh side-by-side run gateA_main_r3 (same hosts, same code).
# Each machine turns to continuation collection (recovery_host.sh / hydrogen) as soon as its evaluation work is done.
cd /Users/alpha/lfm3-android; . logs/r15_cloud.env
K=$HOME/.ssh/ma_pool_aws.pem; AK=$HOME/.ssh/ma_pool_azure
log() { echo "[$(date +%T)] $*"; }
for i in $(seq 1 120); do
  ssh -i $K -o ConnectTimeout=10 ubuntu@$EC2_IP 'curl -s --max-time 5 127.0.0.1:18083/v1/models' < /dev/null 2>/dev/null | grep -q "c2-Q8_0" && break; sleep 60
done
ssh -i $K ubuntu@$EC2_IP 'curl -s --max-time 5 127.0.0.1:18083/v1/models' < /dev/null | grep -q "c2-Q8_0" || { log "C2 not served"; exit 1; }
log "C2 served"
# gate A (C2 only) on each gate host after its C shards; then: AndroidWorld C2 (4.154.163.111) or collection
off=0
for ip in 4.154.163.111 52.237.178.62 52.238.26.186; do
  cat > /tmp/r15_c2_gate_$off.sh <<EOS
#!/bin/bash
cd ~/lfm3; export ANDROID_HOME=\$HOME/android ADB=\$HOME/android/platform-tools/adb PATH=\$HOME/android/platform-tools:\$HOME/android/emulator:\$PATH
while pgrep -f "gate_a.sh" > /dev/null; do sleep 30; done
T=\$(~/venv/bin/python -c "import sys; sys.path.insert(0,'eval/pool'); from tasks import TEMPLATES; print(','.join(t.name for t in TEMPLATES if t.split != 'train'))")
for i in 0 1; do e=\$((5570 + 2*i)); s=\$(($off + i))
  ~/venv/bin/python eval/pool/run_pool.py --serial emulator-\$e --server http://127.0.0.1:18083 --templates "\$T" --instances 6 --temps 0 --shard \$s/6 --label gateA_r3C2 --out results/round15/gate_a/gateA_r3C2 > results/round15/gate_a/gateA_r3C2.shard\$s.log 2>&1 &
  sleep 10
done; wait
if [ "$ip" = 4.154.163.111 ]; then
  EXPECT_MODEL=c2-Q8_0 bash scripts/androidworld/linux_paired_aw.sh r3C2_q8 7 18083 > logs/linux_aw_r3C2_q8_seed7.log 2>&1
fi
MODES="inject env done real" bash scripts/training/r15/recovery_host.sh 18082 0 2 "results/round15/rollouts/main_q8_v7" 5570 5572
EOS
  scp -q -i $AK /tmp/r15_c2_gate_$off.sh scripts/training/r15/recovery_host.sh azureuser@$ip:/home/azureuser/ < /dev/null
  ssh -i $AK azureuser@$ip "cp ~/recovery_host.sh ~/lfm3/scripts/training/r15/; (setsid nohup bash ~/r15_c2_gate_$off.sh > ~/r15_c2_gate.log 2>&1 < /dev/null &)" < /dev/null
  off=$((off + 2))
done
log "C2 gate A queued on 3 hosts (AndroidWorld C2 on 4.154.163.111 after it)"
ssh -i $K -f -N -o ExitOnForwardFailure=yes -L 28083:localhost:18083 ubuntu@$EC2_IP
.venv-data/bin/python -I eval/androidcontrol/sop.py --server http://127.0.0.1:28083 --name r3C2_q8 --history_steps 8 --notes none \
  --episodes 400 --threads 3 --out results/round15/gate_b/sop_r3C2_q8.jsonl > results/round15/gate_b/sop_r3C2_q8.log 2>&1 &
# held-out 2 for C2 on the Mac after C's
while pgrep -f "label heldout2_r3C " > /dev/null || pgrep -f "label heldout2_r3C$" > /dev/null; do sleep 30; done
T=$(.venv-aw/bin/python -c "import json,glob; print(','.join(sorted({json.load(open(f))['template'] for f in glob.glob('results/round15/heldout2/main/*.json')})))")
i=0
for s in 5570 5572 5574 5580; do
  off=$(( (i+1)*100 )); [ $s = 5580 ] && off=500
  (SIMAPPS_PORT_OFFSET=$off POOL_SIMAPPS=1 nohup .venv-aw/bin/python eval/pool/run_pool.py --serial emulator-$s --server http://127.0.0.1:28083 --templates "$T" --instances 3 --temps 0 --shard $i/4 --label heldout2_r3C2 --out results/round15/heldout2/r3C2 > results/round15/heldout2/r3C2.shard$i.log 2>&1 < /dev/null &)
  i=$((i+1)); sleep 3
done
log "held-out 2 for C2 started on the Mac"
wait
log "SOP C2: $(grep ^SOP results/round15/gate_b/sop_r3C2_q8.log | cut -c1-200)"
