"""Installed SecureKube utilities; cluster probes require explicit targeting."""

import argparse
import os
import subprocess
import sys
from pathlib import Path

from . import __version__


def main():
    parser = argparse.ArgumentParser(prog="securekube")
    parser.add_argument("--version", action="version", version=__version__)
    parser.add_argument(
        "command", choices=["harden", "network", "runtime", "active-defense"]
    )
    parser.add_argument("--kubeconfig", type=Path)
    parser.add_argument("--context")
    args, rest = parser.parse_known_args()
    if args.command == "harden":
        from . import _harden as runner
    else:
        if not args.kubeconfig or not args.context:
            parser.error("cluster probes require --kubeconfig and --context")
        if not args.kubeconfig.is_file():
            parser.error("kubeconfig does not exist")
        os.environ["KUBECONFIG"] = str(args.kubeconfig.resolve())
        try:
            result = subprocess.run(
                ["kubectl", "config", "current-context"],
                capture_output=True,
                text=True,
                timeout=10,
                check=True,
            )
        except (OSError, subprocess.SubprocessError) as exc:
            parser.error(str(exc))
        if result.stdout.strip() != args.context:
            parser.error(
                "kubeconfig current context differs from --context; use a dedicated kubeconfig"
            )
        os.environ["KUBE_CONTEXT"] = args.context
        from . import _probes as runner

        rest.insert(0, args.command)
    sys.argv = ["securekube " + args.command, *rest]
    return runner.main() or 0
