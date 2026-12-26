#!/usr/bin/env python3
"""Check the reviewed release baseline, local prerequisites, and Helm rendering."""

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tarfile
from pathlib import Path
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parents[1]
CHARTS = {
    "gatekeeper": (
        "GATEKEEPER",
        "https://open-policy-agent.github.io/gatekeeper/charts",
        "helm/gatekeeper-values.yaml",
        "gatekeeper-system",
    ),
    "falco": (
        "FALCO",
        "https://falcosecurity.github.io/charts",
        "helm/falco-values.yaml",
        "falco",
    ),
    "falco-talon": (
        "TALON",
        "https://falcosecurity.github.io/charts",
        "helm/falco-talon-values.yaml",
        "falco",
    ),
    "argo-cd": (
        "ARGOCD",
        "https://argoproj.github.io/argo-helm",
        "helm/argocd-values.yaml",
        "argocd",
    ),
    "kube-prometheus-stack": (
        "MONITORING",
        "https://prometheus-community.github.io/helm-charts",
        "helm/kube-prometheus-stack-values.yaml",
        "monitoring",
    ),
    "external-secrets": (
        "EXTERNAL_SECRETS",
        "https://charts.external-secrets.io",
        "helm/external-secrets-values.yaml",
        "external-secrets",
    ),
}


class UniqueLoader(yaml.SafeLoader):
    """Reject mappings that would silently replace earlier settings."""


def unique_mapping(loader: UniqueLoader, node: yaml.MappingNode) -> dict[Any, Any]:
    result = {}
    for key_node, value_node in node.value:
        key = loader.construct_object(key_node)
        if key in result:
            raise ValueError(
                f"duplicate YAML key {key!r} at line {key_node.start_mark.line + 1}"
            )
        result[key] = loader.construct_object(value_node)
    return result


UniqueLoader.add_constructor(
    yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG, unique_mapping
)


def mkdocs_fence(loader: UniqueLoader, node: yaml.Node) -> str:
    # A known MkDocs configuration tag; never import or execute arbitrary Python tags.
    return "pymdownx.superfences.fence_code_format"


UniqueLoader.add_constructor(
    "tag:yaml.org,2002:python/name:pymdownx.superfences.fence_code_format", mkdocs_fence
)


def load_yaml(path: Path) -> list[Any]:
    return list(yaml.load_all(path.read_text(), Loader=UniqueLoader))


def versions(path: Path = ROOT / "versions.env") -> dict[str, str]:
    result = {}
    for line in path.read_text().splitlines():
        if not line or line.startswith("#"):
            continue
        if not re.fullmatch(r"[A-Z_]+=[A-Za-z0-9.:/@-]+", line):
            raise ValueError(f"Invalid literal version assignment: {line}")
        key, value = line.split("=", 1)
        if key in result:
            raise ValueError(f"Duplicate version key: {key}")
        result[key] = value
    return result


def version_tuple(value: str) -> tuple[int, int, int]:
    match = re.search(r"v?(\d+)\.(\d+)\.(\d+)", value)
    if not match:
        raise ValueError(f"Could not read semantic version from {value!r}")
    return tuple(int(n) for n in match.groups())  # type: ignore[return-value]


def skew_ok(client: str, server: str) -> bool:
    a, b = version_tuple(client), version_tuple(server)
    return a[0] == b[0] and abs(a[1] - b[1]) <= 1


def run(command: list[str], timeout: int = 30) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        command, cwd=ROOT, capture_output=True, text=True, timeout=timeout, check=False
    )


def check(root: Path = ROOT) -> list[str]:
    errors = []
    pins = versions(root / "versions.env")
    paths = (
        run(
            ["git", "ls-files", "--cached", "--others", "--exclude-standard", "-z"]
        ).stdout.split("\0")
        if root == ROOT
        else [str(p.relative_to(root)) for p in root.rglob("*.yaml")]
    )
    for name in sorted(set(paths)):
        path = root / name
        if path.suffix not in (".yaml", ".yml"):
            continue
        try:
            load_yaml(path)
        except (ValueError, yaml.YAMLError, OSError) as exc:
            errors.append(f"{name}: {exc}")
    node = pins.get("KIND_NODE_IMAGE", "")
    if not re.fullmatch(r"kindest/node:v\d+\.\d+\.\d+@sha256:[a-f0-9]{64}", node):
        errors.append(
            "KIND_NODE_IMAGE must pin a Kubernetes version and SHA-256 digest"
        )
    elif not skew_ok(pins["KUBECTL_VERSION"], node):
        errors.append(
            "kubectl must be within one Kubernetes minor version of the node image"
        )
    apps = []
    projects = {}
    for path in (root / "gitops/apps").glob("*.yaml"):
        data = load_yaml(path)[0]
        if data["kind"] == "AppProject":
            projects[data["metadata"]["name"]] = data["spec"]
        elif data["kind"] == "Application":
            apps.append(data)
    for app in apps:
        spec = app["spec"]
        project = projects[spec["project"]]
        sources = spec.get("sources", [spec.get("source", {})])
        for source in sources:
            chart = source.get("chart")
            if chart in CHARTS:
                expected = pins[CHARTS[chart][0] + "_CHART_VERSION"]
                if source["targetRevision"] != expected:
                    errors.append(
                        f"{app['metadata']['name']}: {chart} differs from versions.env ({expected})"
                    )
            # PLACEHOLDER is replaced at install time; source URLs still must be allowed.
            if source.get("repoURL") not in project["sourceRepos"]:
                errors.append(
                    f"{app['metadata']['name']}: source repository not allowed by AppProject"
                )
        if spec["destination"] not in project["destinations"]:
            errors.append(
                f"{app['metadata']['name']}: destination not allowed by AppProject"
            )
    return errors


def doctor(cluster: bool = False) -> int:
    pins = versions()
    errors = check()
    commands = {
        "terraform": ["terraform", "version", "-json"],
        "kubectl": ["kubectl", "version", "--client", "-o", "json"],
        "helm": ["helm", "version", "--short"],
        "kind": ["kind", "version"],
        "argocd": ["argocd", "version", "--client", "--short"],
        "gator": ["gator", "--version"],
    }
    print(f"Python: {sys.version.split()[0]} (requires 3.11+)")
    if sys.version_info < (3, 11):  # noqa: UP036 -- doctor must explain old host Python
        errors.append("Python 3.11+ is required")
    for tool, command in commands.items():
        expected = pins[tool.upper() + "_VERSION"]
        if not shutil.which(tool):
            errors.append(f"{tool} is missing (baseline {expected})")
            continue
        try:
            result = run(command)
            if result.returncode:
                raise ValueError(result.stderr.strip())
            raw = result.stdout
            if tool == "terraform":
                raw = json.loads(raw)["terraform_version"]
            elif tool == "kubectl":
                raw = json.loads(raw)["clientVersion"]["gitVersion"]
            actual = version_tuple(raw)
            if tool == "kubectl" and not skew_ok(raw, pins["KIND_NODE_IMAGE"]):
                errors.append(
                    "Installed kubectl exceeds supported skew for the pinned node image"
                )
            if actual < version_tuple(expected):
                errors.append(
                    f"{tool} {'.'.join(map(str, actual))} is older than baseline {expected}"
                )
            else:
                print(
                    f"PASS: {tool} {'.'.join(map(str, actual))} (baseline {expected})"
                )
        except (ValueError, KeyError, subprocess.TimeoutExpired) as exc:
            errors.append(f"{tool}: {exc}")
    for tool in ["docker", "make", "git"]:
        if not shutil.which(tool):
            errors.append(f"{tool} is missing")
    if shutil.which("docker"):
        try:
            result = run(["docker", "info", "--format", "{{.ServerVersion}}"])
            if result.returncode:
                errors.append("Docker daemon is unavailable")
            else:
                print(f"PASS: Docker daemon {result.stdout.strip()}")
        except subprocess.TimeoutExpired:
            errors.append("Docker daemon did not respond")
    print(f"New-cluster image: {pins['KIND_NODE_IMAGE']}")
    if cluster:
        try:
            config, context = (
                os.environ.get("KUBECONFIG", ""),
                os.environ.get("KUBE_CONTEXT", ""),
            )
            if (
                not config
                or not context
                or not Path(config).is_absolute()
                or not Path(config).is_file()
            ):
                raise ValueError("Set an absolute KUBECONFIG and explicit KUBE_CONTEXT")
            selected = run(
                ["kubectl", "--kubeconfig", config, "config", "current-context"]
            )
            if selected.returncode or selected.stdout.strip() != context:
                raise ValueError("kubeconfig current context differs from KUBE_CONTEXT")
            result = run(
                [
                    "kubectl",
                    "--kubeconfig",
                    config,
                    "--context",
                    context,
                    "--request-timeout=10s",
                    "version",
                    "-o",
                    "json",
                ]
            )
            if result.returncode:
                errors.append("Current Kubernetes context is unreachable")
            else:
                data = json.loads(result.stdout)
                client, server = (
                    data["clientVersion"]["gitVersion"],
                    data["serverVersion"]["gitVersion"],
                )
                print(f"Current context: kubectl {client}, server {server}")
                if not skew_ok(client, server):
                    errors.append(
                        "Current kubectl/server version skew exceeds one minor"
                    )
                if (
                    version_tuple(server)[:2]
                    != version_tuple(pins["KIND_NODE_IMAGE"])[:2]
                ):
                    errors.append(
                        "Existing cluster differs from the reviewed minor; create a separate lab to test the new baseline"
                    )
        except (ValueError, KeyError, subprocess.TimeoutExpired) as exc:
            errors.append(f"Cluster check failed: {exc}")
    for error in errors:
        print(f"FAIL: {error}")
    print("VERDICT: FAIL" if errors else "VERDICT: PASS")
    return int(bool(errors))


def charts(cache: Path | None = None) -> int:
    pins = versions()
    kube = ".".join(map(str, version_tuple(pins["KIND_NODE_IMAGE"])))
    for chart, (key, repo, values, namespace) in CHARTS.items():
        version = pins[key + "_CHART_VERSION"]
        if cache:
            with tarfile.open(cache / (chart + ".tgz")) as archive:
                member = archive.extractfile(chart + "/Chart.yaml")
                if member is None or yaml.safe_load(member)["version"] != version:
                    raise ValueError(
                        f"{chart}: cached archive does not match version {version}"
                    )
        command = ["helm", "template", "argocd" if chart == "argo-cd" else chart]
        command += (
            [str(cache / (chart + ".tgz"))]
            if cache
            else [chart, "--repo", repo, "--version", version]
        )
        command += ["--namespace", namespace, "--kube-version", kube, "-f", values]
        result = run(command, timeout=180)
        if result.returncode:
            print(f"FAIL: {chart} {version}: {result.stderr}")
            return 1
        resources = list(yaml.safe_load_all(result.stdout))
        print(
            f"PASS: {chart} {version}: {len(resources)} rendered resources on Kubernetes {kube}"
        )
        if cache:
            (cache / (chart + "-rendered.yaml")).write_text(result.stdout)
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["check", "doctor", "charts"])
    parser.add_argument(
        "--cluster",
        action="store_true",
        help="Also inspect the current kubeconfig context (read-only)",
    )
    parser.add_argument(
        "--chart-cache", type=Path, help="Use predownloaded chart-name.tgz archives"
    )
    args = parser.parse_args()
    try:
        if args.command == "doctor":
            return doctor(args.cluster)
        if args.command == "charts":
            return charts(args.chart_cache)
        errors = check()
        for error in errors:
            print(f"FAIL: {error}")
        print("VERDICT: FAIL" if errors else "VERDICT: PASS")
        return int(bool(errors))
    except (
        OSError,
        ValueError,
        KeyError,
        yaml.YAMLError,
        subprocess.TimeoutExpired,
    ) as exc:
        print(f"FAIL: {exc}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
