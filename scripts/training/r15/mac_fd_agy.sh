#!/bin/bash
# Mac: Gemini 4 Hydrogen (agy) as teacher on the app-coverage tasks (breadth-first), 4 emulators; the teacher sleeps
# when the agy quota is out. APKs in data/fdroid/apks (no native code: they install on the arm64 emulators too).
cd /Users/alpha/lfm3-android; R=results/round15/rollouts
T=$(python3 -c "
import json, collections
by = collections.OrderedDict()
for x in json.load(open('data/fdroid/tasks.json')):
    by.setdefault(x['pkg'], []).append(x['name'])
order, k = [], 0
while any(len(v) > k for v in by.values()):
    order += [v[k] for v in by.values() if len(v) > k]; k += 1
print(','.join(order))")
i=0
for s in 5570 5572 5574 5580; do
  GEMINI_BACKEND=agy GEMINI_TEACHER_MODELS=gemini-4-hydrogen nohup .venv-aw/bin/python eval/pool/run_teacher.py --serial emulator-$s \
    --teacher gemini --thinking low --fresh 0:1 --templates "$T" --temps 1 --shard $i/4 --out $R/fdroid_teacher_agy \
    --profiles default,default,small,dense,large_font,dark,small_dark,dialogs > $R/fdroid_teacher_agy.$i.log 2>&1 < /dev/null &
  i=$((i + 1)); sleep 2
done
