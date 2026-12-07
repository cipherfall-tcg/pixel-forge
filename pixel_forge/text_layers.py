"""Validated editable lettering rendered by Qt at the destination resolution."""

import copy
import math
import os
import uuid

from PIL import Image

from .editing import check_size, color, hex_color

_application = None


def ensure_application():
    global _application
    from PySide6.QtWidgets import QApplication

    if QApplication.instance() is None:
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        _application = QApplication([])


def new_layer(size):
    from PySide6.QtGui import QFont, QFontInfo

    ensure_application()
    return dict(
        id=uuid.uuid4().hex,
        text="Your text",
        font=QFontInfo(QFont("Sans Serif")).family(),
        size=max(8, min(48, size[1] // 12)),
        x=round(size[0] * 0.1),
        y=round(size[1] * 0.1),
        width=max(1, round(size[0] * 0.8)),
        color="#ffffffff",
        bold=False,
        italic=False,
        visible=True,
        align="left",
        basis=[1, 0, 0, 1],
    )


def validate(layers):
    if not isinstance(layers, list) or len(layers) > 64:
        raise ValueError("A document supports up to 64 text layers")
    result, ids = [], set()
    for value in layers:
        if not isinstance(value, dict):
            raise ValueError("Invalid text layer")
        layer = dict(value)
        for key, maximum in (("id", 128), ("text", 4096), ("font", 256)):
            if not isinstance(layer.get(key), str) or len(layer[key]) > maximum:
                raise ValueError("Invalid text layer " + key)
        if not layer["id"] or layer["id"] in ids or not layer["font"]:
            raise ValueError("Duplicate text layer or missing font")
        ids.add(layer["id"])
        for key in ("x", "y", "size", "width"):
            number = layer.get(key)
            if type(number) not in (float, int) or not math.isfinite(number) or abs(number) > 32768:
                raise ValueError("Invalid text layer position or size")
        if not 1 <= layer["size"] <= 4096 or not 1 <= layer["width"] <= 32768:
            raise ValueError("Invalid text layer size or width")
        for key in ("bold", "italic", "visible"):
            if type(layer.get(key)) is not bool:
                raise ValueError("Invalid text layer style")
        if layer.get("align") not in ("left", "center", "right"):
            raise ValueError("Invalid text alignment")
        basis = layer.get("basis", [1, 0, 0, 1])
        if (
            not isinstance(basis, list)
            or len(basis) != 4
            or any(type(v) is not int or v not in (-1, 0, 1) for v in basis)
            or basis[0] ** 2 + basis[1] ** 2 != 1
            or basis[2] ** 2 + basis[3] ** 2 != 1
            or basis[0] * basis[2] + basis[1] * basis[3] != 0
        ):
            raise ValueError("Invalid text layer orientation")
        layer["basis"] = basis.copy()
        layer["color"] = hex_color(color(layer.get("color")), True)
        result.append(layer)
    return result


def paint(painter, layers, *, outlines=True):
    from PySide6.QtGui import QTransform

    for layer in validate(layers):
        if not layer["visible"]:
            continue
        painter.save()
        try:
            painter.translate(layer["x"], layer["y"])
            painter.setTransform(QTransform(*layer["basis"], 0, 0), combine=True)
            painter.translate(-layer["x"], -layer["y"])
            _paint_layer(painter, layer, outlines)
        finally:
            painter.restore()


def _paint_layer(painter, layer, outlines):
    from PySide6.QtCore import QPointF, QRectF, Qt
    from PySide6.QtGui import (
        QColor,
        QFont,
        QPainter,
        QPainterPath,
        QTextLayout,
        QTextOption,
        QTransform,
    )

    font = QFont(layer["font"])
    font.setHintingPreference(QFont.HintingPreference.PreferNoHinting)
    font.setStyleStrategy(
        QFont.StyleStrategy.PreferAntialias | QFont.StyleStrategy.NoSubpixelAntialias
    )
    font.setPixelSize(round(layer["size"]))
    font.setBold(layer["bold"])
    font.setItalic(layer["italic"])
    painter.setFont(font)
    painter.setPen(QColor(*color(layer["color"])))
    option = QTextOption()
    option.setAlignment(
        {
            "left": Qt.AlignmentFlag.AlignLeft,
            "center": Qt.AlignmentFlag.AlignHCenter,
            "right": Qt.AlignmentFlag.AlignRight,
        }[layer["align"]]
    )
    option.setWrapMode(QTextOption.WrapMode.WrapAtWordBoundaryOrAnywhere)
    option.setUseDesignMetrics(True)
    if not outlines:
        painter.drawText(
            QRectF(layer["x"], layer["y"], layer["width"], 65536), layer["text"], option
        )
        return
    # Raster glyph caches can depend on prior GUI zooms. Paint shaped font
    # outlines instead, so previews and isolated export workers agree.
    design_font = QFont(font)
    design_font.setPixelSize(1000)
    design_scale = round(layer["size"]) / 1000
    layout = QTextLayout(layer["text"].replace("\r\n", "\n").replace("\n", "\u2028"), design_font)
    layout.setTextOption(option)
    layout.beginLayout()
    y = 0
    while y * design_scale < 65536:
        line = layout.createLine()
        if not line.isValid():
            break
        line.setLineWidth(layer["width"] / design_scale)
        line.setPosition(QPointF(0, y))
        y += line.height()
    layout.endLayout()
    path = QPainterPath()
    for run in layout.glyphRuns():
        glyphs = {}
        raw = run.rawFont()
        for index, position in zip(run.glyphIndexes(), run.positions()):
            if index not in glyphs:
                glyphs[index] = raw.pathForGlyph(index)
            transform = QTransform.fromTranslate(
                layer["x"] + position.x() * design_scale,
                layer["y"] + position.y() * design_scale,
            )
            transform.scale(design_scale, design_scale)
            path.addPath(transform.map(glyphs[index]))
    painter.save()
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QColor(*color(layer["color"])))
    painter.drawPath(path)
    painter.restore()


def qimage(image):
    from PySide6.QtGui import QImage

    image = image.convert("RGBA")
    return QImage(image.tobytes(), image.width, image.height, QImage.Format.Format_RGBA8888).copy()


def pillow(image):
    from PySide6.QtGui import QImage

    image = image.convertToFormat(QImage.Format.Format_RGBA8888)
    return Image.frombytes(
        "RGBA",
        (image.width(), image.height()),
        bytes(image.constBits()),
        "raw",
        "RGBA",
        image.bytesPerLine(),
    ).copy()


def render(base, layers, size=None, *, smooth=False, max_mp=128):
    from PySide6.QtCore import QRectF
    from PySide6.QtGui import QImage, QPainter

    ensure_application()
    size = size or base.size
    check_size(size, max_mp)
    output = QImage(*size, QImage.Format.Format_RGBA8888)
    output.fill(0)
    painter = QPainter(output)
    try:
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, smooth)
        painter.drawImage(QRectF(0, 0, *size), qimage(base))
        painter.scale(size[0] / base.width, size[1] / base.height)
        paint(painter, layers)
    finally:
        painter.end()
    return pillow(output)


def translated(layers, dx, dy):
    result = copy.deepcopy(layers)
    for layer in result:
        layer["x"] += dx
        layer["y"] += dy
    return validate(result)
