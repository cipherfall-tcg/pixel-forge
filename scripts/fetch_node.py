"""Download the pinned official Node runtime after SHA-256 verification."""

import hashlib
import io
import platform
import tarfile
import urllib.request
import zipfile
from pathlib import Path

VERSION = "22.23.3"


def fetch(root):
    root = Path(root)
    system = {"Linux": "linux", "Darwin": "darwin", "Windows": "win"}[platform.system()]
    architecture = "arm64" if platform.machine().lower() in ("arm64", "aarch64") else "x64"
    extension = "zip" if system == "win" else "tar.gz"
    stem = f"node-v{VERSION}-{system}-{architecture}"
    filename = f"{stem}.{extension}"
    base = f"https://nodejs.org/dist/v{VERSION}/"
    checksums = urllib.request.urlopen(base + "SHASUMS256.txt", timeout=60).read().decode()
    expected = next(
        line.split()[0] for line in checksums.splitlines() if line.split()[-1] == filename
    )
    data = urllib.request.urlopen(base + filename, timeout=120).read()
    if hashlib.sha256(data).hexdigest() != expected:
        raise RuntimeError("Node checksum mismatch")
    target = root / "vendor/node"
    target.mkdir(parents=True, exist_ok=True)
    names = ["node.exe", "LICENSE"] if system == "win" else ["bin/node", "LICENSE"]
    if extension == "zip":
        archive = zipfile.ZipFile(io.BytesIO(data))
        for name in names:
            (target / Path(name).name).write_bytes(archive.read(stem + "/" + name))
    else:
        archive = tarfile.open(fileobj=io.BytesIO(data))
        for name in names:
            stream = archive.extractfile(stem + "/" + name)
            if stream is None:
                raise RuntimeError("Node archive missing " + name)
            (target / Path(name).name).write_bytes(stream.read())
        (target / "node").chmod(0o755)
    (target / "VERSION").write_text(VERSION + "\n", encoding="utf-8")
    return target


if __name__ == "__main__":
    print(fetch(Path(__file__).resolve().parents[1]))
