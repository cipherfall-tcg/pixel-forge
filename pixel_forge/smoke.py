"""Source and frozen-runtime smoke checks, including actual GUI worker launches."""

import os
import sys
import tempfile
import time
from pathlib import Path

from PIL import Image


def main():
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    os.environ["PIXEL_FORGE_RENDERER"] = "qt"
    from PySide6.QtWidgets import QApplication

    from .gui import Window
    from .runtime import node_binary
    from .smoke_result import emit

    app = QApplication.instance() or QApplication([])
    window = Window()
    window.show()
    # A bundled executable must not depend on system Python/Node lookup.
    old_path = os.environ.get("PATH", "")
    if getattr(sys, "frozen", False):
        assert node_binary() and "vendor" in node_binary(), "Bundled Node runtime missing"
        os.environ["PATH"] = ""

    def wait():
        deadline = time.monotonic() + 90
        while time.monotonic() < deadline:
            app.processEvents()
            if not window.process and not window.queue:
                app.processEvents()
                return
            time.sleep(0.01)
        raise RuntimeError("GUI worker timed out: " + window.status.text())

    try:
        with tempfile.TemporaryDirectory(prefix="pixel-forge-smoke-") as directory:
            folder = Path(directory)
            source = folder / "space name.png"
            image = Image.new("RGBA", (16, 16))
            image.paste((30, 140, 190, 255), (3, 3, 12, 12))
            image.save(source)
            window.load_image(str(source))
            wait()
            assert len(window.session.nodes) == 1, window.status.text()
            assert not window.windowIcon().isNull(), "Bundled application icon missing"
            assert not app.windowIcon().isNull(), "Application icon missing"
            assert not window.views[1].scene().items(), "Original must not be duplicated in B"
            root = window.session.input
            previous_events = window.progress_details.events_seen
            window.generate()
            wait()
            assert len(window.round_results) == 12, window.status.text() + str(window.failed)
            assert not window.failed, str(window.failed)
            assert window.progress_details.events_seen > previous_events, (
                "Effect progress events missing"
            )
            assert not window.progress_details.timer.isActive(), "Task timer still running"
            assert "Completed" in window.progress_details.text()
            first = window.round_results.copy()
            assert window.comparison, "Comparison should start without a Start button"
            window.choose("b")
            window.choose("tie")
            window.undo()
            window.comparison = None
            window.select_node(first[0])
            window.use_input()
            for method, checkbox in window.method_checks.items():
                checkbox.setChecked(method in ("pixelpure", "nearest_neighbor"))
            window.generate()
            wait()
            assert len(window.round_results) == 2
            window.select_node(first[0])
            exported = window.save_to(str(folder / "chosen.svg"))
            assert (
                exported
                and exported.read_bytes() == window.session.nodes[first[0]].path.read_bytes()
            )
            window.select_node(root)
            window.use_input()
            assert all(key in window.session.nodes for key in first)
            # Exercise independent workspaces and batch routing in every frozen package.
            first_workspace = window.workspace
            second_source = folder / "second.jpg"
            image.convert("RGB").save(second_source)
            window.load_image(str(second_source))
            wait()
            second_workspace = window.workspace
            assert len(window.workspaces) == 2
            window.generate_batch()
            window.activate_workspace(first_workspace.id)
            wait()
            assert len(first_workspace.round_results) == 2
            assert len(second_workspace.round_results) == 2
            assert all(
                n.parent == second_workspace.session.input
                for n in second_workspace.session.nodes.values()
                if n.parent
            )
            window.choose_output()
            window.activate_workspace(second_workspace.id)
            window.choose_output()
            exports = folder / "batch-exports"
            exports.mkdir()
            report = window.export_workspaces(list(window.workspaces.values()), exports, "chosen")
            assert report == "Saved 2 outputs.", report
            window.activate_workspace(first_workspace.id)
            screenshot = os.environ.get("PIXEL_FORGE_SCREENSHOT")
            if screenshot:
                app.processEvents()
                window.grab().save(screenshot)
            from .editing import apply
            from .editor import EditorDialog

            editor = EditorDialog(image, window)
            editor.document.replace(
                apply(image, "color_swap", {"color": "#1e8cbe", "replacement": "#cc00ff"})
            )
            editor.document.undo()
            assert editor.document.image.tobytes() == image.tobytes()
            editor.document.redo()
            window.workspace.editor_drafts[window.session.selected] = editor.document.state()
            editor.done(0)
            project = folder / "frozen-project.pixelforge"
            assert window.write_project(project), "Packaged project save failed"
            assert window.open_project_path(project), "Packaged project open failed"
            assert window.workspace.editor_drafts, "Editing draft was lost"
            from . import recipes

            recipe_file = folder / "recipes.json"
            steps = [
                {"method": "nearest_neighbor", "params": {"scale": 2}},
                {"method": "pixelpure", "params": {}},
            ]
            recipes.update("Smoke chain", steps, path=recipe_file)
            window.run_recipe(
                "Smoke chain",
                recipes.load(recipe_file)["Smoke chain"],
                list(window.workspaces.values()),
            )
            wait()
            for workspace in window.workspaces.values():
                assert not workspace.failed, str(workspace.failed)
                assert recipes.capture(workspace.session, workspace.chosen)[-2:] == steps
            from PySide6.QtCore import QTimer

            text_errors = []

            def add_lettering():
                dialog = window.active_editor[2]
                try:
                    dialog.brush_size.setValue(3)
                    before = dialog.document.image.copy()
                    dialog.canvas.draw((2, 2))
                    dialog.document.commit(before)
                    dialog.canvas.selection = (1, 1, 4, 4)
                    assert dialog.copy_selection()
                    dialog.canvas.selection = (6, 6, 9, 9)
                    dialog.paste_selection()
                    assert dialog.document.image.getpixel((7, 7)) == (0, 0, 0, 255)
                    dialog.text_panel.add()
                    dialog.text_panel.text.setPlainText("PF")
                    dialog.text_panel.fields["size"].setValue(4)
                    dialog.text_panel.fields["x"].setValue(2)
                    dialog.text_panel.fields["y"].setValue(2)
                    dialog.deselect()
                    dialog.transform_artwork("rotate_cw")
                    dialog.finish()
                except Exception as error:
                    text_errors.append(str(error))
                    dialog.done(0)

            QTimer.singleShot(0, add_lettering)
            window.edit_image()
            wait()
            assert not text_errors, str(text_errors)
            layered = window.session.selected
            assert window.workspace.layer_documents[layered]["text_layers"]
            assert window.write_project(project)
            assert window.open_project_path(project)
            assert window.workspace.layer_documents[layered]["text_layers"][0]["text"] == "PF"
            assert window.workspace.layer_documents[layered]["text_layers"][0]["basis"] == [
                0,
                1,
                -1,
                0,
            ]
            from .printing import PrintSpec

            spec = PrintSpec(dpi=72)
            asset = window.print_asset(window.workspace, window.session.nodes[layered])
            for output_format in ("png", "pdf"):
                window.enqueue(
                    dict(
                        kind="print-export",
                        source=asset["source"],
                        assets=[asset],
                        target=str(folder / ("print." + output_format)),
                        format=output_format,
                        spec=spec.state(),
                        max_mp=16,
                    ),
                    dict(kind="export", label="Print " + output_format),
                )
            wait()
            assert (folder / "print.pdf").read_bytes().startswith(b"%PDF")
            with Image.open(folder / "print.png") as printed:
                assert printed.size == spec.pixels
            result = dict(
                ok=True,
                editing=True,
                projects=True,
                recipes=True,
                text_layers=True,
                print_exports=True,
                editor_tools=True,
                per_effect_progress=True,
                product="gui",
                methods=12,
                branching=True,
                automatic_review=True,
                application_icon=True,
                multi_file=True,
                batch_export=True,
                export=True,
                frozen=bool(getattr(sys, "frozen", False)),
            )
            emit(result)
        return 0
    finally:
        window.project_dirty = False
        window.close()
        app.processEvents()
        os.environ["PATH"] = old_path
