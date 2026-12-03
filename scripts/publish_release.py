"""Publish only after the complete four-platform package set is verified."""

import hashlib
import json
import os
import re
import subprocess
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def gh(*args, check=True):
    return subprocess.run(["gh", *args], check=check, capture_output=True, text=True)


def main():
    tag = os.environ["GITHUB_REF_NAME"]
    version = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"][
        "version"
    ]
    if not re.fullmatch(r"v\d+\.\d+\.\d+(?:-[A-Za-z0-9.-]+)?", tag) or tag != "v" + version:
        raise RuntimeError("Invalid or mismatched release tag")
    folder = ROOT / "release-assets"
    expected = [
        f"pixel-forge-{tag}-{name}.{extension}"
        for name, extension in [
            ("linux-x64", "tar.gz"),
            ("windows-x64", "zip"),
            ("macos-arm64", "zip"),
            ("macos-x64", "zip"),
        ]
    ]
    files = [folder / name for name in expected]
    if not all(file.is_file() and file.stat().st_size > 0 for file in files):
        raise RuntimeError("Release package set is incomplete")
    (folder / "SHA256SUMS.txt").write_text(
        "".join(hashlib.sha256(p.read_bytes()).hexdigest() + "  " + p.name + "\n" for p in files),
        encoding="utf-8",
    )
    (folder / "release-info.json").write_text(
        json.dumps(
            dict(version=version, commit=os.environ["GITHUB_SHA"], packages=expected),
            indent=2,
        ),
        encoding="utf-8",
    )
    notes = folder / "release-notes.md"
    notes.write_text(
        f"""# Cipherfall Pixel Forge {version}

Native desktop GUI and chainable CLI. Download the archive for your OS and CPU,
extract the whole folder, and run Pixel Forge. Python and Node are included.

All four native build jobs passed conversion tests, GUI interaction tests,
frozen-runtime smoke tests and extracted-archive checks before publication.

- [GUI guide](https://github.com/cipherfall-tcg/pixel-forge/blob/{tag}/docs/gui.md)
- [CLI guide](https://github.com/cipherfall-tcg/pixel-forge/blob/{tag}/docs/cli.md)
- [First launch and troubleshooting](https://github.com/cipherfall-tcg/pixel-forge/blob/{tag}/docs/troubleshooting.md)

Initial packages are unsigned. SHA256SUMS.txt lists the package checksums.
Commit: `{os.environ["GITHUB_SHA"]}`. License: GNU AGPL-3.0-or-later;
third-party components retain their own licenses and source availability notices.
""",
        encoding="utf-8",
    )
    existing = gh("release", "view", tag, "--json", "isDraft", check=False)
    if existing.returncode == 0:
        if not json.loads(existing.stdout)["isDraft"]:
            raise RuntimeError("Refusing to overwrite a published release")
    else:
        gh(
            "release",
            "create",
            tag,
            "--draft",
            "--verify-tag",
            "--title",
            "Pixel Forge " + version,
            "--notes-file",
            str(notes),
        )
    assets = files + [folder / "SHA256SUMS.txt", folder / "release-info.json"]
    gh("release", "upload", tag, *map(str, assets), "--clobber")
    listed = json.loads(gh("release", "view", tag, "--json", "assets").stdout)["assets"]
    if not {p.name for p in assets}.issubset({p["name"] for p in listed}):
        raise RuntimeError("Release asset verification failed; keeping draft")
    args = ["release", "edit", tag, "--draft=false", "--notes-file", str(notes)]
    if "-" in version:
        args += ["--prerelease"]
    gh(*args)


if __name__ == "__main__":
    main()
