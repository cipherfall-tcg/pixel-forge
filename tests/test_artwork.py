"""Run with: python -m unittest discover -s tests -v"""

import contextlib
import importlib.util
import io
import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

from PIL import Image

from pixel_forge import artwork


class ArtworkTests(unittest.TestCase):
    def fixture(self):
        image = Image.new("RGBA", (6, 5))
        # Includes a hole, an isolated pixel, opaque black and partial alpha.
        for y in range(4):
            for x in range(4):
                image.putpixel((x, y), (20, 70, 140, 255))
        image.putpixel((1, 1), (0, 0, 0, 0))
        image.putpixel((5, 4), (0, 0, 0, 255))
        image.putpixel((4, 0), (100, 200, 50, 128))
        return image

    def test_exact_geometry_transparency_and_no_overlaps(self):
        image = self.fixture()
        root = ET.fromstring(artwork.pixel_perfect(image))
        reconstructed = Image.new("RGBA", image.size)
        covered = set()
        count = 0
        for group in root:
            rgb = tuple(int(group.attrib["fill"][i : i + 2], 16) for i in (1, 3, 5))
            rgba = rgb + (round(float(group.attrib.get("fill-opacity", "1")) * 255),)
            for rect in group:
                count += 1
                x, y, w, h = (int(rect.attrib[a]) for a in ("x", "y", "width", "height"))
                for yy in range(y, y + h):
                    for xx in range(x, x + w):
                        self.assertNotIn((xx, yy), covered)
                        covered.add((xx, yy))
                        reconstructed.putpixel((xx, yy), rgba)
        self.assertEqual(image.tobytes(), reconstructed.tobytes())
        self.assertLess(count, len(covered))
        self.assertEqual(artwork.pixel_perfect(image), artwork.pixel_perfect(image))

    def test_exact_render_at_1x_and_4x(self):
        image = self.fixture()
        # Compare exact RGBA for opaque pixels; renderers can round premultiplied RGB.
        image.putpixel((4, 0), (100, 200, 50, 255))
        for scale in (1, 4):
            actual = artwork.render(artwork.pixel_perfect(image), scale)
            expected = image.resize(actual.size, Image.Resampling.NEAREST)
            self.assertEqual(actual.tobytes(), expected.tobytes())

    def test_nearest_upscale_and_overwrite_guard(self):
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory)
            source = folder / "space name.PNG"
            image = self.fixture()
            image.save(source)
            output = folder / "out"
            args = ["upscale", str(source), "-o", str(output)]
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(artwork.main(args), 0)
            target = output / "space name.nnup.png"
            with Image.open(target) as actual:
                self.assertEqual(
                    actual.tobytes(),
                    image.resize((24, 20), Image.Resampling.NEAREST).tobytes(),
                )
            with (
                contextlib.redirect_stderr(io.StringIO()),
                self.assertRaises(SystemExit),
            ):
                artwork.main(args)
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(artwork.main(args + ["--overwrite"]), 0)

    def test_colliding_filenames_rejected_before_writing(self):
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory)
            inputs = []
            for sub in ("a", "b"):
                (folder / sub).mkdir()
                path = folder / sub / "same.png"
                self.fixture().save(path)
                inputs.append(str(path))
            output = folder / "out"
            with (
                contextlib.redirect_stderr(io.StringIO()),
                self.assertRaises(SystemExit),
            ):
                artwork.main(["pixel-perfect", *inputs, "-o", str(output)])
            self.assertFalse(output.exists())

    def test_corrupt_input_does_not_stop_batch(self):
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory)
            (folder / "bad.png").write_bytes(b"not a PNG")
            self.fixture().save(folder / "good.png")
            output = folder / "out"
            with (
                contextlib.redirect_stderr(io.StringIO()),
                contextlib.redirect_stdout(io.StringIO()),
            ):
                self.assertEqual(artwork.main(["pixel-perfect", str(folder), "-o", str(output)]), 1)
            self.assertTrue((output / "good.pixelpure.svg").is_file())
            self.assertFalse((output / "bad.pixelpure.svg").exists())

    @unittest.skipUnless(importlib.util.find_spec("vtracer"), "VTracer not installed")
    def test_both_trace_workflows_produce_scaled_vector_curves(self):
        # A small asymmetric outline with a transparent hole and narrow strokes.
        image = Image.new("RGBA", (20, 16))
        for y in range(2, 14):
            for x in range(2, 17):
                if x < 6 or y < 6 or x > 12:
                    image.putpixel((x, y), (30, 160, 200, 255))
        for mode, scale in [("smooth", 3), ("upscale-trace", 4)]:
            svg = artwork.trace(image, mode, scale)
            root = ET.fromstring(svg)
            self.assertEqual(root.attrib["width"], "20")
            self.assertEqual(root.attrib["viewBox"], f"0 0 {20 * scale} {16 * scale}")
            self.assertFalse(root.findall(f".//{{{artwork.SVG}}}image"))
            paths = root.findall(f".//{{{artwork.SVG}}}path")
            self.assertTrue(any("C" in p.attrib["d"].upper() for p in paths))
            actual = artwork.render(svg, 4)
            self.assertEqual(actual.size, (80, 64))
            self.assertEqual(actual.getpixel((0, 0))[3], 0)

    def test_fully_transparent_artwork(self):
        image = Image.new("RGBA", (8, 6))
        for mode, scale in [("smooth", 3), ("upscale-trace", 4)]:
            actual = artwork.render(artwork.trace(image, mode, scale), 4)
            self.assertEqual(actual.size, (32, 24))
            self.assertIsNone(actual.getchannel("A").getbbox())

    @unittest.skipUnless(importlib.util.find_spec("vtracer"), "VTracer not installed")
    def test_file_functions_chain_in_every_order(self):
        from itertools import permutations

        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory)
            for order in permutations(["pixelpure", "nnup", "smooth"]):
                case = folder / "-".join(order)
                case.mkdir()
                source = case / "original.png"
                image = self.fixture()
                image.putpixel((4, 0), (100, 200, 50, 255))
                image.save(source)
                current = source
                tokens = []
                for operation in order:
                    tokens.append(operation)
                    current = getattr(artwork, operation)(current)
                    extension = ".png" if tokens == ["nnup"] else ".svg"
                    self.assertEqual(current.name, "original." + ".".join(tokens) + extension)
                self.assertEqual(artwork.read_image(current).size, (24, 20))
                self.assertEqual(Image.open(source).tobytes(), image.tobytes())

    def test_cli_stdout_is_chainable_path_and_explicit_file_supported(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "original.png"
            self.fixture().save(source)
            stream = io.StringIO()
            with contextlib.redirect_stdout(stream):
                self.assertEqual(artwork.main(["pixelpure", str(source)]), 0)
            first = Path(stream.getvalue().strip())
            self.assertEqual(first.name, "original.pixelpure.svg")
            stream = io.StringIO()
            with contextlib.redirect_stdout(stream):
                self.assertEqual(artwork.main(["nnup", str(first)]), 0)
            second = Path(stream.getvalue().strip())
            self.assertEqual(second.name, "original.pixelpure.nnup.svg")
            actual = artwork.read_image(second)
            expected = artwork.read_image(first).resize(actual.size, Image.Resampling.NEAREST)
            self.assertEqual(actual.tobytes(), expected.tobytes())
            custom = Path(directory) / "custom.svg"
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(artwork.main(["pixelpure", str(source), "-o", str(custom)]), 0)
            self.assertTrue(custom.is_file())

    def test_jpeg_input_extensions_and_lossless_nearest_output(self):
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory)
            for index, extension in enumerate((".jpg", ".jpeg", ".JPG", ".JPEG")):
                case = folder / f"{index}-{extension[1:]}"
                case.mkdir()
                source = case / ("original" + extension)
                self.fixture().convert("RGB").save(source, format="JPEG")
                with Image.open(source) as opened:
                    decoded = opened.convert("RGBA")
                self.assertEqual(artwork.read_image(source).tobytes(), decoded.tobytes())
                self.assertEqual(
                    artwork.discover([case], artwork.INPUT_EXTENSIONS),
                    [source.resolve()],
                )
                pure = artwork.pixelpure(source)
                self.assertEqual(pure.name, "original.pixelpure.svg")
                self.assertEqual(artwork.read_image(pure).tobytes(), decoded.tobytes())
                with contextlib.redirect_stdout(io.StringIO()):
                    self.assertEqual(artwork.main(["nnup", str(source)]), 0)
                enlarged = case / "original.nnup.png"
                with Image.open(enlarged) as actual:
                    self.assertEqual(actual.format, "PNG")
                    self.assertEqual(
                        actual.tobytes(),
                        decoded.resize(actual.size, Image.Resampling.NEAREST).tobytes(),
                    )

    @unittest.skipUnless(importlib.util.find_spec("vtracer"), "VTracer not installed")
    def test_jpeg_smoothing_and_full_chain(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "original.jpeg"
            self.fixture().convert("RGB").save(source)
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(artwork.main(["smooth", str(source)]), 0)
            self.assertTrue((source.parent / "original.smooth.svg").is_file())
            final = artwork.smooth(artwork.nnup(artwork.pixelpure(source)))
            self.assertEqual(final.name, "original.pixelpure.nnup.smooth.svg")
            self.assertEqual(artwork.read_image(final).size, (24, 20))

    def test_jpeg_exif_orientation(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "rotated.jpg"
            image = Image.new("RGB", (8, 6), "red")
            exif = Image.Exif()
            exif[274] = 6
            image.save(source, exif=exif)
            self.assertEqual(artwork.read_image(source).size, (6, 8))

    def test_nearest_neighbor_name_and_legacy_aliases(self):
        self.assertIs(artwork.nnup, artwork.nearest_neighbor)
        for command in ("nearest-neighbor", "nnup", "upscale"):
            with tempfile.TemporaryDirectory() as directory:
                source = Path(directory) / "original.png"
                self.fixture().save(source)
                stream = io.StringIO()
                with contextlib.redirect_stdout(stream):
                    self.assertEqual(artwork.main([command, str(source), "--scale", "2"]), 0)
                result = Path(stream.getvalue().strip())
                self.assertEqual(result.name, "original.nnup.png")
                self.assertEqual(artwork.read_image(result).size, (12, 10))

    def test_plain_scale_preserves_vector_paths_and_viewbox(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "curves.svg"
            source.write_text(
                '<svg xmlns="http://www.w3.org/2000/svg" width="20" height="10" viewBox="0 0 20 10"><path fill="#abcdef" d="M0 0 C1 2 8 9 20 10 Z"/></svg>',
                encoding="utf-8",
            )
            original = ET.fromstring(source.read_bytes())
            result = artwork.scale(source, factor=1.25)
            scaled = ET.fromstring(result.read_bytes())
            self.assertEqual(result.name, "curves.scale.svg")
            self.assertEqual(scaled.attrib["width"], "25")
            self.assertEqual(scaled.attrib["height"], "12.5")
            self.assertEqual(scaled.attrib["viewBox"], original.attrib["viewBox"])
            self.assertEqual(ET.tostring(scaled[0]), ET.tostring(original[0]))
            self.assertEqual(artwork.read_image(result).size, (25, 12))

    def test_plain_scale_raster_input_stays_exact(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "original.png"
            image = self.fixture()
            image.putpixel((4, 0), (100, 200, 50, 255))
            image.save(source)
            result = artwork.scale(source, factor=4)
            self.assertEqual(result.name, "original.scale.svg")
            self.assertEqual(
                artwork.read_image(result).tobytes(),
                image.resize((24, 20), Image.Resampling.NEAREST).tobytes(),
            )

    def test_bicubic_and_lanczos_match_pillow_and_chain_svg(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "original.png"
            image = self.fixture()
            image.save(source)
            for name, method in [
                ("bicubic", Image.Resampling.BICUBIC),
                ("lanczos", Image.Resampling.LANCZOS),
            ]:
                function = getattr(artwork, name)
                for factor, dimensions in [(2, (12, 10)), (0.5, (3, 2)), (1.5, (9, 8))]:
                    result = function(
                        source, Path(directory) / f"{name}-{factor}.png", factor=factor
                    )
                    self.assertEqual(
                        artwork.read_image(result).tobytes(),
                        image.resize(dimensions, method).tobytes(),
                    )
                pure = artwork.pixelpure(source, Path(directory) / f"{name}.pixelpure.svg")
                result = function(pure, factor=2)
                self.assertEqual(result.name, f"{name}.pixelpure.{name}.svg")
                svg = ET.fromstring(result.read_bytes())
                self.assertEqual((svg.attrib["width"], svg.attrib["height"]), ("12", "10"))
                self.assertFalse(svg.findall(f".//{{{artwork.SVG}}}image"))
                self.assertTrue(artwork.scale(result, factor=0.5).is_file())

    def test_new_scaling_cli_names_and_invalid_factors(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "original.JPEG"
            self.fixture().convert("RGB").save(source)
            for name, extension in [
                ("scale", ".svg"),
                ("bicubic", ".png"),
                ("lanczos", ".png"),
            ]:
                stream = io.StringIO()
                with contextlib.redirect_stdout(stream):
                    self.assertEqual(artwork.main([name, str(source), "--scale", "1.5"]), 0)
                result = Path(stream.getvalue().strip())
                self.assertEqual(result.name, f"original.{name}{extension}")
                self.assertEqual(artwork.read_image(result).size, (9, 8))
                for bad in ("0", "-1", "nan", "inf"):
                    with (
                        contextlib.redirect_stderr(io.StringIO()),
                        self.assertRaises(SystemExit),
                    ):
                        artwork.parser().parse_args([name, str(source), "--scale", bad])
                with self.assertRaises(ValueError):
                    getattr(artwork, name)(source, factor=float("nan"))

    @unittest.skipUnless(importlib.util.find_spec("vtracer"), "VTracer not installed")
    def test_compare_gallery_variants_dimensions_and_overwrite_guard(self):
        import json

        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "original & test.png"
            self.fixture().save(source)
            original_bytes = source.read_bytes()
            gallery = artwork.compare(source, factor=2)
            report = json.loads((gallery.parent / "comparison.json").read_text(encoding="utf-8"))
            self.assertEqual(len(report["versions"]), 18)
            self.assertEqual(report["failures"], [])
            self.assertEqual(report["preview_size"], [12, 10])
            self.assertIn("original &amp; test.png", gallery.read_text(encoding="utf-8"))
            for version in report["versions"]:
                self.assertTrue((gallery.parent / version["file"]).is_file())
                with Image.open(gallery.parent / version["preview"]) as image:
                    self.assertEqual(image.size, (12, 10))
            self.assertTrue(
                (gallery.parent / "original & test.pixelpure.nnup.smooth.svg").is_file()
            )
            self.assertEqual(source.read_bytes(), original_bytes)
            with self.assertRaises(ValueError):
                artwork.compare(source, factor=2)

    def test_compare_partial_failure_keeps_other_versions_and_returns_nonzero(self):
        import json
        from unittest.mock import patch

        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "original.png"
            self.fixture().save(source)
            output = Path(directory) / "comparisons"
            with patch.object(artwork, "smooth", side_effect=RuntimeError("tracer unavailable")):
                stream = io.StringIO()
                with (
                    contextlib.redirect_stdout(stream),
                    contextlib.redirect_stderr(io.StringIO()),
                ):
                    status = artwork.main(
                        ["compare", str(source), "-o", str(output), "--scale", "2"]
                    )
            self.assertEqual(status, 1)
            gallery = Path(stream.getvalue().strip())
            self.assertTrue(gallery.is_file())
            report = json.loads((gallery.parent / "comparison.json").read_text(encoding="utf-8"))
            self.assertEqual(len(report["versions"]), 12)
            self.assertEqual(len(report["failures"]), 6)
            self.assertIn("tracer unavailable", gallery.read_text(encoding="utf-8"))
            with (
                contextlib.redirect_stderr(io.StringIO()),
                self.assertRaises(SystemExit),
            ):
                artwork.main(["compare", str(source), "-o", str(output)])

    def test_scale2x_reference_rules_palette_borders_and_scale4x(self):
        import random

        random.seed(17)
        palette = [(0, 0, 0, 0), (0, 0, 0, 255), (220, 40, 60, 255), (30, 80, 120, 128)]
        with tempfile.TemporaryDirectory() as directory:
            for width, height in [(1, 1), (1, 5), (5, 1), (5, 6)]:
                image = Image.new("RGBA", (width, height))
                for y in range(height):
                    for x in range(width):
                        image.putpixel((x, y), random.choice(palette))
                expected = Image.new("RGBA", (width * 2, height * 2))
                for y in range(height):
                    for x in range(width):
                        b = image.getpixel((x, max(0, y - 1)))
                        d = image.getpixel((max(0, x - 1), y))
                        e = image.getpixel((x, y))
                        f = image.getpixel((min(width - 1, x + 1), y))
                        h = image.getpixel((x, min(height - 1, y + 1)))
                        values = [
                            d if d == b and b != h and d != f else e,
                            f if b == f and b != h and d != f else e,
                            d if d == h and b != h and d != f else e,
                            f if h == f and b != h and d != f else e,
                        ]
                        for i, color in enumerate(values):
                            expected.putpixel((x * 2 + i % 2, y * 2 + i // 2), color)
                source = Path(directory) / f"{width}-{height}.png"
                image.save(source)
                result = artwork.read_image(artwork.scale2x(source))
                self.assertEqual(result.tobytes(), expected.tobytes())
                twice = artwork.read_image(
                    artwork.scale2x(artwork.result_path(source, "scale2x", ".png"))
                )
                four = artwork.read_image(artwork.scale4x(source))
                self.assertEqual(four.tobytes(), twice.tobytes())

    def test_all_pixel_art_methods_file_types_alpha_and_chainability(self):
        with tempfile.TemporaryDirectory() as directory:
            for extension in (".png", ".jpeg", ".svg"):
                folder = Path(directory) / extension[1:]
                folder.mkdir()
                source = folder / ("original" + extension)
                if extension == ".svg":
                    source.write_bytes(artwork.pixel_perfect(self.fixture()))
                else:
                    image = self.fixture()
                    (image.convert("RGB") if extension == ".jpeg" else image).save(source)
                for name, factor in [
                    ("scale2x", 2),
                    ("scale4x", 4),
                    ("hq2x", 2),
                    ("hq4x", 4),
                    ("xbrz", 4),
                ]:
                    result = getattr(artwork, name)(source)
                    self.assertEqual(
                        result.name,
                        f"original.{name}" + (".svg" if extension == ".svg" else ".png"),
                    )
                    actual = artwork.read_image(result)
                    self.assertEqual(actual.size, (6 * factor, 5 * factor))
                    if extension != ".jpeg":
                        self.assertEqual(actual.getpixel((factor * 5, factor))[3], 0)
                    self.assertTrue(artwork.pixelpure(result).is_file())
                if extension != ".jpeg":
                    result = artwork.depixelization(source)
                    root = ET.fromstring(result.read_bytes())
                    self.assertEqual(root.attrib["viewBox"], "0 0 6 5")
                    self.assertFalse(root.findall(f".//{{{artwork.SVG}}}image"))
                    self.assertTrue(root.findall(f".//{{{artwork.SVG}}}path"))
                    self.assertEqual(artwork.read_image(result).getpixel((5, 1))[3], 0)

    def test_xbrz_factors_and_invalid_inputs(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "original.png"
            self.fixture().save(source)
            for factor in range(2, 7):
                output = artwork.xbrz(source, Path(directory) / f"{factor}.png", factor=factor)
                self.assertEqual(artwork.read_image(output).size, (6 * factor, 5 * factor))
            for factor in [1, 7, 2.5, True]:
                with self.assertRaises(ValueError):
                    artwork.xbrz(source, factor=factor)

    def test_new_pixel_art_cli_and_depixelization_alias(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "original.png"
            self.fixture().save(source)
            for name in [
                "scale2x",
                "scale4x",
                "hq2x",
                "hq4x",
                "xbrz",
                "depixelization",
            ]:
                stream = io.StringIO()
                with contextlib.redirect_stdout(stream):
                    self.assertEqual(artwork.main([name, str(source)]), 0)
                self.assertTrue(Path(stream.getvalue().strip()).is_file())
            self.assertIs(artwork.depixalization, artwork.depixelization)
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(artwork.main(["depixalization", str(source), "--overwrite"]), 0)

    def test_depixelization_curves_and_missing_backend(self):
        from unittest.mock import patch

        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "diagonal.png"
            image = Image.new("RGBA", (7, 7))
            for y in range(1, 6):
                for x in range(1, y + 1):
                    image.putpixel((x, y), (255, 0, 0, 255))
            image.save(source)
            result = artwork.depixelization(source)
            root = ET.fromstring(result.read_bytes())
            self.assertTrue(
                any(
                    "Q" in p.attrib.get("d", "").upper() or "C" in p.attrib.get("d", "").upper()
                    for p in root.findall(f".//{{{artwork.SVG}}}path")
                )
            )
            self.assertEqual(artwork.read_image(artwork.scale(result, factor=4)).size, (28, 28))
            with patch("pixel_forge.runtime.node_binary", return_value=None):
                with self.assertRaisesRegex(RuntimeError, "Node.js"):
                    artwork.depixelization(source, Path(directory) / "missing.svg")
            self.assertFalse((Path(directory) / "missing.svg").exists())

    def test_hqx_reference_corner_interpolation(self):
        # Center-block reference values from the independent hqx 1.0 port of
        # Maxim Stepin's tables. Scalerack uses float rounding (<=1 byte delta).
        image = Image.new("RGB", (3, 3))
        for xy in [(1, 0), (0, 1), (1, 1)]:
            image.putpixel(xy, (255, 255, 255))
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "corner.png"
            image.save(source)
            for name, factor, corner in [("hq2x", 2, 223), ("hq4x", 4, 127)]:
                result = artwork.read_image(getattr(artwork, name)(source))
                for y in range(factor):
                    for x in range(factor):
                        expected = corner if x == factor - 1 and y == factor - 1 else 255
                        actual = result.getpixel((factor + x, factor + y))
                        for channel in actual[:3]:
                            self.assertLessEqual(abs(channel - expected), 1)
                        self.assertEqual(actual[3], 255)

    def test_scale_must_be_positive(self):
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            artwork.parser().parse_args(["upscale", "input.png", "-o", "out", "--scale", "0"])

    def test_qt_pixelpure_fractional_scaling_and_alpha_are_exact(self):
        from pixel_forge import qt_render
        from pixel_forge.pixel_svg import decode

        image = self.fixture()
        svg = artwork.pixel_perfect(image)
        self.assertEqual(decode(svg).tobytes(), image.tobytes())
        root = ET.fromstring(svg)
        root.set("width", "17")
        root.set("height", "13")
        actual = qt_render.render(ET.tostring(root))
        self.assertEqual(
            actual.tobytes(), image.resize((17, 13), Image.Resampling.NEAREST).tobytes()
        )
        # Legacy SVGs get the same exact preview. General vectors retain their renderer.
        del root.attrib["data-pixel-forge"]
        self.assertEqual(decode(ET.tostring(root)).tobytes(), image.tobytes())
        root.set("opacity", "0.5")
        self.assertIsNone(decode(ET.tostring(root)))


if __name__ == "__main__":
    unittest.main()
