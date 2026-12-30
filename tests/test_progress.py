import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from PIL import Image

from pixel_forge import artwork, worker
from pixel_forge.progress import EventDecoder, Reporter, report, reporting


class ProgressTests(unittest.TestCase):
    def test_throttles_counts_but_delivers_transitions_and_endpoints(self):
        now, events = [0.0], []
        reporter = Reporter(events.append, lambda: now[0])
        reporter.report("Scan", 0, 100, "rows")
        now[0] = 0.01
        reporter.report("Scan", 1, 100, "rows")
        now[0] = 0.11
        reporter.report("Scan", 10, 100, "rows")
        reporter.report("Scan", 100, 100, "rows")
        reporter.report("Save")
        self.assertEqual([e.get("completed") for e in events], [0, 10, 100, None])

    def test_scoped_reporter_is_optional_and_restored_after_errors(self):
        events = []
        report("Disabled")
        with reporting(events.append):
            report("Outer")
            with self.assertRaises(ValueError), reporting(None):
                report("Disabled nested")
                raise ValueError()
            report("Restored")
        report("Disabled again")
        self.assertEqual([e["stage"] for e in events], ["Outer", "Restored"])

    def test_decoder_handles_fragmented_unicode_and_unterminated_result(self):
        events = []
        decoder = EventDecoder(events.append)
        event = dict(event="progress", stage="Tracing café 🔥")
        data = (json.dumps(event, ensure_ascii=False) + "\n").encode()
        for byte in data[:-1]:
            decoder.feed(bytes([byte]))
        self.assertEqual(events, [])
        decoder.feed(data[-1:] + b'{"ok":true,"path":"done"}')
        self.assertEqual(events, [event])
        self.assertIsNone(decoder.result)
        decoder.feed(b"", final=True)
        self.assertEqual(decoder.result, dict(ok=True, path="done"))
        decoder.feed(data)
        self.assertEqual(events, [event])

    def test_decoder_keeps_errors_and_rejects_invalid_progress(self):
        events = []
        decoder = EventDecoder(events.append)
        decoder.feed(b'warning\n{}\n[]\n{"event":"progress","stage":3}\n')
        self.assertEqual(events, [])
        self.assertIn("warning", decoder.diagnostics)
        decoder.feed(b'{"ok":false,"error":"bad input"}\n')
        self.assertEqual(decoder.result["error"], "bad input")
        self.assertIsNone(EventDecoder().result)

    def test_worker_reporting_preserves_outputs_and_result_shape(self):
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory)
            source = folder / "source.png"
            image = Image.new("RGBA", (16, 12), "red")
            image.save(source)
            expected = artwork.pixel_perfect(image)
            events = []
            result = worker.execute(
                dict(
                    kind="convert",
                    method="pixelpure",
                    source=str(source),
                    target=str(folder / "out.svg"),
                    preview=str(folder / "preview.png"),
                ),
                events.append,
            )
            self.assertEqual(Path(result["path"]).read_bytes(), expected)
            self.assertEqual(result["size"], [16, 12])
            self.assertNotIn("event", result)
            stages = [e["stage"] for e in events]
            self.assertIn("Scanning pixel rows", stages)
            self.assertIn("Building SVG", stages)
            self.assertIn("Writing output", stages)
            self.assertEqual(stages[-1], "Generating preview")
            self.assertTrue(any(e.get("completed") == 12 for e in events))

    def test_worker_protocol_is_opt_in_and_errors_stay_terminal(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "source.png"
            Image.new("RGBA", (2, 2), "blue").save(source)
            request = dict(kind="inspect", source=str(source))
            for enabled in (False, True):
                request["report_progress"] = enabled
                output = subprocess.run(
                    [sys.executable, "-m", "pixel_forge.worker"],
                    input=json.dumps(request),
                    capture_output=True,
                    text=True,
                    check=True,
                ).stdout
                if enabled:
                    records = [json.loads(line) for line in output.splitlines()]
                    self.assertGreater(len(records), 1)
                    self.assertEqual(records[0]["event"], "progress")
                    self.assertTrue(records[-1]["ok"])
                else:
                    self.assertTrue(json.loads(output)["ok"])
            request["source"] = str(source.with_name("missing.png"))
            failed = subprocess.run(
                [sys.executable, "-m", "pixel_forge.worker"],
                input=json.dumps(request),
                capture_output=True,
                text=True,
            )
            self.assertNotEqual(failed.returncode, 0)
            self.assertFalse(json.loads(failed.stdout.splitlines()[-1])["ok"])

    def test_palette_reports_real_selection_and_mapping_counts(self):
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory)
            source = folder / "colors.png"
            image = Image.new("RGBA", (8, 8))
            image.putdata([(n * 4, n * 2, n, 255) for n in range(64)])
            image.save(source)
            events = []
            result = worker.execute(
                dict(
                    kind="palette_suggest",
                    source=str(source),
                    target=str(folder / "palette.json"),
                    count=8,
                ),
                events.append,
            )
            mapping = json.loads(Path(result["path"]).read_text())
            self.assertEqual(len(mapping), 64)
            self.assertEqual(len(set(mapping.values())), 8)
            for stage, total in [("Selecting palette colors", 8), ("Mapping palette colors", 64)]:
                self.assertTrue(
                    any(
                        e["stage"] == stage
                        and e.get("completed") == total
                        and e.get("total") == total
                        for e in events
                    )
                )
