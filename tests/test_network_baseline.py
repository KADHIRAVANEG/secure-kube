"""Both advertised workload namespaces must receive the isolation baseline."""

import shutil
import subprocess
import unittest
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]


@unittest.skipUnless(shutil.which("kubectl"), "kubectl is required to render Kustomize")
class NetworkBaselineTests(unittest.TestCase):
    def test_both_workload_namespaces_deny_ingress_and_egress(self):
        result = subprocess.run(
            ["kubectl", "kustomize", str(ROOT / "kustomize/base")],
            check=True,
            capture_output=True,
            text=True,
            timeout=30,
        )
        resources = list(yaml.safe_load_all(result.stdout))
        policies = {
            (r["metadata"].get("namespace", "default"), r["metadata"]["name"]): r[
                "spec"
            ]
            for r in resources
            if r["kind"] == "NetworkPolicy"
        }
        for namespace in ("default", "securekube-workloads"):
            with self.subTest(namespace=namespace):
                deny = policies[(namespace, "default-deny-all")]
                self.assertEqual(deny["podSelector"], {})
                self.assertEqual(set(deny["policyTypes"]), {"Ingress", "Egress"})
                self.assertFalse(deny.get("ingress"))
                self.assertFalse(deny.get("egress"))
                dns = policies[(namespace, "allow-dns-egress")]
                self.assertEqual(
                    dns["egress"][0]["to"],
                    [
                        {
                            "namespaceSelector": {
                                "matchLabels": {
                                    "kubernetes.io/metadata.name": "kube-system"
                                }
                            }
                        }
                    ],
                )
                self.assertEqual(
                    {(p["protocol"], p["port"]) for p in dns["egress"][0]["ports"]},
                    {("UDP", 53), ("TCP", 53)},
                )
