# Active Threat Defense & Pod Quarantine

SecureKube transforms traditional runtime security from **passive logging** into **active, zero-trust automated enforcement**.

The [Falco Talon](https://github.com/falcosecurity/falco-talon) response engine receives Falco alerts and requests the configured Kubernetes response. The verification below checks observed detection and termination rather than assuming the pipeline succeeded. Applying a quarantine label alone does not demonstrate network isolation.

---

## 🏗️ Architecture

```mermaid
sequenceDiagram
    autonumber
    actor Attacker as Compromised Workload / Attacker
    participant Kernel as Linux Kernel (eBPF)
    participant Falco as Falco DaemonSet
    participant Sidekick as FalcoSidekick
    participant Talon as Falco Talon Controller
    participant K8sAPI as Kubernetes API Server

    Attacker->>Kernel: Spawns interactive shell (execve /bin/sh)
    Kernel-->>Falco: Captures syscall event via modern eBPF probe
    Falco->>Falco: Evaluates rule: "Terminal shell in container"
    Falco->>Sidekick: Emits structured JSON alert (Priority: Notice)
    Sidekick->>Talon: POST http://falco-talon:2803
    Talon->>Talon: Matches rule "Terminal Shell Active Defense"
    Talon->>K8sAPI: DELETE /api/v1/namespaces/{ns}/pods/{pod} (gracePeriodSeconds=0)
    K8sAPI-->>Attacker: SIGKILL sent — Pod immediately evicted
    Talon->>K8sAPI: Emits audit event into Kubernetes Events
```

---

## ⚙️ Configuration & Remediation Rules

Falco Talon is configured via `helm/falco-talon-values.yaml`. Rules combine actions with pattern matching on Falco event tags and rule names:

```yaml
config:
  watchRules: true
  deduplication:
    leaderElection: false
    timeWindowSeconds: 5

  rulesOverride: |
    # Action 1: Terminate the compromised pod immediately
    - action: Terminate Compromised Pod
      actionner: kubernetes:terminate
      parameters:
        grace_period_seconds: 0
        ignore_daemonsets: true
        ignore_statefulsets: false

    # Action 2: Apply zero-trust network quarantine label
    - action: Quarantine Suspicious Pod
      actionner: kubernetes:label
      parameters:
        labels:
          security.securekube.io/quarantine: "true"

    # Rule 1: Rogue terminal shell inside container -> Immediate pod termination
    - rule: Terminal Shell Active Defense
      description: "Terminate any pod where an interactive terminal shell is executed"
      match:
        rules:
          - "Terminal shell in container"
        namespaces:
          not:
            - kube-system
            - falco
            - gatekeeper-system
            - monitoring
            - argocd
            - calico-system
            - external-secrets
      actions:
        - action: Terminate Compromised Pod

    # Rule 2: Credential theft or sensitive file read -> Quarantine & Terminate
    - rule: Sensitive File Access Defense
      description: "Terminate any pod reading sensitive credentials or host files"
      match:
        rules:
          - "Read sensitive file untrusted"
          - "Write below etc"
        namespaces:
          not:
            - kube-system
            - falco
            - gatekeeper-system
            - monitoring
            - argocd
            - calico-system
            - external-secrets
      actions:
        - action: Quarantine Suspicious Pod
        - action: Terminate Compromised Pod
```

---

## 🚀 Installation & Verification

### Install Falco Talon

```bash
make talon
```

Verify that the Talon controller is active:

```bash
kubectl get pods -n falco -l app.kubernetes.io/name=falco-talon
```

### Run Active Defense Verification

SecureKube provides a dedicated automated verification test (`make test-active-defense`):

```bash
make test-active-defense
```

This test:
1. Requires ready Falco/Talon pods and access to Falco logs and Kubernetes events.
2. Deploys a compliant temporary pod and captures its unique name, namespace, and UID.
3. Executes a terminal shell with a unique marker and waits for a fresh Falco event matching that pod and command.
4. Requires a fresh Talon `kubernetes:terminate:success` event and disappearance of the original pod before cleanup. `Running`, `Terminating`, and other remaining pod states fail if they persist through the timeout.
5. Fails on a replacement UID, missing events, API errors, unavailable components, or incomplete cleanup. Cleanup uses the original UID as a deletion precondition.

The [Talon v0.3 notifier](https://github.com/falcosecurity/falco-talon/blob/v0.3.0/notifiers/k8sevents/k8sevents.go) omits `involvedObject.uid`. Such events are correlated using the fresh event time and unique test pod name/namespace, bound to the pod UID captured before the trigger. If an event supplies a UID, it must match. This is observed event/lifecycle correlation, not a cryptographic attribution of the delete request.

Use `make test-active-defense REPORT=/tmp/active-defense.jsonl` to append structured results alongside the console output. Records include the original pod UID and, on success, the Talon event name/UID. A missing target UID is represented as `null` rather than invented. This probe verifies termination; it does not test the sensitive-file rule or network quarantine.
