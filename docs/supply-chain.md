# Image signature verification

SecureKube uses the established Sigstore Policy Controller for admission-time
cryptographic verification. Pod annotations are not accepted as signature proof.
The former annotation-only Gatekeeper template and constraint have been removed.
This is separate from registry allow-list policies: an allowed registry does not
prove that an image was signed.

## Install deliberately

Use a dedicated kubeconfig and an explicit context:

```sh
export KUBECONFIG=/path/to/lab.kubeconfig
export KUBE_CONTEXT=kind-your-lab
make signature-policy
```

The installer pins upstream policy-controller chart 0.10.8 (controller 0.13.1),
waits for the webhook and installs `sigstore/release-images.yaml`. It does not
label existing namespaces or change your current context. Review the policy
before explicitly enabling a workload namespace:

```sh
kubectl --kubeconfig "$KUBECONFIG" --context "$KUBE_CONTEXT" \
  label namespace YOUR_WORKLOAD_NAMESPACE policy.sigstore.dev/include=true
```

The policy trusts GitHub Actions OIDC certificates for this repository's
`release.yaml` workflow on version tags. Main-branch images are not signed by
the existing release workflow, and are not trusted by this policy. Unmatched
images must be denied in opted-in namespaces. Infrastructure namespaces should
remain outside this policy until their own signer policies are reviewed.

Sigstore verifies registry signatures and resolves tags to digests. Signature
verification needs registry access and Sigstore trust data; unavailable verification
must not silently permit workloads. A signed image is not proof that its code is
safe, vulnerability-free, or SLSA Level 3 compliant.

## Existing installations

Removing YAML from the repository does not remove a live Gatekeeper object.
On a deliberately selected cluster, retire `K8sRequireSignedImages/require-signed-images`
and its template after installing and testing Sigstore. Do not merely change the
old annotation policy to `deny`: that never performs cryptographic verification.
No existing cluster is automatically migrated by these repository changes.

## Verify release artifacts manually

`make verify-sbom IMAGE=ghcr.io/kadhiravaneg/secure-kube:VERSION` uses Cosign to
verify the signature and SPDX attestation. The signing identity and issuer must
match the intended release workflow. An SBOM attestation alone does not establish
a SLSA assurance level.

## Verification — 22 December 2026

A separate one-node kind cluster, `securekube-signatures-20261222`, was used.
Eight live admission checks passed: trusted signed digest, signed tag resolution,
rejection without a trusted signature, forged annotation rejection, unsigned init
container rejection, signed ephemeral admission, unsigned ephemeral rejection and
wrong-signer rejection. Ephemeral updates require digest-pinned images; the test
uses the real ephemeral-container API subresource.

The production policy also admitted SecureKube `v1.6.0`, pinning it to the same
digest independently verified with Cosign, and rejected the unsigned `edge` image.
The eight reusable fixture tests use Sigstore's public signed controller image
with an explicit test-only upstream signing identity. That test policy is removed
afterwards; it is not part of the SecureKube release trust policy.

Run the repeatable tests only on a disposable signature lab:

```sh
python3 scripts/test-signature-admission.py \
  --kubeconfig /path/to/signature-lab.kubeconfig \
  --context kind-securekube-signatures-YOUR_LAB
```

The `Signature admission lab` workflow runs these checks on matching pull requests
or manual dispatch. Source policy tests, existing offline Gatekeeper checks and
the full Python regression suite are also required. This change does not upgrade
or label any existing cluster namespace.

The disposable test cluster was removed after validation. The original kubeconfig
fingerprint and original cluster container identities matched their saved baseline
before and after cleanup. Evidence is retained in
`~/.cache/securekube-signatures/`. No existing cluster was migrated.
