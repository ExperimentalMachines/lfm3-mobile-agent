#!/bin/bash
# FB1 on a SageMaker training job (fallback: Colab had no A100/G4/L4 on 2026-11-30 afternoon). Same training as
# scripts/training/r15/vm_train_base.sh (Main's recipe from the base model + the FB1 rows x 5), L4 layout bs 2 x 16
# without gradient checkpointing (18 s/step, 21 GB peak on L4; memory aws-gpu-access). Then the pinned llama.cpp
# (cd959bae9) converts the merged model to an F16 GGUF; the Mac quantizes it to Q8_0 with the same commit.
# Channels: code (this script, sft_vlm.py, agent_format.py), fb1in (rows.parquet). Everything under /opt/ml/checkpoints
# syncs to S3 while the job runs, and a restarted job resumes from it. FB1_MODE=smoke: 20 steps on 2,000 replay rows.
set -uo pipefail
C=/opt/ml/input/data/code; IN=/opt/ml/input/data/fb1in; CK=/opt/ml/checkpoints
mkdir -p $CK /content/work && cp $C/* /content/work/ && cd /content/work || exit 1
log() { echo "[$(date -u +%T)] fb1: $*" | tee -a $CK/fb1.log; }
MODE=${FB1_MODE:-smoke}
export TOKENIZERS_PARALLELISM=false HF_HUB_DISABLE_TELEMETRY=1 PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True HF_HOME=/opt/ml/input/hf
log "mode $MODE; gpu $(nvidia-smi --query-gpu=name,memory.total --format=csv,noheader); rows $(ls -la $IN/rows.parquet | awk '{print $5}')"
if [ ! -f $CK/.pip_ok ] || ! python -c "import peft, trl" 2>/dev/null; then
  pip install -q "torch==2.14.1" "torchvision==0.29.1" "torchao==0.18.0" "trl==1.16.0" "transformers==5.20.2" "peft==0.21.2" \
    "accelerate==1.15.0" "datasets==5.1.0" "huggingface-hub==2.3.0" "tokenizers==0.23.3" "safetensors==0.8.0" tensorboard pillow pyarrow numpy hf_xet \
    > $CK/pip.log 2>&1 || { log "PIP FAILED"; tail -5 $CK/pip.log; exit 1; }
  touch $CK/.pip_ok
fi
if [ "$MODE" = smoke ]; then ST=20; RR=2000; O=$CK/fb1_smoke; else ST=1250; RR=0; O=$CK/fb1; fi
if [ ! -f $O/merged/config.json ]; then
  log "train: $ST steps x 32, replay rows ${RR:-all}"
  python sft_vlm.py --model_id LiquidAI/LFM3-VL-2B --model_revision 23387beda43c60310348e83e25f78f33c3140d3a \
    --train $IN/rows.parquet --train_repeat 5 \
    --replay "experimentalmachines/MobileAgent-SFT@train#337553984ee970a767dceb21adc6343f3d613602" --replay_rows $RR \
    --out $O --lr 2e-4 --epochs 1 --max_steps $ST --bs 2 --grad_accum 16 --no_gc \
    --lora_r 64 --lora_alpha 128 --modules_to_save --max_pixels 774400 --save_steps 50 --workers 6 > $O.log 2>&1 \
    || { log "TRAIN FAILED"; grep -v Warning $O.log | tail -15 | tee -a $CK/fb1.log; exit 1; }
fi
log "$(grep -m1 'mixed replay' $O.log)"; log "last: $(tail -1 $O/logs/train_log.jsonl 2>/dev/null | cut -c1-300)"
[ -f $O/merged/config.json ] || { log "NO MERGED MODEL"; ls $O | tee -a $CK/fb1.log; exit 1; }
if [ ! -s $CK/$(basename $O)-F16.gguf ]; then
  L=/content/llama.cpp
  [ -d $L ] || git clone -q --filter=blob:none https://github.com/ggml-org/llama.cpp $L >> $CK/convert.log 2>&1
  (cd $L && git checkout -q cd959bae9 && pip install -q ./gguf-py) >> $CK/convert.log 2>&1 || { log "LLAMA.CPP SETUP FAILED"; tail -5 $CK/convert.log; exit 1; }
  python $L/convert_hf_to_gguf.py $O/merged --outtype f16 --outfile $CK/$(basename $O)-F16.gguf >> $CK/convert.log 2>&1 \
    || { log "CONVERT FAILED"; tail -8 $CK/convert.log | tee -a $CK/fb1.log; exit 1; }
fi
log "gguf $(ls -la $CK/$(basename $O)-F16.gguf | awk '{print $5}') sha $(sha256sum $CK/$(basename $O)-F16.gguf | cut -c1-16)"
log "DONE"
