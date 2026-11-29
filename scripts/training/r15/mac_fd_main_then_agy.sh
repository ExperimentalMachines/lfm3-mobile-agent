#!/bin/bash
# Mac: while the agy quota is out, Main (local server 8122) takes a second sample of the app-coverage tasks (T=0.7,
# reverse task order so it complements the Linux runs); at the given time, switch to the hydrogen teacher.
cd /Users/alpha/lfm3-android; R=results/round15/rollouts; UNTIL=$1
T=$(python3 -c "
import json, collections
by = collections.OrderedDict()
for x in json.load(open('data/fdroid/tasks.json')):
    by.setdefault(x['pkg'], []).append(x['name'])
order, k = [], 0
while any(len(v) > k for v in by.values()):
    order += [v[k] for v in by.values() if len(v) > k]; k += 1
print(','.join(reversed(order)))")
i=0
for s in 5570 5572 5574 5580; do
  nohup .venv-aw/bin/python eval/pool/run_pool.py --serial emulator-$s --server http://127.0.0.1:8122 --templates "$T" --instances 1 \
    --temps 0.7 --shard $i/4 --label fdroid_main_mac --out $R/fdroid_main_mac \
    --profiles default,default,small,dense,large_font,dark,small_dark,dialogs > $R/fdroid_main_mac.$i.log 2>&1 < /dev/null &
  i=$((i + 1)); sleep 2
done
while [ "$(date +%s)" -lt "$UNTIL" ]; do sleep 60; done
for p in $(pgrep -f "run_pool.py --serial emulator-5"); do kill $p; done
sleep 10
bash scripts/training/r15/mac_fd_agy.sh
