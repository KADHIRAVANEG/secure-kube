"""Verify accepted upstream checksum formats and fail before corrupt extraction."""

import hashlib
import os
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class InstallerTests(unittest.TestCase):
    def exercise(self, prefix="", corrupt=False):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            tools = root / "mock-bin"
            tools.mkdir()
            curl = tools / "curl"
            curl.write_text("""#!/usr/bin/env python3
import os, sys
from pathlib import Path
args = sys.argv[1:]
output = Path(args[args.index('-o') + 1])
if output.name == 'terraform-checksums':
    output.write_text(os.environ['CHECKSUM_LINE'])
else:
    output.write_bytes(b'download')
""")
            curl.chmod(0o755)
            unzip = tools / "unzip"
            unzip.write_text('#!/bin/sh\ntouch "$EXTRACT_MARKER"\nexit 42\n')
            unzip.chmod(0o755)
            marker = root / "extracted"
            destination = root / "installed"
            release = next(
                line.split("=", 1)[1]
                for line in (ROOT / "versions.env").read_text().splitlines()
                if line.startswith("TERRAFORM_VERSION=")
            )
            digest = "0" * 64 if corrupt else hashlib.sha256(b"download").hexdigest()
            env = dict(
                os.environ,
                PATH=str(tools) + os.pathsep + os.environ["PATH"],
                EXTRACT_MARKER=str(marker),
                TARGETARCH="amd64",
                CHECKSUM_LINE=f"{digest}  {prefix}terraform_{release}_linux_amd64.zip\n",
            )
            result = subprocess.run(
                ["bash", str(ROOT / "scripts/install-tools.sh"), str(destination)],
                env=env,
                check=False,
                capture_output=True,
                text=True,
                timeout=10,
            )
            self.assertEqual(list(destination.iterdir()), [])
            return result, marker.exists()

    def test_checksum_mismatch_stops_before_extraction(self):
        result, extracted = self.exercise(corrupt=True)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("FAILED", result.stdout)
        self.assertFalse(extracted)

    def test_upstream_filename_formats_reach_extraction(self):
        for prefix in ("", "*", "./"):
            with self.subTest(prefix=prefix):
                result, extracted = self.exercise(prefix=prefix)
                self.assertEqual(result.returncode, 42, result.stderr)
                self.assertTrue(extracted)
