"""Execute documentation commands against public fixtures, in temporary output."""

import subprocess
import sys
import tempfile
from pathlib import Path

root = Path(__file__).resolve().parents[1]
with tempfile.TemporaryDirectory() as directory:
    output = Path(directory)
    source = root / "examples/robot.png"

    def run(*args):
        subprocess.run([sys.executable, "-m", "pixel_forge.cli", *map(str, args)], check=True)

    run("pixelpure", source, "-o", output)
    run("nearest-neighbor", output / "robot.pixelpure.svg", "--scale", 4, "-o", output)
    run("smooth", output / "robot.pixelpure.nnup.svg", "-o", output)
    run("render", output / "robot.pixelpure.nnup.smooth.svg", "--scale", 1, "-o", output)
    run("compare", source, "--scale", 4, "-o", output / "compare")
    assert (output / "compare/robot.png/index.html").is_file()
print("Documentation examples passed")
