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
            window.generate()
            wait()
            assert len(window.round_results) == 12, window.status.text() + str(window.failed)
            assert not window.failed, str(window.failed)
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
            result = dict(
                ok=True,
                editing=True,
                projects=True,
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
