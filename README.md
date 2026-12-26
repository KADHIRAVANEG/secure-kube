<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/assets/banner-dark.png">
    <source media="(prefers-color-scheme: light)" srcset="docs/assets/banner-light.png">
    <img alt="secure-kube" src="docs/assets/banner-dark.png" width="600">
  </picture>
</p>

<p align="center">
  <a href="https://github.com/KADHIRAVANEG/secure-kube/actions/workflows/ci.yaml"><img src="https://img.shields.io/github/actions/workflow/status/KADHIRAVANEG/secure-kube/ci.yaml?branch=main&label=CI&style=for-the-badge&logo=github" alt="CI"></a>
  <a href="https://github.com/KADHIRAVANEG/secure-kube/releases"><img src="https://img.shields.io/github/v/release/KADHIRAVANEG/secure-kube?style=for-the-badge&color=blue&logo=github" alt="Release"></a>
  <a href="https://hub.docker.com/r/joker53/secure-kube"><img src="https://img.shields.io/docker/pulls/joker53/secure-kube?style=for-the-badge&color=blue&logo=docker" alt="Docker Pulls"></a>
  <a href="https://github.com/KADHIRAVANEG/secure-kube/blob/main/LICENSE"><img src="https://img.shields.io/github/license/KADHIRAVANEG/secure-kube?style=for-the-badge&color=blue" alt="License"></a>
  <br>
  <a href="https://kadhiravaneg.github.io/secure-kube/"><img src="https://img.shields.io/badge/Kubernetes-1.37%20lab-blue?style=for-the-badge&logo=kubernetes" alt="Kubernetes lab baseline"></a>
  <a href="https://kadhiravaneg.github.io/secure-kube/active-defense/"><img src="https://img.shields.io/badge/Defense-Falco%20Talon-blueviolet?style=for-the-badge" alt="Active Defense"></a>
  <a href="https://kadhiravaneg.github.io/secure-kube/supply-chain/"><img src="https://img.shields.io/badge/SBOM-SPDX-blue?style=for-the-badge&logo=sigstore" alt="SPDX SBOM"></a>
  <a href="https://kadhiravaneg.github.io/secure-kube/"><img src="https://img.shields.io/badge/Docs-GitHub%20Pages-blue?style=for-the-badge&logo=materialformkdocs" alt="Documentation"></a>
</p>

<p align="center">
  <strong>A CIS-aligned, zero-trust Kubernetes cluster provisioned via IaC — no manual security configuration required, 100% local, zero cloud cost.</strong><br>
  📖 <strong><a href="https://kadhiravaneg.github.io/secure-kube/">Read the Interactive Documentation Portal →</a></strong>
</p>

<p align="center">
  <img src="docs/assets/demo.gif" alt="SecureKube Live Terminal & Active Defense Showcase" width="100%">
</p>

## Container image

>No local tool installation required — pull the image and run:

```bash
docker run --rm -it \
  -v /var/run/docker.sock:/var/run/docker.sock \
  -v "$(pwd):$(pwd)" \
  -w "$(pwd)" \
  -e KUBECONFIG="$(pwd)/demo.kubeconfig" \
  -e KUBE_CONTEXT=kind-securekube \
  ghcr.io/kadhiravaneg/secure-kube:latest \
  make deploy
```

Or from Docker Hub:

```bash
docker pull joker53/secure-kube:latest
```

The image bundles `terraform`, `kubectl`, `helm`, `kind`, and the `argocd` CLI at pinned versions. The Docker socket mount is required because `kind` creates cluster nodes as containers on your host Docker daemon.

## Problem statement

Default Kubernetes installations ship with zero network isolation, no pod security standards, and permissive RBAC. Teams adopt K8s fast and configure security slowly — or never. SecureKube eliminates that gap entirely at provisioning time: `make deploy` and the cluster is already hardened.

## Objectives

- CIS Kubernetes Benchmark controls enforced out of the box (see **Known limitations** for what's realistic on `kind`)
- Zero-trust networking via **default-deny NetworkPolicy** across all namespaces
- **Least-privilege RBAC** — no wildcard permissions, no cluster-admin for workloads
- **Pod security standards** — no root containers, no privileged pods, read-only root filesystem, dropped capabilities, no privileged ports
- **Audit logging** and runtime policy enforcement via OPA Gatekeeper (9 constraints) + Falco
- **One-command deployment** — `make deploy`, entirely on `kind` (local), no cloud account, no API keys, no billing

## Visual Showcase & Live Verification

The entire SecureKube stack is fully functional on local Kind clusters, enforced by admission controllers, monitored via eBPF runtime probes, and synced declaratively via GitOps:

### 1. GitOps Continuous Reconciliation (Argo CD)
Every layer — from Calico CNI and Gatekeeper constraints to NetworkPolicies, RBAC, and workload deployments — is monitored for drift and managed declaratively via Argo CD.

![Argo CD GitOps Dashboard](docs/screenshots/argocd-dashboard.png)

---

### 2. Unified Security & Observability Dashboard (Grafana)
Real-time correlation of Gatekeeper policy violations, Falco runtime threat events, cluster resource consumption, and network flow metrics in a single pane of glass.

![Grafana Unified Security Dashboard](docs/screenshots/grafana-dashboard.png)

---

### 3. Runtime Threat Detection & Audit Telemetry (Falco Sidekick)
Falco continuously inspects kernel syscalls via modern eBPF. Anomalies, shell spawns inside containers, and sensitive directory access are streamed to Falco Sidekick UI and Redis.

![Falco Sidekick UI](docs/screenshots/falco-sidekick-ui.png)

---

### 4. Admission Control & Policy Enforcement (`make test`)
Automated test suite validates both negative test cases (8/8 non-compliant pods blocked by OPA Gatekeeper and Pod Security Standards) and positive test cases (hardened microservice admitted cleanly).

![Policy Enforcement Tests](docs/screenshots/terminal-policy-tests.png)

---

### 5. Multi-Node Cluster Health & Component Status (`make status`)
Single-command overview of the 3-node Kind cluster, Calico networking, Gatekeeper constraint enforcement audit counts, and active services across all security namespaces.

![Cluster and Component Status](docs/screenshots/terminal-cluster-status.png)

## Architecture

```
1. Provision cluster        kind CLI, driven by Terraform (static kind-config.yaml)
        |
        v
2. Network isolation        Calico CNI + default-deny NetworkPolicy
        |
        v
3. RBAC hardening            Least privilege, no wildcards
        |
        v
4. Policy enforcement        OPA Gatekeeper (9 constraints) + Pod Security Standards
        |
        v
5. Runtime monitoring        Falco (modern eBPF driver) + audit logging
        |
        v
6. Observability & GitOps    kube-prometheus-stack + Grafana + Argo CD
        |
        v
7. CIS validation             kube-bench score reported
        |
        v
   Cluster ready -- secure by default
```

## Tech stack

| Layer | Tool |
|---|---|
| Cluster provisioning | `kind` CLI, invoked from Terraform via `local-exec` |
| Package management | Helm (Gatekeeper, Falco) |
| Namespace policy | Kustomize |
| Local demo target | kind |
| CI validation | GitHub Actions |
| CIS scoring | kube-bench |

## GitOps with Argo CD

Every policy layer (NetworkPolicy, RBAC, Pod Security Standards, Gatekeeper constraints) is registered as an Argo CD `Application` pointing at this repo. Argo CD continuously watches for drift between git and the live cluster, and shows it in a UI — but **won't apply changes automatically** (manual sync mode). You approve each sync explicitly.

```
gitops/
└── apps/
    ├── 00-project.yaml                  Argo CD AppProject for cluster policies & workloads
    ├── 00-project-infra.yaml            Argo CD AppProject for Helm infrastructure controllers
    ├── calico-system-app.yaml           Calico CNI infrastructure application
    ├── gatekeeper-system-app.yaml       Gatekeeper controller Helm chart
    ├── gatekeeper-templates-app.yaml    OPA ConstraintTemplates
    ├── gatekeeper-constraints-app.yaml  OPA Constraints (cluster-wide enforcement)
    ├── falco-system-app.yaml            Falco & Sidekick UI Helm chart
    ├── monitoring-helm-app.yaml         kube-prometheus-stack Helm release (Prometheus, Grafana, Alertmanager)
    ├── observability-app.yaml           Observability Kustomize app (dashboards, rules, ServiceMonitor)
    ├── network-policies-app.yaml        Kustomize default-deny & DNS-allow network policies
    ├── pod-security-app.yaml            PSA namespace admission profiles
    ├── rbac-app.yaml                    Workload runtime least-privilege RBAC
    └── secure-app.yaml                  Hardened reference application
```

Argo CD is installed as part of `make deploy`. Once up:

```bash
make dashboard-argocd    # open UI at localhost:8080 (prints admin password)
make sync-all            # trigger sync across all policy and infrastructure layers
make sync-policies       # trigger sync for network policies only
make sync-rbac           # RBAC only
make sync-gatekeeper     # Gatekeeper templates + constraints
make sync-helm-apps      # Core Helm apps (Gatekeeper, Falco, Argo CD, Monitoring)
make sync-observability  # Observability dashboards, rules, and ServiceMonitors
make status              # shows Argo CD app health alongside everything else
```

**What GitOps gives you here:**
- Any manual `kubectl apply` someone does outside git gets flagged as drift in the UI
- Policy changes go through git → PR review → merge → manual sync approval, not ad-hoc shell commands
- Full audit trail of what changed, when, and why (git history)

Prerequisites: `terraform`, `kubectl`, `helm`, `kind`, `docker` (with your user in the `docker` group — see Troubleshooting if you hit permission errors).

```bash
git clone <this-repo>
cd securekube
export KUBECONFIG="$(pwd)/demo.kubeconfig"
export KUBE_CONTEXT=kind-securekube
make deploy
```

This runs, in order: `cluster` -> `policies` -> `gatekeeper` -> `falco` -> `test`.

Edit `config.env` to change the cluster name or toggle Calico/Falco before deploying.

### Useful commands

```bash
make status               # health of every component + active constraints + recent violations
make lint                 # static analysis: shellcheck, terraform fmt, YAML validation
make test-offline         # offline Gatekeeper policy tests via gator CLI
make test                 # live policy tests (negative tests rejected + positive test allowed)
make attack               # simulate 8 real-world cyber attacks and verify defense resilience
make harden FILE=...      # auto-harden non-compliant manifests with required securityContexts & resources
make generate-network-policy # auto-discover pod ports and generate minimal egress/ingress NetworkPolicy
make vap                  # deploy Kubernetes native in-tree CEL ValidatingAdmissionPolicies
make secrets-init         # generate Age encryption keypair and configure .sops.yaml
make secrets-apply        # decrypt on-the-fly and apply encrypted secrets into Kubernetes
make secrets-eso          # deploy External Secrets Operator & sync secrets from remote vaults
make cloud-eks            # provision hardened AWS EKS cluster with CIS logging & IRSA via Terraform
make cloud-gke            # provision hardened GCP GKE cluster with Cilium eBPF & Workload Identity via Terraform
make bench                # CIS Benchmark score via kube-bench
make dashboard            # port-forward Falco Sidekick UI to localhost:2802
make dashboard-argocd     # port-forward Argo CD UI to localhost:8080 (prints admin password)
make dashboard-grafana    # port-forward Grafana to localhost:3000 (prints admin password)
make dashboard-prometheus # port-forward Prometheus to localhost:9090
make sync-all             # trigger Argo CD sync across all registered applications
make logs                 # tail live Falco alerts
make clean-logs           # remove stale kube-bench/test job leftovers
make destroy              # tear down everything
```

### Try the example workloads yourself

`make attack` verifies network isolation using a temporary HTTP receiver and two
clients in `default`. An explicitly allowed client must receive the receiver's
unique response before and after three denied-client attempts. Unexpected success,
connection refusal, application errors, failed commands, and unhealthy workloads
fail the check. Repeated timeouts with healthy positive controls are evidence
consistent with policy isolation; the test does not collect packet-drop telemetry.

The runtime check starts a temporary pod, executes a terminal shell with a unique
marker, and waits for a fresh JSON Falco `Terminal shell in container` event matching
the pod, namespace, and command. A running Falco pod alone cannot pass. This checks
detection, not Talon remediation. Falco must be ready on the probe's node, emit JSON
events to its container logs, and include Kubernetes metadata and `proc.cmdline`.
See Falco's [default rule](https://falco.org/docs/reference/rules/default-rules/)
and [JSON output fields](https://falco.org/docs/concepts/outputs/channels/).

Both checks clean up their own temporary resources. They require permission to
create pods and network policies, exec into probe pods, and read Falco logs. The
network check requires an existing namespace-wide default-deny egress policy.
The probe runner requires Python 3.11 or newer on the host. Probe pods use
`docker.io/library/python:3.13-alpine`, which must be pullable by
the cluster and allowed by its admission policies. Run `make test-probes` for the
regression tests without a cluster; these also run as part of `make test-offline`.

`make test-active-defense` additionally requires a ready Talon responder, a fresh
successful `kubernetes:terminate` event for the test pod, and disappearance of the
original pod UID before cleanup. A surviving or replaced pod, missing evidence,
API error, or unavailable component produces `FAIL` and a nonzero exit code.
Talon v0.3 events omit the target UID: the test correlates their unique pod name
and namespace with the UID captured before the trigger, and rejects replacement
pods or conflicting event UIDs. It does not claim to verify network quarantine.

Each admission, network, runtime, and active-defense check prints a JSON result
alongside its console output. To append the records to a JSONL file:

```bash
make attack REPORT=/tmp/securekube-attack.jsonl
make test-active-defense REPORT=/tmp/securekube-active-defense.jsonl
```

Records include `schema_version`, `timestamp`, `run_id`, `check`, `status`,
`message`, `namespace`, and `evidence`. Reports append across runs; use `run_id`
to distinguish them. An unwritable report causes failure. Admission probes use
server-side dry runs. The active-defense probe also needs permission to read
Kubernetes events; its cleanup uses a UID precondition to protect replacement pods.

```bash
kubectl apply -f examples/secure-app.yaml              # should succeed
kubectl apply -f examples/insecure-apps.yaml           # every pod here should be rejected
make secrets-apply                                     # decrypts and applies database credentials
kubectl apply -f examples/secure-app-with-secret.yaml  # runs compliant pod mounting decrypted secret
```

## Repository layout

```
securekube/
├── Makefile                         one-command deploy entrypoint
├── config.env                       cluster name, feature toggles
├── terraform/kind/
│   ├── main.tf                      shells out to the real `kind` CLI (see docs/architecture.md for why)
│   ├── variables.tf
│   ├── outputs.tf
│   ├── kind-config.yaml             static kind cluster config: audit logging, hardened API server flags
│   └── audit-policy.yaml            CIS 3.2.x audit policy
├── terraform/eks/                   hardened AWS EKS cluster module (KMS, CIS logging, IMDSv2, IRSA)
├── terraform/gke/                   hardened GCP GKE cluster module (Datapath V2 eBPF, Workload Identity)
├── kustomize/base/
│   ├── network-policies/            default-deny + DNS-allow NetworkPolicy & egress-templates
│   │   ├── egress-templates/        per-workload egress templates (database, external API)
│   │   └── kustomization.yaml
│   ├── rbac/                        least-privilege Role/RoleBinding, no-wildcard rules
│   ├── pod-security/                PSA "restricted" labels per namespace
│   └── vap/                         Kubernetes 1.30+ native in-tree CEL ValidatingAdmissionPolicies
├── gatekeeper/
│   ├── constraint-templates/        Rego: no-root, no-privileged, readonly-rootfs,
│   │                                 no-hostpath, no-host-namespaces, require-resources,
│   │                                 allowed-repos, capabilities-and-ports
│   └── constraints/                 activation of each template cluster-wide
├── .sops.yaml                       SOPS encryption configuration & Age recipient rules
├── gitops/
│   ├── apps/                        Argo CD AppProjects and 13 declarative application manifests
│   └── secrets/
│       ├── eso/                     External Secrets Operator (ClusterSecretStore, ExternalSecret)
│       └── *.enc.yaml               SOPS+Age encrypted Kubernetes Secrets (safe for Git)
├── helm/
│   ├── gatekeeper-values.yaml       fail-open webhook (see docs/architecture.md), 3 replicas
│   ├── falco-values.yaml            modern_ebpf driver, JSON output, sidekick UI, Talon webhook
│   ├── falco-talon-values.yaml      automated threat response & zero-trust pod quarantine
│   ├── external-secrets-values.yaml hardened non-root External Secrets Operator chart values
│   └── kube-prometheus-stack-values.yaml tuned monitoring stack values (local Kind storage)
├── observability/
│   ├── dashboards/                  Grafana JSON dashboards (unified security & cluster overview)
│   ├── alerts/                      PrometheusRules for Falco alerts
│   ├── falco-servicemonitor.yaml    ServiceMonitor scraping Falco metrics
│   └── kustomization.yaml           Kustomize manifest bundling observability resources
├── examples/
│   ├── secure-app.yaml              passes every policy layer -- proves the "happy path" works
│   ├── secure-app-with-secret.yaml  hardened reference workload mounting decrypted SOPS secret
│   ├── secure-app-with-vault-secret.yaml workload mounting secret synchronized via External Secrets Operator
│   ├── insecure-apps.yaml           8 pods, each violating exactly one constraint
│   └── three-tier-app.yaml          reference multi-tier workload with isolated network policies
├── scripts/
│   ├── harden-manifest.py           automated CLI tool injecting required security contexts & resources
│   ├── generate-network-policy.sh   automated pod connection discovery & least-privilege policy generator
│   ├── test-policies.sh             live cluster negative + positive policy tests
│   ├── test-offline.sh              offline Gatekeeper policy validation via gator CLI
│   ├── simulate-attacks.sh          automated 8-vector offensive assault and defense verification
│   ├── test-active-defense.sh       Falco + Talon active threat response & pod quarantine verification
│   ├── verify-sbom.sh               cryptographic container signature & SLSA 3 SPDX SBOM verifier
│   ├── secrets-tool.sh              SOPS + Age encryption, decryption, and key management
│   ├── install-argocd.sh            automated Argo CD bootstrap and app registration
│   └── sign-images.sh               Cosign keyless/key-pair image signing utility
├── docs/
│   ├── index.md                     interactive documentation portal home
│   ├── architecture.md              the real reasoning behind every non-obvious decision
│   ├── operations-guide.md          day-2 runbook, dashboard access, workload guide
│   ├── active-defense.md            eBPF Falco Talon automated response & pod quarantine guide
│   ├── networking.md                zero-trust microsegmentation & Calico policies
│   ├── secrets.md                   dual secret management: SOPS+Age and External Secrets Operator
│   ├── supply-chain.md              Sigstore signature enforcement, Cosign & SPDX SBOMs
│   ├── cloud/                       AWS EKS and GCP GKE CIS-hardened deployment runbooks
│   └── screenshots/                 live UI & terminal verification captures
├── mkdocs.yml                       Material for MkDocs portal configuration
└── .github/workflows/
    ├── ci.yaml                      automated CI testing + 8-vector offensive assault gate
    ├── release.yaml                 multi-arch build, Cosign signing, and SLSA 3 SBOM attestation
    └── docs.yaml                    automated MkDocs documentation deployment to GitHub Pages
```

## Known limitations (read this before treating it as "done")

- **`make bench` will not show a clean pass.** `kind` runs Kubernetes components as containers on your machine, not as a real multi-node control plane — controls around etcd file permissions, kubelet config file ownership, and certain node-level TLS settings can't be satisfied the way they would be on bare metal or a managed node group.
- **`anonymous-auth` is intentionally left enabled** on the API server, despite CIS 1.2.1 recommending it be disabled. Disabling it breaks `kubeadm join`'s bootstrap token discovery outright (a real, reproducible failure we hit and fixed — see `docs/architecture.md`). RBAC + NodeRestriction constrain what an unauthenticated request can actually do instead.
- **Gatekeeper's webhook is fail-open (`Ignore`), not fail-closed (`Fail`).** Fail-closed causes an unrecoverable deadlock with Calico's cluster-scoped IPAM CRDs on this stack (also a real failure we hit — full explanation in `docs/architecture.md`). This means there's a brief enforcement gap any time the webhook pod restarts.
- **The allowed-repos list ships permissive** (`docker.io/library/`, `ghcr.io/`, `gcr.io/`, `registry.k8s.io/`) so the bundled examples work out of the box. Tighten `gatekeeper/constraints/allowed-repos-constraint.yaml` to your actual registry before treating this as a real supply-chain control.

## Troubleshooting

| Symptom | Likely cause | Fix |
|---|---|---|
| `permission denied ... docker.sock` | Your user isn't in the `docker` group, or the group change hasn't taken effect yet | `sudo usermod -aG docker $USER`, then fully log out and back in (not just `newgrp`) |
| `make cluster` / `kind create cluster` hangs or is slow | Normal on first run — pulling `kindest/node` image (~1GB+) | Let it run; check `docker images \| grep kindest` to confirm the pull is progressing |
| Worker nodes never join, `kubeadm join` retries forever | `anonymous-auth: false` breaks kubeadm's bootstrap token discovery | Already fixed in this repo's `kind-config.yaml` — don't re-add that flag |
| Gatekeeper pods stuck `ContainerCreating` forever, referencing its own webhook in events | Fail-closed webhook deadlocked against Calico's cluster-scoped IPAM CRDs | Already fixed via `validatingWebhookFailurePolicy: Ignore` in `helm/gatekeeper-values.yaml` |
| `helm install falco` fails with `driver.kind=ebpf ... no longer supported` | Falco chart renamed the value | Already fixed — `helm/falco-values.yaml` uses `modern_ebpf` |
| `kubectl apply` fails with `invalid object to validate` right after installing a new CRD | Stale local kubectl schema cache | `rm -rf ~/.kube/cache` and retry |
| `make test` — secure-app gets rejected on `seccompProfile` | Pod Security Standards' `restricted` profile requires `securityContext.seccompProfile.type: RuntimeDefault` | Already set in `examples/secure-app.yaml` |
| PVCs stuck in `Pending` state | Kind's local volume provisioner helper pod blocked by Gatekeeper | Already fixed — `local-path-storage` is excluded in `gatekeeper/constraints/*.yaml` |
| `make bench` hangs, `kubectl wait` times out on `job/kube-bench` | `kube-bench` needs `hostPID`/`hostPath`, which our own restricted PSA on `default` blocks | Already fixed — `make bench` now runs it in `kube-system`, which is intentionally unlabeled for system tooling |
| Port 2802 already in use (`make dashboard`) | Another process is bound to it | `kubectl port-forward -n falco svc/falco-falcosidekick-ui <free-port>:2802` manually |
| `make destroy` leaves resources behind | Terraform state drift after manual `kubectl`/`kind` changes | `kind delete cluster --name securekube` as a manual fallback |

## Documentation Index

- **[Interactive Documentation Portal](https://kadhiravaneg.github.io/secure-kube/)** — Full documentation website powered by Material for MkDocs.
- **[Architecture Deep-Dive](docs/architecture.md)** — Rationale behind security controls, trade-offs (`anonymous-auth`, fail-open webhook), and lessons learned.
- **[Operations & Day-2 Guide](docs/operations-guide.md)** — Practical runbook for cluster access, dashboard credentials, compliant workload authoring, and troubleshooting.
- **[Active Threat Defense & Pod Quarantine](docs/active-defense.md)** — Falco modern eBPF and Falco Talon automated runtime remediation.
- **[Network Policies Guide](docs/networking.md)** — Zero-trust template index and multi-tier application reference.
- **[Secret Management Guide](docs/secrets.md)** — Dual secret management: SOPS + Age GitOps and External Secrets Operator (Vault, AWS, GCP).
- **[Supply-Chain & SLSA 3 Guide](docs/supply-chain.md)** — Keyless Cosign OIDC signing, Syft SPDX SBOMs, and attestation verification.
- **[AWS EKS Terraform Guide](docs/cloud/eks.md)** — Production AWS EKS module with KMS encryption, CIS logging, and IRSA.
- **[GCP GKE Terraform Guide](docs/cloud/gke.md)** — Production GCP GKE module with Datapath V2, Shielded Nodes, and Workload Identity.
- **[Contributing Guide](CONTRIBUTING.md)** — Contribution workflow, commit conventions, Gatekeeper constraint checklist, and test requirements.
- **[Security Policy](SECURITY.md)** — Vulnerability reporting protocol and documented trade-offs.
- **[Changelog](CHANGELOG.md)** — Keep a Changelog tracking releases, features, and fixes.

## References

- CIS Kubernetes Benchmark v1.8 -- https://www.cisecurity.org/benchmark/kubernetes
- NSA/CISA Kubernetes Hardening Guide (2022) -- https://media.defense.gov
- NIST SP 800-190, Application Container Security Guide
- Kubernetes Pod Security Standards -- https://kubernetes.io/docs/concepts/security/pod-security-standards

## Roadmap

- [x] GitOps layer — Argo CD managing all policy layers (NetworkPolicy, RBAC, PSA, Gatekeeper constraints)
- [x] GitOps for Helm releases (Gatekeeper, Falco, Argo CD itself as Argo CD Applications)
- [x] Image signing/verification via Cosign + Gatekeeper
- [x] Per-workload egress NetworkPolicy allow-lists
- [x] Secrets management via SOPS + Age encryption (GitOps zero-trust secrets)
- [x] Automated Offensive Security Assault & Defense Verification (`make attack` 8 vectors)
- [x] Automated Workload Manifest Hardener (`make harden FILE=...`)
- [x] NetworkPolicy Auto-Discovery & Generation (`make generate-network-policy POD=...`)
- [x] Kubernetes 1.30+ In-Tree CEL ValidatingAdmissionPolicies (`make vap`)
- [x] Secrets management via External Secrets Operator (Vault, AWS Secrets Manager, GCP Secret Manager)
- [x] Hardened AWS EKS Terraform module (KMS envelope encryption, CIS logging, IMDSv2, IRSA)
- [x] Hardened GCP GKE Terraform module (Datapath V2 eBPF, Shielded Nodes, Workload Identity)
- [x] Automated Offensive Assault in CI (`make attack` as a required gate in `.github/workflows/ci.yaml`)
- [x] Active Threat Termination & Pod Quarantine via Falco Talon (`make talon`, `make test-active-defense`)
- [x] Signed SPDX SBOM attestation via Syft + Cosign (`make verify-sbom`)
- [x] Interactive Documentation Portal via Material for MkDocs deployed to GitHub Pages (`kadhiravaneg.github.io/secure-kube`)

## Compatibility baseline

The reviewed local-lab versions live in [`versions.env`](versions.env). Install the
checksum-verified Linux tools with `./scripts/install-tools.sh`, put
`$HOME/.local/bin` first in `PATH`, then run:

```sh
python3 -m pip install -r requirements-tools.txt  # use a virtual environment
make doctor
make check-compatibility
make render-charts
```

See [compatibility and upgrade notes](docs/compatibility.md) before applying these
changes to an existing cluster. Terraform replacement can delete that cluster.

## Package distributions

The `1.7.0rc1` candidate prepares an installable `securekube-cli` distribution,
standalone Terraform module archives, and the tooling container. Registry uploads
and account registration are separate from local builds.

```sh
python -m pip install build
python -m build
pipx install dist/securekube_cli-1.7.0rc1-py3-none-any.whl
securekube --version
```

See [publishing and registry setup](docs/publishing.md) for PyPI trusted publishing,
GitHub Releases, GHCR, Docker Hub, Terraform Registry and Artifact Hub instructions.

### Optional signature admission

`make signature-policy` installs Sigstore Policy Controller using an explicitly
provided `KUBECONFIG` and `KUBE_CONTEXT`. Enable enforcement deliberately on selected
workload namespaces. See [the signature policy guide](docs/supply-chain.md).
Pod annotations do not establish that an image is signed.

## Select a cluster explicitly

Before deployment, tests or cleanup, set an absolute `KUBECONFIG` and the matching
`KUBE_CONTEXT`. For example, a separate `my-lab` uses
`KUBE_CONTEXT=kind-my-lab` and `make cluster CLUSTER_NAME=my-lab`. Keep separate
Terraform state for each lab. See [explicit targeting](docs/operations-guide.md#explicit-cluster-targeting).
Offline packaging, rendering, linting and hardening need no cluster.
