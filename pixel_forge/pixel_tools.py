"""Exact RGBA drawing, selection compositing, and orthogonal transforms."""

from PIL import Image, ImageDraw

TRANSFORMS = {
    "flip_horizontal": ((-1, 0, 0, 1), Image.Transpose.FLIP_LEFT_RIGHT),
    "flip_vertical": ((1, 0, 0, -1), Image.Transpose.FLIP_TOP_BOTTOM),
    "rotate_cw": ((0, 1, -1, 0), Image.Transpose.ROTATE_270),
    "rotate_ccw": ((0, -1, 1, 0), Image.Transpose.ROTATE_90),
    "rotate_180": ((-1, 0, 0, -1), Image.Transpose.ROTATE_180),
}


def bounds(rect, size):
    if len(rect) != 4 or any(type(v) is not int for v in rect):
        raise ValueError("Invalid pixel selection")
    x0, y0, x1, y1 = rect
    if not (0 <= x0 < x1 <= size[0] and 0 <= y0 < y1 <= size[1]):
        raise ValueError("Selection must be inside the canvas")
    return tuple(rect)


def line_points(start, end):
    x, y = start
    end_x, end_y = end
    dx, dy = abs(end_x - x), -abs(end_y - y)
    sx, sy = (1 if x < end_x else -1), (1 if y < end_y else -1)
    error = dx + dy
    while True:
        yield x, y
        if (x, y) == (end_x, end_y):
            return
        twice = 2 * error
        if twice >= dy:
            error += dy
            x += sx
        if twice <= dx:
            error += dx
            y += sy


def draw(image, start, end, ink, width=1, *, rectangle=False, filled=False, selection=None):
    if type(width) is not int or not 1 <= width <= 128:
        raise ValueError("Brush size must be 1–128 pixels")
    result = image.copy()
    painter = ImageDraw.Draw(result)
    if rectangle:
        x0, x1 = sorted((start[0], end[0]))
        y0, y1 = sorted((start[1], end[1]))
        painter.rectangle((x0, y0, x1, y1), fill=ink if filled else None, outline=ink, width=width)
    else:
        half = width // 2
        for x, y in line_points(start, end):
            painter.rectangle(
                (x - half, y - half, x - half + width - 1, y - half + width - 1), fill=ink
            )
    if selection is not None:
        rect = bounds(selection, image.size)
        clipped = image.copy()
        clipped.paste(result.crop(rect), rect[:2])
        return clipped
    return result


def paste(image, patch, position):
    """Composite onto the artwork, clipping at the right/bottom canvas edges."""
    x, y = position
    if not (0 <= x < image.width and 0 <= y < image.height):
        raise ValueError("Paste position must be inside the canvas")
    width, height = min(patch.width, image.width - x), min(patch.height, image.height - y)
    result = image.copy()
    result.alpha_composite(patch.convert("RGBA").crop((0, 0, width, height)), (x, y))
    return result, (x, y, x + width, y + height)


def move(image, selection, dx, dy):
    x0, y0, x1, y1 = bounds(selection, image.size)
    dx = max(-x0, min(dx, image.width - x1))
    dy = max(-y0, min(dy, image.height - y1))
    if dx == 0 and dy == 0:
        return image.copy(), (x0, y0, x1, y1)
    result = image.copy()
    result.paste((0, 0, 0, 0), (x0, y0, x1, y1))
    return paste(result, image.crop((x0, y0, x1, y1)), (x0 + dx, y0 + dy))


def transform(image, operation, selection=None):
    if operation not in TRANSFORMS:
        raise ValueError("Unknown artwork transform")
    transpose = TRANSFORMS[operation][1]
    if selection is None:
        return image.transpose(transpose), None
    rect = bounds(selection, image.size)
    patch = image.crop(rect).transpose(transpose)
    if patch.width > image.width or patch.height > image.height:
        raise ValueError(
            "Rotated selection does not fit the canvas. Deselect to rotate the whole canvas."
        )
    x = min(rect[0], image.width - patch.width)
    y = min(rect[1], image.height - patch.height)
    result = image.copy()
    result.paste((0, 0, 0, 0), rect)
    return paste(result, patch, (x, y))


def transform_layers(layers, operation, size):
    from .text_layers import validate

    matrix = TRANSFORMS[operation][0]
    a, b, c, d = matrix
    tx = size[0] if operation in ("flip_horizontal", "rotate_180") else 0
    if operation == "rotate_cw":
        tx = size[1]
    ty = size[1] if operation in ("flip_vertical", "rotate_180") else 0
    if operation == "rotate_ccw":
        ty = size[0]
    result = []
    for layer in validate(layers):
        x, y = layer["x"], layer["y"]
        u, v, w, z = layer["basis"]
        layer.update(
            x=a * x + c * y + tx,
            y=b * x + d * y + ty,
            basis=[a * u + c * v, b * u + d * v, a * w + c * z, b * w + d * z],
        )
        result.append(layer)
    return validate(result)
