import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from PIL import Image
from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QImage, QPainter
from PySide6.QtSvgWidgets import QGraphicsSvgItem
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QPushButton
from test_gui import app, wait_for_idle

from pixel_forge.gui import Window
from pixel_forge.model import Comparison


class ReviewTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.source = Path(self.temp.name) / "blocks.png"
        image = Image.new("RGBA", (24, 18), (27, 22, 60, 255))
        for y in range(18):
            for x in range(24):
                image.putpixel((x, y), ((x // 3) * 30, (y // 2) * 25, ((x + y) // 4) * 15, 255))
        image.save(self.source)
        self.w = Window()
        self.w.show()
        self.w.load_image(str(self.source))
        wait_for_idle(self.w)
        self.w.set_effects(False)

    def tearDown(self):
        self.w.close()
        app.processEvents()
        self.temp.cleanup()

    def effects(self, *names):
        self.w.set_effects(False)
        for name in names:
            self.w.method_checks[name].setChecked(True)

    def test_source_shown_once_and_files_have_dedicated_drop_target(self):
        w = self.w
        self.assertEqual(len(w.views[0].scene().items()), 1)
        self.assertFalse(w.views[1].scene().items())
        self.assertFalse(w.acceptDrops())
        self.assertTrue(w.drop_zone.acceptDrops())
        self.assertNotIn("drop", w.views[0].empty_hint.lower())
        self.assertGreaterEqual(w.prefer_buttons[0].font().pointSizeF(), 14)
        self.assertFalse(w.windowIcon().isNull())
        with patch.object(w, "open_dialog"):
            self.effects("pixelpure")
            QTest.mouseClick(w.prefer_buttons[0], Qt.MouseButton.LeftButton)
            wait_for_idle(w)
        self.assertIsNotNone(w.comparison)
        self.assertIsNotNone(w.comparison.challenger)

    def test_vote_advances_without_start_and_generates_pending_challenger(self):
        w = self.w
        self.effects("pixelpure", "hq2x", "smooth")
        launch = w.next_job
        with patch.object(w, "next_job"):
            w.generate()
            launch()  # Only complete the first worker; later effects are still queued.
            for _ in range(1000):
                app.processEvents()
                if w.process is None:
                    break
                QTest.qWait(10)
            self.assertIsNone(w.process)
            self.assertEqual(len(w.round_results), 1)
            self.assertIsNotNone(w.comparison)
            first = w.comparison.challenger
            self.assertIn(first, w.session.nodes)
            QTest.mouseClick(w.prefer_buttons[1], Qt.MouseButton.LeftButton)
            self.assertEqual(w.comparison.champion, first)
            self.assertNotIn(w.comparison.challenger, w.session.nodes)
            self.assertIn("Generating", w.views[1].empty_title)
            self.assertFalse(w.views[1].scene().items())
            self.assertEqual(w.queue[0][1]["pending"], w.comparison.challenger)
        launch()
        wait_for_idle(w)
        self.assertTrue(w.views[1].scene().items())
        while w.comparison.challenger:
            QTest.mouseClick(w.prefer_buttons[0], Qt.MouseButton.LeftButton)
        self.assertEqual(w.comparison.champion, first)
        self.assertEqual(w.views[1].empty_title, "Complete!")
        self.assertFalse(w.views[1].scene().items())
        self.assertEqual(w.comparison.wins, set(w.comparison.pool) - {first})
        w.undo()
        self.assertTrue(w.views[1].scene().items())

    def test_swap_works_during_inspection_and_votes_for_visible_image(self):
        w = self.w
        self.effects("pixelpure", "hq2x", "smooth")
        w.generate()
        wait_for_idle(w)
        candidate = w.round_results[0]
        w.select_node(candidate)
        self.assertIsNone(w.comparison)
        w.swap()
        self.assertEqual(w.pair_ids()[0], candidate)
        self.assertEqual(w.view_labels[0].text(), w.session.nodes[candidate].label)
        QTest.mouseClick(w.prefer_buttons[0], Qt.MouseButton.LeftButton)
        self.assertEqual(w.comparison.champion, candidate)
        self.assertFalse(w.swapped)
        self.assertNotEqual(w.comparison.challenger, candidate)

    def test_new_winner_must_beat_earlier_losers_and_undo_preserves_progress(self):
        review = Comparison("original", ["pure", "scale", "trace"], exhaustive=True)
        review.choose("champion")  # original beats pure
        review.choose("challenger")  # scale beats original
        self.assertEqual(review.queue, ["pure", "trace"])
        review.choose("champion")
        review.choose("champion")
        self.assertFalse(review.queue)
        self.assertEqual(review.wins, {"original", "pure", "trace"})
        review.undo()
        self.assertEqual(review.challenger, "trace")
        review.undo()
        review.undo()
        self.assertEqual(review.champion, "original")
        self.assertEqual(review.wins, {"pure"})

    def test_breadcrumbs_jump_to_earlier_input_without_losing_descendants(self):
        w = self.w
        root = w.session.input
        self.effects("pixelpure")
        w.generate()
        wait_for_idle(w)
        w.select_node(w.round_results[0])
        w.use_input()
        self.effects("scale")
        w.generate()
        wait_for_idle(w)
        selected = w.round_results[0]
        w.select_node(selected)
        buttons = w.breadcrumb_widget.findChildren(QPushButton)
        # deleteLater widgets may still exist until Qt flushes deferred deletes.
        buttons = [
            w.breadcrumbs.itemAt(i).widget()
            for i in range(w.breadcrumbs.count())
            if isinstance(w.breadcrumbs.itemAt(i).widget(), QPushButton)
        ]
        self.assertEqual(
            [b.text() for b in buttons],
            ["Original", "Pixelpure SVG", "Plain vector scale (current)"],
        )
        QTest.mouseClick(buttons[0], Qt.MouseButton.LeftButton)
        self.assertEqual(w.session.input, root)
        self.assertIn(selected, w.session.nodes)

    def test_pixelpure_preview_matches_png_at_fractional_zoom_without_seams(self):
        w = self.w
        self.effects("pixelpure")
        w.generate()
        wait_for_idle(w)
        w.select_node(w.round_results[0])
        self.assertFalse(
            any(isinstance(item, QGraphicsSvgItem) for item in w.views[1].scene().items())
        )

        def render(scene):
            image = QImage(349, 261, QImage.Format.Format_ARGB32_Premultiplied)
            image.fill(Qt.GlobalColor.transparent)
            painter = QPainter(image)
            painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
            scene.render(painter, QRectF(0.3, 0.7, 347.4, 259.2), scene.sceneRect())
            painter.end()
            return bytes(image.constBits())

        self.assertEqual(render(w.views[0].scene()), render(w.views[1].scene()))

    def test_cancelled_next_effect_can_resume_after_user_choice(self):
        w = self.w
        self.effects("pixelpure", "hq2x")
        with patch.object(w, "next_job"):
            w.generate()
            w.cancel()
        self.assertFalse(w.queue)
        # Merely revisiting a canceled file must not silently restart its jobs.
        w.rebuild_workspace()
        self.assertFalse(w.queue)
        pending_job = next(iter(w.workspace.pending_jobs.values()))
        Path(pending_job[0]["target"]).write_bytes(b"partial canceled output")
        self.assertTrue(w.prefer_buttons[0].isEnabled())
        QTest.mouseClick(w.prefer_buttons[0], Qt.MouseButton.LeftButton)
        wait_for_idle(w)
        self.assertTrue(w.comparison.challenger in w.session.nodes)
