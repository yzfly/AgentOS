#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
mkdir -p .cache/input
while read -r name sha path; do
    if [ "$name" = qemu-user-static ] && [ "${1:-}" != --arm-test ]; then continue; fi
    file=.cache/input/$name.deb
    if ! [ -s "$file" ]; then
        curl -fsSL --retry 3 "https://deb.debian.org/debian/$path" -o "$file.part"
        echo "$sha  $file.part" | sha256sum -c -
        mv "$file.part" "$file"
    fi
    echo "$sha  $file" |sha256sum -c -
    dpkg-deb -x "$file" .cache/input/$name
done <input/sources.lock
