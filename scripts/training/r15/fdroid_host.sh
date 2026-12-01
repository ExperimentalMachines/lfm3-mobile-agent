#!/bin/bash
# App coverage rollouts on a Linux pool host (owner 2026-11-30: online RL + app coverage).
#   main:    Main (served at <port>) attempts every app-coverage task once at T=0.7 (expert-iteration sample)
#   teacher: MAI-UI-8B (served at <port>) attempts every task once (demonstrations where Main fails)
# Tasks run breadth-first (every app's 1st task, then every app's 2nd, ...), sharded globally: shard_offset/shard_total
# count all emulators of this role across hosts. Device profiles per task incl. permission pop-ups ("dialogs").
# Env: FDROID_TASKS=<tasks file> (default all), PROF=<profiles> (2026-12-01 batch d adds launcher_murine/milki/pie).
# Usage (on the host, in ~/lfm3): bash scripts/training/r15/fdroid_host.sh <main|teacher> <port> <shard_off> <shard_total> <emulator...>
set -u
cd ~/lfm3; R=results/round15/rollouts; MODE=$1; PORT=$2; OFF=$3; TOT=$4; shift 4
export POOL_SKIP_IDS=$HOME/lfm3/data/fdroid/done_ids_$MODE.txt  # attempts finished on any host (fd_sync)
export ANDROID_HOME=$HOME/android ADB=$HOME/android/platform-tools/adb PATH=$HOME/android/platform-tools:$HOME/android/emulator:$PATH
PROF=${PROF:-default,default,small,dense,large_font,dark,small_dark,dialogs}
export FDROID_TASKS=${FDROID_TASKS:-$HOME/lfm3/data/fdroid/tasks.json}  # 2026-12-01: a batch file runs only that batch
T=$(python3 -c "
import json, collections
by = collections.OrderedDict()
for x in json.load(open('$FDROID_TASKS')):
    by.setdefault(x['pkg'], []).append(x['name'])
order, k = [], 0
while any(len(v) > k for v in by.values()):
    order += [v[k] for v in by.values() if len(v) > k]; k += 1
print(','.join(order))")
i=0
for s in "$@"; do
  sh=$((OFF + i))
  if [ "$MODE" = main ]; then
    setsid nohup ~/venv/bin/python eval/pool/run_pool.py --serial emulator-$s --server http://127.0.0.1:$PORT --templates "$T" \
      --instances 1 --temps 0.7 --shard $sh/$TOT --label fdroid_main --out $R/fdroid_main --profiles $PROF > $R/fdroid_main.$sh.log 2>&1 < /dev/null &
  else
    setsid nohup ~/venv/bin/python eval/pool/run_teacher.py --serial emulator-$s --server http://127.0.0.1:$PORT --teacher maiui8b \
      --fresh 0:1 --templates "$T" --temps 0 --shard $sh/$TOT --out $R/fdroid_teacher --profiles $PROF > $R/fdroid_teacher.$sh.log 2>&1 < /dev/null &
  fi
  i=$((i + 1)); sleep 3
done
sleep 30; tail -qn 1 $R/fdroid_$MODE.*.log 2>/dev/null | cut -c1-150
