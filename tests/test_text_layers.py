import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
import copy
import unittest

from PIL import Image

from pixel_forge import text_layers
from pixel_forge.edit_document import EditDocument


class TextLayerTests(unittest.TestCase):
    def setUp(self):
        text_layers.ensure_application()
        self.base = Image.new("RGBA", (240, 320), (20, 50, 80, 255))
        self.layer = text_layers.new_layer(self.base.size)
        self.layer.update(text="Clean text", x=20, y=40, width=200, size=28, bold=True)

    def test_editable_layers_render_without_changing_pixels_and_roundtrip_undo(self):
        document = EditDocument(self.base)
        before = document.image.tobytes()
        document.set_text_layers([self.layer])
        self.assertEqual(document.image.tobytes(), before)
        self.assertNotEqual(document.composite().tobytes(), before)
        document.undo()
        self.assertEqual(document.composite().tobytes(), before)
        document.redo()
        state = document.state()
        restored = EditDocument.restore(state)
        self.assertEqual(restored.text_layers[0]["text"], "Clean text")
        restored.undo()
        self.assertEqual(restored.text_layers, [])
        restored.redo()
        self.assertEqual(restored.text_layers[0]["text"], "Clean text")
        state["undo"][0]["after_layers"][0]["text"] = "Mutated snapshot"
        self.assertEqual(document.undo_stack[0]["after_layers"][0]["text"], "Clean text")
        layers = copy.deepcopy(restored.text_layers)
        layers[0]["visible"] = False
        restored.set_text_layers(layers)
        self.assertEqual(restored.composite().tobytes(), before)

    def test_geometry_changes_undo_pixels_and_layer_positions_together(self):
        document = EditDocument(self.base)
        document.set_text_layers([self.layer])
        document.replace(
            Image.new("RGBA", (260, 340)),
            layers=text_layers.translated(document.text_layers, 10, 10),
        )
        self.assertEqual(document.text_layers[0]["x"], 30)
        document.undo()
        self.assertEqual(document.image.size, self.base.size)
        self.assertEqual(document.text_layers[0]["x"], 20)
        document.redo()
        restored = EditDocument.restore(document.state())
        self.assertEqual(restored.image.size, (260, 340))
        self.assertEqual(restored.text_layers[0]["y"], 50)
        restored.undo()
        self.assertEqual(restored.image.tobytes(), self.base.tobytes())

    def test_destination_resolution_rerenders_glyphs_instead_of_scaling_flattened_text(self):
        document = EditDocument(self.base)
        document.set_text_layers([self.layer])
        low = document.composite()
        high = document.composite((960, 1280))
        nearest = low.resize(high.size, Image.Resampling.NEAREST)
        self.assertNotEqual(high.tobytes(), nearest.tobytes())
        self.assertEqual(high.getpixel((0, 0)), self.base.getpixel((0, 0)))
        with self.assertRaises(ValueError):
            document.composite((10000, 10000), max_mp=1)

    def test_invalid_layers_and_history_budget(self):
        for key, value in (
            ("size", -1),
            ("x", float("inf")),
            ("visible", "yes"),
            ("text", "x" * 4097),
            ("align", "random"),
            ("basis", [1, 1, 0, 1]),
        ):
            layer = dict(self.layer, **{key: value})
            with self.subTest(key=key), self.assertRaises(ValueError):
                text_layers.validate([layer])
        with self.assertRaises(ValueError):
            text_layers.validate([self.layer, self.layer])
        document = EditDocument(self.base)
        document.history_limit = 1
        document.set_text_layers([self.layer])
        self.assertTrue(document.history_trimmed)
        self.assertFalse(document.undo_stack)
        old = EditDocument(self.base).state()
        old.pop("text_layers")
        self.assertFalse(EditDocument.restore(old).text_layers)


if __name__ == "__main__":
    unittest.main()
