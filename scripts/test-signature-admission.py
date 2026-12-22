#!/usr/bin/env python3
"""Real keyless signature admission tests, restricted to disposable signature labs."""

import argparse
import copy
import json
import subprocess
import time
import uuid

SIGNED = "ghcr.io/sigstore/policy-controller/policy-controller@sha256:0bcd60beb93f4427c29cf3a669743caf58490e98ded4380c33c09f092734a6ab"
UNSIGNED = "docker.io/library/alpine@sha256:02bb6f428431fbc2809c5d1b41eab5a68350194fb508869a33cb1af4444c9b11"
SUBJECT = "https://github.com/sigstore/policy-controller/.github/workflows/release.yaml@refs/tags/v0.13.1"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--kubeconfig", required=True)
    parser.add_argument("--context", required=True)
    args = parser.parse_args()
    if not args.context.startswith("kind-securekube-signatures-"):
        parser.error(
            "Only disposable kind-securekube-signatures-* contexts are allowed"
        )
    prefix = [
        "kubectl",
        "--kubeconfig",
        args.kubeconfig,
        "--context",
        args.context,
        "--request-timeout=60s",
    ]

    def call(*command, data=None, check=True):
        return subprocess.run(
            [*prefix, *command],
            input=json.dumps(data) if data is not None else None,
            capture_output=True,
            text=True,
            check=check,
            timeout=90,
        )

    suffix = uuid.uuid4().hex[:10]
    namespace = "signature-test-" + suffix
    policy_name = "signature-test-" + suffix
    policy = {
        "apiVersion": "policy.sigstore.dev/v1beta1",
        "kind": "ClusterImagePolicy",
        "metadata": {"name": policy_name},
        "spec": {
            "images": [{"glob": "**"}],
            "authorities": [
                {
                    "keyless": {
                        "identities": [
                            {
                                "issuer": "https://token.actions.githubusercontent.com",
                                "subject": SUBJECT,
                            }
                        ]
                    }
                }
            ],
        },
    }
    pod = {
        "apiVersion": "v1",
        "kind": "Pod",
        "metadata": {"name": "signature-probe", "namespace": namespace},
        "spec": {"containers": [{"name": "main", "image": SIGNED}]},
    }
    results = []

    def verify(name, resource, allowed):
        result = call(
            "create",
            "--dry-run=server",
            "-o",
            "json",
            "-f",
            "-",
            data=resource,
            check=False,
        )
        if allowed:
            if result.returncode:
                raise RuntimeError(result.stderr)
            if (
                "@sha256:"
                not in json.loads(result.stdout)["spec"]["containers"][0]["image"]
            ):
                raise RuntimeError("Admitted image was not digest-pinned")
        else:
            if not (
                result.returncode != 0
                and "denied the request" in result.stderr
                and "signature" in result.stderr.lower()
            ):
                raise RuntimeError(result.stderr)
        results.append({"case": name, "status": "PASS"})
        print("PASS:", name, flush=True)

    try:
        call(
            "create",
            "-f",
            "-",
            data={
                "apiVersion": "v1",
                "kind": "Namespace",
                "metadata": {
                    "name": namespace,
                    "labels": {"policy.sigstore.dev/include": "true"},
                },
            },
        )
        call("create", "-f", "-", data=policy)
        # Policy cache propagation is asynchronous; require an observed positive control.
        for attempt in range(30):
            result = call(
                "create", "--dry-run=server", "-f", "-", data=pod, check=False
            )
            if result.returncode == 0:
                break
            if attempt == 29:
                raise RuntimeError(result.stderr)
            time.sleep(1)
        verify("trusted signed digest admitted", pod, True)
        tagged = copy.deepcopy(pod)
        tagged["spec"]["containers"][0]["image"] = SIGNED.split("@")[0] + ":v0.13.1"
        verify("trusted tag resolved to signed digest", tagged, True)
        unsigned = copy.deepcopy(pod)
        unsigned["spec"]["containers"][0]["image"] = UNSIGNED
        verify("image without trusted signature rejected", unsigned, False)
        forged = copy.deepcopy(unsigned)
        forged["metadata"]["annotations"] = {
            "cosign.sigstore.dev/verified": "true",
            "cosign.sigstore.dev/signature": "forged",
        }
        verify("self-supplied signature annotations rejected", forged, False)
        init = copy.deepcopy(pod)
        init["spec"]["initContainers"] = [
            {"name": "init", "image": UNSIGNED, "command": ["true"]}
        ]
        verify("unsigned init container rejected", init, False)
        # Exercise the real ephemeral-container subresource with server dry-run.
        live = copy.deepcopy(pod)
        live["spec"]["automountServiceAccountToken"] = False
        live["spec"]["containers"][0]["command"] = ["/not-a-program"]
        call("create", "-f", "-", data=live)
        for image, allowed in [(SIGNED, True), (UNSIGNED, False)]:
            update = {
                "spec": {
                    "ephemeralContainers": [
                        {"name": "debug", "image": image, "command": ["/not-a-program"]}
                    ]
                }
            }
            result = call(
                "patch",
                "pod",
                "signature-probe",
                "-n",
                namespace,
                "--subresource=ephemeralcontainers",
                "--type=merge",
                "--dry-run=server",
                "-p",
                json.dumps(update),
                "-o",
                "json",
                check=False,
            )
            if allowed and result.returncode:
                raise RuntimeError(result.stderr)
            if not allowed and not (
                result.returncode
                and "denied the request" in result.stderr
                and "signature" in result.stderr.lower()
            ):
                raise RuntimeError(
                    "Ephemeral unsigned image was not denied by signature verification: "
                    + result.stderr
                )
            name = (
                "trusted ephemeral image admitted"
                if allowed
                else "unsigned ephemeral image rejected"
            )
            results.append({"case": name, "status": "PASS"})
            print("PASS:", name, flush=True)
        # A second matching policy is ANDed with the trusted authority policy.
        wrong = copy.deepcopy(policy)
        wrong["metadata"]["name"] = policy_name + "-wrong"
        wrong["spec"]["authorities"][0]["keyless"]["identities"][0]["subject"] = (
            "https://example.invalid/not-the-signer"
        )
        call("create", "-f", "-", data=wrong)
        for attempt in range(30):
            result = call(
                "create", "--dry-run=server", "-f", "-", data=pod, check=False
            )
            if result.returncode and "denied the request" in result.stderr:
                break
            if attempt == 29:
                raise RuntimeError("Wrong signer was not rejected")
            time.sleep(1)
        verify("valid signature from wrong identity rejected", pod, False)
    finally:
        call(
            "delete",
            "clusterimagepolicy",
            policy_name,
            policy_name + "-wrong",
            "--ignore-not-found",
            check=False,
        )
        call(
            "delete",
            "namespace",
            namespace,
            "--ignore-not-found",
            "--wait=false",
            check=False,
        )
    print(
        json.dumps(
            {"results": results, "signed_fixture": SIGNED, "trusted_subject": SUBJECT}
        )
    )


if __name__ == "__main__":
    main()
