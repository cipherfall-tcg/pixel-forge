import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from PIL import Image
from PySide6.QtCore import QRectF
from PySide6.QtPdf import QPdfDocument

from pixel_forge import printing, text_layers


class PrintingTests(unittest.TestCase):
    def setUp(self):
        text_layers.ensure_application()
        self.temp = tempfile.TemporaryDirectory()
        self.folder = Path(self.temp.name)
        self.source = self.folder / "art.png"
        Image.new("RGBA", (120, 160), (20, 60, 100, 255)).save(self.source)
        self.asset = dict(source=str(self.source), label="Test card")

    def tearDown(self):
        self.temp.cleanup()

    def test_physical_size_dpi_metadata_bleed_and_fit_without_artwork_guides(self):
        spec = printing.PrintSpec(width_mm=50.8, height_mm=76.2, bleed_mm=2.54, dpi=300)
        self.assertEqual(spec.pixels, (660, 960))
        target = self.folder / "card.png"
        printing.export_png(self.asset, target, spec)
        with Image.open(target) as image:
            self.assertEqual(image.size, (660, 960))
            self.assertAlmostEqual(image.info["dpi"][0], 300, delta=0.1)
            self.assertEqual(image.getpixel((0, 0)), (20, 60, 100, 255))
            self.assertEqual(image.getpixel((330, 480)), (20, 60, 100, 255))
        rect = printing.placement((10, 20), QRectF(0, 0, 100, 100), "cover")
        self.assertEqual((rect.x(), rect.y(), rect.width(), rect.height()), (0, -50, 100, 200))
        spec = printing.PrintSpec(width_mm=50, height_mm=50, bleed_mm=0, fit="contain")
        pixels = text_layers.pillow(printing.raster(self.asset, spec, size=(100, 100)))
        self.assertEqual(pixels.getpixel((0, 50))[3], 0)
        self.assertEqual(pixels.getpixel((50, 50))[3], 255)

    def test_pdf_pages_paper_geometry_crop_marks_and_live_text(self):
        layer = text_layers.new_layer((120, 160))
        layer.update(text="VECTOR LETTERING", x=12, y=35, width=96, size=12, bold=True)
        asset = dict(self.asset, layers=[layer])
        target = self.folder / "proof.pdf"
        spec = printing.PrintSpec()
        result = printing.export_pdf([asset] * 5, target, spec)
        self.assertEqual(result["pages"], 2)
        doc = QPdfDocument()
        self.assertEqual(doc.load(str(target)), QPdfDocument.Error.None_)
        self.assertEqual(doc.pageCount(), 2)
        self.assertAlmostEqual(doc.pagePointSize(0).width(), 210 * 72 / 25.4, delta=1)
        self.assertIn("VECTOR LETTERING", " ".join(doc.getAllText(0).text().split()))
        self.assertIn("Page 2/2", doc.getAllText(1).text())
        image = doc.render(0, doc.pagePointSize(0).toSize() * 2)
        self.assertFalse(image.isNull())
        doc.close()
        landscape = self.folder / "landscape.pdf"
        printing.export_pdf(
            [self.asset], landscape, printing.PrintSpec(paper="Letter", landscape=True)
        )
        self.assertEqual(doc.load(str(landscape)), QPdfDocument.Error.None_)
        self.assertGreater(doc.pagePointSize(0).width(), doc.pagePointSize(0).height())
        doc.close()

    def test_limits_invalid_layout_and_failed_write_preserve_originals(self):
        for data in (
            {"dpi": 0},
            {"width_mm": float("nan")},
            {"safe_mm": 90},
            {"fit": "stretch"},
            {"unknown": 1},
        ):
            with self.subTest(data=data), self.assertRaises(ValueError):
                printing.PrintSpec.from_dict(data)
        with self.assertRaises(ValueError):
            printing.export_pdf(
                [self.asset], self.folder / "too-large.pdf", printing.PrintSpec(width_mm=500)
            )
        with self.assertRaises(ValueError):
            printing.export_png(
                self.asset, self.folder / "huge.png", printing.PrintSpec(dpi=1200), max_mp=1
            )
        before = self.source.read_bytes()
        with self.assertRaisesRegex(ValueError, "source artwork"):
            printing.export_png(self.asset, self.source, printing.PrintSpec())
        self.assertEqual(self.source.read_bytes(), before)
        target = self.folder / "saved.png"
        target.write_bytes(b"previous export")
        with patch.object(printing.os, "replace", side_effect=OSError("disk error")):
            with self.assertRaises(OSError):
                printing.export_png(self.asset, target, printing.PrintSpec())
        self.assertEqual(target.read_bytes(), b"previous export")


if __name__ == "__main__":
    unittest.main()
