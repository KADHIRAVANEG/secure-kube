# Isolated lab verification

Verified 19 December 2026 using the separate two-node
`securekube-compat-20261218` kind cluster and a dedicated kubeconfig.

- Kubernetes 1.37.0 and Calico 3.33.1: both nodes and CNI components ready.
- Admission: eight insecure patterns rejected; compliant workload accepted.
- Networking: allowed and denied paths verified in both workload namespaces,
  including a receiver and clients on different nodes.
- Runtime: fresh, command-correlated Falco alert observed. Talon termination
  success event matched, and the original probe pod UID was absent.
- Grafana 13.4.0: database healthy, both SecureKube dashboards provisioned,
  Prometheus datasource query succeeded with 22 `up` series.
- Argo CD: successful manual syncs of RBAC, network policies, pod security,
  Gatekeeper templates/constraints, observability and native CEL policies.
  The CEL sync succeeded on retry after an external GitHub TLS handshake timeout.

Fixes found through testing: CNI bootstrap ordering and readiness checks,
missing network isolation in `securekube-workloads`, nginx listening on the
wrong port, obsolete Argo ApplicationSet settings, Git fetch/RPC deadlines,
Grafana's insufficient memory limit, and incomplete Talon event references.
The Talon fallback requires exact target/message lines, a unique command
marker, a fresh success event and original-pod absence; conflicting object
identities remain rejected.

57 regression tests passed. The original kubeconfig fingerprint and original
cluster container identities matched the recorded baseline. The host restarted
between sessions, so unchanged container start times are not claimed.

Cold image pulls required longer waits. Only the new lab nodes were configured
for up to three parallel image pulls. Full tooling-image builds and managed cloud
clusters were outside this run. Raw evidence is retained under
`~/.cache/securekube-labs/compat-20261218/`.
