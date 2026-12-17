#!/bin/bash
# Optional helper for our dedicated Android 12 image. No APK or installed service.
set -euo pipefail
cd "$(dirname "$0")/../.."
export JAVA_HOME="$HOME/.local/jdks/jdk-17.0.21+9"
export PATH="$JAVA_HOME/bin:$HOME/android-sdk/build-tools/36.0.0:$PATH"
sdk="$HOME/android-sdk/platforms/android-35/android.jar"
out=build/android-stream
if [[ ${1:-} == --local ]];then out+=-local;fi
mkdir -p "$out"
tmp=$(mktemp -d "$out/tmp-XXXXXX")
trap 'rm -rf "$tmp"' EXIT
files=(frames.dex)
if [[ $out == *-local ]];then
    ndk="${ANDROID_NDK_HOME:-$HOME/android-sdk/ndk/27.3.13750724}"
    for arch in x86_64 aarch64;do
        "$ndk/toolchains/llvm/prebuilt/linux-x86_64/bin/$arch-linux-android31-clang" -O3 -Wall -Wextra -Werror \
           -shared -fPIC -fvisibility=hidden -Wl,-z,relro,-z,now,-z,max-page-size=16384 -Wl,--no-undefined \
           android/stream/buffer.c -landroid -o "$tmp/$arch.so"
        files+=("$arch.so")
    done
    x86=$(sha256sum "$tmp/x86_64.so"|cut -d' ' -f1)
    arm=$(sha256sum "$tmp/aarch64.so"|cut -d' ' -f1)
fi
echo "package io.agentos.stream; final class NativeBuild { static final String X86=\"${x86:-}\", ARM=\"${arm:-}\"; }" >"$tmp/NativeBuild.java"
javac --release 8 -encoding UTF-8 -cp "$sdk" -d "$tmp" android/stream/{Frames,FrameHistory}.java "$tmp/NativeBuild.java"
d8 --min-api 31 --lib "$sdk" --output "$tmp" "$tmp"/io/agentos/stream/*.class
mv "$tmp/classes.dex" "$tmp/frames.dex"
for file in "${files[@]}";do mv "$tmp/$file" "$out/$file";done
(cd "$out";sha256sum "${files[@]}" |tee SHA256SUMS)
