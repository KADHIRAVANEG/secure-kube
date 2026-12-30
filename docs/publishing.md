# Publishing SecureKube

The prepared candidate is **1.7.0rc1**. No registry upload is implied by a local
build. Confirm ownership and name availability before publishing immutable versions.

## Python / PyPI

The distribution is `securekube-cli`; the installed command is `securekube`.
It contains the manifest hardener and network/runtime/active-response probes.
It does not install or provision the full Kubernetes stack. Build and check:

```sh
python -m pip install build twine
python -m build
python -m twine check dist/*.whl dist/securekube_cli-*.tar.gz
```

Configure a PyPI Trusted Publisher for owner `KADHIRAVANEG`, repository
`secure-kube`, workflow `packages.yaml`, environment `pypi`. Enable repository
variable `PUBLISH_PYPI=true` only after setup. TestPyPI rehearsal is recommended.
A matching Git tag, e.g. `v1.7.0-rc.1`, triggers publishing; mismatched versions fail.
Change the version in `src/securekube/__init__.py` for each new release.

## GitHub Releases, GHCR and Docker Hub

The existing release workflow builds Linux amd64/arm64 images and uploads to
GHCR and Docker Hub. Configure `DOCKERHUB_USERNAME` and `DOCKERHUB_TOKEN` secrets.
The separate package workflow builds Python distributions and standalone module
archives, available as a GitHub Actions artifact. The release workflow also attaches these plus `SHA256SUMS`
to the GitHub Release. Validate the container build before creating a release tag.
An SBOM/signature alone is not a claim of SLSA Level 3 compliance.

## Terraform Registry

```sh
python scripts/package-release.py
```

Exports are self-contained, licensed module roots. Publish each from a separately
named public GitHub repository:

| Export | Suggested repository |
| --- | --- |
| kind | `terraform-null-securekube-kind` |
| EKS | `terraform-aws-securekube-eks` |
| GKE | `terraform-google-securekube-gke` |

Extract the archive contents into that repository root, inspect them, commit and
add a semantic version tag. Connect the repository through Terraform Registry's
module publishing UI. Registry module versions must use supported semantic version
tags; use a stable tag for the initial public listing. Cloud exports inherit
provider configuration from callers. EKS/GKE live deployments remain unverified;
validation does not prove production readiness. The kind export uses local-exec,
needs Docker/kind/kubectl and can delete its managed cluster on replacement/destroy.
Use the reviewed tool versions in `versions.env` for a live kind rehearsal. In
particular, kind v0.27 cannot bootstrap the pinned Kubernetes 1.37 node image;
kind v0.33 works. Give each rehearsal a unique cluster name, a dedicated absolute
`KUBECONFIG`, matching `KUBE_CONTEXT`, and a separate Terraform state directory.

## Artifact Hub

Register the GHCR container repository with Artifact Hub; it indexes artifacts
hosted elsewhere. Container labels include documentation and a README URL.
Copy `packaging/artifacthub-repo.yml.example`, fill in the assigned repository UUID,
and run the `Artifact Hub ownership metadata` workflow with that UUID. It publishes
the GHCR `artifacthub.io` metadata tag through ORAS. Do not publish the placeholder UUID. No SecureKube
Helm chart is advertised: the project currently supplies values for upstream charts.

## Release validation

Build both Python distribution formats, install each in a clean virtual environment
outside this checkout, run CLI help/version, harden a fixture, and check probe
commands reject missing cluster targets. Extract each Terraform archive outside the
checkout and run `terraform init -backend=false` and `terraform validate`. Run the
project regression suite and compatibility validation. Registry account ownership,
remote uploads, signatures and index discovery require verification after release.

## Local validation record — 19 December 2026

- Wheel and source distribution passed Twine checks and installed in separate
  clean environments outside the checkout. Both produced identical hardened YAML.
- 61 regression tests passed on Python 3.11 and Python 3.15.
- All three exported module roots passed offline-provider initialization and
  Terraform validation outside the checkout; no cloud resources were created.
- Publication workflows passed Actionlint; Python lint, shell lint and the strict
  documentation build passed. Artifact checksums verified successfully.
- Linux amd64 tooling image built and its installed CLI hardened all eight example
  manifests. Linux arm64 builds are configured in CI and were not executed locally.

No PyPI upload, Terraform Registry registration, Artifact Hub registration or
public image/release upload was performed during preparation. Local validation
artifacts and logs are under `~/.cache/securekube-publishing/`.

## Release rehearsal — 30 December 2026

- The `b8f8385` branch workflows passed CI, package validation, documentation
  deployment and image build. GitHub Release creation was skipped on the branch;
  PyPI upload was skipped because `PUBLISH_PYPI` is not enabled.
- All five local release archives passed `sha256sum -c`. The wheel and source
  archive installed in separate clean environments, reported `1.7.0rc1`, and
  produced identical hardened output for the eight-resource fixture. The CLI
  rejected a wrong context against the lab kubeconfig. All 81 tests passed.
- The exported kind module passed `terraform init` and `validate`, then created
  a dedicated three-node Kubernetes 1.37 cluster with the pinned kind v0.33.
  All nodes became Ready. Terraform destroyed all three managed resources and
  removed the lab cluster; pre-existing kind clusters remained listed.
- The public `latest` image still identifies as version 1.6.0. Use the image
  for the exact commit (`main-b8f8385`) when validating this candidate; the
  `latest` tag is not evidence of the 1.7 release. The exact-commit GHCR image
  reported `1.7.0rc1`, produced the same hardened fixture as both Python
  archives, and rejected a probe without a kubeconfig.
