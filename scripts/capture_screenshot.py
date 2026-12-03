"""Reproduce the guide screenshot using the public synthetic robot fixture."""

import os
import time
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtWidgets import QApplication

from pixel_forge.gui import Window
from pixel_forge.model import Comparison

root = Path(__file__).resolve().parents[1]
app = QApplication.instance() or QApplication([])
window = Window()
window.show()


def wait():
    end = time.monotonic() + 60
    while time.monotonic() < end:
        app.processEvents()
        if not window.process and not window.queue:
            return
        time.sleep(0.01)
    raise RuntimeError("Screenshot generation timed out")


try:
    window.load_images([str(root / "examples/robot.png"), str(root / "examples/scene.jpg")])
    wait()
    window.generate_batch()
    wait()
    assert len(window.round_results) == 12, window.status.text()
    challenger = next(n for n in window.round_results if window.session.nodes[n].method == "xbrz")
    window.comparison = Comparison(window.session.input, [challenger])
    window.show_pair()
    window.status.setText("Compare methods, then choose a result as the next input.")
    app.processEvents()
    destination = root / "docs/screenshots/workspace.png"
    destination.parent.mkdir(exist_ok=True)
    assert window.grab().save(str(destination))
    print(destination)
finally:
    window.close()
    app.processEvents()
