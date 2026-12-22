"""Ensure the production policy requires cryptographic identity verification."""

import re
import unittest
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]


class SignaturePolicyTests(unittest.TestCase):
    def test_no_annotation_signature_placeholder_remains(self):
        self.assertFalse(
            (
                ROOT / "gatekeeper/constraint-templates/require-signed-images.yaml"
            ).exists()
        )
        self.assertFalse(
            (
                ROOT / "gatekeeper/constraints/require-signed-images-constraint.yaml"
            ).exists()
        )

    def test_release_identity_is_restricted(self):
        p = yaml.safe_load((ROOT / "sigstore/release-images.yaml").read_text())
        self.assertEqual(p["kind"], "ClusterImagePolicy")
        for a in p["spec"]["authorities"]:
            self.assertNotIn("static", a)
            for identity in a["keyless"]["identities"]:
                self.assertEqual(
                    identity["issuer"], "https://token.actions.githubusercontent.com"
                )
                self.assertIn("refs/tags/v", identity["subjectRegExp"])
                self.assertNotIn("refs/heads/main", identity["subjectRegExp"])

    def test_only_release_workflow_tag_subjects_match(self):
        p = yaml.safe_load((ROOT / "sigstore/release-images.yaml").read_text())
        regex = p["spec"]["authorities"][0]["keyless"]["identities"][0]["subjectRegExp"]
        good = "https://github.com/KADHIRAVANEG/secure-kube/.github/workflows/release.yaml@refs/tags/v1.7.0"
        self.assertRegex(good, regex)
        for bad in [
            good.replace("refs/tags/v1.7.0", "refs/heads/main"),
            good.replace("release.yaml", "other.yaml"),
            good.replace("KADHIRAVANEG", "attacker"),
        ]:
            self.assertIsNone(re.fullmatch(regex, bad))

    def test_verifier_is_fail_closed(self):
        values = yaml.safe_load(
            (ROOT / "helm/policy-controller-values.yaml").read_text()
        )
        self.assertEqual(values["webhook"]["failurePolicy"], "Fail")
        self.assertEqual(values["webhook"]["configData"]["no-match-policy"], "deny")

    def test_verifier_infrastructure_namespace_can_bootstrap(self):
        for path in (ROOT / "gatekeeper/constraints").glob("*.yaml"):
            self.assertIn(
                "cosign-system",
                yaml.safe_load(path.read_text())["spec"]["match"]["excludedNamespaces"],
            )
