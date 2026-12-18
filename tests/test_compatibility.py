"""Regression tests for unsafe config parsing and compatibility drift."""

import contextlib
import importlib.util
import io
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

SPEC = importlib.util.spec_from_file_location(
    "compatibility", Path(__file__).resolve().parents[1] / "scripts/compatibility.py"
)
assert SPEC and SPEC.loader
compat = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(compat)


class CompatibilityTests(unittest.TestCase):
    def test_skew_boundaries(self):
        for client in ("1.36.0", "1.37.4", "1.38.0"):
            self.assertTrue(compat.skew_ok(client, "kindest/node:v1.37.0"))
        for client in ("1.35.9", "1.39.0", "2.37.0"):
            self.assertFalse(compat.skew_ok(client, "v1.37.0"))

    def test_duplicate_yaml_settings_fail(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "values.yaml"
            path.write_text("grafana: {enabled: true}\ngrafana: {enabled: false}\n")
            with self.assertRaisesRegex(ValueError, "duplicate YAML key"):
                compat.load_yaml(path)

    def test_python_yaml_cannot_execute(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "values.yaml"
            path.write_text(
                'value: !!python/object/apply:os.system ["touch /tmp/never-execute"]'
            )
            with self.assertRaises(compat.yaml.YAMLError):
                compat.load_yaml(path)

    def test_version_file_is_literal(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "versions.env"
            for text in (
                "KIND_VERSION=$(id)",
                "KIND_VERSION=1.0.0\nKIND_VERSION=2.0.0",
            ):
                path.write_text(text)
                with self.assertRaises(ValueError):
                    compat.versions(path)

    def fixture(self, root):
        (root / "versions.env").write_text((compat.ROOT / "versions.env").read_text())
        apps = root / "gitops/apps"
        apps.mkdir(parents=True)
        for path in (compat.ROOT / "gitops/apps").glob("*.yaml"):
            (apps / path.name).write_text(path.read_text())

    def test_chart_version_drift_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.fixture(root)
            self.assertEqual(compat.check(root), [])
            path = root / "gitops/apps/falco-helm-app.yaml"
            path.write_text(path.read_text().replace("9.2.2", "0.0.1"))
            self.assertTrue(
                any(
                    "differs from versions.env" in error for error in compat.check(root)
                )
            )

    def test_unapproved_gitops_source_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.fixture(root)
            path = root / "gitops/apps/falco-helm-app.yaml"
            path.write_text(
                path.read_text().replace(
                    "https://falcosecurity.github.io/charts",
                    "https://example.invalid/charts",
                )
            )
            self.assertTrue(any("not allowed" in error for error in compat.check(root)))

    def test_doctor_missing_tools_fails_without_cluster_commands(self):
        with (
            patch.object(compat.shutil, "which", return_value=None),
            patch.object(compat, "run") as run,
        ):
            with (
                patch.object(compat, "check", return_value=[]),
                contextlib.redirect_stdout(io.StringIO()),
            ):
                self.assertEqual(compat.doctor(), 1)
            run.assert_not_called()


if __name__ == "__main__":
    unittest.main()
