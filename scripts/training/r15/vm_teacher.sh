#!/bin/bash
# ON A COLAB VM (night 3, second teacher on the other Colab account): build llama.cpp cd959bae9 if missing, convert
# MAI-UI-8B (Tongyi-MAI, Apache-2.0, pinned e00a0097ab) to Q8_0 + f16 mmproj, serve it with 8 slots (q8_0 KV cache to
# fit an L4) on 127.0.0.1:$LPORT, and keep a reverse tunnel to the EC2 hub (EC2 localhost:$RPORT; the key may only open
# listeners on localhost:18080-18084). Same model and settings as vm_teacher_fb1.sh. Env: EC2_IP, LPORT, RPORT.
set -u
S=/content/srv; L=$S/teach.log; LPORT=${LPORT:-18093}; RPORT=${RPORT:-18083}; mkdir -p $S
[ -x $S/llama.cpp/build/bin/llama-server ] || bash /content/work/vm_build_llama.sh
grep -q "BUILD_RC 0" $S/build.log || { echo "llama.cpp build FAILED" >> $L; exit 1; }
cd $S/llama.cpp
python -c "from huggingface_hub import snapshot_download as s; s('Tongyi-MAI/MAI-UI-8B', revision='e00a0097ab', local_dir='$S/maiui8b')" >> $S/maiui_dl.log 2>&1; echo "download rc $?" >> $L
[ -s $S/maiui8b-Q8_0.gguf ] || {
  python convert_hf_to_gguf.py $S/maiui8b --outtype f16 --outfile $S/maiui8b-F16.gguf >> $S/teach_convert.log 2>&1; echo "convert rc $?" >> $L
  python convert_hf_to_gguf.py $S/maiui8b --mmproj --outtype f16 --outfile $S/maiui8b-mmproj-F16.gguf >> $S/teach_convert.log 2>&1; echo "mmproj rc $?" >> $L
  ./build/bin/llama-quantize $S/maiui8b-F16.gguf $S/maiui8b-Q8_0.gguf Q8_0 >> $S/teach_quant.log 2>&1; echo "quant rc $?" >> $L
  rm -f $S/maiui8b-F16.gguf; }
nohup ./build/bin/llama-server -m $S/maiui8b-Q8_0.gguf --mmproj $S/maiui8b-mmproj-F16.gguf -c 98304 -np 8 -fa on -ctk q8_0 -ctv q8_0 \
  --image-max-tokens 1400 -ngl 99 --port $LPORT --host 127.0.0.1 > $S/teach_server.log 2>&1 &
for _ in $(seq 1 120); do curl -s --max-time 2 127.0.0.1:$LPORT/health | grep -q ok && break; sleep 3; done
curl -s --max-time 2 127.0.0.1:$LPORT/health | grep -q ok || { echo "teacher FAILED to start: $(tail -3 $S/teach_server.log)" >> $L; exit 1; }
echo "teacher up $(date +%T) $(nvidia-smi --query-gpu=memory.used --format=csv,noheader)" >> $L
chmod 600 $S/r15_ec2_key
while true; do
  ssh -N -o ServerAliveInterval=20 -o ServerAliveCountMax=3 -o ExitOnForwardFailure=yes -o StrictHostKeyChecking=accept-new \
      -i $S/r15_ec2_key -R $RPORT:127.0.0.1:$LPORT ubuntu@${EC2_IP:?} >> $S/teach_tunnel.log 2>&1
  echo "teach tunnel dropped $(date +%T)" >> $L; sleep 5
done
