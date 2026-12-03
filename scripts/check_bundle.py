"""Test a freshly extracted distribution, outside the source/development runtime."""

import hashlib
import json
import os
import platform
import subprocess
import tarfile
import tempfile
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main():
    archives = list((ROOT / "dist/releases").glob("*"))
    assert len(archives) == 1, "Expected exactly one package for this native build"
    archive = archives[0]
    with tempfile.TemporaryDirectory(prefix="pixel-forge extracted ") as directory:
        folder = Path(directory)
        if platform.system() == "Darwin":
            subprocess.run(["ditto", "-x", "-k", str(archive), str(folder)], check=True)
        elif archive.name.endswith(".tar.gz"):
            with tarfile.open(archive) as source:
                source.extractall(folder, filter="data")
        else:
            with zipfile.ZipFile(archive) as source:
                source.extractall(folder)
        stage = next(p for p in folder.iterdir() if p.is_dir() and p.name != "__MACOSX")
        if platform.system() == "Darwin":
            base = stage / "Pixel Forge.app/Contents/MacOS"
        else:
            base = stage
        suffix = ".exe" if platform.system() == "Windows" else ""
        env = dict(os.environ, QT_QPA_PLATFORM="offscreen", PIXEL_FORGE_RENDERER="qt")
        result = subprocess.run(
            [str(base / ("pixel-forge" + suffix)), "--self-test"],
            env=env,
            check=True,
            capture_output=True,
            text=True,
            timeout=180,
            cwd=folder,
        )
        record = json.loads(result.stdout.strip().splitlines()[-1])
        assert record["frozen"]
        record["archive"] = archive.name
        record["sha256"] = hashlib.sha256(archive.read_bytes()).hexdigest()
        (ROOT / "dist/bundle-check.json").write_text(
            json.dumps(record, indent=2) + "\n", encoding="utf-8"
        )
        print(json.dumps(record))


if __name__ == "__main__":
    main()
