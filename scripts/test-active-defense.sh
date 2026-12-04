#!/usr/bin/env bash
# Verify a correlated Falco alert, Talon termination event and original pod deletion.
# The Python runner reports failures and cleans up only its own probe resources.
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
exec python3 "${SCRIPT_DIR}/security-probes.py" active-defense "$@"
