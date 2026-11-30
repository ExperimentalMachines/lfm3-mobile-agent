#!/bin/bash
# Round 15 continuation data (owner 2026-11-30: collect the transferable skill = recovering from the agent's own
# mistakes): on a Linux pool host, MAI-UI continues Main's rollouts made on Linux hosts (Mac screens differ: replays
# must stay on one platform). Per emulator, in order: real mistakes (Main's own failure vs a success of the same
# instance), injected detours (wrong app / scroll away / back / home inside a verified success, 2 per instance at
# different steps), premature "done". Own simulated-app servers per emulator. Output: results/round15/rollouts/recovery_r4.
# 2026-11-30 night 3 (owner: corrections on all 14 emulators): default order done -> real -> inject -> env (false "done" is
# Main's dominant failure); VERDICTS=<json {episode id: success}> lets app-coverage (fd_) episodes, judged blind, be sources;
# their continuations have no checker and are judged afterwards.
# DEFER_T=<t1,t2,..>: templates where the teacher has never produced a verified correction (>= 5 attempts, 0 verified
# over nights 1-2; each attempt runs to the 25-step limit) go to a last pass after all modes. Logs are appended.
# MODES_ODD="real inject done env": odd emulators use this order (night 3 22:55: false "done" alone would take the whole
# night at ~20-33% verified; real mistakes / injected detours verify at 62-70%). Shards stay per emulator.
# Usage (on the host, in ~/lfm3): [MODES="inject done real"] bash scripts/training/r15/recovery_host.sh <server_port> <shard_offset> <shard_total> \
#   "<source dirs>" <emulator> [<emulator> ...]
set -u
cd ~/lfm3; R=results/round15/rollouts; PORT=$1; OFF=$2; TOT=$3; SRC=$4; shift 4
export ANDROID_HOME=$HOME/android ADB=$HOME/android/platform-tools/adb PATH=$HOME/android/platform-tools:$HOME/android/emulator:$PATH POOL_SIMAPPS=1
i=0
for s in "$@"; do
  sh=$((OFF + i)); off=$(( (i+1)*100 ))
  bash scripts/training/r15/simapps_up.sh $off > /dev/null 2>&1
  ORDER=${MODES:-done real inject env}; [ $((i % 2)) = 1 ] && [ -n "${MODES_ODD:-}" ] && ORDER=$MODES_ODD
  SIMAPPS_PORT_OFFSET=$off setsid nohup bash -c "
    for mode in $ORDER; do
      ~/venv/bin/python eval/pool/run_recovery.py --serial emulator-$s --server http://127.0.0.1:$PORT --mode \$mode \
        --per_instance 2 --main_dirs $SRC --succ_dirs $SRC --out $R/recovery_r4 --shard $sh/$TOT ${VERDICTS:+--verdicts $VERDICTS} \
        ${DEFER_T:+--skip_templates $DEFER_T} >> $R/recovery_r4.\$mode.$sh.log 2>&1
    done
    for mode in ${DEFER_T:+${MODES:-done real inject env}}; do
      ~/venv/bin/python eval/pool/run_recovery.py --serial emulator-$s --server http://127.0.0.1:$PORT --mode \$mode \
        --per_instance 2 --main_dirs $SRC --succ_dirs $SRC --out $R/recovery_r4 --shard $sh/$TOT ${VERDICTS:+--verdicts $VERDICTS} \
        --templates $DEFER_T >> $R/recovery_r4.\$mode.deferred.$sh.log 2>&1
    done" > /dev/null 2>&1 < /dev/null &
  i=$((i+1)); sleep 3
done
sleep 20; head -qn1 $R/recovery_r4.real.*.log 2>/dev/null
