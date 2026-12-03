"""Exact raster preview of Pixel Forge's rectilinear SVGs, without edge antialiasing."""

import xml.etree.ElementTree as ET

from PIL import Image, ImageDraw

SVG = "{http://www.w3.org/2000/svg}"


def decode(svg):
    """Return the SVG's source pixel grid, or None for general vector artwork.

    Only our strict, non-overlapping rectangle schema is recognized. ViewBox stays
    authoritative so plain vector scaling does not expand the source pixel grid.
    """
    root = ET.fromstring(svg)
    if root.tag != SVG + "svg" or root.get("shape-rendering") != "crispEdges":
        return None
    if set(root.attrib) - {"width", "height", "viewBox", "shape-rendering", "data-pixel-forge"}:
        return None
    try:
        box = [float(v) for v in root.attrib["viewBox"].split()]
        if len(box) != 4 or box[:2] != [0, 0] or any(v != int(v) for v in box):
            return None
        width, height = map(int, box[2:])
        if width < 1 or height < 1 or width * height > 128_000_000:
            return None
        rects = []
        # Legacy files have no marker. Check that their rectangles do not overlap
        # before using replacement writes instead of SVG alpha compositing.
        coverage = Image.new("1", (width, height)) if not root.get("data-pixel-forge") else None
        for group in root:
            if group.tag != SVG + "g" or set(group.attrib) - {"fill", "fill-opacity"}:
                return None
            fill = group.attrib["fill"]
            if len(fill) != 7 or not fill.startswith("#"):
                return None
            rgb = tuple(int(fill[i : i + 2], 16) for i in (1, 3, 5))
            rgba = rgb + (round(float(group.get("fill-opacity", "1")) * 255),)
            for rect in group:
                if rect.tag != SVG + "rect" or set(rect.attrib) != {"x", "y", "width", "height"}:
                    return None
                x, y, w, h = (int(rect.attrib[k]) for k in ("x", "y", "width", "height"))
                if x < 0 or y < 0 or w < 1 or h < 1 or x + w > width or y + h > height:
                    return None
                if coverage is not None:
                    if coverage.crop((x, y, x + w, y + h)).getbbox():
                        return None
                    ImageDraw.Draw(coverage).rectangle((x, y, x + w - 1, y + h - 1), fill=1)
                rects.append(((x, y, x + w - 1, y + h - 1), rgba))
        image = Image.new("RGBA", (width, height))
        painter = ImageDraw.Draw(image)
        for bounds, color in rects:
            painter.rectangle(bounds, fill=color)
        return image
    except (KeyError, ValueError, OverflowError):
        return None
