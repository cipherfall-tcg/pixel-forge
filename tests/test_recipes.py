import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from PySide6.QtCore import QLockFile, QSaveFile

from pixel_forge import recipes
from pixel_forge.model import Node, Session


class RecipeTests(unittest.TestCase):
    def test_capture_only_selected_branch_with_detached_parameters(self):
        session = Session()
        root = Node(Path("source.png"), "Original", (4, 4))
        session.add(root)
        first = Node(Path("first.png"), "Scale", (8, 8), root.id, "nearest_neighbor", {"scale": 2})
        session.add(first)
        sibling = Node(Path("other.svg"), "Trace", (4, 4), root.id, "smooth", {"preset": "soft"})
        session.add(sibling)
        last = Node(Path("last.svg"), "Pixelpure", (8, 8), first.id, "pixelpure")
        session.add(last)
        result = recipes.capture(session, last.id)
        self.assertEqual([s["method"] for s in result], ["nearest_neighbor", "pixelpure"])
        result[0]["params"]["scale"] = 9
        self.assertEqual(first.params, {"scale": 2})
        with self.assertRaisesRegex(ValueError, "1–64"):
            recipes.capture(session, root.id)
        last.method = "pixel_edit"
        with self.assertRaisesRegex(ValueError, "Freehand"):
            recipes.capture(session, last.id)
        first.parent = last.id
        with self.assertRaisesRegex(ValueError, "history"):
            recipes.capture(session, last.id)

    def test_invalid_steps_and_unsafe_parameters(self):
        normalized = recipes.validate_steps(
            [{"method": "nearest_neighbor", "params": {"scale": 2.0}}]
        )
        self.assertIs(type(normalized[0]["params"]["scale"]), int)
        for steps in (
            [],
            [{"method": "shell", "params": {}}],
            [{"method": "scale", "params": {"factor": float("inf")}}],
            [{"method": "scale", "params": {"factor": True}}],
            [{"method": "nearest_neighbor", "params": {"scale": 1.5}}],
            [{"method": "xbrz", "params": {"factor": 7}}],
            [{"method": "smooth", "params": {"preset": "unknown"}}],
            [{"method": "pixelpure", "params": {"overwrite": True}}],
            [{"method": "pad", "params": {"raster_size": [4, 4]}}],
            [{"method": "pixelpure", "params": {}}] * 65,
        ):
            with self.subTest(steps=steps[:1]), self.assertRaises(ValueError):
                recipes.validate_steps(steps)

    def test_library_persistence_replace_delete_and_locked_update(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "recipes.json"
            first = [{"method": "scale2x", "params": {}}]
            second = [{"method": "pixelpure", "params": {}}]
            recipes.update("My recipe", first, path=path)
            recipes.update("Other", second, path=path)
            with self.assertRaises(FileExistsError):
                recipes.update("My recipe", second, path=path)
            self.assertEqual(recipes.load(path), {"My recipe": first, "Other": second})
            recipes.update("My recipe", second, replace=True, path=path)
            recipes.update("Other", None, path=path)
            self.assertEqual(recipes.load(path), {"My recipe": second})
            lock = QLockFile(str(path) + ".lock")
            self.assertTrue(lock.tryLock(0))
            try:
                with self.assertRaisesRegex(OSError, "Another window"):
                    recipes.update("Third", first, path=path)
            finally:
                lock.unlock()
            self.assertEqual(recipes.load(path), {"My recipe": second})

    def test_failed_atomic_commit_and_corrupt_library_are_preserved(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "recipes.json"
            first = [{"method": "scale2x", "params": {}}]
            recipes.update("Saved", first, path=path)
            original = path.read_bytes()
            with patch.object(QSaveFile, "commit", return_value=False), self.assertRaises(OSError):
                recipes.update("New", first, path=path)
            self.assertEqual(path.read_bytes(), original)
            path.write_text("{broken")
            with self.assertRaises(ValueError):
                recipes.update("New", first, path=path)
            self.assertEqual(path.read_text(), "{broken")
            path.write_text(json.dumps({"schema": 2, "recipes": {}}))
            with self.assertRaisesRegex(ValueError, "version"):
                recipes.load(path)


if __name__ == "__main__":
    unittest.main()
