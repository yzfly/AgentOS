#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
for arch in "$@"; do
    dest="$PWD/build/dianmo/$arch/kit"
    mkdir -p "$dest"/{dianmo,fonts}
    cp build/dianmo/data/* build/dianmo/"$arch"/dianmo-linux "$dest/dianmo/"
    cp build/dianmo/fonts/* "$dest/fonts/"
    cp rootfs/opt/agentos/dianmo*.py "$dest/"
done
