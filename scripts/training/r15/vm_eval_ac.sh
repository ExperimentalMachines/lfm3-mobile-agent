#!/bin/bash
# Round 15 gate B ON THE COLAB VM: AndroidControl test, high-level rows, v4 prompt rendered from the pinned v1 test split
# exactly as round 6 rendered Main's reference (data/sft_memgui_mix.py v4_render_test == generate.py --prompt_v4_pool).
# Main's predictions on the same rows: results/v44_dev/lfm3_v4ref_test_ac_high.jsonl (paired comparison on the Mac).
# Env: MODEL (merged dir), NAME, LIMIT (0 = all 9,987 rows)
set -uo pipefail
cd /content/work
M=${MODEL:?}; N=${NAME:?}; L=${LIMIT:-0}; E=/content/eval; mkdir -p $E
LIM=""; [ "$L" != 0 ] && LIM="--limit $L"
python generate.py --model "$M" --data "experimentalmachines/MobileAgent-SFT-AndroidControl@test#f88a843239b7e0b68ea8fcb6eb0c5539276d64eb" \
  --filter_mode high --prompt_v4_pool meta/app_pool.json --out $E/${N}_test_ac_high.jsonl --enable_thinking 1 --bs 32 \
  --max_pixels 774400 $LIM > $E/${N}_test_ac_high.gen.log 2>&1 || { echo "GEN FAILED"; tail -5 $E/${N}_test_ac_high.gen.log; exit 1; }
python score.py $E/${N}_test_ac_high.jsonl --gt meta/androidcontrol_test_gt.jsonl --modes high --allow_incomplete \
  --out $E/${N}_test_ac_high.metrics.json > /dev/null || { echo "SCORE FAILED"; exit 1; }
echo "AC DONE $N"; cat $E/${N}_test_ac_high.metrics.json | head -c 600
