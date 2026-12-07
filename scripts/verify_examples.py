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
    run("palette", source, "--count", 8, "-o", output / "palette.json")
    run("reduce-palette", source, "--mapping", output / "palette.json", "-o", output)
    run(
        "add-outline",
        output / "robot.reduce-palette.png",
        "--color",
        "#ffbd2e",
        "--width",
        2,
        "-o",
        output,
    )
    run("pixelpure", output / "robot.reduce-palette.add-outline.png", "-o", output)
    run(
        "remove-background",
        root / "examples/scene.jpg",
        "--color",
        "#1b3850",
        "--tolerance",
        10,
        "-o",
        output,
    )
    from pixel_forge.projects import load_project

    documents, active, settings = load_project(root / "examples/editing-demo.pixelforge")
    assert documents and active and documents[0].editor_drafts
    for workspace in documents:
        workspace.temp.cleanup()
print("Documentation examples passed")
