#!/bin/bash
# ONE sealed AndroidWorld pass (one model, one seed) on a Linux pool host (Azure D4s_v5, nested KVM; set up 2026-11-29),
# with the model served elsewhere: an OpenAI-compatible llama-server at 127.0.0.1:<server_port> (round 15: the reverse
# tunnel, 18080 = Main, 18081 = candidate). Same sealing and agent flags as the Mac's held-out runs
# (local_sealed_aw_v3.sh arm v4, local_sealed_aw_e.sh, diag_precision_pass.sh):
#   - results only in results/androidworld_linux/<label>_seed<seed>/; the runner's output only inside that folder, with
#     outcome lines filtered out; progress = episode-file counts; "finished" = exit 0 and 116 episode files
#   - a cold-booted emulator for the pass (AndroidWorldAvd, Pixel 6, API 33 google_apis x86_64; console 5556, gRPC 8556;
#     the Mac's emulator flags), then, on that boot, AndroidWorld's per-app setup + reset snapshots
#     (scripts/androidworld/setup_snapshots.py, as on the Mac before round 15's runs) and verify_reset.py must pass.
#     The snapshots must be made on the same boot: Android deletes /data/data/android_world (no package owns it) at
#     every boot, so a rebooted emulator has no per-task reset (seen on az2, 2026-11-29)
#   - Main's agent flags: --agent=lfm --enable_thinking=true --prompt_version=v4, greedy (temperature 0), 880x880 image
#     budget, 8-step history, no guards / notes (run_aw.py defaults)
# Linux additions (the server is remote, the host is shared): a guard probes the emulator (adb shell echo, 15 s bound)
# and the server (/health) every 10 s and, after two failed probes in a row, stops run_aw.py so no more episodes crash;
# the pass then waits for the server, cold-boots and resumes in the same run directory (at most 3 times; each resume
# is logged). An episode interrupted by the guard leaves no file and is re-run on resume; saved exception episodes are
# kept as failures (run_aw.py default, as on the Mac). The server's /props are saved at start and end.
# Only this pass's emulator (5556) is stopped (at start and end); the shared adb server and the pool emulators
# (5570/5572) are never touched.
# Usage (on the VM, in ~/lfm3):
#   [EXPECT_MODEL=<substring of the server's model_path>] nohup bash scripts/androidworld/linux_paired_aw.sh \
#     <label> <seed> <server_port> [resume_run_dir] > logs/linux_aw_<label>_seed<seed>.log 2>&1 &
set -u
cd "$(dirname "$0")/../.." || exit 1
export ANDROID_HOME=$HOME/android ANDROID_SDK_ROOT=$HOME/android
export PATH=$HOME/android/platform-tools:$HOME/android/emulator:$PATH
ADB=$HOME/android/platform-tools/adb; PY=$HOME/venv/bin/python
LABEL=${1:?label}; SEED=${2:?seed}; PORT=${3:?server port}; RESUME=${4:-}
CP=5556; GP=8556; AVD=AndroidWorldAvd; MAX_RESUMES=3
NAME=${LABEL}_seed${SEED}
OUT=results/androidworld_linux/$NAME
LOG=$OUT/run_output.SEALED.log
FILTER="Task Successful\|Task Failed\|_os_env_vars\|FD from fork\|fork_posix"
log() { echo "[$(date '+%F %T')] $NAME: $*"; }
healthy() { curl -s --max-time 10 127.0.0.1:$PORT/health | grep -q ok; }
props() {  # model_path, slots, build and per-slot context of the server, as JSON
  curl -s --max-time 15 127.0.0.1:$PORT/props | $PY -c "import json,sys; d=json.load(sys.stdin); g=d.get('default_generation_settings',{}); print(json.dumps({'model_path': d.get('model_path'), 'total_slots': d.get('total_slots'), 'build_info': d.get('build_info'), 'n_ctx': g.get('n_ctx')}))"
}
run_dir() { ls -d "$OUT"/run_*/ 2>/dev/null | tail -1; }
count() { local d; d=$(run_dir); [ -n "$d" ] && ls "$d"*.pkl.gz 2>/dev/null | wc -l | tr -d ' ' || echo 0; }
exceptions() {  # episodes saved with exception_info (infrastructure health only; outcomes are not read)
  local d; d=$(run_dir); [ -n "$d" ] || { echo 0; return; }
  $PY -c "import glob,gzip,pickle,sys; print(sum(1 for f in glob.glob(sys.argv[1] + '*.pkl.gz') for e in pickle.loads(gzip.open(f).read()) if e.get('exception_info') is not None))" "$d" 2>/dev/null || echo "?"
}
stop_emulator() {
  if $ADB devices | grep -q "^emulator-$CP[[:space:]]"; then
    $ADB -s emulator-$CP emu kill > /dev/null 2>&1
    local t0; t0=$(date +%s)
    while $ADB devices | grep -q "^emulator-$CP[[:space:]]"; do
      sleep 2; [ $(( $(date +%s) - t0 )) -gt 120 ] && { log "emulator-$CP did not stop"; return 1; }
    done
  fi
  # a leftover qemu of THIS AVD would hold its lock (the pool AVD is ma-pool and never matches)
  local q; q=$(pgrep -f "[q]emu-system.*-avd $AVD -port $CP ")
  [ -n "$q" ] && { kill $q; sleep 10; }
  sleep 5
}
cold_boot() {
  stop_emulator || return 1
  setsid nohup emulator -avd $AVD -port $CP -grpc $GP -no-snapshot -no-window -no-audio -no-boot-anim \
    -gpu swiftshader_indirect > "logs/emulator_linux_aw_$CP.log" 2>&1 < /dev/null &
  local t0; t0=$(date +%s)
  until [ "$($ADB -s emulator-$CP shell getprop sys.boot_completed 2>/dev/null | tr -d '\r')" = 1 ]; do
    [ $(( $(date +%s) - t0 )) -gt 600 ] && { log "emulator $CP did not boot in 600 s"; return 1; }
    sleep 5
  done
  sleep 20; log "emulator-$CP cold-booted ($(( $(date +%s) - t0 )) s)"
}
guard() {  # $1 = run_aw.py pid
  local ef=0 sf=0
  while kill -0 "$1" 2>/dev/null; do
    if [ "$(timeout 15 $ADB -s emulator-$CP shell echo ok 2>/dev/null | tr -d '\r')" = ok ]; then ef=0
    else ef=$((ef + 1)); log "guard: emulator-$CP probe failed ($ef)"; fi
    if healthy; then sf=0; else sf=$((sf + 1)); log "guard: server :$PORT probe failed ($sf)"; fi
    if [ $ef -ge 2 ] || [ $sf -ge 2 ]; then
      log "guard: stopping run_aw.py (pid $1) before more episodes crash"; kill "$1"; return
    fi
    sleep 10
  done
}

# --- preflight
healthy || { log "server :$PORT not healthy; NOT STARTED"; exit 1; }
P0=$(props); MP=$(echo "$P0" | $PY -c "import json,sys; print(json.load(sys.stdin)['model_path'])")
if [ -n "${EXPECT_MODEL:-}" ] && [[ "$MP" != *"$EXPECT_MODEL"* ]]; then
  log "server :$PORT serves $MP, not *$EXPECT_MODEL*; NOT STARTED"; exit 1
fi
if [ -n "$RESUME" ]; then
  [ -d "$RESUME" ] || { log "resume dir $RESUME missing"; exit 1; }
else
  [ -e "$OUT" ] && { log "$OUT exists; refusing to mix runs (pass its run_* dir to resume)"; exit 1; }
fi
pgrep -f "[r]un_aw.py --console_port=$CP " > /dev/null && { log "emulator $CP busy (run_aw.py running)"; exit 1; }
mkdir -p "$OUT" logs
echo "$P0" >> "$OUT/server_props_start.json"
log "server :$PORT serves $MP"

prepare() {  # cold boot -> app setup + snapshots -> reset check, on one boot; 2 tries; $1 = log suffix
  local k SS VR
  for k in 1 2; do
    cold_boot || continue
    sleep 60  # this host is slower than the Mac: right after boot, Chrome's first launch exceeds AW's 5 s bound
    $PY scripts/androidworld/setup_snapshots.py --console_port $CP --grpc_port $GP --adb_path "$ADB" \
      > "$OUT/setup_snapshots$1_try$k.log" 2>&1
    SS=$(grep "^SETUP SUMMARY" "$OUT/setup_snapshots$1_try$k.log")
    $PY scripts/androidworld/verify_reset.py --console_port $CP --grpc_port $GP --adb_path "$ADB" \
      > "$OUT/verify_reset$1_try$k.log" 2>&1
    VR=$(grep "^RESET SUMMARY" "$OUT/verify_reset$1_try$k.log")
    log "setup_snapshots: ${SS:-no summary} | verify_reset: ${VR:-no summary}"
    # the Mac's emulators report exactly this (23 apps restored, none failed or without a snapshot)
    [ "$VR" = "RESET SUMMARY ok 23, failed 0, no snapshot or no package 0" ] && return 0
  done
  return 1
}

# --- cold boot + snapshots + reset check
prepare "" || { log "per-task reset NOT verified; NOT STARTED"; stop_emulator; exit 1; }

# --- the pass (+ guarded resumes)
CKDIR=$RESUME; n_res=0
while true; do
  log "run_aw.py starting (seed $SEED, server :$PORT, label $LABEL${CKDIR:+, resume $CKDIR})"
  $PY eval/androidworld/run_aw.py --console_port=$CP --grpc_port=$GP --adb_path="$ADB" \
    --server_url=http://127.0.0.1:$PORT --task_random_seed=$SEED --n_task_combinations=1 \
    --agent=lfm --enable_thinking=true --prompt_version=v4 --agent_label=$LABEL \
    --output_path=$OUT ${CKDIR:+--checkpoint_dir=$CKDIR} > >(grep --line-buffered -v "$FILTER" >> "$LOG") 2>&1 &
  RP=$!
  guard $RP &
  GPID=$!
  wait $RP; RC=$?
  kill $GPID 2>/dev/null; wait $GPID 2>/dev/null
  N=$(count)
  log "run_aw.py exit $RC; ${N}/116 episodes, $(exceptions) with exceptions"
  [ "$RC" = 0 ] && break
  [ "$N" -ge 116 ] && break
  [ $n_res -ge $MAX_RESUMES ] && { log "no resumes left ($MAX_RESUMES used)"; break; }
  n_res=$((n_res + 1)); CKDIR=$(run_dir); CKDIR=${CKDIR%/}
  [ -n "$CKDIR" ] || { log "no run dir to resume"; break; }
  t0=$(date +%s)
  until healthy; do
    [ $(( $(date +%s) - t0 )) -gt 21600 ] && { log "server :$PORT down for 6 h; giving up"; break 2; }
    sleep 30
  done
  log "RESUME $n_res/$MAX_RESUMES in $CKDIR (after exit $RC; server healthy)" | tee -a "$OUT/resumes.log"
  prepare "_resume$n_res" || { log "per-task reset NOT verified for the resume; stopping"; break; }
done

props >> "$OUT/server_props_end.json" 2>/dev/null
stop_emulator
N=$(count)
if [ "$RC" = 0 ] && [ "$N" = 116 ]; then log "SEALED AndroidWorld finished ($N/116, $(exceptions) with exceptions, $n_res resumes)"
else log "SEALED AndroidWorld FAILED (exit $RC, $N/116 episodes, $n_res resumes)"; exit 1; fi
