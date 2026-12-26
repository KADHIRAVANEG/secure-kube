"""Exercise the real targeting guard with fake CLIs; never contact a cluster."""

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
GUARD = ROOT / "scripts/cluster-command.py"


class TargetingTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.config = self.root / "config"
        self.config.write_text("unchanged kubeconfig")
        self.log = self.root / "calls"
        source = """#!/usr/bin/env python3
import json,os,sys
if 'current-context' in sys.argv:
 print(os.environ['FAKE_CONTEXT'])
else:
 with open(os.environ['FAKE_LOG'],'a') as f:f.write(json.dumps(sys.argv[1:])+'\\n')
"""
        for tool in ["kubectl", "helm", "kind"]:
            p = self.root / tool
            p.write_text(source)
            p.chmod(0o755)
        self.env = {
            **os.environ,
            "PATH": str(self.root) + os.pathsep + os.environ["PATH"],
            "KUBECONFIG": str(self.config),
            "KUBE_CONTEXT": "kind-lab",
            "FAKE_CONTEXT": "kind-lab",
            "FAKE_LOG": str(self.log),
        }

    def invoke(self, tool, *args):
        return subprocess.run(
            [sys.executable, str(GUARD), tool, *args],
            env=self.env,
            capture_output=True,
            text=True,
            check=False,
            timeout=10,
        )

    def test_missing_target_prevents_mutation(self):
        for key in ["KUBECONFIG", "KUBE_CONTEXT"]:
            with self.subTest(key=key):
                value = self.env.pop(key)
                self.assertNotEqual(
                    self.invoke("kubectl", "delete", "pods", "--all").returncode, 0
                )
                self.env[key] = value
        self.assertFalse(self.log.exists())

    def test_wrong_context_blocks_every_mutating_tool(self):
        self.env["FAKE_CONTEXT"] = "production"
        for tool, args in [
            ("kubectl", ["apply", "-f", "pod.yaml"]),
            ("helm", ["upgrade", "app", "chart"]),
            ("kind", ["delete", "cluster", "--name", "lab"]),
        ]:
            self.assertNotEqual(self.invoke(tool, *args).returncode, 0)
        self.assertFalse(self.log.exists())
        self.assertEqual(self.config.read_text(), "unchanged kubeconfig")

    def test_correct_target_is_passed_explicitly(self):
        for tool, args, flag in [
            ("kubectl", ["get", "pods"], "--context"),
            ("helm", ["list"], "--kube-context"),
        ]:
            self.assertEqual(self.invoke(tool, *args).returncode, 0)
            call = json.loads(self.log.read_text().splitlines()[-1])
            self.assertEqual(call[call.index(flag) + 1], "kind-lab")
            self.assertEqual(call[call.index("--kubeconfig") + 1], str(self.config))

    def test_conflicting_override_and_kind_name_are_blocked(self):
        for tool, args in [
            ("kubectl", ["--context", "production", "delete", "pods", "--all"]),
            ("kind", ["delete", "cluster", "--name", "production"]),
        ]:
            self.assertNotEqual(self.invoke(tool, *args).returncode, 0)
        self.assertFalse(self.log.exists())

    def test_offline_render_does_not_require_cluster_settings(self):
        self.env.pop("KUBECONFIG")
        self.env.pop("KUBE_CONTEXT")
        self.assertEqual(
            self.invoke("kubectl", "kustomize", "kustomize/base").returncode, 0
        )

    def test_bootstrap_writes_only_named_lab_kubeconfig(self):
        self.config.unlink()
        self.assertEqual(
            self.invoke("kind", "create", "cluster", "--name", "lab").returncode, 0
        )
        call = json.loads(self.log.read_text())
        self.assertEqual(call[-2:], ["--kubeconfig", str(self.config)])

    def test_make_refuses_missing_target_before_applying(self):
        self.env.pop("KUBECONFIG")
        self.env.pop("KUBE_CONTEXT")
        result = subprocess.run(
            ["make", "policies"],
            cwd=ROOT,
            env=self.env,
            capture_output=True,
            text=True,
            check=False,
            timeout=10,
        )
        self.assertNotEqual(result.returncode, 0)
        self.assertFalse(self.log.exists())

    def test_matching_kind_name_with_existing_wrong_context_is_blocked(self):
        self.env["FAKE_CONTEXT"] = "production"
        self.assertNotEqual(
            self.invoke("kind", "create", "cluster", "--name", "lab").returncode, 0
        )
        self.assertFalse(self.log.exists())

    def test_config_selection_is_not_mutated(self):
        self.assertNotEqual(
            self.invoke(
                "kubectl",
                "--kubeconfig",
                str(self.config),
                "config",
                "use-context",
                "production",
            ).returncode,
            0,
        )
        self.assertFalse(self.log.exists())

    def test_direct_probe_commands_refuse_wrong_context(self):
        self.env["FAKE_CONTEXT"] = "production"
        for probe in ["network", "runtime", "active-defense"]:
            result = subprocess.run(
                [sys.executable, str(ROOT / "scripts/security-probes.py"), probe],
                env=self.env,
                capture_output=True,
                text=True,
                check=False,
                timeout=10,
            )
            self.assertEqual(result.returncode, 2)
        self.assertFalse(self.log.exists())

    def test_online_template_and_server_version_do_not_bypass_guard(self):
        self.env.pop("KUBE_CONTEXT")
        for tool, args in [
            ("helm", ["template", "chart", "--validate"]),
            ("kubectl", ["version", "--client", "--client=false"]),
        ]:
            self.assertNotEqual(self.invoke(tool, *args).returncode, 0)
        self.assertFalse(self.log.exists())

    def test_server_overrides_cannot_redirect_a_matching_context(self):
        for tool, args in [
            ("kubectl", ["--server=https://production", "delete", "pods", "--all"]),
            ("kubectl", ["--cluster", "production", "get", "pods"]),
            ("helm", ["--kube-apiserver", "https://production", "list"]),
        ]:
            self.assertNotEqual(self.invoke(tool, *args).returncode, 0)
        self.assertFalse(self.log.exists())
