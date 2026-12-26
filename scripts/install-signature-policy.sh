#!/usr/bin/env bash
# Explicitly scoped, opt-in installation. Never changes the caller's context.
set -euo pipefail
SECUREKUBE_SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
export PATH="$SECUREKUBE_SCRIPT_DIR/scoped-bin:$PATH"
kubectl config current-context >/dev/null || exit 1
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
# shellcheck disable=SC1091
source "$ROOT/versions.env"
: "${KUBECONFIG:?Set a dedicated kubeconfig}"
: "${KUBE_CONTEXT:?Set the intended context}"
helm upgrade --install policy-controller policy-controller \
  --repo https://sigstore.github.io/helm-charts --version "$POLICY_CONTROLLER_CHART_VERSION" \
  --kubeconfig "$KUBECONFIG" --kube-context "$KUBE_CONTEXT" \
  --namespace cosign-system --create-namespace --wait --timeout 600s \
  -f "$ROOT/helm/policy-controller-values.yaml"
kubectl --kubeconfig "$KUBECONFIG" --context "$KUBE_CONTEXT" apply -f "$ROOT/sigstore/release-images.yaml"
printf '%s\n' 'Installed. Explicitly opt in selected namespaces with policy.sigstore.dev/include=true.'
