#!/bin/bash
# Round 15, ON THE TRAINING VM after training: convert the merged candidate to Q8_0 GGUF with llama.cpp cd959bae9 (built
# in the background during training by vm_build_llama.sh), serve it on 127.0.0.1:18091 (8 slots) and keep a reverse
# tunnel to the EC2 pool host (EC2 localhost:18081 -> this server; the key may only open that listener).
# Env: RUN, EC2_IP, TUNNEL_PORT (default 18081)
set -u
RUN=${RUN:?}; OUT=/content/out/$RUN; S=/content/srv; mkdir -p $S; L=$S/post.log
until grep -q "BUILD_RC" $S/build.log 2>/dev/null; do sleep 20; done
grep -q "BUILD_RC 0" $S/build.log || { echo "llama.cpp build failed" >> $L; exit 1; }
cd $S/llama.cpp
pip -q install ./gguf-py >> $L 2>&1
python convert_hf_to_gguf.py $OUT/merged --outtype f16 --outfile $S/cand-F16.gguf >> $S/convert.log 2>&1; echo "convert rc $?" >> $L
./build/bin/llama-quantize $S/cand-F16.gguf $S/cand-Q8_0.gguf Q8_0 >> $S/quant.log 2>&1; echo "quant rc $?" >> $L
rm -f $S/cand-F16.gguf
python -c "from huggingface_hub import hf_hub_download as h; h('LiquidAI/LFM3-VL-2B-GGUF','mmproj-LFM3-VL-2B-Q8_0.gguf',revision='1add221a5ea6c047fcf1eaaf2d247939d7cf8849',local_dir='$S')" >> $L 2>&1
echo "gguf sha $(sha256sum $S/cand-Q8_0.gguf | cut -c1-64)" >> $L
nohup ./build/bin/llama-server -m $S/cand-Q8_0.gguf --mmproj $S/mmproj-LFM3-VL-2B-Q8_0.gguf -c 65536 --image-max-tokens 1024 \
  --reasoning-format deepseek -np 8 -ngl 99 --port 18091 --host 127.0.0.1 > $S/server.log 2>&1 &
until curl -s --max-time 2 127.0.0.1:18091/health | grep -q ok; do sleep 2; done
echo "server up $(date +%T)" >> $L
chmod 600 $S/r15_ec2_key
while true; do
  ssh -N -o ServerAliveInterval=20 -o ServerAliveCountMax=3 -o ExitOnForwardFailure=yes -o StrictHostKeyChecking=accept-new \
      -i $S/r15_ec2_key -R ${TUNNEL_PORT:-18081}:127.0.0.1:18091 ubuntu@${EC2_IP:?} >> $S/tunnel.log 2>&1
  echo "tunnel dropped $(date +%T)" >> $L; sleep 5
done
