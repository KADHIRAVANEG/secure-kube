#!/bin/sh
SECUREKUBE_SCRIPT_DIR=$(CDPATH='' cd -- "$(dirname "$0")" && pwd)
export PATH="$SECUREKUBE_SCRIPT_DIR/scoped-bin:$PATH"
exec /bin/bash "$@"
