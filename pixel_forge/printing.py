"""Physical card geometry, DPI-tagged PNGs and paginated PDF proof sheets."""

import math
import os
import tempfile
from contextlib import contextmanager
from dataclasses import asdict, dataclass
from pathlib import Path

from . import artwork, text_layers
from .editing import check_size
from .progress import report


@dataclass(frozen=True)
class PrintSpec:
    width_mm: float = 63
    height_mm: float = 88
    dpi: int = 300
    bleed_mm: float = 3
    safe_mm: float = 3
    fit: str = "cover"
    smooth: bool = False
    paper: str = "A4"
    landscape: bool = False
    margin_mm: float = 10
    gap_mm: float = 2
    proof_guides: bool = False

    def __post_init__(self):
        for key in ("width_mm", "height_mm", "bleed_mm", "safe_mm", "margin_mm", "gap_mm"):
            value = getattr(self, key)
            if type(value) not in (float, int) or not math.isfinite(value):
                raise ValueError("Print dimensions must be finite numbers")
        if not (1 <= self.width_mm <= 500 and 1 <= self.height_mm <= 500):
            raise ValueError("Card dimensions must be 1–500 mm")
        if type(self.dpi) is not int or not 72 <= self.dpi <= 1200:
            raise ValueError("DPI must be 72–1200")
        if (
            not 0 <= self.bleed_mm <= 20
            or not 0 <= self.safe_mm < min(self.width_mm, self.height_mm) / 2
        ):
            raise ValueError("Invalid bleed or safe-area inset")
        if not 0 <= self.margin_mm <= 100 or not 0 <= self.gap_mm <= 50:
            raise ValueError("Invalid page margin or spacing")
        if self.fit not in ("cover", "contain") or self.paper not in ("A4", "Letter", "A3"):
            raise ValueError("Invalid print layout")
        if any(type(getattr(self, k)) is not bool for k in ("smooth", "landscape", "proof_guides")):
            raise ValueError("Invalid print option")

    @classmethod
    def from_dict(cls, settings):
        if not isinstance(settings, dict):
            raise ValueError("Invalid print settings")
        try:
            return cls(**settings)
        except TypeError as error:
            raise ValueError("Unknown print setting") from error

    def state(self):
        return asdict(self)

    @property
    def outer_mm(self):
        return self.width_mm + 2 * self.bleed_mm, self.height_mm + 2 * self.bleed_mm

    @property
    def pixels(self):
        return tuple(max(1, round(mm * self.dpi / 25.4)) for mm in self.outer_mm)

    @property
    def page_mm(self):
        size = {"A4": (210, 297), "Letter": (215.9, 279.4), "A3": (297, 420)}[self.paper]
        return size[::-1] if self.landscape else size

    def grid(self):
        width, height = self.page_mm
        card_w, card_h = self.outer_mm
        cols = math.floor((width - 2 * self.margin_mm + self.gap_mm) / (card_w + 6 + self.gap_mm))
        rows = math.floor(
            (height - 2 * self.margin_mm - 8 + self.gap_mm) / (card_h + 11 + self.gap_mm)
        )
        if cols < 1 or rows < 1:
            raise ValueError("The card, bleed and crop marks do not fit this paper layout")
        return cols, rows


def placement(size, rect, fit):
    from PySide6.QtCore import QRectF

    factor = (max if fit == "cover" else min)(rect.width() / size[0], rect.height() / size[1])
    width, height = size[0] * factor, size[1] * factor
    return QRectF(
        rect.x() + (rect.width() - width) / 2,
        rect.y() + (rect.height() - height) / 2,
        width,
        height,
    )


def asset_size(asset):
    source = Path(asset["source"])
    if source.suffix.lower() == ".svg":
        import xml.etree.ElementTree as ET

        root = ET.fromstring(source.read_bytes())
        size = tuple(float(root.attrib[k]) for k in ("width", "height"))
        if any(not math.isfinite(v) or v <= 0 or v > 32768 for v in size):
            raise ValueError("Invalid SVG print dimensions")
        return size
    from PIL import Image

    with Image.open(source) as image:
        check_size(image.size, 128)
        size = image.size
        if image.getexif().get(274) in (5, 6, 7, 8):
            size = size[::-1]
        return size


def draw_asset(painter, asset, rect, spec, *, include_text=True):
    from PySide6.QtCore import QByteArray
    from PySide6.QtGui import QPainter
    from PySide6.QtSvg import QSvgRenderer

    size = asset_size(asset)
    destination = placement(size, rect, spec.fit)
    painter.save()
    try:
        painter.setClipRect(rect)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, spec.smooth)
        source = Path(asset["source"])
        if source.suffix.lower() == ".svg":
            renderer = QSvgRenderer(QByteArray(source.read_bytes()))
            if not renderer.isValid():
                raise ValueError("Invalid SVG print source")
            renderer.render(painter, destination)
        else:
            painter.drawImage(destination, text_layers.qimage(artwork.read_image(source)))
        if include_text and asset.get("layers"):
            painter.translate(destination.x(), destination.y())
            painter.scale(destination.width() / size[0], destination.height() / size[1])
            text_layers.paint(painter, asset["layers"])
    finally:
        painter.restore()


def raster(asset, spec, *, max_mp=128, size=None, include_text=True):
    from PySide6.QtCore import QRectF
    from PySide6.QtGui import QImage, QPainter

    text_layers.ensure_application()
    size = size or spec.pixels
    check_size(size, max_mp)
    image = QImage(*size, QImage.Format.Format_RGBA8888)
    image.fill(0)
    painter = QPainter(image)
    try:
        draw_asset(painter, asset, QRectF(0, 0, *size), spec, include_text=include_text)
    finally:
        painter.end()
    return image


def paint_guides(painter, spec, pixels_per_mm=1):
    from PySide6.QtCore import QRectF, Qt
    from PySide6.QtGui import QColor, QPen

    for inset, color, style in (
        (spec.bleed_mm, "#00b4d8", Qt.PenStyle.SolidLine),
        (spec.bleed_mm + spec.safe_mm, "#e5a500", Qt.PenStyle.DashLine),
    ):
        pen = QPen(QColor(color), 1.2 / pixels_per_mm)
        pen.setStyle(style)
        painter.setPen(pen)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawRect(
            QRectF(inset, inset, spec.outer_mm[0] - 2 * inset, spec.outer_mm[1] - 2 * inset)
        )


@contextmanager
def atomic_output(target, assets):
    target = Path(target)
    if any(target.resolve() == Path(a["source"]).resolve() for a in assets):
        raise ValueError("A print export cannot replace its source artwork")
    descriptor, temporary = tempfile.mkstemp(
        prefix=".pixel-forge-print-", suffix=target.suffix, dir=target.parent
    )
    os.close(descriptor)
    try:
        yield Path(temporary)
        with open(temporary, "rb+") as output:
            os.fsync(output.fileno())
        os.replace(temporary, target)
    finally:
        Path(temporary).unlink(missing_ok=True)


def export_png(asset, target, spec, *, max_mp=128):
    if Path(target).suffix.lower() != ".png":
        raise ValueError("Print image output must be PNG")
    report("Rendering print artwork")
    image = text_layers.pillow(raster(asset, spec, max_mp=max_mp))
    with atomic_output(target, [asset]) as temporary:
        report("Writing print PNG")
        image.save(temporary, format="PNG", dpi=(spec.dpi, spec.dpi))
    return Path(target)


def export_pdf(assets, target, spec, *, max_mp=128):
    from PySide6.QtCore import QMarginsF, QPointF, QRectF
    from PySide6.QtGui import (
        QColor,
        QFont,
        QFontMetricsF,
        QPageLayout,
        QPageSize,
        QPainter,
        QPdfWriter,
        QPen,
    )

    if not assets or len(assets) > 512:
        raise ValueError("A proof sheet requires 1–512 images")
    if Path(target).suffix.lower() != ".pdf":
        raise ValueError("Proof sheet output must be PDF")
    check_size(spec.pixels, max_mp)
    cols, rows = spec.grid()
    per_page = cols * rows
    pages = math.ceil(len(assets) / per_page)
    text_layers.ensure_application()
    with atomic_output(target, assets) as temporary:
        report("Preparing PDF proof sheets")
        writer = QPdfWriter(str(temporary))
        writer.setResolution(72)
        writer.setTitle("Pixel Forge print proof")
        writer.setCreator("Pixel Forge")
        paper = QPageSize(getattr(QPageSize.PageSizeId, spec.paper))
        writer.setPageLayout(
            QPageLayout(
                paper,
                QPageLayout.Orientation.Landscape
                if spec.landscape
                else QPageLayout.Orientation.Portrait,
                QMarginsF(0, 0, 0, 0),
            )
        )
        painter = QPainter(writer)
        if not painter.isActive():
            raise OSError("Could not create the PDF proof sheet")
        painter.setRenderHint(QPainter.RenderHint.LosslessImageRendering, True)
        try:
            report("Rendering PDF cards", 0, len(assets), "cards")
            for index, asset in enumerate(assets):
                slot = index % per_page
                if slot == 0:
                    if index and not writer.newPage():
                        raise OSError("Could not add PDF page")
                    painter.resetTransform()
                    painter.scale(72 / 25.4, 72 / 25.4)
                    font = QFont("Sans Serif")
                    font.setPixelSize(3)
                    painter.setFont(font)
                    painter.setPen(QColor("#333333"))
                    painter.drawText(
                        QRectF(
                            spec.margin_mm,
                            spec.page_mm[1] - spec.margin_mm - 5,
                            spec.page_mm[0] - 2 * spec.margin_mm,
                            5,
                        ),
                        f"Pixel Forge proof - {spec.width_mm:g} x {spec.height_mm:g} mm - "
                        f"{spec.dpi} DPI - Page {index // per_page + 1}/{pages} - Print at 100%",
                    )
                col, row = slot % cols, slot // cols
                width, height = spec.outer_mm
                x = spec.margin_mm + col * (width + 6 + spec.gap_mm) + 3
                y = spec.margin_mm + row * (height + 11 + spec.gap_mm) + 3
                rect = QRectF(x, y, width, height)
                image = raster(asset, spec, max_mp=max_mp, include_text=False)
                painter.drawImage(rect, image)
                if asset.get("layers"):
                    size = asset_size(asset)
                    placed = placement(size, rect, spec.fit)
                    painter.save()
                    painter.setClipRect(rect)
                    painter.translate(placed.x(), placed.y())
                    painter.scale(placed.width() / size[0], placed.height() / size[1])
                    text_layers.paint(painter, asset["layers"], outlines=False)
                    painter.restore()
                if spec.proof_guides:
                    painter.save()
                    painter.translate(x, y)
                    paint_guides(painter, spec, 72 / 25.4)
                    painter.restore()
                painter.setPen(QPen(QColor("black"), 0.15))
                for trim_x in (x + spec.bleed_mm, x + width - spec.bleed_mm):
                    painter.drawLine(QPointF(trim_x, y - 2.5), QPointF(trim_x, y - 0.5))
                    painter.drawLine(
                        QPointF(trim_x, y + height + 0.5), QPointF(trim_x, y + height + 2.5)
                    )
                for trim_y in (y + spec.bleed_mm, y + height - spec.bleed_mm):
                    painter.drawLine(QPointF(x - 2.5, trim_y), QPointF(x - 0.5, trim_y))
                    painter.drawLine(
                        QPointF(x + width + 0.5, trim_y), QPointF(x + width + 2.5, trim_y)
                    )
                font = QFont("Sans Serif")
                font.setPixelSize(3)
                painter.setFont(font)
                label = f"{index + 1}. {asset.get('label', Path(asset['source']).name)}"
                from PySide6.QtCore import Qt

                label = QFontMetricsF(font).elidedText(label, Qt.TextElideMode.ElideRight, width)
                painter.drawText(QRectF(x, y + height + 3, width, 5), label)
                report("Rendering PDF cards", index + 1, len(assets), "cards")
        finally:
            report("Finalizing PDF")
            painter.end()
        del writer
    return dict(path=str(target), pages=pages, cards=len(assets))
