"""Smoke-test results also work with windowed executables that have no stdout."""

import json
import os
import sys
from pathlib import Path


def emit(result):
    target = os.environ.get("PIXEL_FORGE_SMOKE_RESULT")
    if "--smoke-result-file" in sys.argv:
        index = sys.argv.index("--smoke-result-file")
        target = sys.argv[index + 1]
    if target:
        Path(target).write_text(json.dumps(result) + "\n", encoding="utf-8")
    if sys.stdout is not None:
        print(json.dumps(result), flush=True)
