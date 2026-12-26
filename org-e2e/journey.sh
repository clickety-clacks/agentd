#!/usr/bin/env bash
set -euo pipefail
mkdir source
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
