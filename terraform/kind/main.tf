terraform {
  required_version = ">= 1.5.0"

  required_providers {
    null = {
      source  = "hashicorp/null"
      version = "~> 3.2"
    }
  }
}

# Shared with Make, the tooling image and CI. Only literal KEY=value lines are used.
locals {
  versions = {
    for line in split("\n", file("${path.module}/../../versions.env")) :
    split("=", line)[0] => split("=", line)[1]
    if can(regex("^[A-Z_]+=", line))
  }
}

# ------------------------------------------------------------------
# Cluster provisioning via the real `kind` CLI, driven by a static
# YAML config (kind-config.yaml). We moved away from the tehcyx/kind
# Terraform provider's inline `kind_config` block: it repeatedly failed
# to complete multi-node worker joins when combined with custom
# kubeadm_config_patches (workers never even attempted `kubeadm join`
# after several minutes). Shelling out to `kind` directly is the same
# underlying tool, just without that provider's translation layer.
# ------------------------------------------------------------------
resource "null_resource" "kind_cluster" {
  triggers = {
    cluster_name = var.cluster_name
    config_hash  = filesha256("${path.module}/kind-config.yaml")
    node_image   = local.versions["KIND_NODE_IMAGE"]
  }

  provisioner "local-exec" {
    command = <<-EOT
      set -e
      : "$${KUBECONFIG:?Set a dedicated kubeconfig}"
      case "$KUBECONFIG" in /*) ;; *) echo 'KUBECONFIG must be absolute' >&2; exit 1 ;; esac
      case "$KUBECONFIG" in *:*) echo 'Use a single kubeconfig file' >&2; exit 1 ;; esac
      test "$${KUBE_CONTEXT:-}" = "kind-${var.cluster_name}"
      if [ -s "$KUBECONFIG" ]; then
        test "$(kubectl --kubeconfig "$KUBECONFIG" config current-context)" = "$KUBE_CONTEXT"
      fi
      cd "${path.module}"
      if kind get clusters | grep -qx "${var.cluster_name}"; then
        echo "Cluster '${var.cluster_name}' already exists; verify its node version with make doctor"
      else
        # With kindnet disabled, nodes cannot become Ready until the next
        # resource installs Calico. Wait for node readiness only after CNI.
        kind create cluster --name ${var.cluster_name} --config kind-config.yaml --image ${local.versions["KIND_NODE_IMAGE"]} --wait 0s --kubeconfig "$KUBECONFIG"
      fi
    EOT
  }

  provisioner "local-exec" {
    when    = destroy
    command = <<-EOT
      set -e
      : "$${KUBECONFIG:?Set a dedicated kubeconfig}"
      case "$KUBECONFIG" in /*) ;; *) echo 'KUBECONFIG must be absolute' >&2; exit 1 ;; esac
      case "$KUBECONFIG" in *:*) echo 'Use a single kubeconfig file' >&2; exit 1 ;; esac
      test "$${KUBE_CONTEXT:-}" = "kind-${self.triggers.cluster_name}"
      test "$(kubectl --kubeconfig "$KUBECONFIG" config current-context)" = "$KUBE_CONTEXT"
      kind delete cluster --name ${self.triggers.cluster_name} --kubeconfig "$KUBECONFIG"
    EOT
  }
}

# Install Calico when default CNI is disabled, since kindnet does not
# enforce NetworkPolicy (required for CIS 5.3.2 / zero-trust default-deny)
resource "null_resource" "install_calico" {
  count = var.enable_network_policy_cni ? 1 : 0

  triggers = {
    cluster_id     = null_resource.kind_cluster.id
    calico_version = local.versions["CALICO_VERSION"]
  }

  depends_on = [null_resource.kind_cluster]

  provisioner "local-exec" {
    command = <<-EOT
      set -e
      : "$${KUBECONFIG:?Set a dedicated kubeconfig}"
      case "$KUBECONFIG" in /*) ;; *) echo 'KUBECONFIG must be absolute' >&2; exit 1 ;; esac
      case "$KUBECONFIG" in *:*) echo 'Use a single kubeconfig file' >&2; exit 1 ;; esac
      test "$${KUBE_CONTEXT:-}" = "kind-${var.cluster_name}"
      test "$(kubectl --kubeconfig "$KUBECONFIG" config current-context)" = "$KUBE_CONTEXT"
      kubectl --kubeconfig "$KUBECONFIG" --context kind-${var.cluster_name} apply -f https://raw.githubusercontent.com/projectcalico/calico/v${local.versions["CALICO_VERSION"]}/manifests/calico.yaml
      # Installing CNI binaries can mark nodes Ready before calico/node has
      # finished pulling and started routing traffic. Wait for the actual CNI.
      kubectl --context kind-${var.cluster_name} -n kube-system rollout status daemonset/calico-node --timeout=600s
      kubectl --context kind-${var.cluster_name} -n kube-system rollout status deployment/calico-kube-controllers --timeout=300s
    EOT
  }
}

# Wait for all nodes to report Ready before Terraform hands control
# back to the Makefile — otherwise `make policies` / `make gatekeeper`
# could run against a cluster that still can't schedule pods.
resource "null_resource" "wait_for_nodes_ready" {
  triggers = {
    cluster_id = null_resource.kind_cluster.id
    calico_id  = join("", null_resource.install_calico[*].id)
  }

  depends_on = [null_resource.install_calico, null_resource.kind_cluster]

  provisioner "local-exec" {
    command = <<-EOT
      set -e
      : "$${KUBECONFIG:?Set a dedicated kubeconfig}"
      case "$KUBECONFIG" in /*) ;; *) echo 'KUBECONFIG must be absolute' >&2; exit 1 ;; esac
      case "$KUBECONFIG" in *:*) echo 'Use a single kubeconfig file' >&2; exit 1 ;; esac
      test "$${KUBE_CONTEXT:-}" = "kind-${var.cluster_name}"
      kubectl --kubeconfig "$KUBECONFIG" --context "$KUBE_CONTEXT" wait --for=condition=Ready nodes --all --timeout=180s
    EOT
  }
}
