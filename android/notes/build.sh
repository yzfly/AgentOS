#!/bin/bash
# Build two official variants of a single tiny Android app. Use a disposable test signer.
set -euo pipefail
cd "$(dirname "$0")/../.."
export JAVA_HOME="$HOME/.local/jdks/jdk-17.0.21+9"
export PATH="$JAVA_HOME/bin:$HOME/android-sdk/build-tools/36.0.0:$PATH"
sdk="$HOME/android-sdk/platforms/android-35/android.jar"
out="$PWD/.cache/android-notes"
mkdir -p "$out"
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
mkdir -p "$tmp/classes"
javac --release 8 -encoding UTF-8 -cp "$sdk" -d "$tmp/classes" android/notes/Note.java
cd "$tmp"
d8 --min-api 26 --lib "$sdk" --output . classes/io/agentos/preview/*.class
export SIGNER_PASS="$(openssl rand -hex 22)"
keytool -genkeypair -keystore "$tmp/key.jks" -storepass:env SIGNER_PASS -alias notes -keyalg RSA -keysize 2048 -dname CN=AgentOS-QA -validity 365 -noprompt
for slot in work personal;do
   name=工作
   if [ "$slot" = personal ];then name=个人;fi
   for v in 1 2;do
      cat > AndroidManifest.xml <<EOF
<manifest xmlns:android="http://schemas.android.com/apk/res/android" package="io.agentos.preview.notes.$slot" android:versionCode="$v" android:versionName="$v.0">
<uses-sdk android:minSdkVersion="26" android:targetSdkVersion="35"/>
<application android:label="随手记 · $name" android:theme="@android:style/Theme.Material.Light.NoActionBar" android:allowBackup="false" android:usesCleartextTraffic="false">
<activity android:name="io.agentos.preview.Note" android:exported="true" android:launchMode="singleTask" android:windowSoftInputMode="stateAlwaysHidden|adjustResize">
<intent-filter><action android:name="android.intent.action.MAIN"/><category android:name="android.intent.category.LAUNCHER"/></intent-filter>
</activity></application></manifest>
EOF
      file="$slot-$v"
      aapt2 link --manifest AndroidManifest.xml -I "$sdk" -o "$file.zip"
      zip -q "$file.zip" classes.dex
      zipalign -f 4 "$file.zip" "$file-aligned.apk"
      apksigner sign --ks "$tmp/key.jks" --ks-pass env:SIGNER_PASS --out "$out/$file.apk" "$file-aligned.apk"
      apksigner verify "$out/$file.apk"
      aapt dump badging "$out/$file.apk" | sed -n '1p'
   done
done
echo APK_READY
