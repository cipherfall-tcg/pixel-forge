import json
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

import numpy as np
from PIL import Image, ImageDraw

from pixel_forge import artwork, editing, projects
from pixel_forge.edit_document import EditDocument
from pixel_forge.model import Comparison, Node, Workspace


class EditingTests(unittest.TestCase):
    def test_swap_preserves_alpha_and_selection(self):
        image = Image.new("RGBA", (3, 1), (10, 20, 30, 120))
        image.putpixel((2, 0), (10, 20, 30, 0))
        mask = Image.new("L", image.size)
        mask.putpixel((0, 0), 255)
        out = editing.apply(
            image, "color_swap", dict(color="#0a141e", replacement="#ff000040"), selection=mask
        )
        self.assertEqual(
            list(out.get_flattened_data()), [(255, 0, 0, 120), (10, 20, 30, 120), (10, 20, 30, 0)]
        )
        replaced = editing.apply(
            image, "color_swap", dict(color="#0a141e", replacement="#ff000040", replace_alpha=True)
        )
        self.assertEqual(replaced.getpixel((0, 0))[3], 64)
        self.assertEqual(image.getpixel((0, 0)), (10, 20, 30, 120))

    def test_edge_background_does_not_remove_enclosed_or_diagonal_match(self):
        image = Image.new("RGBA", (5, 5), "white")
        ImageDraw.Draw(image).rectangle((1, 1, 3, 3), fill="black")
        image.putpixel((2, 2), (255, 255, 255, 255))
        out = editing.apply(image, "remove_background", {"color": "#ffffff"})
        self.assertEqual(out.getpixel((0, 0))[3], 0)
        self.assertEqual(out.getpixel((2, 2))[3], 255)
        out = editing.apply(image, "remove_background", {"color": "#ffffff", "all_matching": True})
        self.assertEqual(out.getpixel((2, 2))[3], 0)
        mask = np.eye(3, dtype=bool)
        self.assertEqual(int(editing.connected(mask, [(0, 0)]).sum()), 1)

    def test_outline_padding_removal_and_holes(self):
        image = Image.new("RGBA", (3, 3), "red")
        image.putpixel((1, 1), (0, 0, 0, 255))
        out = editing.apply(image, "add_outline", {"color": "#000000", "width": 1})
        self.assertEqual(out.size, (5, 5))
        self.assertEqual(out.getpixel((0, 0)), (0, 0, 0, 255))
        clean = editing.apply(out, "remove_outline", {"color": "#000000", "width": 1})
        self.assertEqual(clean.getpixel((0, 0))[3], 0)
        self.assertEqual(clean.getpixel((2, 2)), (0, 0, 0, 255))
        ring = Image.new("RGBA", (7, 7))
        ImageDraw.Draw(ring).rectangle((1, 1, 5, 5), fill="red")
        ring.putpixel((3, 3), (0, 0, 0, 0))
        grown = editing.apply(
            ring, "add_outline", {"color": "#00ff00", "width": 1, "expand": False}
        )
        self.assertEqual(grown.getpixel((3, 3))[3], 0)

    def test_palette_locks_preserve_alpha_and_mapping_does_not_cascade(self):
        image = Image.new("RGBA", (3, 1))
        image.putdata([(255, 0, 0, 80), (250, 0, 0, 255), (0, 0, 255, 0)])
        mapping = editing.suggest_palette(image, 1, ["#ff0000"])
        self.assertEqual(set(mapping.values()), {"#ff0000"})
        self.assertNotIn("#0000ff", mapping)
        result = editing.apply(
            image, "reduce_palette", {"mapping": {"#ff0000": "#fa0000", "#fa0000": "#00ff00"}}
        )
        self.assertEqual(result.getpixel((0, 0)), (250, 0, 0, 80))
        self.assertEqual(result.getpixel((1, 0)), (0, 255, 0, 255))
        self.assertEqual(result.getpixel((2, 0)), (0, 0, 255, 0))

    def test_multiple_locks_are_distinct_and_draft_restore_does_not_mutate_saved_state(self):
        image = Image.new("RGBA", (4, 1))
        image.putdata([(255, 0, 0, 255), (0, 255, 0, 255), (0, 0, 255, 255), (120, 120, 120, 255)])
        first = editing.suggest_palette(image, 3, ["#ff0000", "#00ff00"])
        second = editing.suggest_palette(image, 3, ["#00ff00", "#ff0000"])
        self.assertEqual(first, second)
        self.assertEqual(len(set(first.values())), 3)
        document = EditDocument(image)
        document.replace(Image.new("RGBA", (4, 1), "black"))
        state = document.state()
        restored = EditDocument.restore(state)
        restored.undo()
        self.assertEqual(len(state["undo"]), 1)
        self.assertEqual(state["redo"], [])

    def test_canvas_operations_limits_and_exact_svg_grid(self):
        image = Image.new("RGBA", (6, 6))
        image.putpixel((2, 3), (1, 2, 3, 40))
        self.assertEqual(editing.apply(image, "trim").size, (1, 1))
        self.assertEqual(editing.apply(image, "crop", {"bounds": [1, 2, 4, 5]}).size, (3, 3))
        self.assertEqual(editing.apply(image, "pad", {"padding": 2}).getpixel((0, 0))[3], 0)
        with self.assertRaises(ValueError):
            editing.apply(image, "add_outline", {"width": 33})
        with self.assertRaises(ValueError):
            editing.apply(image, "pad", {"padding": 100}, max_mp=0.001)
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "pixels.svg"
            path.write_bytes(artwork.pixel_perfect(image))
            self.assertEqual(editing.load(path).tobytes(), image.tobytes())
            path.write_text(
                '<svg xmlns="http://www.w3.org/2000/svg" width="6" height="6"><rect width="6" height="6" fill="red"/></svg>'
            )
            with self.assertRaisesRegex(ValueError, "raster dimensions"):
                editing.load(path)
            self.assertEqual(editing.load(path, size=(12, 12)).size, (12, 12))

    def test_edit_draft_patch_undo_dimensions_and_restore(self):
        document = EditDocument(Image.new("RGBA", (10, 10)))
        before = document.image.copy()
        document.image.putpixel((5, 5), (255, 0, 0, 100))
        document.commit(before)
        self.assertEqual(document.undo_stack[0]["bounds"], (5, 5, 6, 6))
        document.undo()
        self.assertEqual(document.image.getpixel((5, 5))[3], 0)
        document.redo()
        self.assertEqual(document.image.getpixel((5, 5))[3], 100)
        document.replace(Image.new("RGBA", (3, 4), "blue"))
        document.undo()
        self.assertEqual(document.image.size, (10, 10))
        restored = EditDocument.restore(document.state())
        restored.redo()
        self.assertEqual(restored.image.size, (3, 4))
        document.history_limit = 0
        document.replace(Image.new("RGBA", (2, 2), "green"))
        self.assertTrue(document.history_trimmed)
        self.assertFalse(document.undo_stack)

    def test_cli_batch_mapping_input_preservation_and_collision(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            source = root / "sprite.png"
            Image.new("RGBA", (2, 2), (255, 0, 0, 99)).save(source)
            before = source.read_bytes()
            output = root / "out"
            self.assertEqual(
                editing.main(
                    [
                        "color-swap",
                        str(source),
                        "--color",
                        "#ff0000",
                        "--replacement",
                        "#00ff00",
                        "-o",
                        str(output),
                    ]
                ),
                0,
            )
            with Image.open(output / "sprite.color-swap.png") as image:
                self.assertEqual(image.getpixel((0, 0)), (0, 255, 0, 99))
            self.assertEqual(source.read_bytes(), before)
            with self.assertRaises(SystemExit):
                editing.main(["color-swap", str(source), "-o", str(source)])


class ProjectTests(unittest.TestCase):
    def make_workspace(self):
        w = Workspace()
        source = Path(w.temp.name) / "original.png"
        Image.new("RGBA", (4, 4), "red").save(source)
        a = Node(source, "Original", (4, 4))
        w.session.add(a)
        w.source = source
        child = source.with_name("edited.png")
        Image.new("RGBA", (4, 4), "blue").save(child)
        b = Node(child, "Edited", (4, 4), parent=a.id, method="pixel_edit")
        w.session.add(b)
        w.session.rounds[a.id] = [b.id]
        w.session.input = b.id
        w.session.selected = b.id
        w.session.shortlist = {b.id}
        w.chosen = b.id
        review = Comparison(a.id, [b.id])
        review.choose("challenger")
        key = (a.id, ("cache",))
        w.session.comparisons[key] = review
        w.review_key = key
        w.review = review
        w.comparison = review
        draft = EditDocument(Image.new("RGBA", (4, 4), "blue"))
        draft.replace(Image.new("RGBA", (4, 4), (1, 2, 3, 40)))
        w.editor_drafts[b.id] = draft.state()
        return w

    def test_portable_multifile_round_trip_keeps_drafts_histories_and_choices(self):
        with tempfile.TemporaryDirectory() as temp:
            workspaces = [self.make_workspace(), self.make_workspace()]
            path = Path(temp) / "art.pixelforge"
            projects.save_project(path, workspaces, workspaces[1].id, {"factor": 2})
            expected = workspaces[0].session.selected
            for w in workspaces:
                w.temp.cleanup()
            restored, active, settings = projects.load_project(path)
            try:
                self.assertEqual(active, restored[1].id)
                self.assertEqual(settings["factor"], 2)
                self.assertEqual(restored[0].chosen, expected)
                self.assertEqual(len(restored[0].session.nodes), 2)
                self.assertEqual(restored[0].comparison.champion, expected)
                restored[0].comparison.undo()
                self.assertNotEqual(restored[0].comparison.champion, expected)
                draft = EditDocument.restore(restored[0].editor_drafts[expected])
                draft.undo()
                self.assertEqual(draft.image.getpixel((0, 0)), (0, 0, 255, 255))
            finally:
                for w in restored:
                    w.temp.cleanup()

    def test_bad_archives_and_interrupted_save_do_not_destroy_project(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            path = root / "art.pixelforge"
            w = self.make_workspace()
            try:
                projects.save_project(path, [w], w.id, {})
                before = path.read_bytes()
                with patch.object(projects.os, "replace", side_effect=OSError("disk error")):
                    with self.assertRaises(OSError):
                        projects.save_project(path, [w], w.id, {})
                self.assertEqual(path.read_bytes(), before)
                for name, manifest in [
                    ("../escape", {}),
                    ("project.json", {"format": "pixel-forge", "schema": 99}),
                ]:
                    bad = root / "bad.pixelforge"
                    with zipfile.ZipFile(bad, "w") as archive:
                        archive.writestr(name, json.dumps(manifest))
                    with self.assertRaises((ValueError, KeyError)):
                        projects.load_project(bad)
            finally:
                w.temp.cleanup()
