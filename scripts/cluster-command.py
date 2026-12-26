"""Enforce explicit cluster targeting for repository cluster commands."""

import os
import shutil
import sys
from pathlib import Path


def main():
    tool, *args = sys.argv[1:]
    if tool not in {"kubectl", "helm", "kind"}:
        raise SystemExit("Unsupported cluster command")
    wrappers = Path(__file__).resolve().parent / "scoped-bin"
    search = os.pathsep.join(
        p for p in os.get_exec_path() if Path(p).resolve() != wrappers
    )
    binary = shutil.which(tool, path=search)
    if not binary:
        raise SystemExit(f"{tool} is not installed")
    for arg in args:
        if arg.split("=", 1)[0] in {"--server", "--cluster", "--kube-apiserver"} or (
            tool == "kubectl" and arg.startswith("-s") and not arg.startswith("--")
        ):
            raise SystemExit(
                "Cluster command blocked: API server/cluster overrides are disabled"
            )
    offline = False
    if tool == "kubectl":
        offline = args[:1] == ["kustomize"] or (
            args[:1] == ["version"]
            and ("--client" in args or "--client=true" in args)
            and "--client=false" not in args
            and "false" not in args
        )
    elif tool == "helm":
        offline = args[:1] in [["version"], ["pull"], ["repo"], ["show"]] or (
            args[:1] == ["template"]
            and not any(arg.startswith("--validate") for arg in args)
            and "--dry-run=server" not in args
            and not ("--dry-run" in args and "server" in args)
        )
    elif tool == "kind":
        offline = args[:1] == ["version"] or args[:2] == ["get", "clusters"]
    if offline:
        os.execv(binary, [binary, *args])
    config = os.environ.get("KUBECONFIG", "")
    context = os.environ.get("KUBE_CONTEXT", "")
    creating = tool == "kind" and args[:2] == ["create", "cluster"]
    if (
        not config
        or not context
        or os.pathsep in config
        or (not creating and not Path(config).is_file())
        or not Path(config).is_absolute()
    ):
        raise SystemExit(
            "Cluster command blocked: set an absolute KUBECONFIG file and KUBE_CONTEXT explicitly"
        )
    for index, arg in enumerate(args):
        for flag in ["--kubeconfig", "--context", "--kube-context"]:
            if arg == flag or arg.startswith(flag + "="):
                value = args[index + 1] if arg == flag else arg.split("=", 1)[1]
                if value != (config if flag == "--kubeconfig" else context):
                    raise SystemExit(
                        "Cluster command blocked: conflicting target override"
                    )
    if tool == "kind":
        if "--name" not in args or context != "kind-" + args[args.index("--name") + 1]:
            raise SystemExit(
                "Cluster command blocked: kind cluster name does not match KUBE_CONTEXT"
            )
        if creating and (not Path(config).exists() or Path(config).stat().st_size == 0):
            os.execv(binary, [binary, *args, "--kubeconfig", config])
    import subprocess

    kubectl = shutil.which("kubectl", path=search)
    if not kubectl:
        raise SystemExit("kubectl is required to validate the selected context")
    result = subprocess.run(
        [kubectl, "--kubeconfig", config, "config", "current-context"],
        capture_output=True,
        text=True,
        check=False,
        timeout=10,
    )
    if result.returncode or result.stdout.strip() != context:
        raise SystemExit(
            "Cluster command blocked: kubeconfig current context differs from KUBE_CONTEXT"
        )
    if tool == "kubectl":
        if "config" in args and args[
            args.index("config") + 1 : args.index("config") + 2
        ] not in [["current-context"], ["view"]]:
            raise SystemExit(
                "Cluster command blocked: changing kubeconfig through this wrapper is disabled"
            )
        args = ["--kubeconfig", config, "--context", context, *args]
    elif tool == "helm":
        args = ["--kubeconfig", config, "--kube-context", context, *args]
    elif tool == "kind":
        args = [*args, "--kubeconfig", config]
    os.execv(binary, [binary, *args])


if __name__ == "__main__":
    main()
