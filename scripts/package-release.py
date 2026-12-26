"""Build standalone Terraform module archives without deploying infrastructure."""

import hashlib
import shutil
import tarfile
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main():
    import sys

    sys.path.insert(0, str(ROOT / "src"))
    from securekube import __version__

    output = ROOT / "dist"
    output.mkdir(exist_ok=True)
    for module, provider in [("kind", "null"), ("eks", "aws"), ("gke", "google")]:
        name = f"terraform-{provider}-securekube-{module}"
        with tempfile.TemporaryDirectory() as tmp:
            dest = Path(tmp) / name
            dest.mkdir()
            # Allow-list source files: never distribute tfvars, state, credentials
            # or provider caches that happen to exist in a working checkout.
            for source in (ROOT / "terraform" / module).iterdir():
                if source.is_file() and source.suffix in {".tf", ".yaml", ".md"}:
                    shutil.copyfile(source, dest / source.name)
            shutil.copyfile(ROOT / "LICENSE", dest / "LICENSE")
            if module == "kind":
                shutil.copyfile(ROOT / "versions.env", dest / "versions.env")
                path = dest / "main.tf"
                path.write_text(
                    path.read_text().replace(
                        "${path.module}/../../versions.env",
                        "${path.module}/versions.env",
                    )
                )
            else:
                # Reusable modules inherit provider configurations from callers.
                path = dest / "main.tf"
                text = path.read_text()
                import re

                text, count = re.subn(
                    r'provider "(?:aws|google)" \{[^}]*\}\n', "", text, count=1
                )
                if count != 1:
                    raise ValueError(
                        f"{module}: expected exactly one root provider block"
                    )
                path.write_text(text)
            readme = dest / "README.md"
            prior = readme.read_text() if readme.exists() else ""
            readme.write_text(
                f"# {name}\n\nStandalone SecureKube module export, version {__version__}.\n\n"
                + (
                    "Requires local Docker, kind and kubectl. Set an absolute KUBECONFIG and KUBE_CONTEXT=kind-<cluster_name>. Creates/deletes a local cluster; inspect plans before applying.\n\n"
                    if module == "kind"
                    else "Cloud deployment has not been integration-tested in this release. Supply provider configuration in the calling root module.\n\n"
                )
                + prior
            )
            with tarfile.open(
                output / f"{name}-{__version__}.tar.gz", "w:gz"
            ) as archive:
                archive.add(dest, arcname=name)
    files = sorted(
        p for p in output.iterdir() if p.is_file() and p.name != "SHA256SUMS"
    )
    (output / "SHA256SUMS").write_text(
        "".join(
            f"{hashlib.sha256(p.read_bytes()).hexdigest()}  {p.name}\n" for p in files
        )
    )


if __name__ == "__main__":
    main()
