"""Stable GitHub GUI updates; stage and verify before handing off installation."""

import hashlib
import json
import os
import platform
import re
import shlex
import shutil
import ssl
import stat
import subprocess
import sys
import tarfile
import tempfile
import urllib.request
import zipfile
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from urllib.parse import urlsplit

import certifi

REPOSITORY = "cipherfall-tcg/pixel-forge"
RELEASES_URL = f"https://github.com/{REPOSITORY}/releases"
API_URL = f"https://api.github.com/repos/{REPOSITORY}/releases/latest"
MAX_DOWNLOAD = 700 * 1024 * 1024
MAX_EXTRACTED = 3 * 1024 * 1024 * 1024


def version_key(version):
    match = re.fullmatch(r"v?(\d+)\.(\d+)\.(\d+)(?:-([A-Za-z0-9.-]+))?", version)
    if not match:
        raise ValueError("Unrecognized release version")
    major, minor, patch, prerelease = match.groups()
    return (int(major), int(minor), int(patch), prerelease is None)


def target_name(system=None, machine=None):
    system = system or sys.platform
    machine = (machine or platform.machine()).lower()
    if system == "darwin" and machine in ("arm64", "aarch64", "x86_64", "amd64"):
        return "macos-" + ("arm64" if machine in ("arm64", "aarch64") else "x64")
    if machine in ("x86_64", "amd64") and system in ("win32", "linux"):
        return "windows-x64" if system == "win32" else "linux-x64"
    raise RuntimeError("No automatic update package is available for this OS and CPU")


@dataclass(frozen=True)
class Release:
    version: str
    name: str
    url: str
    digest: str
    size: int


def release_from_json(data, current, target):
    if data.get("draft") or data.get("prerelease"):
        return None
    tag = data["tag_name"]
    if not re.fullmatch(r"v\d+\.\d+\.\d+", tag):
        raise ValueError("Expected a stable version tag")
    if version_key(tag) <= version_key(current):
        return None
    suffix = ".tar.gz" if target.startswith("linux-") else ".zip"
    name = f"pixel-forge-gui-{tag}-{target}{suffix}"
    assets = [a for a in data.get("assets", []) if a.get("name") == name]
    if len(assets) != 1:
        raise RuntimeError("This release has no matching GUI download")
    asset = assets[0]
    url = asset["browser_download_url"]
    if url != f"{RELEASES_URL}/download/{tag}/{name}":
        raise ValueError("Unexpected update download URL")
    digest = asset.get("digest", "")
    if not re.fullmatch(r"sha256:[0-9a-f]{64}", digest):
        raise ValueError("The release is missing its SHA-256 download digest")
    size = asset["size"]
    if not isinstance(size, int) or not 0 < size <= MAX_DOWNLOAD:
        raise ValueError("Invalid update download size")
    return Release(tag[1:], name, url, digest[7:], size)


def tls_context():
    # Frozen Python can retain certificate paths from the build host. Add a
    # bundled root set while retaining any usable OS/default trust configuration.
    context = ssl.create_default_context()
    context.load_verify_locations(cafile=certifi.where())
    return context


def request(url, *, token=None):
    request = urllib.request.Request(url, headers={"User-Agent": "Pixel-Forge-Updater"})
    if token:
        if url != API_URL:
            raise ValueError("API credentials cannot be sent to download hosts")
        # CI's optional API credential must never follow a redirect or be used
        # for asset downloads. Normal GUI checks do not supply any credential.
        request.add_unredirected_header("Authorization", "Bearer " + token)
    return urllib.request.urlopen(
        request,
        timeout=30,
        context=tls_context(),
    )


def error_message(error):
    reason = getattr(error, "reason", error)
    if isinstance(reason, ssl.SSLCertVerificationError):
        return (
            "The secure update connection could not be verified. "
            "Use View GitHub releases to download and replace the app manually, then retry. "
            "Your installed app is unchanged. Details: " + str(reason)
        )
    return str(error)


def check_latest(current, *, api_token=None):
    response = request(API_URL, token=api_token) if api_token else request(API_URL)
    with response:
        payload = response.read(2 * 1024 * 1024 + 1)
    if len(payload) > 2 * 1024 * 1024:
        raise ValueError("Release response too large")
    return release_from_json(json.loads(payload), current, target_name())


def install_location():
    if not getattr(sys, "frozen", False):
        raise RuntimeError("Automatic installation is only available in packaged GUI downloads")
    exe = Path(sys.executable).absolute()
    if sys.platform == "darwin":
        target = exe.parents[2]
        if target.name != "Pixel Forge.app" or "/AppTranslocation/" in str(target):
            raise RuntimeError("Move Pixel Forge.app to Applications before updating")
        if str(target).startswith("/Volumes/"):
            raise RuntimeError("Move Pixel Forge.app off the disk image before updating")
    else:
        target = exe.parent
        if not re.fullmatch(
            r"pixel-forge-gui-v[0-9A-Za-z.+-]+|PixelForgeGUI|Pixel Forge", target.name
        ):
            raise RuntimeError(
                "Keep the app in its own extracted pixel-forge-gui folder before updating"
            )
        if not (target / "build-info.json").is_file():
            raise RuntimeError("Extract the complete GUI download before updating")
    if target.is_symlink() or not target.is_dir():
        raise RuntimeError("The app installation must be a real directory")
    # Test actual parent write access without changing the installed app.
    with tempfile.TemporaryDirectory(prefix=".pixel-forge-write-", dir=target.parent):
        pass
    return target


def safe_member(name):
    path = PurePosixPath(name)
    if not name or "\\" in name or ":" in name or path.is_absolute() or ".." in path.parts:
        raise ValueError("Unsafe path in update archive")
    return path


def extract_archive(archive, destination):
    """Reject traversal, special files, escaping links and extraction bombs."""
    destination.mkdir()
    if archive.name.endswith(".tar.gz"):
        with tarfile.open(archive) as source:
            members = source.getmembers()
            if len(members) > 100000 or sum(m.size for m in members) > MAX_EXTRACTED:
                raise ValueError("Update archive is too large")
            for member in members:
                safe_member(member.name)
                if not (member.isfile() or member.isdir() or member.issym()):
                    raise ValueError("Unsupported archive entry")
                if member.issym():
                    safe_member(str(PurePosixPath(member.name).parent / member.linkname))
            source.extractall(destination, filter="data")
    else:
        with zipfile.ZipFile(archive) as source:
            entries = source.infolist()
            if len(entries) > 100000 or sum(e.file_size for e in entries) > MAX_EXTRACTED:
                raise ValueError("Update archive is too large")
            # Mac framework symlinks can contain .. while remaining within the archive.
            # Validate their resolved archive-relative destination before ditto runs.
            for entry in entries:
                safe_member(entry.filename)
                mode = entry.external_attr >> 16
                if stat.S_ISLNK(mode):
                    link = source.read(entry).decode("utf-8")
                    if link.startswith("/") or "\\" in link or ":" in link:
                        raise ValueError("Unsafe archive symlink")
                    resolved = (destination / entry.filename).parent.joinpath(link).resolve()
                    if not resolved.is_relative_to(destination.resolve()):
                        raise ValueError("Archive symlink escapes its destination")
                elif mode and stat.S_IFMT(mode) not in (0, stat.S_IFREG, stat.S_IFDIR):
                    raise ValueError("Unsupported archive entry")
            # Never allow files written through an archive symlink (even an internal one).
            links = {e.filename.rstrip("/") for e in entries if stat.S_ISLNK(e.external_attr >> 16)}
            for entry in entries:
                if any(str(p) in links for p in PurePosixPath(entry.filename).parents):
                    raise ValueError("Archive entry traverses a symlink")
            link_targets = {
                e.filename.rstrip("/"): source.read(e).decode("utf-8")
                for e in entries
                if e.filename.rstrip("/") in links
            }
            for link in links:
                parts = list(PurePosixPath(link).parts)
                resolved = []
                expansions = 0
                while parts:
                    part = parts.pop(0)
                    if part == "..":
                        if not resolved:
                            raise ValueError("Archive symlink escapes its destination")
                        resolved.pop()
                    elif part != ".":
                        resolved.append(part)
                        key = "/".join(resolved)
                        if key in link_targets:
                            expansions += 1
                            if expansions > 40:
                                raise ValueError("Cyclic archive symlink")
                            resolved.pop()
                            parts = list(PurePosixPath(link_targets[key]).parts) + parts
            if sys.platform == "darwin":
                subprocess.run(
                    ["/usr/bin/ditto", "-x", "-k", str(archive), str(destination)],
                    check=True,
                    capture_output=True,
                    timeout=180,
                )
            else:
                if links:
                    raise ValueError("Symlinks are not supported in this package")
                source.extractall(destination)


def verify_mac(app, installed):
    def team(path):
        result = subprocess.run(
            ["/usr/bin/codesign", "-dv", "--verbose=4", str(path)],
            check=True,
            capture_output=True,
            text=True,
            timeout=60,
        )
        match = re.search(r"^TeamIdentifier=([A-Z0-9]{10})$", result.stderr, re.M)
        if not match:
            raise RuntimeError("Missing Developer ID team")
        return match[1]

    subprocess.run(
        ["/usr/bin/codesign", "--verify", "--deep", "--strict", str(app)],
        check=True,
        capture_output=True,
        timeout=120,
    )
    if team(app) != team(installed):
        raise RuntimeError("Update is signed by a different Apple developer")
    subprocess.run(
        ["/usr/sbin/spctl", "--assess", "--type", "execute", str(app)],
        check=True,
        capture_output=True,
        timeout=120,
    )


def prepare_update(release, target, progress=lambda done, total: None, canceled=lambda: False):
    folder = Path(tempfile.mkdtemp(prefix=".pixel-forge-update-", dir=target.parent))
    try:
        archive = folder / release.name
        digest = hashlib.sha256()
        count = 0
        with request(release.url) as response, archive.open("wb") as output:
            if urlsplit(response.url).scheme != "https":
                raise ValueError("Update redirect is not HTTPS")
            while chunk := response.read(1024 * 1024):
                if canceled():
                    raise RuntimeError("Download canceled")
                count += len(chunk)
                if count > release.size:
                    raise ValueError("Download exceeds expected size")
                output.write(chunk)
                digest.update(chunk)
                progress(count, release.size)
        if count != release.size or digest.hexdigest() != release.digest:
            raise ValueError("Update download failed SHA-256 verification")
        if canceled():
            raise RuntimeError("Download canceled")
        extracted = folder / "extracted"
        extract_archive(archive, extracted)
        roots = [p for p in extracted.iterdir() if p.name != "__MACOSX"]
        if len(roots) != 1 or not roots[0].is_dir():
            raise ValueError("Unexpected update archive layout")
        package = roots[0]
        info = json.loads((package / "build-info.json").read_text())
        if (info.get("product"), info.get("version")) != ("gui", release.version):
            raise ValueError("Update package version or product mismatch")
        if str(info.get("platform")) + "-" + str(info.get("architecture")) != target_name():
            raise ValueError("Update package platform mismatch")
        staged = package / "Pixel Forge.app" if sys.platform == "darwin" else package
        entry = staged / (
            "Contents/MacOS/pixel-forge-gui"
            if sys.platform == "darwin"
            else "pixel-forge-gui.exe"
            if sys.platform == "win32"
            else "pixel-forge-gui"
        )
        if not entry.is_file():
            raise ValueError("GUI executable missing from update")
        if sys.platform == "darwin":
            verify_mac(staged, target)
        result_file = folder / "probe.json"
        result = subprocess.run(
            [str(entry), "--update-probe", "--smoke-result-file", str(result_file)],
            cwd=staged,
            env=clean_environment(),
            capture_output=True,
            timeout=60,
        )
        if result.returncode or not result_file.is_file():
            raise RuntimeError("The downloaded app could not start; current app is unchanged")
        probe = json.loads(result_file.read_text())
        if probe != {"product": "gui", "version": release.version, "frozen": True}:
            raise RuntimeError("The downloaded app did not confirm its version")
        archive.unlink()
        return folder, staged
    except Exception:
        shutil.rmtree(folder, ignore_errors=True)
        raise


def installer_script(target, staged, pid, windows=False, folder=None):
    """External OS interpreter outlives the app; all paths are quoted as literals."""
    folder = folder or staged.parent
    backup = target.with_name(target.name + ".previous-" + folder.name)
    log = folder / "install.log"
    if windows:

        def q(path):
            return "'" + str(path).replace("'", "''") + "'"

        return f"""$ErrorActionPreference = 'Stop'
$target = {q(target)}; $staged = {q(staged)}; $backup = {q(backup)}
try {{
  Wait-Process -Id {pid} -Timeout 120 -ErrorAction SilentlyContinue
  if (Get-Process -Id {pid} -ErrorAction SilentlyContinue) {{ throw 'App did not exit' }}
  if (Test-Path -LiteralPath $backup) {{ throw 'Previous backup already exists' }}
  Move-Item -LiteralPath $target -Destination $backup
  try {{
    Move-Item -LiteralPath $staged -Destination $target
    $probe = {q(folder / "installed-probe.json")}
    $process = Start-Process -FilePath (Join-Path $target 'pixel-forge-gui.exe') -ArgumentList @('--update-probe', '--smoke-result-file', ('"' + $probe + '"')) -WorkingDirectory $target -Wait -PassThru
    if ($process.ExitCode -ne 0 -or !(Test-Path -LiteralPath $probe)) {{ throw 'Updated app could not start' }}
    Start-Process -FilePath (Join-Path $target 'pixel-forge-gui.exe') -WorkingDirectory $target
  }} catch {{
    if (Test-Path -LiteralPath $target) {{ Move-Item -LiteralPath $target -Destination $staged }}
    Move-Item -LiteralPath $backup -Destination $target
    Start-Process -FilePath (Join-Path $target 'pixel-forge-gui.exe') -WorkingDirectory $target
    throw
  }}
}} catch {{ $_ | Out-File -LiteralPath {q(log)}; exit 1 }}
"""

    def q(path):
        return shlex.quote(str(path))

    restart = (
        "/usr/bin/open " + q(target)
        if sys.platform == "darwin"
        else q(target / "pixel-forge-gui") + " >/dev/null 2>&1 &"
    )
    return f"""#!/bin/sh
exec >>{q(log)} 2>&1
count=0
while kill -0 {pid} 2>/dev/null; do
  count=$((count + 1)); [ "$count" -lt 120 ] || exit 1
  sleep 1
done
[ ! -e {q(backup)} ] || exit 1
mv {q(target)} {q(backup)} || exit 1
if mv {q(staged)} {q(target)}; then
  entry={q(target / ("Contents/MacOS/pixel-forge-gui" if sys.platform == "darwin" else "pixel-forge-gui"))}
  if "$entry" --update-probe --smoke-result-file {q(folder / "installed-probe.json")} && [ -s {q(folder / "installed-probe.json")} ]; then
    {restart}
    exit 0
  fi
  mv {q(target)} {q(staged)} || exit 1
fi
mv {q(backup)} {q(target)} || exit 1
{restart}
exit 1
"""


def launch_installer(target, staged, folder):
    import psutil

    for process in psutil.process_iter(["pid", "exe"]):
        if process.info["pid"] == os.getpid() or not process.info["exe"]:
            continue
        if Path(process.info["exe"]).is_relative_to(target):
            raise RuntimeError("Close other Pixel Forge windows before installing the update")
    windows = sys.platform == "win32"
    script = folder / ("install.ps1" if windows else "install.sh")
    script.write_text(
        installer_script(target, staged, os.getpid(), windows, folder), encoding="utf-8"
    )
    environment = clean_environment()
    if windows:
        subprocess.Popen(
            [
                "powershell.exe",
                "-NoProfile",
                "-NonInteractive",
                "-ExecutionPolicy",
                "Bypass",
                "-File",
                str(script),
            ],
            cwd=folder,
            env=environment,
            creationflags=subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
    else:
        subprocess.Popen(
            ["/bin/sh", str(script)],
            cwd=folder,
            env=environment,
            start_new_session=True,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )


def clean_environment():
    environment = {
        key: value
        for key, value in os.environ.items()
        if not key.startswith(("_PYI_", "PYINSTALLER_"))
    }
    environment["PYINSTALLER_RESET_ENVIRONMENT"] = "1"
    # PyInstaller changes loader search paths; external programs and a new runtime
    # must not load libraries from the version being replaced.
    for name in ("LD_LIBRARY_PATH", "DYLD_LIBRARY_PATH"):
        original = environment.pop(name + "_ORIG", None)
        if original is None:
            environment.pop(name, None)
        else:
            environment[name] = original
    return environment
