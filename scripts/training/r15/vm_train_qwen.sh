#!/bin/bash
# Qwen3.5-2B "hail mary" (owner 2026-12-02: "train qwen 3.5 2b on the same data"): Main's exact data and recipe on another
# base model. Data: MobileAgent-SFT @ 3375539 (all 92,229 rows, nothing added). Recipe as Main / FB1-FB3: LoRA r64/a128,
# no modules_to_save, lr 2e-4, cosine, warm-up 0.03, 1,250 x 32 rows, max_pixels 774400, seed 42. Qwen-specific, as the
# earlier Qwen3.5-2B runs (scripts/jobs/qwen35_train_l4.json @45e1c3df): the chat template with generation markers
# (assistant-only loss) and LoRA on Qwen's layer names (MLP up/down, linear-attention in/out projections). ON THE COLAB VM.
set -u
cd /content/work
RUN=${RUN:-qwen1}; OUT=/content/out/$RUN; mkdir -p "$OUT"
[ -f "$OUT/DONE" ] && { echo "already done"; exit 0; }
GC=""; [ "${NO_GC:-0}" = 1 ] && GC="--no_gc"
export PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True
python sft_vlm.py --model_id Qwen/Qwen3.5-2B --model_revision 15852e8c16360a2fea060d615a32b45270f8a8fc \
  --train "experimentalmachines/MobileAgent-SFT@train#337553984ee970a767dceb21adc6343f3d613602" \
  --out "$OUT" --lr "${LR:-2e-4}" --epochs 1 --max_steps "${MAX_STEPS:-1250}" --bs "${BS:-2}" --grad_accum "${GA:-16}" $GC \
  --lora_r 64 --lora_alpha 128 --modules_to_save --max_pixels 774400 \
  --chat_template_path /content/work/qwen35_chat_template_gen.jinja \
  --target_regex '.*language_model.*\.(q_proj|k_proj|v_proj|o_proj|gate_proj|up_proj|down_proj|in_proj\w*|out_proj)' \
  --save_steps 100 --late_frac 0.8 --late_save_steps 25 --save_now_file /content/SAVE_NOW --workers 4 \
  >> "$OUT/train.log" 2>&1
rc=$?
echo "exit $rc" > "$OUT/DONE"
exit $rc
