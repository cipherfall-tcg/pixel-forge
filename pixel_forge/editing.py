"""Deterministic RGBA pixel operations shared by the editor, workers and CLI."""

import json
import math
import sys
from collections import deque
from pathlib import Path

import numpy as np
from PIL import Image, ImageChops, ImageFilter, ImageOps

from . import artwork
from .pixel_svg import decode
from .progress import report

OPERATIONS = (
    "add_outline",
    "remove_outline",
    "remove_background",
    "set_background",
    "color_swap",
    "reduce_palette",
    "crop",
    "trim",
    "pad",
)


def color(value):
    if isinstance(value, str):
        text = value.removeprefix("#")
        if len(text) not in (6, 8):
            raise ValueError("Colors must be #RRGGBB or #RRGGBBAA")
        try:
            value = tuple(int(text[i : i + 2], 16) for i in range(0, len(text), 2))
        except ValueError:
            raise ValueError("Invalid hexadecimal color") from None
    value = tuple(value)
    if len(value) == 3:
        value += (255,)
    if len(value) != 4 or any(type(c) is not int or not 0 <= c <= 255 for c in value):
        raise ValueError("RGBA components must be integers from 0 to 255")
    return value


def hex_color(value, alpha=False):
    return "#" + "".join(f"{c:02x}" for c in color(value)[: 4 if alpha else 3])


def check_size(size, max_mp=16):
    if not math.isfinite(max_mp) or not 0 < max_mp <= 128:
        raise ValueError("Megapixel limit must be greater than zero and at most 128")
    if (
        len(size) != 2
        or min(size) < 1
        or max(size) > 32768
        or size[0] * size[1] > max_mp * 1_000_000
    ):
        raise ValueError(f"Image size {size} exceeds the {max_mp:g} MP limit")


def load(source, *, size=None, max_mp=16):
    source = Path(source)
    if source.suffix.lower() == ".svg":
        data = source.read_bytes()
        image = decode(data)
        if image is None:
            import xml.etree.ElementTree as ET

            root = ET.fromstring(data)
            natural = (float(root.get("width", 0)), float(root.get("height", 0)))
            if size is None:
                raise ValueError("Choose raster dimensions before editing a general SVG")
            check_size(size, max_mp)
            if min(natural) <= 0:
                raise ValueError("SVG requires numeric width and height")
            image = artwork.render(data, size[0] / natural[0])
            image = image.resize(tuple(size), Image.Resampling.NEAREST)
    else:
        with Image.open(source) as original:
            check_size(original.size, max_mp)
            image = ImageOps.exif_transpose(original).convert("RGBA")
    check_size(image.size, max_mp)
    return image


def lab(rgb):
    values = np.asarray(rgb, dtype=np.float64) / 255
    linear = np.where(values <= 0.04045, values / 12.92, ((values + 0.055) / 1.055) ** 2.4)
    xyz = (
        linear
        @ np.array(
            [
                [0.4124564, 0.3575761, 0.1804375],
                [0.2126729, 0.7151522, 0.0721750],
                [0.0193339, 0.1191920, 0.9503041],
            ]
        ).T
    )
    xyz /= np.array([0.95047, 1, 1.08883])
    f = np.where(xyz > (6 / 29) ** 3, np.cbrt(xyz), xyz / (3 * (6 / 29) ** 2) + 4 / 29)
    return np.stack(
        (116 * f[..., 1] - 16, 500 * (f[..., 0] - f[..., 1]), 200 * (f[..., 1] - f[..., 2])),
        axis=-1,
    )


def palette(image):
    report("Counting palette colors")
    array = np.asarray(image.convert("RGBA"))
    visible = array[..., 3] > 0
    colors, counts = np.unique(array[..., :3][visible], axis=0, return_counts=True)
    order = np.argsort(-counts, kind="stable")[:65536]
    total = int(counts.sum())
    return [
        dict(
            color=hex_color(tuple(int(x) for x in colors[i])),
            count=int(counts[i]),
            coverage=float(counts[i] / total),
            total_colors=len(colors),
        )
        for i in order
    ]


def suggest_palette(image, count=16, keep=()):
    entries = palette(image)
    if not 1 <= count <= 256:
        raise ValueError("Target palette size must be 1–256")
    retained = sorted(set(hex_color(c) for c in keep))
    available = {e["color"] for e in entries}
    for retained_color in retained:
        if retained_color not in available:
            hits = matching(image, retained_color)
            usage = int(hits.sum())
            if usage:
                entries.append(dict(color=retained_color, count=usage, coverage=0))
                available.add(retained_color)
    if any(c not in available for c in retained) or len(retained) > count:
        raise ValueError("Locked colors must exist in the image and fit the target count")
    # Weighted farthest-point selection preserves distinct colors, then assigns by ΔE76.
    colors = [e["color"] for e in entries]
    if not colors:
        return {}
    values = lab([color(c)[:3] for c in colors])
    indexes = [colors.index(c) for c in retained]
    if not indexes:
        indexes = [0]
    distances = np.full(len(colors), np.inf)
    weights = np.sqrt(np.array([e["count"] for e in entries]))
    for index in indexes:
        distances = np.minimum(distances, np.linalg.norm(values - values[index], axis=1))
    target_count = min(count, len(colors))
    report("Selecting palette colors", len(indexes), target_count, "colors")
    while len(indexes) < target_count:
        index = int(np.argmax(distances * weights))
        indexes.append(index)
        distances = np.minimum(distances, np.linalg.norm(values - values[index], axis=1))
        report("Selecting palette colors", len(indexes), target_count, "colors")
    # Chunk comparisons so large JPEG palettes do not create a huge distance tensor.
    mapping = {}
    report("Mapping palette colors", 0, len(colors), "colors")
    for start in range(0, len(colors), 4096):
        nearest = np.argmin(
            np.linalg.norm(values[start : start + 4096, None] - values[indexes], axis=2), axis=1
        )
        for offset, index in enumerate(nearest):
            mapping[colors[start + offset]] = colors[indexes[index]]
        report("Mapping palette colors", min(start + 4096, len(colors)), len(colors), "colors")
    return mapping


def matching(image, picked, tolerance=0):
    if not 0 <= tolerance <= 100:
        raise ValueError("Tolerance must be between 0 and 100")
    array = np.asarray(image)
    rgb = np.array(color(picked)[:3])
    if tolerance == 0:
        mask = np.all(array[..., :3] == rgb, axis=2)
    else:
        # Unique-color matching avoids allocating a full-image Lab tensor.
        unique, inverse = np.unique(array[..., :3].reshape(-1, 3), axis=0, return_inverse=True)
        matches = np.linalg.norm(lab(unique) - lab(rgb), axis=1) <= tolerance
        mask = matches[inverse].reshape(array.shape[:2])
    return mask & (array[..., 3] > 0)


def connected(mask, seeds):
    """Scanline flood fill: queue spans rather than one Python object per pixel."""
    height, width = mask.shape
    available = mask.copy()
    result = np.zeros_like(mask, dtype=bool)
    queue = deque(seeds)
    while queue:
        x, y = queue.popleft()
        if not (0 <= x < width and 0 <= y < height) or not available[y, x]:
            continue
        left_stops = np.flatnonzero(~available[y, :x])
        right_stops = np.flatnonzero(~available[y, x:])
        left = int(left_stops[-1] + 1) if left_stops.size else 0
        right = int(x + right_stops[0]) if right_stops.size else width
        available[y, left:right] = False
        result[y, left:right] = True
        for row in (y - 1, y + 1):
            if 0 <= row < height:
                segment = available[row, left:right]
                starts = np.flatnonzero(segment & ~np.r_[False, segment[:-1]])
                queue.extend((left + int(offset), row) for offset in starts)
    return result


def edge_seeds(size):
    width, height = size
    return [(x, y) for x in range(width) for y in (0, height - 1)] + [
        (x, y) for y in range(height) for x in (0, width - 1)
    ]


def exterior(image):
    padded = np.pad(np.asarray(image)[..., 3] == 0, 1, constant_values=True)
    outside = connected(padded, [(0, 0)])
    return Image.fromarray((outside[1:-1, 1:-1] * 255).astype("uint8"))


def apply(image, operation, params=None, *, selection=None, max_mp=16):
    image = image.convert("RGBA")
    params = dict(params or {})
    check_size(image.size, max_mp)
    if operation not in OPERATIONS:
        raise ValueError("Unknown editing operation")
    output = image.copy()
    picked = params.get("color", "#000000")
    tolerance = float(params.get("tolerance", 0))
    if operation in ("add_outline", "remove_outline"):
        width = int(params.get("width", 1))
        if not 1 <= width <= 32:
            raise ValueError("Outline width must be 1–32 pixels")
        if operation == "add_outline":
            padding = width if params.get("expand", True) else 0
            check_size((image.width + 2 * padding, image.height + 2 * padding), max_mp)
            image = ImageOps.expand(image, padding)
            alpha = image.getchannel("A").point(lambda a: 255 if a else 0)
            grown = alpha.filter(ImageFilter.MaxFilter(2 * width + 1))
            ring = ImageChops.subtract(grown, alpha)
            ring = ImageChops.multiply(ring, exterior(image))
            output = Image.new("RGBA", image.size)
            outline = Image.new("RGBA", image.size, color(picked)[:3] + (255,))
            output.paste(outline, (0, 0), ring)
            output = Image.alpha_composite(output, image)
        else:
            # Reach the outer silhouette from a padded exterior; do not touch hole edges.
            outside = ImageOps.expand(exterior(image), width, fill=255)
            band = outside.filter(ImageFilter.MaxFilter(2 * width + 1)).crop(
                (width, width, width + image.width, width + image.height)
            )
            mask = matching(image, picked, tolerance) & (np.asarray(band) > 0)
            array = np.array(image)
            array[mask, 3] = 0
            output = Image.fromarray(array)
    elif operation in ("remove_background", "color_swap"):
        mask = matching(image, picked, tolerance)
        if operation == "remove_background" and not params.get("all_matching", False):
            # Transparent pixels allow edge connectivity through already cleared areas.
            traversable = mask | (np.asarray(image)[..., 3] == 0)
            mask &= connected(traversable, edge_seeds(image.size))
        array = np.array(image)
        if operation == "remove_background":
            array[mask, 3] = 0
        else:
            destination = color(params.get("replacement", "#ffffff"))
            array[mask, :3] = destination[:3]
            if params.get("replace_alpha", False):
                array[mask, 3] = destination[3]
        output = Image.fromarray(array)
    elif operation == "set_background":
        output = Image.alpha_composite(
            Image.new("RGBA", image.size, color(picked)[:3] + (255,)), image
        )
    elif operation == "reduce_palette":
        mapping = params.get("mapping")
        if mapping is None:
            mapping = suggest_palette(image, int(params.get("count", 16)), params.get("keep", []))
        mapping = {color(k)[:3]: color(v)[:3] for k, v in mapping.items()}
        array = np.array(image)
        rgb = array[..., :3]
        unique, inverse = np.unique(rgb.reshape(-1, 3), axis=0, return_inverse=True)
        replacements = unique.copy()
        targets = sorted(set(mapping.values()))
        if not targets and np.any(array[..., 3]):
            raise ValueError("Palette mapping has no retained colors")
        unknown = []
        for index, row in enumerate(unique):
            key = tuple(int(c) for c in row)
            if key in mapping:
                replacements[index] = mapping[key]
            else:
                unknown.append(index)
        if targets:
            target_lab = lab(targets)
            for start in range(0, len(unknown), 4096):
                indexes = unknown[start : start + 4096]
                nearest = np.argmin(
                    np.linalg.norm(lab(unique[indexes])[:, None] - target_lab, axis=2), axis=1
                )
                replacements[indexes] = np.asarray(targets, dtype="uint8")[nearest]

        changed = replacements[inverse].reshape(rgb.shape)
        visible = array[..., 3] > 0
        array[visible, :3] = changed[visible]
        output = Image.fromarray(array)
    elif operation == "pad":
        padding = int(params.get("padding", 1))
        if not 0 <= padding <= 4096:
            raise ValueError("Padding must be 0–4096 pixels")
        check_size((image.width + padding * 2, image.height + padding * 2), max_mp)
        output = ImageOps.expand(image, padding, color(params.get("color", "#00000000")))
    elif operation == "trim":
        bounds = image.getchannel("A").getbbox()
        output = image.crop(bounds) if bounds else Image.new("RGBA", (1, 1))
    elif operation == "crop":
        bounds = tuple(int(v) for v in params["bounds"])
        if len(bounds) != 4 or not (
            0 <= bounds[0] < bounds[2] <= image.width and 0 <= bounds[1] < bounds[3] <= image.height
        ):
            raise ValueError("Crop must be inside the image")
        output = image.crop(bounds)
    check_size(output.size, max_mp)
    if selection is not None:
        if output.size != image.size:
            raise ValueError("Deselect before changing canvas dimensions")
        output = Image.composite(output, image, selection.convert("L"))
    return output


def edit_file(
    input_file,
    output_file=None,
    *,
    operation,
    overwrite=False,
    max_mp=16,
    raster_size=None,
    **params,
):
    target = artwork.result_path(input_file, operation.replace("_", "-"), ".png", output_file)
    if target.suffix.lower() != ".png":
        raise ValueError("Editing output must be PNG")
    artwork.check_target(input_file, target, overwrite)
    report("Loading edit source")
    image = load(input_file, size=raster_size, max_mp=max_mp)
    report("Applying " + operation.replace("_", " "))
    result = apply(image, operation, params, max_mp=max_mp)
    return artwork.save_result(input_file, target, artwork.png_bytes(result), overwrite)


def add_outline(input_file, output_file=None, **kwargs):
    return edit_file(input_file, output_file, operation="add_outline", **kwargs)


def remove_outline(input_file, output_file=None, **kwargs):
    return edit_file(input_file, output_file, operation="remove_outline", **kwargs)


def remove_background(input_file, output_file=None, **kwargs):
    return edit_file(input_file, output_file, operation="remove_background", **kwargs)


def set_background(input_file, output_file=None, **kwargs):
    return edit_file(input_file, output_file, operation="set_background", **kwargs)


def color_swap(input_file, output_file=None, **kwargs):
    return edit_file(input_file, output_file, operation="color_swap", **kwargs)


def reduce_palette(input_file, output_file=None, **kwargs):
    return edit_file(input_file, output_file, operation="reduce_palette", **kwargs)


def main(argv=None):
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "operation", choices=[o.replace("_", "-") for o in OPERATIONS] + ["palette"]
    )
    parser.add_argument("inputs", nargs="+")
    parser.add_argument("-o", "--output", type=Path)
    parser.add_argument("--color")
    parser.add_argument("--replacement", default="#ffffff")
    parser.add_argument("--width", type=int, default=1)
    parser.add_argument("--tolerance", type=float, default=0)
    parser.add_argument("--count", type=int, default=16)
    parser.add_argument("--keep", action="append", default=[])
    parser.add_argument("--mapping", type=Path)
    parser.add_argument("--all-matching", action="store_true")
    parser.add_argument("--replace-alpha", action="store_true")
    parser.add_argument("--no-expand", action="store_true")
    parser.add_argument("--padding", type=int, default=1)
    parser.add_argument("--bounds", type=int, nargs=4)
    parser.add_argument("--raster-size", type=int, nargs=2)
    parser.add_argument("--max-mp", type=float, default=16)
    parser.add_argument("--overwrite", action="store_true")
    args = parser.parse_args(argv)
    try:
        if args.operation == "crop" and args.bounds is None:
            raise ValueError("crop requires --bounds LEFT TOP RIGHT BOTTOM")
        sources = artwork.discover(args.inputs, artwork.INPUT_EXTENSIONS)
        params = dict(
            color=args.color or ("#00000000" if args.operation == "pad" else "#000000"),
            replacement=args.replacement,
            width=args.width,
            tolerance=args.tolerance,
            count=args.count,
            keep=args.keep,
            all_matching=args.all_matching,
            replace_alpha=args.replace_alpha,
            expand=not args.no_expand,
            padding=args.padding,
        )
        if args.bounds:
            params["bounds"] = args.bounds
        if args.mapping:
            params["mapping"] = json.loads(args.mapping.read_text())
        jobs = []
        for source in sources:
            extension = ".json" if args.operation == "palette" else ".png"
            target = source.with_name(source.stem + "." + args.operation + extension)
            if args.output:
                if args.output.suffix.lower() in (".png", ".json") and not args.output.is_dir():
                    if len(sources) != 1:
                        raise ValueError("Output filename requires one input")
                    target = args.output
                else:
                    target = args.output / target.name
            artwork.check_target(source, target, args.overwrite)
            if target.resolve() in sources:
                raise ValueError("Refusing to overwrite inputs")
            jobs.append((source, target))
        if len({p.resolve() for _, p in jobs}) != len(jobs):
            raise ValueError("Colliding output filenames")
        failures = 0
        for source, target in jobs:
            try:
                if args.operation == "palette":
                    image = load(source, size=args.raster_size, max_mp=args.max_mp)
                    mapping = suggest_palette(image, args.count, args.keep)
                    artwork.save_result(
                        source,
                        target,
                        (json.dumps(mapping, indent=2) + "\n").encode(),
                        args.overwrite,
                    )
                    print(target)
                else:
                    print(
                        edit_file(
                            source,
                            target,
                            operation=args.operation.replace("-", "_"),
                            overwrite=args.overwrite,
                            max_mp=args.max_mp,
                            raster_size=args.raster_size,
                            **params,
                        )
                    )
            except (ValueError, OSError, KeyError) as error:
                failures += 1
                print(f"FAILED {source}: {error}", file=sys.stderr)
        return int(failures > 0)
    except (ValueError, OSError, KeyError) as error:
        parser.error(str(error))
