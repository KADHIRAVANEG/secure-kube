# Compatibility and upgrades

Reviewed on **18 December 2026** for the local kind college lab. These pins are a
reproducible starting point; rendering manifests does not prove a running cluster
is healthy. Cloud modules need separate provider and managed-service testing.

| Component | Reviewed pin |
| --- | --- |
| kind / node image | 0.33.0 / Kubernetes 1.37.0, SHA-256 pinned |
| kubectl | 1.37.4 |
| Calico | 3.33.1 |
| Terraform / Helm | 1.17.3 / 4.3.3 |
| Argo CD CLI / chart | 3.6.7 / 10.20.12 (server 3.6.6) |
| Gatekeeper / gator | 3.24.0 |
| Falco chart | 9.2.2 (Falco 0.45.2) |
| Falco Talon chart | 0.5.1 (Talon 0.3.0) |
| kube-prometheus-stack chart | 96.7.0 |
| External Secrets chart | 2.15.0 |

All source pins live in `versions.env`. Make, Terraform's kind module, the tooling
image and CI consume this file. GitOps chart revisions are checked against it.

## Why Kubernetes 1.37?

[Kubernetes 1.38](https://kubernetes.io/releases/) was released on 16 December.
[Calico's tested matrix](https://docs.tigera.io/calico/latest/getting-started/kubernetes/requirements)
currently includes 1.35–1.37. The
[kind 0.33.0 release](https://github.com/kubernetes-sigs/kind/releases/tag/v0.33.0)
publishes a digest for 1.37.0. That official artifact is pinned here; **it is older
than the current 1.37.4 patch**. This is not a claim that every component is at its
latest security patch or that the lab is production ready. Review Kubernetes
advisories before exposing it to untrusted workloads. A newer node image needs
its own published digest and a runtime test before changing the pin.

kubectl 1.37.4 stays within the supported
[one-minor version skew](https://kubernetes.io/releases/version-skew-policy/).
The kubeadm patches use the v1beta4 API and its list-based extra arguments.

## Check your machine

Use Linux amd64 or arm64, Python 3.11+, Docker, Git and Make. The installer verifies
upstream SHA-256 checksums before installing binaries; these checks detect damaged
or mismatched downloads and rely on the upstream HTTPS endpoints.

```sh
./scripts/install-tools.sh "$HOME/.local/bin"
export PATH="$HOME/.local/bin:$PATH"
python3 -m venv .venv
. .venv/bin/activate
python3 -m pip install -r requirements-tools.txt
make doctor
make check-compatibility
make render-charts
```

`make doctor` is read-only. It checks tools, Docker and configuration without
contacting a Kubernetes cluster. To also inspect the currently selected context:

```sh
python3 scripts/compatibility.py doctor --cluster
```

A failure means something needs attention, not that doctor repaired it. Helm
rendering checks all six pinned charts using the actual project values. It needs
network access unless chart archives are supplied with `--chart-cache`.

## Existing labs

Do **not** run `terraform apply` blindly after updating this repository. Changes
to the node image or kind configuration replace the Terraform cluster resource;
its destroy provisioner deletes that cluster and its local data.

Back up manifests and any data you need. Prefer a separate checkout, separate
Terraform state directory and a distinct `CLUSTER_NAME` for testing. Select its
kubeconfig context explicitly before applying policies or installing charts.
Do not reuse the original Terraform state for that second cluster.

Inspect `terraform plan` before any upgrade. Keep the old cluster until admission,
network-policy enforcement, Falco events and Talon response pass on the new one.
Falco requires supported host kernel/BPF features; a successful chart render alone
cannot check those. The full stack runs three nodes and is not a small-memory lab.

## Maintenance

For each update, change `versions.env` and matching GitOps revisions, read upstream
breaking changes, then run lint, offline policy tests and all chart renders.
Duplicate YAML settings and unapproved GitOps source/destination changes now fail
validation. Re-run live policy and runtime probes on an isolated cluster before
recommending the new baseline for a demo.

## Verification of this refresh

Local checks passed with the reviewed Linux amd64 CLIs: 52 Python regression
tests, all eight offline Gatekeeper deny scenarios and the allowed workload,
Terraform initialization/validation/formatting, shell lint, six Helm chart renders,
version/GitOps checks, doctor and a strict documentation build.

A fresh cluster deployment, kernel-dependent Falco/Talon behavior, the complete
Docker image build and managed cloud deployments were not exercised in this
refresh. Keep those as the final integration checks before using a new baseline
for a demonstration. No existing cluster was upgraded or deleted.
