#!/bin/bash
# Only the installer needs the ext4 utilities. Keep them out of the installed OS.
set -euo pipefail
cd "$(dirname "$0")/.."
d=$PWD/.cache/installer15
mkdir -p "$d"
while read -r digest name;do
    if [[ ! -s "$d/$name" ]];then
        curl -fsSL --retry 3 "https://dl-cdn.alpinelinux.org/alpine/v3.23/main/x86_64/$name" -o "$d/$name.part"
        echo "$digest  $d/$name.part" |sha256sum -c -
        mv "$d/$name.part" "$d/$name"
    fi
done <installer/tools.sha256
mapfile -t files < <(awk '{print $2}' installer/tools.sha256)
[[ ${#files[@]} == 4 ]]
(cd "$d";sha256sum -c "$OLDPWD/installer/tools.sha256")
docker run --rm --network none -u "$(id -u):$(id -g)" -v "$PWD/build/sysroot/usr/share/apk/keys:/keys:ro" \
    -v "$d:/out:ro" -w /out alpine:3.20 apk --repositories-file /dev/null --keys-dir /keys verify "${files[@]}"
t=$(mktemp -d "$d/bin.XXXXXX")
trap 'rm -rf -- "$t"' EXIT
for f in "${files[@]}";do tar xzf "$d/$f" -C "$t" --warning=no-unknown-keyword;done
mkdir -p build/installer15
install -m755 "$t/sbin/e2fsck" "$t/usr/sbin/resize2fs" build/installer15/
for f in libe2p.so.2 libext2fs.so.2 libcom_err.so.2 libss.so.2;do
    install -m644 "$t/usr/lib/$f" build/installer15/
done
echo INSTALL_TOOLS_OK
