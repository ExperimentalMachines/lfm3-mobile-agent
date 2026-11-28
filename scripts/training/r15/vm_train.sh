#!/bin/bash
# Round 15 candidate training ON THE COLAB VM (docs/preregistrations/round-15-verified-own-rollouts.md step 4).
# Continues from Main's merged weights (pinned) with a new LoRA r64/a128; new rows repeated REPEAT times + a random
# REPLAY_ROWS subset of Main's own training data (pinned) so replay is >= 50% of the mix. Checkpoints every 100 steps,
# every 25 in the last 20%, and immediately when /content/SAVE_NOW appears (the Mac-side guard creates it).
set -u
cd /content/work
RUN=${RUN:-r15a}; OUT=/content/out/$RUN; mkdir -p "$OUT"
[ -f "$OUT/DONE" ] && { echo "already done"; exit 0; }
python sft_vlm.py --model_id experimentalmachines/LFM3-VL-2B-MobileAgent \
  --model_revision 0a159c96c37b915d9c29252c07e5275ae74ee0ec \
  --train /content/work/rows.parquet --train_repeat "${REPEAT:-2}" \
  --replay "experimentalmachines/MobileAgent-SFT@train#337553984ee970a767dceb21adc6343f3d613602" \
  --replay_rows "${REPLAY_ROWS:?}" --out "$OUT" --lr "${LR:-1e-4}" --epochs 1 --bs "${BS:-8}" --grad_accum "${GA:-4}" \
  --save_steps 100 --late_frac 0.8 --late_save_steps 25 --save_now_file /content/SAVE_NOW --workers 4 ${MAX_STEPS:+--max_steps $MAX_STEPS} \
  >> "$OUT/train.log" 2>&1
rc=$?
echo "exit $rc" > "$OUT/DONE"
exit $rc
