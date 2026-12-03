import tempfile
import unittest
from pathlib import Path

from pixel_forge.methods import dimensions, parameters
from pixel_forge.model import Comparison, Node, Session


class ModelTests(unittest.TestCase):
    def test_branch_history_and_selection(self):
        session = Session()
        root = Node(Path("root.png"), "Original", (20, 20))
        session.add(root)
        a = Node(Path("a.svg"), "Pixelpure", (20, 20), root.id, "pixelpure")
        session.add(a)
        b = Node(Path("b.png"), "HQ4x", (80, 80), root.id, "hq4x")
        session.add(b)
        self.assertEqual(session.selected, root.id)
        self.assertEqual(session.input, root.id)
        self.assertIn("HQ4x", session.recipe(b.id))
        self.assertNotIn("Pixelpure", session.recipe(b.id))

    def test_comparison_choices_and_undo(self):
        c = Comparison("input", ["a", "b", "c", "d"])
        c.choose("challenger")
        self.assertEqual(c.champion, "a")
        c.choose("tie")
        self.assertEqual(c.shortlist, {"a", "b"})
        c.choose("skip")
        self.assertEqual(c.challenger, "d")
        c.undo()
        self.assertEqual(c.challenger, "c")
        c.undo()
        self.assertEqual(c.shortlist, set())
        c.undo()
        self.assertEqual(c.champion, "input")
        self.assertEqual(c.queue, ["a", "b", "c", "d"])

    def test_cache_keys_include_content_and_params(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "a"
            p.write_bytes(b"a")
            key = Session.cache_key(p, "hq4x", {})
            self.assertEqual(key, Session.cache_key(p, "hq4x", {}))
            self.assertNotEqual(key, Session.cache_key(p, "hq4x", {"factor": 2}))
            p.write_bytes(b"b")
            self.assertNotEqual(key, Session.cache_key(p, "hq4x", {}))

    def test_parameter_validation_and_sizes(self):
        with self.assertRaises(ValueError):
            parameters("xbrz", 7)
        with self.assertRaises(ValueError):
            parameters("nearest_neighbor", 1.5)
        self.assertEqual(dimensions("hq4x", (8, 6), {}), (32, 24))
        self.assertEqual(dimensions("scale", (8, 6), {"factor": 0.5}), (4, 3))
