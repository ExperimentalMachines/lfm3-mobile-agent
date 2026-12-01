#!/bin/bash
# App expansion, step 1 on a Linux pool host (owner 2026-12-01: more and more diverse apps): download this host's share of
# a new F-Droid batch (sha256-checked), boot each emulator from the pool snapshot, then fdroid_tour.py (install, open,
# screenshot the first screen, record whether it runs, uninstall) on global shards. Results: results/fdroid/tour/.
# Usage (on the host, in ~/lfm3): bash scripts/training/r15/fdroid_tour_host.sh <apps json in data/fdroid/> <shard_offset> <shard_total> <emulator...>
set -u
cd ~/lfm3; APPS=$1; OFF=$2; TOT=$3; shift 3
export ANDROID_HOME=$HOME/android ADB=$HOME/android/platform-tools/adb PATH=$HOME/android/platform-tools:$HOME/android/emulator:$PATH
mkdir -p logs results/fdroid/tour
# this host's shards only: apps[s::TOT] for s in OFF .. OFF+n-1
n=$#; ~/venv/bin/python - "$APPS" "$OFF" "$TOT" "$n" > /tmp/tour_fetch.tsv <<'EOF'
import json, sys
apps = json.load(open("data/fdroid/" + sys.argv[1])); off, tot, n = map(int, sys.argv[2:5])
for s in range(off, off + n):
    for x in apps[s::tot]:
        print(f'{x["pkg"]}\t{x["file"].lstrip("/")}\t{x["sha256"]}')
EOF
bash scripts/training/r15/fdroid_fetch.sh /tmp/tour_fetch.tsv > logs/tour_fetch.log 2>&1
tail -1 logs/tour_fetch.log
i=0
for s in "$@"; do
  sh=$((OFF + i))
  ~/venv/bin/python -c "import sys; sys.path.insert(0, 'eval/pool'); from device import Dev; Dev('emulator-$s').relaunch()" > logs/tour_boot.$s.log 2>&1
  setsid nohup ~/venv/bin/python eval/pool/fdroid_tour.py --serial emulator-$s --shard $sh/$TOT --apps "$APPS" --out results/fdroid/tour \
    > logs/tour.$APPS.$sh.log 2>&1 < /dev/null &
  i=$((i+1))
done
sleep 30; tail -qn1 logs/tour.$APPS.*.log
