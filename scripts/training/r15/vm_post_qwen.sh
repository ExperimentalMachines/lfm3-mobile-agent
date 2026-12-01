#!/bin/bash
# Qwen3.5-2B run, ON THE TRAINING VM after training: Q8_0 GGUF + F16 vision projector (mmproj) with llama.cpp cd959bae9.
# The merged model carries the TRAINING chat template ({% generation %} markers for the assistant-only loss); llama.cpp
# must get Qwen's original template, so it is restored from the pinned base revision before conversion (and checked).
# No server and no tunnel: the Mac pulls both files (sha256 in post.log) and serves them like Main.
set -u
RUN=${RUN:?}; OUT=/content/out/$RUN; M=$OUT/merged; S=/content/srv; mkdir -p $S; L=$S/post.log
until grep -q "BUILD_RC" $S/build.log 2>/dev/null; do sleep 20; done
grep -q "BUILD_RC 0" $S/build.log || { echo "llama.cpp build failed" >> $L; exit 1; }
cd $S/llama.cpp
pip -q install ./gguf-py >> $L 2>&1
python - "$M" >> $L 2>&1 <<'EOF'
import json, os, sys
from huggingface_hub import hf_hub_download
m = sys.argv[1]
orig = open(hf_hub_download("Qwen/Qwen3.5-2B", "chat_template.jinja", revision="15852e8c16360a2fea060d615a32b45270f8a8fc")).read()
open(os.path.join(m, "chat_template.jinja"), "w").write(orig)
for f in ("tokenizer_config.json", "processor_config.json", "chat_template.json"):
    p = os.path.join(m, f)
    if os.path.exists(p):
        d = json.load(open(p))
        if "chat_template" in d:
            d["chat_template"] = orig
            json.dump(d, open(p, "w"), indent=2, ensure_ascii=False)
bad = [f for f in os.listdir(m) if f.endswith((".json", ".jinja")) and "generation %}" in open(os.path.join(m, f)).read()]
print("template restored; files still holding generation markers:", bad)
sys.exit(1 if bad else 0)
EOF
[ $? = 0 ] || { echo "TEMPLATE RESTORE FAILED" >> $L; exit 1; }
python convert_hf_to_gguf.py $M --outtype f16 --outfile $S/cand-F16.gguf >> $S/convert.log 2>&1; echo "convert rc $?" >> $L
python convert_hf_to_gguf.py $M --mmproj --outtype f16 --outfile $S/mmproj-cand-F16.gguf >> $S/convert_mmproj.log 2>&1; echo "mmproj rc $?" >> $L
./build/bin/llama-quantize $S/cand-F16.gguf $S/cand-Q8_0.gguf Q8_0 >> $S/quant.log 2>&1; echo "quant rc $?" >> $L
rm -f $S/cand-F16.gguf
echo "mmproj sha $(sha256sum $S/mmproj-cand-F16.gguf | cut -c1-64)" >> $L
echo "gguf sha $(sha256sum $S/cand-Q8_0.gguf | cut -c1-64)" >> $L
