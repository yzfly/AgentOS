#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
export CARGO_TARGET_DIR=$PWD/build/dianmo-target
export CARGO_TARGET_AARCH64_UNKNOWN_LINUX_MUSL_LINKER=rust-lld
export CARGO_TARGET_X86_64_UNKNOWN_LINUX_MUSL_LINKER=rust-lld
for arch in "$@"; do
  triple="$arch-unknown-linux-musl"
  cargo build --locked --offline --release --target "$triple" --manifest-path input/Cargo.toml
  install -Dm755 "$CARGO_TARGET_DIR/$triple/release/dianmo-linux" "build/dianmo/$arch/dianmo-linux"
done
