#!/bin/bash
# Mac, after the round-3 held-out evaluations: Gemini 4 Hydrogen (agy) continuations from the Mac's own Main rollouts
# (arm64 screens: Mac sources only), real mistakes, injected detours, premature "done"; 4 emulators.
cd /Users/alpha/lfm3-android; R=results/round15/rollouts
until grep -q "held-out 2 for C2 started" logs/eval_r3C2.log 2>/dev/null; do sleep 60; done
sleep 30
while pgrep -f "label heldout2_r3C2" > /dev/null; do sleep 60; done
SRC="$R/main_q8_v3 $R/main_q8_new_mac $R/main_q8_v2 $R/web_main_v1 $R/main_q8_anki_mac"
i=0
for s in 5570 5572 5574 5580; do
  off=$(( (i+1)*100 )); [ $s = 5580 ] && off=500
  GEMINI_BACKEND=agy GEMINI_TEACHER_MODELS=gemini-4-hydrogen SIMAPPS_PORT_OFFSET=$off POOL_SIMAPPS=1 nohup bash -c "
    for mode in real inject env done; do
      .venv-aw/bin/python eval/pool/run_recovery.py --serial emulator-$s --teacher gemini --thinking low --mode \$mode --per_instance 2 \
        --main_dirs $SRC --succ_dirs $SRC --out $R/recovery_r4_agy --temps 1 --shard $i/4 > $R/recovery_r4_agy.\$mode.$i.log 2>&1
    done" > /dev/null 2>&1 < /dev/null &
  i=$((i+1)); sleep 2
done
