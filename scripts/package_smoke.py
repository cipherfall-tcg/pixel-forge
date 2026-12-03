"""Exercise a packaged entry point without relying on a windowed app's stdout."""

import json
import os
import subprocess
import tempfile
from pathlib import Path


def run_smoke(executable, product, *, cwd=None):
    with tempfile.TemporaryDirectory(prefix="pixel-forge-smoke-result-") as directory:
        result_path = Path(directory) / "result.json"
        env = dict(os.environ, QT_QPA_PLATFORM="offscreen", PIXEL_FORGE_RENDERER="qt")
        result = subprocess.run(
            [str(executable), "--self-test", "--smoke-result-file", str(result_path)],
            env=env,
            cwd=cwd,
            check=True,
            capture_output=True,
            text=True,
            timeout=180,
        )
        if not result_path.is_file():
            raise RuntimeError(
                "Package smoke test did not produce a result: "
                + result.stdout[-1000:]
                + result.stderr[-1000:]
            )
        record = json.loads(result_path.read_text())
        if not record.get("ok") or not record.get("frozen") or record.get("product") != product:
            raise RuntimeError("Packaged smoke test failed or ran the wrong product")
        return record
