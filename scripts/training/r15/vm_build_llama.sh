#!/bin/bash
# Build llama.cpp cd959bae9 with CUDA (sm_80 + sm_89) on a Colab VM, in the background during training (CPU only).
S=/content/srv; mkdir -p $S; cd $S
[ -d llama.cpp ] || git clone -q https://github.com/ggml-org/llama.cpp
cd llama.cpp && git checkout -q cd959bae9
export CUDACXX=/usr/local/cuda/bin/nvcc PATH=/usr/local/cuda/bin:$PATH
nice -n 10 cmake -B build -DGGML_CUDA=ON -DCMAKE_CUDA_ARCHITECTURES="80;89" -DCMAKE_BUILD_TYPE=Release -DLLAMA_CURL=OFF > $S/cmake.log 2>&1 \
  && nice -n 10 cmake --build build -j4 --target llama-server llama-quantize > $S/build.log 2>&1
echo "BUILD_RC $?" >> $S/build.log
