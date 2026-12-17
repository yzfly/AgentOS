#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
mkdir -p dist
for arch in x86_64 aarch64; do
  kit=build/dianmo/$arch/kit
  cp input/{README.md,pad.py,start.sh} "$kit/"
  test -x "$kit/dianmo/dianmo-linux"
  tar --exclude=__pycache__ --owner=0 --group=0 --transform "s|^\\.|AgentOS-Dianmo-$arch|" -czf "dist/AgentOS-Dianmo-0.3-$arch.tar.gz" -C "$kit" .
done
