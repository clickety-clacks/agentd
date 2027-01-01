# Automatic product journeys

`subprojects.json` inventories the daemon/CLI, optional attention bridge, and
release packaging. The product-journeys workflow discovers every entry on each
pull request and main push, builds that revision, executes the declared native
entry, and retains its revision and output. The existing CI suite remains in
place. Add a subproject's command to the inventory to include it automatically.

For the shared Ops disposable Linux allocation, commit the candidate then run:

```sh
sh org-e2e/run linux --wait 60
```

The launcher locates `org-e2e` on `PATH`. To use a specific shared runner, set
`ORG_E2E_RUNNER=/path/to/shared/org-e2e`; that value takes precedence over PATH.

The adapter runs the shared idempotent `init` during normal setup, preserving
the repository entry and journey. It initializes a private per-run staging
directory, archives HEAD into `inputs`, stages its locked crates as
`inputs/vendor.tar.gz` and delegates allocation, isolation,
reset and cleanup to the shared runner. It does not allocate machines or start
another runner. The shared runner supplies `ORG_E2E_INPUTS` and an empty work
directory to `journey.sh`; source and revision are explicit inputs. Staging
downloads every crate pinned in that revision's `Cargo.lock` from crates.io and
checks it against the lockfile checksum (`org-e2e/vendor.py`), so staging needs
Git, Python 3 and HTTPS access to crates.io. The journey builds offline from
those sources, so the guest needs no network access. The guest needs Rust with
edition 2024 support, Python 3, Linux procfs and a working systemd user manager. It runs all existing locked Cargo tests and both product
journeys with the real shipped user unit, including start, restart, stop and
socket removal. Guest stdout is retained in the shared runner's evidence log.
This systemd mode installs only inside the disposable account. Never invoke
`--systemd` in a working user account. The shared runner destroys the guest,
including display-name state, after collecting output.

The portable CI entries launch the candidate daemon directly in private runtime
and state directories. Both modes exercise ordinary `list`, `watch`, `activity`
and `name` commands with synthetic process names, and never need provider
credentials. Core coverage includes discovery, initial unknown activity,
activity change, display-name persistence and clearing, refusal of a second
listener, process removal, and socket cleanup. The bridge journey launches the
real executable against the real Agentd watch stream and a synthetic local
attention protocol peer, checking post, empty-sender subscription, clear, and
roster availability after bridge shutdown. Packaging reuses the existing release
suite for core-only and optional-bridge archives. The core packaging journey
also invokes the Arch recipe against the extracted payload and checksum-verified
installed guide, checks its installed documentation path and user commands, and
rejects the absent source-file references from Check A. It uses local inputs
offline; verification of a release candidate archive remains a release check.

These journeys do not authenticate genuine coding-agent processes, test reboot
or fresh login, or prove interoperability with the independent attention daemon.
The existing exact-pair fixture in `tests/attention-pair` remains the entry for
that last check and requires its explicit binary/build manifest. Procfs scope
and privacy regressions remain covered by the existing integration and library
suites; no production discovery behavior is changed here.
