#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/../.."
export JAVA_HOME="$HOME/.local/jdks/jdk-17.0.21+9"
export PATH="$JAVA_HOME/bin:$HOME/android-sdk/build-tools/36.0.0:$PATH"
sdk="$HOME/android-sdk/platforms/android-35/android.jar"
out="$PWD/.cache/android-books"
mkdir -p "$out"
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
javac --release 8 -cp "$sdk" -d "$tmp" android/documents/Books.java
aapt2 link --manifest android/documents/AndroidManifest.xml -I "$sdk" -o "$tmp/provider.zip"
cd "$tmp"
d8 --min-api 31 --lib "$sdk" --output . io/agentos/documents/*.class
zip -q provider.zip classes.dex
zipalign -f 4 provider.zip provider.apk
export SIGNER_PASS="$(openssl rand -hex 22)"
keytool -genkeypair -keystore key.jks -storepass:env SIGNER_PASS -alias books -keyalg RSA -keysize 2048 -dname CN=AgentOS-Books -validity 2 -noprompt
apksigner sign --ks key.jks --ks-pass env:SIGNER_PASS --out "$out/books.apk" provider.apk
apksigner verify "$out/books.apk"
echo PROVIDER_READY
