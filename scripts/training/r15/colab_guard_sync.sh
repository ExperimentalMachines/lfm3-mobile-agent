#!/bin/bash
# Round 15 guard for ONE Colab session (explicit allowlist of one). Uses only `ls`, `download`, `upload` and `stop`
# (the Jupyter contents API), never `exec`: the training cell owns the kernel. Every 3 min:
#  - pull every new /content/sync/checkpoint-N.tar (packed by vm_wait.py) to results/round15/train/<run>/, keep the
#    newest two locally; a lost VM or an empty balance then costs at most the steps since the last checkpoint;
#  - balance < SAVE_AT units: upload /content/SAVE_NOW (the trainer saves at its next step), at most once per 30 min;
#  - balance < STOP_AT units: SAVE_NOW, pull the resulting checkpoint (wait up to 10 min), then stop the session;
#  - /content/sync/FINAL_READY: pull logs.tar, lora.tar, merged.tar, verify them, then stop the session.
# Usage (harness-tracked background job): bash scripts/training/r15/colab_guard_sync.sh <session> <run>
set -u
cd "$(dirname "$0")/../../.."
S=$1; RUN=$2; SAVE_AT=${SAVE_AT:-10}; STOP_AT=${STOP_AT:-2.5}
CB=${COLAB_BIN:-$HOME/.local/bin/colab-b}
C() { perl -e 'alarm shift; exec @ARGV' "${T:-180}" "$CB" "$@" < /dev/null 2>&1 | grep -v -i "new version\|colab update\|silence"; }
log() { echo "[$(date +%T)] $*"; }
L=results/round15/train/$RUN; mkdir -p "$L"
: > /tmp/r15_save_now_$$
last_save_now=0

remote() { C ls -s "$S" /content/sync | tr -d ' ' | grep -v '^$'; }

pull() {  # pull <remote name> -> $L/<name>, verified as a tar
  local name=$1
  [ -s "$L/$name" ] && return 0
  T=5400 C download -s "$S" "/content/sync/$name" "$L/$name.part" | tail -1
  if tar -tf "$L/$name.part" > /dev/null 2>&1; then mv "$L/$name.part" "$L/$name"; log "pulled $name ($(du -h "$L/$name" | cut -f1))"; return 0; fi
  log "pull of $name failed or not a tar"; rm -f "$L/$name.part"; return 1
}

sync_ckpts() {
  local f
  for f in $(remote | grep -E '^checkpoint-[0-9]+\.tar$' | sort -t- -k2 -n); do pull "$f"; done
  ls "$L"/checkpoint-*.tar 2>/dev/null | sort -t- -k2 -n | awk '{a[NR]=$0} END{for(i=1;i<=NR-2;i++) print a[i]}' | xargs rm -f 2>/dev/null
}

save_now() { C upload -s "$S" /tmp/r15_save_now_$$ /content/SAVE_NOW | tail -1; last_save_now=$(date +%s); }

newest_local() { ls "$L"/checkpoint-*.tar 2>/dev/null | sed -n 's/.*checkpoint-\([0-9]*\)\.tar$/\1/p' | sort -n | tail -1; }

log "guard up: session $S run $RUN (save below $SAVE_AT, stop below $STOP_AT)"
while true; do
  if ! C sessions | grep -q "\[$S\]"; then sleep 60; C sessions | grep -q "\[$S\]" || { log "session $S gone; newest local checkpoint: $(newest_local)"; exit 1; }; fi
  bal=$(C usage | sed -n 's/^Current balance: \([0-9.]*\).*/\1/p')
  sync_ckpts
  log "balance ${bal:-?}; newest local checkpoint: $(newest_local)"
  if remote | grep -q '^FINAL_READY$'; then
    C download -s "$S" /content/sync/FINAL_READY "$L/FINAL_READY" | tail -1; log "final: $(cat "$L/FINAL_READY")"
    ok=1; for f in logs.tar lora.tar merged.tar; do pull "$f" || ok=0; done
    if [ $ok = 1 ]; then
      C upload -s "$S" /tmp/r15_save_now_$$ /content/sync/PULLED | tail -1
      if [ "${KEEP_SESSION:-0}" = 1 ]; then log "all final files pulled; session kept (serving the candidate)"; exit 0; fi
      log "all final files pulled; stopping $S"; sleep 40; C stop -s "$S" | tail -1; exit 0
    fi
    log "final pull incomplete; retrying next round"
  elif [ -n "$bal" ] && awk -v b="$bal" -v m="$STOP_AT" 'BEGIN{exit !(b < m)}'; then
    before=$(newest_local); log "balance $bal < $STOP_AT: final save (newest local $before)"; save_now
    for _ in $(seq 1 10); do sleep 60; sync_ckpts; [ "$(newest_local)" != "$before" ] && break; done
    log "stopping $S at balance $bal (newest local checkpoint $(newest_local))"; C stop -s "$S" | tail -1; exit 0
  elif [ -n "$bal" ] && awk -v b="$bal" -v m="$SAVE_AT" 'BEGIN{exit !(b < m)}' && [ $(( $(date +%s) - last_save_now )) -gt 1800 ]; then
    log "balance $bal < $SAVE_AT: asking for a checkpoint now"; save_now
  fi
  sleep 180
done
