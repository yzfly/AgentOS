#!/bin/bash
# Build only the optional CUDA module. No CUDA compiler or driver goes into the OS.
set -euo pipefail
cd "$(dirname "$0")/../../.."
work=$PWD/.cache/studio/native05
cd "$work"
sha256sum --quiet -c inputs.sha256
mkdir -p sdk src
for pkg in fetch/*.deb;do dpkg-deb -x "$pkg" sdk;done
for whl in downloads/*.whl;do python3 -m zipfile -e "$whl" sdk;done
export CUDA_HOME="$work/sdk/usr/local/cuda-12.8"
export PATH="$CUDA_HOME/bin:$work/sdk/cmake/data/bin:$work/sdk/ninja-1.11.1.4.data/scripts:$PATH"
chmod +x sdk/cmake/data/bin/* sdk/ninja-1.11.1.4.data/scripts/ninja
tool="$CUDA_HOME/targets/x86_64-linux"
ln -sf "$work/sdk/nvidia/cublas/include/"*.h "$tool/include/"
for file in "$work"/sdk/nvidia/cublas/lib/libcublas{,Lt}.so.12;do
    base=$(basename "$file")
    ln -sf "$file" "$tool/lib/$base"
    ln -sf "$file" "$tool/lib/$(basename "$file" .12)"
done
test -f "$tool/include/cublas_v2.h"
test -f "$tool/lib/libcublas.so"
tar xzf pinned.tgz --strip-components=1 -C src
nvcc --version
cmake --version
ninja --version
cmake -S src -B build75 -G Ninja -DCMAKE_BUILD_TYPE=Release \
  -DGGML_NATIVE=OFF -DGGML_BACKEND_DL=ON -DBUILD_SHARED_LIBS=ON \
  -DCMAKE_CUDA_ARCHITECTURES=75-real -DGGML_CUDA=ON -DGGML_CUDA_NCCL=OFF \
  -DCUDAToolkit_ROOT="$CUDA_HOME" -DCMAKE_CUDA_COMPILER="$CUDA_HOME/bin/nvcc" \
  -DCMAKE_SKIP_RPATH=ON -DGGML_CCACHE=OFF -DLLAMA_BUILD_TESTS=OFF \
  -DLLAMA_BUILD_TOOLS=OFF -DLLAMA_BUILD_EXAMPLES=OFF -DLLAMA_BUILD_SERVER=OFF \
  -DLLAMA_BUILD_COMMON=OFF -DLLAMA_OPENSSL=OFF
cmake --build build75 --target ggml-cuda --parallel 3
lib=build75/bin/libggml-cuda.so
test -f "$lib"
strip --strip-unneeded "$lib"
readelf -d "$lib" |grep -E 'NEEDED|RPATH'
cuobjdump -lelf "$lib" |awk -F. '/ELF file/{print $(NF-1)}'|sort |uniq -c
cuobjdump -lelf "$lib" |grep 'sm_75' >native.list
sha256sum "$lib"
ls -lh "$lib"
echo NATIVE_CUDA_BUILT
