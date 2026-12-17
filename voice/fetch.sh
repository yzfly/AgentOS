#!/bin/bash
set -eu
download(){
 local file=$1 sha=$2 url=$3
 if [ ! -s "$file" ]; then
 curl -fsSL --retry 3 --connect-timeout 12 --max-time 360 -H 'Accept: application/octet-stream' "$url" -o "$file.tmp"
 echo "$sha  $file.tmp" |sha256sum -c -
 mv "$file.tmp" "$file"
 fi
 echo "$sha  $file" |sha256sum -c -
}
base=https://api.github.com/repos/k2-fsa/sherpa-onnx/releases/assets
hf=https://huggingface.co/csukuangfj/sherpa-onnx-whisper-tiny/resolve/65176e2deb88badc814a94058666cadccc29b61c
mkdir -p whisper
download v13.bz2 c0bdb7907d3a74bba1d55d22bf4d9fa75586cf1530614ebe88a27b9118e015c4 "$base/555144003" && tar xjf v13.bz2 &
download llama.tgz 9dfd06783e12d2d03db426fa77497f380acea847b8b3ce1c24b9d6b11b401e9b https://github.com/ggml-org/llama.cpp/releases/download/b13171/llama-b13171-bin-ubuntu-x64.tar.gz && tar -xzf llama.tgz &
if [ "${1:-}" = --models ]; then
download qwen.bz2 393f8a14e2f5fb96746aaab342997a40641001fbd5bf9592a080a8329178ee96 "$base/390698077" && tar xjf qwen.bz2 &
download whisper/tiny-encoder.int8.onnx d24fb083ae3b1041fc24e97971d60e280c9342201fbb67b0ab428a8b4a51a434 "$hf/tiny-encoder.int8.onnx" &
download whisper/tiny-decoder.int8.onnx d2fece8dd42771f1df975c6c0445770d0c292bf7547c2cae04a6c0cc57540925 "$hf/tiny-decoder.int8.onnx" &
download whisper/tiny-tokens.txt b34b360dbb493e781e479794586d661700670d65564001f23024971d1f2fa126 "$hf/tiny-tokens.txt" &
tts=https://huggingface.co/Shlomo426/Qwen3-TTS-12Hz-0.6B-Base-GGUF/resolve/ac1bee0d893e9ad87a884681c778d1c2acf6d3e1
download tts.gguf 005336cee9ef5c586420c720ceb78fcb8101d2b137dd1d423f94ebec3b653c88 "$tts/Qwen3-TTS-12Hz-0.6B-Base-Q4_K_M.gguf" &
download mmproj.gguf 4001720173d6167e8b627a2c9545d8106247a0be1892c8823534eb10c312ec1c "$tts/mmproj-Qwen3-TTS-12Hz-0.6B-Base-Q8_0.gguf" &
fi
for job in $(jobs -p); do wait "$job"; done
