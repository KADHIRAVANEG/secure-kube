#!/usr/bin/env bash
# Verify a correlated Falco alert, Talon termination event and original pod deletion.
# The Python runner reports failures and cleans up only its own probe resources.
set -euo pipefail
SECUREKUBE_SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
export PATH="$SECUREKUBE_SCRIPT_DIR/scoped-bin:$PATH"
kubectl config current-context >/dev/null || exit 1

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
exec python3 "${SCRIPT_DIR}/security-probes.py" active-defense "$@"
