#!/bin/bash
# Round 15: carry one training run to the end across lost Colab VMs. Each attempt = colab_run.sh (gets a GPU, uploads,
# resumes from the newest checkpoint the guard pulled to the Mac) + colab_guard_sync.sh (pulls checkpoints, saves/stops on
# low balance, pulls the final files). Guard exit 0 = finished (or stopped at low balance); exit 1 = the session vanished
# (r15a VM lost at 03:42 PST 11-29) -> stop any leftover session and relaunch, up to MAX_TRIES.
# Usage: RUN=r15a REPLAY_ROWS=... [env of colab_run.sh] bash scripts/training/r15/train_supervisor.sh <rows.parquet>
set -u
cd "$(dirname "$0")/../../.."
ROWS=$1; RUN=${RUN:?}; S=${SESSION:-$RUN}; CB=${COLAB_BIN:-$HOME/.local/bin/colab-b}
for k in $(seq 1 "${MAX_TRIES:-4}"); do
  echo "[$(date +%T)] attempt $k (newest local checkpoint: $(ls results/round15/train/$RUN/checkpoint-*.tar 2>/dev/null | sort -t- -k2 -n | tail -1))"
  if bash scripts/training/r15/colab_run.sh "$ROWS" >> "logs/colab_${RUN}_launch.log" 2>&1; then
    if bash scripts/training/r15/colab_guard_sync.sh "$S" "$RUN" >> "logs/colab_${RUN}_guard.log" 2>&1; then
      echo "[$(date +%T)] finished: $(tail -1 logs/colab_${RUN}_guard.log)"; exit 0
    fi
    echo "[$(date +%T)] session lost: $(tail -1 logs/colab_${RUN}_guard.log)"
  else
    echo "[$(date +%T)] launch failed: $(tail -1 logs/colab_${RUN}_launch.log)"
  fi
  perl -e 'alarm 120; exec @ARGV' "$CB" stop -s "$S" < /dev/null > /dev/null 2>&1  # never leave a half-started VM running
  sleep 60
done
echo "[$(date +%T)] gave up after ${MAX_TRIES:-4} attempts"; exit 1
