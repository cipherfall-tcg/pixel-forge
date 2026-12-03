"""SVG-to-Pillow rendering for standalone Qt bundles and GUI workers."""

import os

from PIL import Image

_application = None


def render(svg):
    global _application
    import xml.etree.ElementTree as ET

    from .pixel_svg import decode

    pixels = decode(svg)
    if pixels is not None:
        root = ET.fromstring(svg)
        size = tuple(max(1, round(float(root.attrib[k]))) for k in ("width", "height"))
        return pixels.resize(size, Image.Resampling.NEAREST)

    from PySide6.QtCore import QByteArray, QRectF
    from PySide6.QtGui import QImage, QPainter
    from PySide6.QtSvg import QSvgRenderer
    from PySide6.QtWidgets import QApplication

    if QApplication.instance() is None:
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        _application = QApplication([])
    renderer = QSvgRenderer(QByteArray(svg))
    if not renderer.isValid():
        raise ValueError("Invalid or unsupported SVG")
    size = renderer.defaultSize()
    if size.width() < 1 or size.height() < 1:
        raise ValueError("SVG has no positive pixel dimensions")
    image = QImage(size, QImage.Format.Format_RGBA8888)
    image.fill(0)
    painter = QPainter(image)
    renderer.render(painter, QRectF(0, 0, size.width(), size.height()))
    painter.end()
    return Image.frombytes(
        "RGBA",
        (size.width(), size.height()),
        bytes(image.constBits()),
        "raw",
        "RGBA",
        image.bytesPerLine(),
    ).copy()
