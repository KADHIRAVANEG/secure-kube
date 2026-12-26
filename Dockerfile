# SecureKube tooling image
# Bundles every tool needed to run `make deploy` so users don't need
# to install anything locally — just Docker.
#
# Tool versions are maintained in versions.env; downloads are checksum verified.
#
# Usage:
#   docker run --rm -it \
#     -v /var/run/docker.sock:/var/run/docker.sock \
#     -v "$(pwd):$(pwd)" \
#     -w "$(pwd)" \
#     -e KUBECONFIG="$(pwd)/demo.kubeconfig" \
#     -e KUBE_CONTEXT=kind-securekube \
#     ghcr.io/kadhiravaneg/secure-kube:latest \
#     make deploy

# ── Stage 1: download all tool binaries ──────────────────────────────
FROM alpine:3.23 AS downloader

ARG TARGETARCH

RUN apk add --no-cache curl unzip bash coreutils

WORKDIR /tools

# Use the same release baseline as Make, CI and the compatibility checker.
COPY versions.env /build/versions.env
COPY scripts/install-tools.sh /build/scripts/install-tools.sh
RUN /build/scripts/install-tools.sh /tools

# Build the same installable CLI distributed through PyPI.
FROM python:3.13-slim AS python-package
WORKDIR /build
COPY pyproject.toml LICENSE ./
COPY src ./src
COPY packaging/PYPI.md ./packaging/PYPI.md
COPY scripts/security-probes.py scripts/harden-manifest.py ./scripts/
RUN pip wheel --wheel-dir /wheels .

# ── Stage 2: final lean image ─────────────────────────────────────────
FROM debian:trixie-slim

RUN apt-get update \
    && apt-get install -y --no-install-recommends \
       bash make git curl ca-certificates python3 python3-yaml python3-venv docker-cli shellcheck \
    && rm -rf /var/lib/apt/lists/*

COPY --from=downloader /tools/terraform  /usr/local/bin/terraform
COPY --from=downloader /tools/kubectl    /usr/local/bin/kubectl
COPY --from=downloader /tools/helm       /usr/local/bin/helm
COPY --from=downloader /tools/kind       /usr/local/bin/kind
COPY --from=downloader /tools/argocd     /usr/local/bin/argocd
COPY --from=downloader /tools/gator      /usr/local/bin/gator

RUN terraform version \
    && kubectl version --client \
    && helm version \
    && kind version \
    && argocd version --client \
    && gator --version \
    && docker --version

COPY --from=python-package /wheels /wheels
RUN python3 -m venv /opt/securekube \
    && /opt/securekube/bin/pip install --no-index --find-links=/wheels securekube-cli \
    && /opt/securekube/bin/securekube --version \
    && rm -rf /wheels
ENV PATH="/opt/securekube/bin:${PATH}"

COPY . /workspace
WORKDIR /workspace

CMD ["make", "help"]

LABEL org.opencontainers.image.title="SecureKube" \
      org.opencontainers.image.description="CIS-aligned zero-trust Kubernetes cluster via IaC" \
      org.opencontainers.image.source="https://github.com/KADHIRAVANEG/secure-kube" \
      org.opencontainers.image.licenses="MIT" \
      org.opencontainers.image.documentation="https://kadhiravaneg.github.io/secure-kube/" \
      io.artifacthub.package.readme-url="https://raw.githubusercontent.com/KADHIRAVANEG/secure-kube/main/README.md"
