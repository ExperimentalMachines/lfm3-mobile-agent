#!/bin/bash
# Fresh unseen-app test set (2026-12-01, independent review): the 20 batch-d apps carved out of all training by md5 of the
# package (results/fdroid/heldout_apps_bd.json, 80 tasks). Same settings as the held-out F-Droid set: Mac, Metal, T = 0,
# one attempt per task, the same device-profile rotation, 3 emulators. Judged blind afterwards.
# Usage: bash scripts/training/r15/mac_heldout_bd.sh <label> <server url>
set -u
cd "$(dirname "$0")/../../.."
L=$1; SRV=$2
PROF=default,default,small,dense,large_font,dark,small_dark,dialogs
TF=$(python3 -c "import json; print(','.join(json.load(open('results/fdroid/heldout_apps_bd.json'))['tasks']))")
mkdir -p results/round15/heldout_bd
echo "[$(date +%T)] $L: carve-out $(echo $TF | tr ',' '\n' | wc -l | tr -d ' ') tasks"
i=0
for s in 5570 5572 5574; do
  ( .venv-aw/bin/python eval/pool/run_pool.py --serial emulator-$s --server $SRV --templates "$TF" --instances 1 --temps 0 \
      --shard $i/3 --label hobd_$L --out results/round15/heldout_bd/$L --profiles $PROF > results/round15/heldout_bd/$L.shard$i.log 2>&1 < /dev/null ) &
  i=$((i + 1)); sleep 5
done
wait
echo "[$(date +%T)] $L done: heldout_bd $(ls results/round15/heldout_bd/$L/*.json 2>/dev/null | wc -l | tr -d ' ')"
