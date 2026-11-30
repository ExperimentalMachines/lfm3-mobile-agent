#!/bin/bash
# FB1 pre-registration (2026-11-30 14:31): the two NEW held-out sets for one model, on the Mac (Metal), T = 0, 3 emulators
# (the llama-server has 3 slots, as for Main@Metal on held-out 2):
#   heldout3:   Catima + openScale (gate A's held-out apps), 5 instances per task type, default device
#   heldout_fd: 30 held-out F-Droid apps, 120 tasks (results/fdroid/heldout_apps.json), device profiles as in collection;
#               success is decided later by the blinded judge
# Usage: bash scripts/training/r15/mac_heldout_new.sh <label> <server url>
cd /Users/alpha/lfm3-android
L=$1; SRV=$2
PROF=default,default,small,dense,large_font,dark,small_dark,dialogs
TF=$(python3 -c "import json; print(','.join(json.load(open('results/fdroid/heldout_apps.json'))['tasks']))")
TC=$(.venv-aw/bin/python -c "import sys; sys.path.insert(0,'eval/pool'); from registry import BY_NAME; print(','.join(sorted(n for n,t in BY_NAME.items() if t.split=='heldout_app' and t.app in ('Catima','openScale'))))")
mkdir -p results/round15/heldout3 results/round15/heldout_fd
echo "[$(date +%T)] $L: Catima/openScale $(echo $TC | tr ',' '\n' | wc -l | tr -d ' ') task types, F-Droid $(echo $TF | tr ',' '\n' | wc -l | tr -d ' ') tasks"
i=0
for s in 5570 5572 5574; do
  ( .venv-aw/bin/python eval/pool/run_pool.py --serial emulator-$s --server $SRV --templates "$TC" --instances 5 --temps 0 \
      --shard $i/3 --label ho3_$L --out results/round15/heldout3/$L > results/round15/heldout3/$L.shard$i.log 2>&1 < /dev/null
    .venv-aw/bin/python eval/pool/run_pool.py --serial emulator-$s --server $SRV --templates "$TF" --instances 1 --temps 0 \
      --shard $i/3 --label hofd_$L --out results/round15/heldout_fd/$L --profiles $PROF > results/round15/heldout_fd/$L.shard$i.log 2>&1 < /dev/null ) &
  i=$((i + 1)); sleep 5
done
wait
echo "[$(date +%T)] $L done: heldout3 $(ls results/round15/heldout3/$L/*.json 2>/dev/null | wc -l | tr -d ' '), heldout_fd $(ls results/round15/heldout_fd/$L/*.json 2>/dev/null | wc -l | tr -d ' ')"
