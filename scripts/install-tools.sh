#!/usr/bin/env bash
# Install pinned Linux CLIs after verifying upstream SHA-256 checksums.
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
# Repository-owned configuration, shared with Make and CI.
# shellcheck disable=SC1091
source "${ROOT}/versions.env"
DEST="${1:-${HOME}/.local/bin}"
ARCH="${TARGETARCH:-$(uname -m)}"
case "${ARCH}" in
  x86_64|amd64) ARCH=amd64 ;;
  aarch64|arm64) ARCH=arm64 ;;
  *) echo "Unsupported architecture: ${ARCH}" >&2; exit 1 ;;
esac
[ "$(uname -s)" = Linux ] || { echo 'This installer supports Linux; use upstream packages on macOS.' >&2; exit 1; }
WORK="$(mktemp -d)"
trap 'rm -rf "${WORK}"' EXIT
mkdir -p "${DEST}"
cd "${WORK}"
fetch() { curl --fail --location --silent --show-error --retry 3 --connect-timeout 15 --max-time 1800 "$1" -o "$2"; }
verify_list() {
  local filename="$1" list="$2" digest
  digest=$(awk -v name="${filename}" '{file=$2; sub(/^\*/, "", file); sub(/^\.\//, "", file); if (file == name) print $1}' "${list}")
  [[ "${digest}" =~ ^[a-fA-F0-9]{64}$ ]] || { echo "Missing/invalid checksum for ${filename}" >&2; exit 1; }
  printf '%s  %s\n' "${digest}" "${filename}" | sha256sum -c -
}

FILE="terraform_${TERRAFORM_VERSION}_linux_${ARCH}.zip"
URL="https://releases.hashicorp.com/terraform/${TERRAFORM_VERSION}"
fetch "${URL}/${FILE}" "${FILE}"
fetch "${URL}/terraform_${TERRAFORM_VERSION}_SHA256SUMS" terraform-checksums
verify_list "${FILE}" terraform-checksums
unzip -q "${FILE}" terraform
install -m 0755 terraform "${DEST}/terraform"

fetch "https://dl.k8s.io/release/v${KUBECTL_VERSION}/bin/linux/${ARCH}/kubectl" kubectl
fetch "https://dl.k8s.io/release/v${KUBECTL_VERSION}/bin/linux/${ARCH}/kubectl.sha256" kubectl.sha256
printf '%s  kubectl\n' "$(cat kubectl.sha256)" | sha256sum -c -
install -m 0755 kubectl "${DEST}/kubectl"

FILE="helm-v${HELM_VERSION}-linux-${ARCH}.tar.gz"
fetch "https://get.helm.sh/${FILE}" "${FILE}"
fetch "https://get.helm.sh/${FILE}.sha256sum" helm-checksums
verify_list "${FILE}" helm-checksums
tar -xzf "${FILE}" "linux-${ARCH}/helm"
install -m 0755 "linux-${ARCH}/helm" "${DEST}/helm"

FILE="kind-linux-${ARCH}"
URL="https://github.com/kubernetes-sigs/kind/releases/download/v${KIND_VERSION}"
fetch "${URL}/${FILE}" "${FILE}"
fetch "${URL}/${FILE}.sha256sum" kind-checksums
verify_list "${FILE}" kind-checksums
install -m 0755 "${FILE}" "${DEST}/kind"

FILE="argocd-linux-${ARCH}"
URL="https://github.com/argoproj/argo-cd/releases/download/v${ARGOCD_VERSION}"
fetch "${URL}/${FILE}" "${FILE}"
fetch "${URL}/cli_checksums.txt" argocd-checksums
verify_list "${FILE}" argocd-checksums
install -m 0755 "${FILE}" "${DEST}/argocd"

FILE="gator-v${GATOR_VERSION}-linux-${ARCH}.tar.gz"
URL="https://github.com/open-policy-agent/gatekeeper/releases/download/v${GATOR_VERSION}"
fetch "${URL}/${FILE}" "${FILE}"
fetch "${URL}/sha256sums.txt" gator-checksums
verify_list "${FILE}" gator-checksums
tar -xzf "${FILE}" gator
install -m 0755 gator "${DEST}/gator"
echo "Pinned tools installed into ${DEST}. Put this directory first in PATH."
