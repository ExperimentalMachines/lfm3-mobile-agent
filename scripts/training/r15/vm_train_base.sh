#!/bin/bash
# FB1 (2026-11-30): retrain FROM THE BASE MODEL with Main's exact recipe (docs/models.md: LiquidAI/LFM3-VL-2B @ 23387bed,
# LoRA r64/a128, no modules_to_save, lr 2e-4, cosine, warm-up 0.03, 1,250 x 32 rows, max_pixels 774400, seed 42) on
# Main's data (MobileAgent-SFT @ 3375539, all 92,229 rows) + the new rows repeated REPEAT times. ON THE COLAB VM.
set -u
cd /content/work
RUN=${RUN:-fb1}; OUT=/content/out/$RUN; mkdir -p "$OUT"
[ -f "$OUT/DONE" ] && { echo "already done"; exit 0; }
# L4 layout (BS=2): no gradient checkpointing, 18 s/step at 21.1 GB peak (memory aws-gpu-access) instead of 28 s/step
GC=""; [ "${BS:-8}" = 2 ] && GC="--no_gc"
export PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True
python sft_vlm.py --model_id LiquidAI/LFM3-VL-2B --model_revision 23387beda43c60310348e83e25f78f33c3140d3a \
  --train /content/work/rows.parquet --train_repeat "${REPEAT:-5}" \
  --replay "experimentalmachines/MobileAgent-SFT@train#337553984ee970a767dceb21adc6343f3d613602" --replay_rows 0 \
  --out "$OUT" --lr "${LR:-2e-4}" --epochs 1 --max_steps "${MAX_STEPS:-1250}" --bs "${BS:-8}" --grad_accum "${GA:-4}" $GC \
  --lora_r 64 --lora_alpha 128 --modules_to_save --max_pixels 774400 \
  --save_steps 100 --late_frac 0.8 --late_save_steps 25 --save_now_file /content/SAVE_NOW --workers 4 \
  >> "$OUT/train.log" 2>&1
rc=$?
echo "exit $rc" > "$OUT/DONE"
exit $rc
