#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
mkdir -p .cache/voice build/voice/{lib,qwen}
src=$PWD/.cache/voice
if [ "${1:-}" != cached ]; then (cd "$src"; bash ../../voice/fetch.sh "$@"); fi
sdk=$src/sherpa-onnx-v1.13.8-linux-x64-shared
out=$PWD/build/voice
gcc -O2 -Wall -I"$sdk/include" voice/engine.c -o "$out/asr" -L"$sdk/lib" -lsherpa-onnx-c-api -Wl,-rpath-link,"$sdk/lib"
cp "$sdk"/lib/{libsherpa-onnx-c-api.so,libonnxruntime.so} "$out/lib/"
cp -L /lib/x86_64-linux-gnu/{ld-linux-x86-64.so.2,libpthread.so.0,libdl.so.2,libm.so.6,libstdc++.so.6,libgcc_s.so.1,libc.so.6,librt.so.1,libgomp.so.1,libssl.so.3,libcrypto.so.3} "$out/lib/"
cp "$src"/llama-b13171/{llama-tts,LICENSE} "$out/"
cp -L "$src"/llama-b13171/{libggml*.so*,libllama*.so*,libmtmd.so*} "$out/lib/"
if [[ ${1:-} = --models ]]; then
  cp -a "$src"/whisper "$out/"
  cp -a "$src"/sherpa-onnx-qwen3-*/{*.onnx,tokenizer} "$out/qwen"
  cp "$src"/{tts.gguf,mmproj.gguf} "$out/"
fi
