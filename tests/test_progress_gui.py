import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from PIL import Image
from PySide6.QtCore import QProcess
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from pixel_forge.editor import BatchEditDialog, EditorDialog, PaletteDialog
from pixel_forge.gui import Window
from pixel_forge.printing import PrintSpec
from pixel_forge.progress_ui import ProgressDetails, WorkerFeedback, duration

app = QApplication.instance() or QApplication([])


def until(predicate, timeout=15):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        app.processEvents()
        if predicate():
            return
        QTest.qWait(10)
    raise AssertionError("Timed out waiting for processing")


class ProgressGuiTests(unittest.TestCase):
    def test_timing_stage_counts_freeze_and_restart(self):
        now = [10.0]
        details = ProgressDetails(clock=lambda: now[0])
        self.addCleanup(details.close)
        details.begin("image.png · effect")
        now[0] = 12
        details.update_progress(dict(stage="Scaling"))
        now[0] = 17
        details.refresh()
        self.assertIn("Elapsed 00:07 · stage 00:05", details.text())
        details.update_progress(dict(stage="Scaling", completed=4, total=8, unit="rows"))
        self.assertIn("4/8 rows", details.text())
        self.assertIn("stage 00:05", details.text())
        details.finish("Canceled")
        text = details.text()
        now[0] = 99
        details.update_progress(dict(stage="Late event"))
        self.assertEqual(details.text(), text)
        self.assertFalse(details.timer.isActive())
        details.begin("Next task")
        self.assertIn("Elapsed 00:00", details.text())
        self.assertNotIn("4/8", details.text())
        details.finish("Completed")
        self.assertEqual(duration(3661), "1:01:01")

    def test_live_event_arrives_before_result_and_timer_runs_during_silence(self):
        with tempfile.TemporaryDirectory() as directory:
            gate = Path(directory) / "continue"
            process = QProcess()
            details = ProgressDetails()
            self.addCleanup(details.close)
            self.addCleanup(process.waitForFinished, 3000)
            self.addCleanup(process.kill)
            now = [0.0]
            details.clock = lambda: now[0]
            feedback = WorkerFeedback(process, {}, details, "Controlled effect")
            script = (
                "import json,sys,time; from pathlib import Path\n"
                "print(json.dumps(dict(event='progress',stage='Tracing curves')),flush=True)\n"
                "gate=Path(sys.argv[1])\n"
                "while not gate.exists(): time.sleep(0.01)\n"
                "print(json.dumps(dict(ok=True,path='done')),end='',flush=True)\n"
            )
            process.start(sys.executable, ["-u", "-c", script, str(gate)])
            until(lambda: details.stage == "Tracing curves")
            self.assertEqual(process.state(), QProcess.ProcessState.Running)
            self.assertIsNone(feedback.decoder.result)
            now[0] = 5
            QTest.qWait(300)
            self.assertIn("Elapsed 00:05", details.text())
            gate.touch()
            until(lambda: process.state() == QProcess.ProcessState.NotRunning)
            self.assertEqual(feedback.result(process.exitCode())["path"], "done")
            self.assertIn("Completed", details.text())
            self.assertFalse(details.timer.isActive())
            details.begin("New task")
            feedback.progress(dict(stage="Obsolete worker"))
            feedback.stop()
            self.assertEqual(details.stage, "Starting worker")
            self.assertTrue(details.timer.isActive())
            details.finish("Canceled")

    def test_missing_result_and_worker_error_stop_timer(self):
        for output, message in [
            (b"", "without a result"),
            (b'{"ok":false,"error":"conversion broke"}\n', "conversion broke"),
            (b'{"ok":true}\n', "exited with code 1"),
        ]:
            process = QProcess()
            details = ProgressDetails()
            self.addCleanup(details.close)
            feedback = WorkerFeedback(process, {}, details, "Broken effect")
            feedback.decoder.feed(output)
            with self.assertRaisesRegex(ValueError, message):
                feedback.result(1)
            self.assertIn("Failed", details.text())
            self.assertFalse(details.timer.isActive())

    def test_dialog_worker_surfaces_receive_events(self):
        image = Image.new("RGBA", (8, 8), "blue")
        for dialog_type in (EditorDialog, BatchEditDialog, PaletteDialog):
            dialog = dialog_type(image)
            try:
                if isinstance(dialog, EditorDialog):
                    dialog.preview_operation()
                elif isinstance(dialog, BatchEditDialog):
                    dialog.preview()
                until(lambda: dialog.process is None)
                self.assertGreater(dialog.progress_details.events_seen, 0, dialog_type.__name__)
                self.assertIn("Completed", dialog.progress_details.text())
                self.assertFalse(dialog.progress_details.timer.isActive())
                if isinstance(dialog, PaletteDialog):
                    before = dialog.progress_details.events_seen
                    dialog.suggest()
                    until(lambda: dialog.process is None)
                    self.assertGreater(dialog.progress_details.events_seen, before)
            finally:
                dialog.done(0)
                dialog.temp.cleanup()
                app.processEvents()

    def test_main_queue_failure_to_start_cancel_and_retry(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "source.png"
            Image.new("RGBA", (8, 8), "red").save(source)
            window = Window()
            try:
                window.load_image(str(source))
                until(lambda: window.process is None and not window.queue)
                self.assertGreater(window.progress_details.events_seen, 0)
                for method, checkbox in window.method_checks.items():
                    checkbox.setChecked(method == "pixelpure")
                with patch(
                    "pixel_forge.gui.worker_command", return_value=[str(source / "missing")]
                ):
                    window.generate()
                    until(lambda: window.process is None and not window.queue)
                self.assertIn("Failed", window.progress_details.text())
                self.assertFalse(window.progress_details.timer.isActive())
                window.retry()
                until(lambda: window.process is None and not window.queue)
                self.assertIn("Completed", window.progress_details.text())
                self.assertFalse(window.failed)
                # A silent, controlled process keeps cancel deterministic.
                with patch(
                    "pixel_forge.gui.worker_command",
                    return_value=[sys.executable, "-c", "import time; time.sleep(60)"],
                ):
                    window.session.cache.clear()
                    window.generate()
                    until(lambda: window.process is not None)
                    window.cancel()
                self.assertIn("Canceled", window.progress_details.text())
                self.assertFalse(window.progress_details.timer.isActive())
            finally:
                window.project_dirty = False
                window.close()
                app.processEvents()

    def test_recipe_step_titles_and_export_stages_with_pdf_card_counts(self):
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory)
            source = folder / "source.png"
            Image.new("RGBA", (8, 8), "red").save(source)
            window = Window()
            try:
                window.load_image(str(source))
                until(lambda: window.process is None and not window.queue)
                with patch.object(
                    window.progress_details, "begin", wraps=window.progress_details.begin
                ) as begin:
                    window.run_recipe(
                        "Cards",
                        [
                            dict(method="nearest_neighbor", params=dict(scale=2)),
                            dict(method="pixelpure", params={}),
                        ],
                        [window.workspace],
                    )
                    until(lambda: window.process is None and not window.queue)
                titles = [call.args[0] for call in begin.call_args_list]
                self.assertTrue(any("Cards · step 1/2" in title for title in titles))
                self.assertTrue(any("Cards · step 2/2" in title for title in titles))
                self.assertEqual(window.jobs_done, 2)
                self.assertEqual(window.jobs_total, 2)
                assets = [dict(source=str(source), label="Card")] * 2
                with patch.object(
                    window.progress_details,
                    "update_progress",
                    wraps=window.progress_details.update_progress,
                ) as progress:
                    for fmt in ("pdf", "png"):
                        window.enqueue(
                            dict(
                                kind="print-export",
                                source=str(source),
                                assets=assets if fmt == "pdf" else assets[:1],
                                target=str(folder / ("proof." + fmt)),
                                format=fmt,
                                spec=PrintSpec(dpi=72).state(),
                            ),
                            dict(kind="export", label="Print " + fmt),
                        )
                    window.enqueue(
                        dict(
                            kind="export-png",
                            source=str(source),
                            target=str(folder / "large.png"),
                            width=64,
                        ),
                        dict(kind="export", label="PNG export"),
                    )
                    until(lambda: window.process is None and not window.queue)
                events = [call.args[0] for call in progress.call_args_list]
                self.assertTrue(
                    any(
                        e["stage"] == "Rendering PDF cards"
                        and e.get("completed") == 2
                        and e.get("total") == 2
                        for e in events
                    )
                )
                self.assertIn("Writing print PNG", [e["stage"] for e in events])
                self.assertIn("Resizing image (Lanczos)", [e["stage"] for e in events])
                self.assertIn("Completed", window.progress_details.text())
                self.assertTrue((folder / "proof.pdf").read_bytes().startswith(b"%PDF"))
                with Image.open(folder / "large.png") as image:
                    self.assertEqual(image.size, (64, 64))
            finally:
                window.project_dirty = False
                window.close()
                app.processEvents()
