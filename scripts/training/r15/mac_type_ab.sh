#!/bin/bash
# Typing A/B (pre-registered 2026-12-02): Main, unchanged weights, with the harness's current typing (insert at the cursor)
# and with replace typing (POOL_TYPE_REPLACE=1: select all before typing). Fresh tasks: 120 of the 368 batch-d tasks
# outside the carve-out (results/fdroid/type_ab_tasks.json, seed 20261202; Main never trained on these apps, and none was
# looked at while finding the typing failure). Mac, Metal, T = 0, same profile rotation as the held-out sets (the profile is
# a hash of the episode id, so both arms get the same profile per task). Per emulator: insert arm, then replace arm.
# Usage: bash scripts/training/r15/mac_type_ab.sh <server url>
set -u
cd "$(dirname "$0")/../../.."
SRV=$1
PROF=default,default,small,dense,large_font,dark,small_dark,dialogs
TF=$(python3 -c "import json; print(','.join(json.load(open('results/fdroid/type_ab_tasks.json'))['tasks']))")
O=results/round15/type_ab; mkdir -p $O
echo "[$(date +%T)] typing A/B: $(echo $TF | tr ',' '\n' | wc -l | tr -d ' ') tasks x 2 arms"
i=0
for s in 5570 5572 5574; do
  (
    for arm in insert replace; do
      R=0; [ $arm = replace ] && R=1
      POOL_TYPE_REPLACE=$R .venv-aw/bin/python eval/pool/run_pool.py --serial emulator-$s --server $SRV --templates "$TF" --instances 1 \
        --temps 0 --shard $i/3 --label tab_$arm --out $O/$arm --profiles $PROF > $O/$arm.shard$i.log 2>&1 < /dev/null
    done
  ) &
  i=$((i + 1)); sleep 5
done
wait
echo "[$(date +%T)] typing A/B done: insert $(ls $O/insert/*.json 2>/dev/null | wc -l | tr -d ' '), replace $(ls $O/replace/*.json 2>/dev/null | wc -l | tr -d ' ')"
