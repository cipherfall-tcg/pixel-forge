"""Publish only after all GUI/CLI archives and Mac disk images are verified."""

import hashlib
import json
import os
import re
import subprocess
import tomllib
from pathlib import Path

try:
    from .package_layout import archive_name, dmg_name, expected_archives
except ImportError:
    from package_layout import archive_name, dmg_name, expected_archives

ROOT = Path(__file__).resolve().parents[1]


def gh(*args, check=True):
    return subprocess.run(["gh", *args], check=check, capture_output=True, text=True)


def verify_macos_notarization(packages):
    records = {}
    for package in packages:
        if "-macos-" not in package.name:
            continue
        evidence = package.with_name(package.name.removesuffix(".zip") + ".notarization.json")
        record = json.loads(evidence.read_text())
        if (
            record.get("status") != "Accepted"
            or not record.get("id")
            or not all(
                record.get(key) is True
                for key in ("stapled", "signature_verified", "gatekeeper_verified")
            )
            or not re.fullmatch(r"[A-Z0-9]{10}", record.get("team_id", ""))
            or record.get("archive") != package.name
            or record.get("sha256") != hashlib.sha256(package.read_bytes()).hexdigest()
        ):
            raise RuntimeError(f"Missing or invalid Mac signing evidence: {package.name}")
        records[package.name] = record
    if len(records) != 6:
        raise RuntimeError(
            "All six GUI/CLI Mac archives and disk images require notarization evidence"
        )
    if len({record["team_id"] for record in records.values()}) != 1:
        raise RuntimeError("All Mac packages must be signed by the same Apple team")
    return records


def download_table(tag):
    base = f"https://github.com/{os.environ.get('GITHUB_REPOSITORY', 'cipherfall-tcg/pixel-forge')}/releases/download/{tag}/"
    rows = ["| Platform | Desktop app | Command line |", "| --- | --- | --- |"]
    for label, target in [
        ("Apple Silicon Mac", "macos-arm64"),
        ("Intel Mac", "macos-x64"),
        ("Windows x64", "windows-x64"),
        ("Linux x64", "linux-x64"),
    ]:
        gui = base + (
            dmg_name(tag, target)
            if target.startswith("macos-")
            else archive_name(tag, "gui", target)
        )
        cli = base + archive_name(tag, "cli", target)
        rows.append(f"| {label} | [Download GUI]({gui}) | [Download CLI]({cli}) |")
    return "\n".join(rows)


def main():
    tag = os.environ["GITHUB_REF_NAME"]
    version = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"][
        "version"
    ]
    if not re.fullmatch(r"v\d+\.\d+\.\d+(?:-[A-Za-z0-9.-]+)?", tag) or tag != "v" + version:
        raise RuntimeError("Invalid or mismatched release tag")
    folder = ROOT / "release-assets"
    expected = expected_archives(tag)
    files = [folder / name for name in expected]
    if not all(file.is_file() and file.stat().st_size > 0 for file in files):
        raise RuntimeError("Release package set is incomplete")
    notarization = verify_macos_notarization(files)
    (folder / "SHA256SUMS.txt").write_text(
        "".join(hashlib.sha256(p.read_bytes()).hexdigest() + "  " + p.name + "\n" for p in files),
        encoding="utf-8",
    )
    (folder / "release-info.json").write_text(
        json.dumps(
            dict(
                version=version,
                commit=os.environ["GITHUB_SHA"],
                packages=expected,
                macos_notarization=notarization,
            ),
            indent=2,
        ),
        encoding="utf-8",
    )
    changelog = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    marker = "## " + version + "\n"
    if marker not in changelog:
        raise RuntimeError("Release version is missing from CHANGELOG.md")
    changes = changelog.split(marker, 1)[1].split("\n## ", 1)[0].strip()
    notes = folder / "release-notes.md"
    notes.write_text(
        f"""# Cipherfall Pixel Forge {version}

{changes}

Versions before 0.1.5 need one manual GUI download to receive the updater.
Version 0.1.5 and later can check, download, and install stable releases from Help → Check for updates.
Mac users seeing CERTIFICATE_VERIFY_FAILED in v0.2.2 or earlier must install this
release manually once; the installed updater cannot fetch its own certificate fix.

GUI and CLI are separate downloads. Choose `pixel-forge-gui-...` for the desktop
app, or `pixel-forge-cli-...` for terminal commands, matching your OS and CPU.
Each download is self-contained; Python and Node are included.

{download_table(tag)}

On Mac, open the GUI DMG, drag **Pixel Forge.app** onto **Applications**, eject the
disk image, then open Pixel Forge from Applications. GUI ZIPs remain available
for compatibility with the in-app updater. CLI users extract the separate CLI ZIP
and run the pixel-forge launcher beside Pixel Forge CLI.app.
The GUI download does not include the command-line tool.

All four native build jobs passed conversion tests, GUI interaction tests,
frozen-runtime smoke tests and extracted-archive checks before publication.
Each frozen GUI also passed live HTTPS checks against the GitHub release API and
redirected download host with default CA file paths unavailable.

- [GUI guide](https://github.com/cipherfall-tcg/pixel-forge/blob/{tag}/docs/gui.md)
- [CLI guide](https://github.com/cipherfall-tcg/pixel-forge/blob/{tag}/docs/cli.md)
- [Batch guide](https://github.com/cipherfall-tcg/pixel-forge/blob/{tag}/docs/batch.md)
- [First launch and troubleshooting](https://github.com/cipherfall-tcg/pixel-forge/blob/{tag}/docs/troubleshooting.md)

Mac apps and GUI disk images are Developer ID signed, notarized by Apple, and
include stapled tickets. Both Mac disk images passed mounted-volume and copied-app checks.
Windows packages are unsigned. SHA256SUMS.txt lists the package checksums;
release-info.json records the Mac notarization submissions and archive hashes.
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
