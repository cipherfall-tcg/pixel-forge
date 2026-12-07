"""Exercise updater HTTPS inside the frozen GUI, without build-host CA paths."""

import json
import os
import subprocess
import tempfile
from pathlib import Path

from .build import paths
from .package_layout import executable


def main():
    stage, _ = paths("gui")
    import platform

    system = {"Darwin": "macos", "Linux": "linux", "Windows": "windows"}[platform.system()]
    entry = executable(stage, "gui", system)
    with tempfile.TemporaryDirectory(prefix="pixel-forge-update-tls-") as directory:
        folder = Path(directory)
        result = folder / "result.json"
        env = dict(
            os.environ,
            SSL_CERT_FILE=str(folder / "no-host-ca.pem"),
            SSL_CERT_DIR=str(folder / "no-host-ca-directory"),
            QT_QPA_PLATFORM="offscreen",
        )
        subprocess.run(
            [str(entry), "--update-network-probe", "--smoke-result-file", str(result)],
            env=env,
            cwd=folder,
            check=True,
            timeout=120,
        )
        record = json.loads(result.read_text())
        if record.get("product") != "gui" or not all(
            record.get(key) is True
            for key in (
                "ok",
                "frozen",
                "bundled_ca_verified",
                "release_api_tls_verified",
                "download_tls_verified",
            )
        ):
            raise RuntimeError("Frozen updater HTTPS probe did not pass")
        (Path(__file__).resolve().parents[1] / "dist/update-network-check.json").write_text(
            json.dumps(record, indent=2) + "\n"
        )
        print(json.dumps(record))


if __name__ == "__main__":
    main()
