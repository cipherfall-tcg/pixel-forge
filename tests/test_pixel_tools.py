import unittest

from PIL import Image

from pixel_forge import pixel_tools


class PixelToolTests(unittest.TestCase):
    def test_square_brush_width_clipping_and_selected_pixels(self):
        image = Image.new("RGBA", (10, 8))
        result = pixel_tools.draw(image, (0, 0), (4, 0), (255, 0, 0, 80), 3)
        self.assertEqual(result.getbbox(), (0, 0, 6, 2))
        self.assertEqual(result.getpixel((3, 1)), (255, 0, 0, 80))
        selected = pixel_tools.draw(
            image, (0, 0), (8, 6), (255, 0, 0, 80), 5, selection=(2, 2, 4, 4)
        )
        self.assertEqual(selected.getbbox(), (2, 2, 4, 4))
        self.assertIsNone(image.getbbox())
        erased = pixel_tools.draw(result, (0, 0), (5, 0), (0, 0, 0, 0), 5)
        self.assertIsNone(erased.getbbox())
        for size in (0, 129, 1.5, True):
            with self.assertRaises(ValueError):
                pixel_tools.draw(image, (1, 1), (2, 2), (0, 0, 0, 255), size)

    def test_lines_all_directions_and_outline_filled_rectangles(self):
        image = Image.new("RGBA", (8, 8))
        color = (1, 2, 3, 100)
        for start, end in (((1, 1), (6, 6)), ((6, 1), (1, 6)), ((2, 6), (2, 1)), ((1, 3), (6, 3))):
            result = pixel_tools.draw(image, start, end, color)
            self.assertEqual(result.getpixel(start), color)
            self.assertEqual(result.getpixel(end), color)
            self.assertEqual(result.tobytes(), pixel_tools.draw(image, end, start, color).tobytes())
        outlined = pixel_tools.draw(image, (6, 6), (1, 1), color, 2, rectangle=True)
        self.assertEqual(outlined.getpixel((1, 1)), color)
        self.assertEqual(outlined.getpixel((3, 3))[3], 0)
        filled = pixel_tools.draw(image, (6, 6), (1, 1), color, rectangle=True, filled=True)
        self.assertEqual(filled.getpixel((3, 3)), color)

    def test_overlapping_moves_preserve_alpha_clear_source_and_clamp_edges(self):
        image = Image.new("RGBA", (7, 3))
        image.putpixel((1, 1), (200, 40, 60, 90))
        image.putpixel((2, 1), (30, 80, 100, 180))
        result, rect = pixel_tools.move(image, (1, 1, 3, 2), 1, 0)
        self.assertEqual(rect, (2, 1, 4, 2))
        self.assertEqual(result.getpixel((1, 1)), (0, 0, 0, 0))
        self.assertEqual(result.getpixel((2, 1)), (200, 40, 60, 90))
        self.assertEqual(result.getpixel((3, 1)), (30, 80, 100, 180))
        moved, rect = pixel_tools.move(image, (1, 1, 3, 2), -100, 100)
        self.assertEqual(rect, (0, 2, 2, 3))
        self.assertEqual(moved.getpixel((0, 2)), image.getpixel((1, 1)))
        self.assertEqual(image.getpixel((1, 1)), (200, 40, 60, 90))

    def test_paste_composites_alpha_and_clips_without_resizing(self):
        image = Image.new("RGBA", (4, 4), (0, 0, 255, 255))
        patch = Image.new("RGBA", (3, 3), (255, 0, 0, 80))
        result, rect = pixel_tools.paste(image, patch, (3, 2))
        self.assertEqual(rect, (3, 2, 4, 4))
        self.assertEqual(result.size, image.size)
        self.assertEqual(result.getpixel((3, 2)), (80, 0, 175, 255))
        self.assertEqual(result.getpixel((2, 2)), (0, 0, 255, 255))

    def test_selection_rotation_fits_and_canvas_transforms_are_reversible(self):
        image = Image.new("RGBA", (6, 4))
        image.putpixel((1, 1), (255, 0, 0, 120))
        image.putpixel((2, 1), (0, 255, 0, 200))
        result, rect = pixel_tools.transform(image, "rotate_cw", (1, 1, 3, 2))
        self.assertEqual(rect, (1, 1, 2, 3))
        self.assertEqual(result.getpixel((1, 1)), (255, 0, 0, 120))
        self.assertEqual(result.getpixel((1, 2)), (0, 255, 0, 200))
        current = image
        for _ in range(4):
            current, _ = pixel_tools.transform(current, "rotate_cw")
        self.assertEqual(current.tobytes(), image.tobytes())
        for operation in ("flip_horizontal", "flip_vertical"):
            current, _ = pixel_tools.transform(image, operation)
            current, _ = pixel_tools.transform(current, operation)
            self.assertEqual(current.tobytes(), image.tobytes())
        with self.assertRaises(ValueError):
            pixel_tools.transform(Image.new("RGBA", (2, 10)), "rotate_cw", (0, 0, 2, 10))


if __name__ == "__main__":
    unittest.main()
