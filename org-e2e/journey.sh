#!/usr/bin/env bash
set -euo pipefail
work=$PWD
mkdir source
if [[ -f "$ORG_E2E_INPUTS/vendor.tar.gz" ]]; then
  tar -xzf "$ORG_E2E_INPUTS/vendor.tar.gz" -C "$work"
  mkdir -p source/.cargo
  cat > source/.cargo/config.toml <<CONFIG
[source.crates-io]
replace-with = "vendored-sources"

[source.vendored-sources]
directory = "$work/vendor"

[net]
offline = true
CONFIG
  echo 'Using prepared offline crate sources'
fi
cd source
tar -xf "$ORG_E2E_INPUTS/source.tar"
printf 'tested_revision=%s\n' "$(cat "$ORG_E2E_INPUTS/revision.txt")"
if [[ -f "$HOME/.config/tightbeam-test/env.sh" ]]; then
  source "$HOME/.config/tightbeam-test/env.sh"
fi
export PATH="$HOME/.cargo/bin:$PATH"
export XDG_RUNTIME_DIR="/run/user/$(id -u)"
cargo test --locked --all-targets
cargo build --locked --bins
python3 org-e2e/journeys.py --systemd
