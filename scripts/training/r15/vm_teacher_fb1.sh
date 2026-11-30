#!/bin/bash
# ON THE fb1 COLAB VM after FB1 training (night 3, owner 2026-11-30: corrections on all 14 cloud emulators): stop the FB1
# server, convert MAI-UI-8B (Tongyi-MAI, Apache-2.0, pinned e00a0097ab, pre-downloaded to /content/srv/maiui8b) with this
# VM's llama.cpp build (cd959bae9) as in last night's teacher, serve it with 8 slots (q8_0 KV cache to fit the L4) and keep
# a reverse tunnel to the EC2 hub (EC2 localhost:18082; the key may only open that kind of listener). Env: EC2_IP.
set -u
S=/content/srv; L=$S/teach.log; cd $S/llama.cpp || exit 1
for p in $(pgrep -f "cand-Q8_0.gguf"); do kill $p; done
for p in $(pgrep -f "vm_post.sh"); do kill $p; done
# idempotent: returns at once if the pre-download (started during training) is complete, else finishes it
python -c "from huggingface_hub import snapshot_download as s; s('Tongyi-MAI/MAI-UI-8B', revision='e00a0097ab', local_dir='$S/maiui8b')" >> $S/maiui_dl.log 2>&1; echo "download rc $?" >> $L
python convert_hf_to_gguf.py $S/maiui8b --outtype f16 --outfile $S/maiui8b-F16.gguf >> $S/teach_convert.log 2>&1; echo "convert rc $?" >> $L
python convert_hf_to_gguf.py $S/maiui8b --mmproj --outtype f16 --outfile $S/maiui8b-mmproj-F16.gguf >> $S/teach_convert.log 2>&1; echo "mmproj rc $?" >> $L
./build/bin/llama-quantize $S/maiui8b-F16.gguf $S/maiui8b-Q8_0.gguf Q8_0 >> $S/teach_quant.log 2>&1; echo "quant rc $?" >> $L
rm -f $S/maiui8b-F16.gguf
nohup ./build/bin/llama-server -m $S/maiui8b-Q8_0.gguf --mmproj $S/maiui8b-mmproj-F16.gguf -c 98304 -np 8 -fa on -ctk q8_0 -ctv q8_0 \
  --image-max-tokens 1400 -ngl 99 --port 18092 --host 127.0.0.1 > $S/teach_server.log 2>&1 &
for _ in $(seq 1 120); do curl -s --max-time 2 127.0.0.1:18092/health | grep -q ok && break; sleep 3; done
curl -s --max-time 2 127.0.0.1:18092/health | grep -q ok || { echo "teacher FAILED to start: $(tail -3 $S/teach_server.log)" >> $L; exit 1; }
echo "teacher up $(date +%T) $(nvidia-smi --query-gpu=memory.used --format=csv,noheader)" >> $L
chmod 600 $S/r15_ec2_key
while true; do
  ssh -N -o ServerAliveInterval=20 -o ServerAliveCountMax=3 -o ExitOnForwardFailure=yes -o StrictHostKeyChecking=accept-new \
      -i $S/r15_ec2_key -R 18082:127.0.0.1:18092 ubuntu@${EC2_IP:?} >> $S/teach_tunnel.log 2>&1
  echo "teach tunnel dropped $(date +%T)" >> $L; sleep 5
done
