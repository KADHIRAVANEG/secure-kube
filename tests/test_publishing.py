"""Installed CLI targeting and publication archive isolation checks."""

import importlib.util
import os
import subprocess
import sys
import tarfile
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class PublishingTests(unittest.TestCase):
    def test_probes_require_explicit_target_before_running_kubectl(self):
        env = dict(os.environ, PYTHONPATH=str(ROOT / "src"))
        result = subprocess.run(
            [sys.executable, "-m", "securekube", "network"],
            env=env,
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(result.returncode, 2)
        self.assertIn("require --kubeconfig and --context", result.stderr)

    def test_mismatched_context_fails_without_modifying_kubeconfig(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            config = root / "config"
            config.write_text("original configuration")
            kubectl = root / "kubectl"
            kubectl.write_text("#!/bin/sh\necho another-context\n")
            kubectl.chmod(0o755)
            env = dict(
                os.environ,
                PYTHONPATH=str(ROOT / "src"),
                PATH=str(root) + os.pathsep + os.environ["PATH"],
            )
            result = subprocess.run(
                [
                    sys.executable,
                    "-m",
                    "securekube",
                    "network",
                    "--kubeconfig",
                    str(config),
                    "--context",
                    "expected-context",
                ],
                env=env,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(result.returncode, 2)
            self.assertIn("current context differs", result.stderr)
            self.assertEqual(config.read_text(), "original configuration")

    def test_module_exports_exclude_local_secret_and_state_files(self):
        spec = importlib.util.spec_from_file_location(
            "release_fixture", ROOT / "scripts/package-release.py"
        )
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        with tempfile.TemporaryDirectory() as tmp:
            fixture = Path(tmp)
            package = fixture / "src" / "securekube"
            package.mkdir(parents=True)
            (package / "__init__.py").write_text(
                (ROOT / "src/securekube/__init__.py").read_text()
            )
            (fixture / "LICENSE").write_text("MIT")
            (fixture / "versions.env").write_text("KIND_VERSION=0.33.0")
            for name, provider in [("kind", "null"), ("eks", "aws"), ("gke", "google")]:
                source = fixture / "terraform" / name
                source.mkdir(parents=True)
                (source / "main.tf").write_text(
                    "" if name == "kind" else f'provider "{provider}" {{}}\n'
                )
                (source / "private.auto.tfvars").write_text("secret_canary_value")
                (source / "terraform.tfstate").write_text("secret_canary_value")
                (source / ".env").write_text("secret_canary_value")
            module.ROOT = fixture
            module.main()
            for path in (fixture / "dist").glob("*.tar.gz"):
                with tarfile.open(path) as bundle:
                    for member in bundle.getmembers():
                        if member.isfile():
                            self.assertNotIn(
                                b"secret_canary_value",
                                bundle.extractfile(member).read(),
                            )

    def test_exported_kind_has_no_parent_file_dependency(self):
        spec = importlib.util.spec_from_file_location(
            "package_release", ROOT / "scripts/package-release.py"
        )
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        module.main()
        archive = next((ROOT / "dist").glob("terraform-null-*.tar.gz"))
        with tarfile.open(archive) as bundle:
            names = bundle.getnames()
            root = names[0]
            self.assertIn(root + "/versions.env", names)
            self.assertIn(root + "/LICENSE", names)
            self.assertNotIn(
                "../../versions.env",
                bundle.extractfile(root + "/main.tf").read().decode(),
            )
            self.assertFalse(
                any(".tfstate" in name or "/.terraform/" in name for name in names)
            )
