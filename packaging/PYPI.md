# SecureKube CLI

Kubernetes manifest hardening and evidence-based network, Falco and Talon probes.
Requires Python 3.11+. Cluster probes also require kubectl and an installed security stack.

```sh
pipx install securekube-cli
securekube --version
securekube harden workload.yaml -o hardened.yaml
securekube network --kubeconfig ./lab.kubeconfig --context kind-my-lab
```

Use a dedicated kubeconfig whose current context matches the supplied context.
Probes create temporary pods and policies; active response deliberately tests pod
termination. Run them in an authorized lab. The CLI does not bundle Kubernetes,
Terraform, Docker, Helm or the full deployment repository.
