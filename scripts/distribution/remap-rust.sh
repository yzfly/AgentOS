#!/bin/bash
# Source from a release build. Keep existing Rust flags and avoid host-specific diagnostics.
agentos_remap_build_home() {
    local base="${HOME%/}" sep=$'\x1f' opt
    [[ "$base" == /* && "$base" != / && -n "$base" && "$base" != *"$sep"* ]] || return 1
    opt="--remap-path-prefix=$base=/build/agentos"
    if [[ -v CARGO_ENCODED_RUSTFLAGS || "$base" == *" "* ]]; then
        if [[ ! -v CARGO_ENCODED_RUSTFLAGS && -n ${RUSTFLAGS-} ]]; then
            local -a existing
            read -ra existing <<<"$RUSTFLAGS"
            local IFS="$sep"
            CARGO_ENCODED_RUSTFLAGS="${existing[*]}"
        fi
        export CARGO_ENCODED_RUSTFLAGS="${CARGO_ENCODED_RUSTFLAGS:+$CARGO_ENCODED_RUSTFLAGS$sep}$opt"
    else
        export RUSTFLAGS="${RUSTFLAGS:+$RUSTFLAGS }$opt"
    fi
}
agentos_remap_build_home
unset -f agentos_remap_build_home
