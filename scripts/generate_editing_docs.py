"""Capture actual editor dialogs, CLI output and public before/after examples."""

import json
import os
import subprocess
import sys
import time
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ["PIXEL_FORGE_RENDERER"] = "qt"

from PIL import Image, ImageDraw, ImageFont
from PySide6.QtWidgets import QApplication

from pixel_forge import editing, projects
from pixel_forge.edit_document import EditDocument
from pixel_forge.editor import BatchEditDialog, EditorDialog, PaletteDialog
from pixel_forge.gui import Window
from pixel_forge.model import Node, Workspace

ROOT = Path(__file__).resolve().parents[1]
SHOTS = ROOT / "docs/screenshots"


def wait(window):
    end = time.monotonic() + 60
    while window.process or getattr(window, "queue", []):
        app.processEvents()
        time.sleep(0.01)
        if time.monotonic() > end:
            raise RuntimeError("Worker timed out")
    app.processEvents()


if __name__ == "__main__":
    SHOTS.mkdir(exist_ok=True)
    app = QApplication([])
    window = Window()
    window.show()
    source = ROOT / "examples/robot.png"
    image = editing.load(source)
    window.load_images([str(source), str(ROOT / "examples/scene.png")])
    wait(window)
    window.grab().save(str(SHOTS / "workspace.png"))
    editor = EditorDialog(image, window)
    editor.show()
    app.processEvents()
    editor.set_ink((204, 0, 255, 128))
    editor.grab().save(str(SHOTS / "editor.png"))
    editor.operations.color.setText("#ffbd2e")
    editor.operations.width.setValue(2)
    editor.preview_operation()
    wait(editor)
    editor.grab().save(str(SHOTS / "outline-preview.png"))
    editor.discard_preview()
    editor.done(0)
    palette = PaletteDialog(image, window)
    wait(palette)
    palette.count.setValue(8)
    palette.suggest()
    wait(palette)
    palette.show()
    app.processEvents()
    palette.grab().save(str(SHOTS / "palette.png"))
    palette.done(0)
    batch = BatchEditDialog(image, window)
    batch.show()
    batch.controls.operation.setCurrentIndex(batch.controls.operation.findData("reduce_palette"))
    batch.controls.count.setValue(8)
    batch.preview()
    wait(batch)
    batch.grab().save(str(SHOTS / "batch-edit.png"))
    batch.done(0)
    # Public reusable mapping and a portable project with an editable draft.
    mapping = editing.suggest_palette(image, 8)
    (ROOT / "examples/palette.json").write_text(json.dumps(mapping, indent=2) + "\n")
    workspace = Workspace()
    workspace.source = source
    original = Node(source, "Original", image.size, preview=source)
    workspace.session.add(original)
    draft = EditDocument(image)
    draft.replace(editing.apply(image, "reduce_palette", {"mapping": mapping}))
    workspace.editor_drafts[original.id] = draft.state()
    projects.save_project(
        ROOT / "examples/editing-demo.pixelforge",
        [workspace],
        workspace.id,
        {"factor": 4, "limit": 16},
    )
    workspace.temp.cleanup()
    # Render actual CLI commands/output without requiring a desktop terminal.
    import tempfile

    transcript = []
    with tempfile.TemporaryDirectory(prefix="pixel-forge-docs-") as directory:
        out = Path(directory)
        for args in [
            ["palette", str(source), "--count", "8", "-o", str(out / "palette.json")],
            ["reduce-palette", str(source), "--mapping", str(out / "palette.json"), "-o", str(out)],
            [
                "add-outline",
                str(out / "robot.reduce-palette.png"),
                "--color",
                "#ffbd2e",
                "--width",
                "2",
                "-o",
                str(out),
            ],
            ["pixelpure", str(out / "robot.reduce-palette.add-outline.png"), "-o", str(out)],
        ]:
            result = subprocess.run(
                [sys.executable, "-m", "pixel_forge.cli", *args],
                check=True,
                capture_output=True,
                text=True,
            )

            def clean(text):
                return text.replace(str(source), "examples/robot.png").replace(str(out), "output")

            transcript.append("$ pixel-forge " + clean(" ".join(args)))
            transcript.extend(clean(result.stdout.strip()).splitlines())
        font_path = "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf"
        font = (
            ImageFont.truetype(font_path, 16)
            if Path(font_path).exists()
            else ImageFont.load_default()
        )
        lines = []
        for line in transcript:
            while len(line) > 110:
                lines.append(line[:110])
                line = "  " + line[110:]
            lines.append(line)
        terminal = Image.new("RGB", (1120, 50 + len(lines) * 27), "#0b1220")
        draw = ImageDraw.Draw(terminal)
        for index, line in enumerate(lines):
            draw.text(
                (20, 20 + index * 27),
                line,
                fill="#62e9ff" if line.startswith("$") else "#d8eeff",
                font=font,
            )
        terminal.save(SHOTS / "cli-edit.png")
    outputs = [
        ("Original", image),
        ("Gold outline", editing.apply(image, "add_outline", {"color": "#ffbd2e", "width": 2})),
        ("8 colors", editing.apply(image, "reduce_palette", {"mapping": mapping})),
    ]
    comparison = Image.new("RGB", (900, 350), "#101c2d")
    draw = ImageDraw.Draw(comparison)
    for index, (title, result) in enumerate(outputs):
        draw.text((index * 300 + 15, 10), title, fill="#d8eeff", font=font)
        result = result.resize((260, 260), Image.Resampling.NEAREST)
        backing = Image.new("RGBA", result.size, "#263347")
        backing = Image.alpha_composite(backing, result)
        comparison.paste(backing.convert("RGB"), (index * 300 + 20, 55))
    comparison.save(SHOTS / "edit-results.png")
    # Real completed edit chain in the main workspace.
    node = window.session.nodes[window.session.input]
    folder = Path(window.temp.name) / "docs-edit"
    folder.mkdir()
    target = folder / "robot.edited.png"
    editing.apply(image, "add_outline", {"color": "#ffbd2e", "width": 2}).save(target)
    window.enqueue(
        dict(kind="inspect", source=str(target), preview=str(folder / "preview.png")),
        dict(
            kind="edit",
            parent=node.id,
            method="add_outline",
            label="Gold outline",
            params={"width": 2, "color": "#ffbd2e"},
        ),
    )
    wait(window)
    window.use_input()
    window.set_effects(False)
    window.method_checks["pixelpure"].setChecked(True)
    window.generate()
    wait(window)
    window.choose("b")
    window.choose_output()
    app.processEvents()
    window.grab().save(str(SHOTS / "completed-chain.png"))
    window.project_dirty = False
    window.close()
    print("Editing screenshots, palette and portable example project generated")
