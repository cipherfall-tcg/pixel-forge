#!/usr/bin/env python3
"""Chainable PNG/JPEG/SVG artwork operations. Each command prints its output paths."""

import argparse
import html
import json
import math
import os
import subprocess
import sys
import xml.etree.ElementTree as ET
from collections import defaultdict
from pathlib import Path
from urllib.parse import quote

from PIL import Image

from .progress import report

RASTER_EXTENSIONS = (".png", ".jpg", ".jpeg")
INPUT_EXTENSIONS = (*RASTER_EXTENSIONS, ".svg")
SVG = "http://www.w3.org/2000/svg"
ET.register_namespace("", SVG)


def positive(value):
    number = int(value)
    if number < 1:
        raise argparse.ArgumentTypeError("must be a positive integer")
    return number


def pixel_perfect(image):
    """Coalesce identical pixels into non-overlapping rectangles; never trace."""
    image = image.convert("RGBA")
    width, height = image.size
    pixels = image.load()
    active, rectangles = {}, []
    report("Scanning pixel rows", 0, height, "rows")
    for y in range(height):
        current = {}
        x = 0
        while x < width:
            color = pixels[x, y]
            end = x + 1
            while end < width and pixels[end, y] == color:
                end += 1
            if color[3]:
                key = (x, end, color)
                rectangle = active.pop(key, [x, y, end - x, 0, color])
                rectangle[3] += 1
                current[key] = rectangle
            x = end
        rectangles.extend(active.values())
        active = current
        report("Scanning pixel rows", y + 1, height, "rows")
    rectangles.extend(active.values())
    groups = defaultdict(list)
    report("Grouping pixel rectangles")
    for x, y, w, h, color in rectangles:
        groups[color].append((x, y, w, h))
    root = ET.Element(
        f"{{{SVG}}}svg",
        {
            "width": str(width),
            "height": str(height),
            "viewBox": f"0 0 {width} {height}",
            "shape-rendering": "crispEdges",
            "data-pixel-forge": "pixelpure",
        },
    )
    count = 0
    report("Building SVG", 0, len(rectangles), "rectangles")
    for (r, g, b, alpha), rects in sorted(groups.items()):
        attributes = {"fill": f"#{r:02x}{g:02x}{b:02x}"}
        if alpha != 255:
            attributes["fill-opacity"] = f"{alpha / 255:.12f}"
        group = ET.SubElement(root, f"{{{SVG}}}g", attributes)
        for x, y, w, h in rects:
            ET.SubElement(
                group,
                f"{{{SVG}}}rect",
                dict(x=str(x), y=str(y), width=str(w), height=str(h)),
            )
            count += 1
            if count % 256 == 0 or count == len(rectangles):
                report("Building SVG", count, len(rectangles), "rectangles")
    report("Serializing SVG")
    return ET.tostring(root, encoding="utf-8", xml_declaration=True)


def trace(image, mode, scale):
    """Use the same VTracer settings as the reviewed sample workflows."""
    if image.getchannel("A").getbbox() is None:
        return pixel_perfect(image)
    try:
        import vtracer
    except ImportError as exc:
        raise RuntimeError("Tracing requires vtracer==1.0.0; see requirements.txt") from exc
    if vtracer.__version__ != "1.0.0":
        raise RuntimeError("Use vtracer==1.0.0 to reproduce the sample settings")
    width, height = image.size
    nearest = mode == "upscale-trace"
    resampling = Image.Resampling.NEAREST if nearest else Image.Resampling.BICUBIC
    report("Preparing trace pixels")
    enlarged = image.resize((width * scale, height * scale), resampling)
    config = vtracer.Config(
        mode="spline",
        hierarchical="stacked",
        filter_speckle=0 if nearest else 4,
        color_precision=8 if nearest else 6,
        layer_difference=0 if nearest else 16,
        simplify=None,
        path_precision=3,
    )
    report("Tracing curves (VTracer)")
    result = vtracer.convert_pixels(enlarged.tobytes(), *enlarged.size, config)
    root = ET.fromstring(result)
    # Geometry is expressed in enlarged coordinates, but logical size stays original.
    root.set("viewBox", f"0 0 {width * scale} {height * scale}")
    root.set("width", str(width))
    root.set("height", str(height))
    return ET.tostring(root, encoding="utf-8", xml_declaration=True)


def render(svg, scale):
    """Rasterize vectors at logical size × scale; do not resize a PNG preview."""
    root = ET.fromstring(svg)
    width, height = float(root.attrib["width"]), float(root.attrib["height"])
    root.set("width", str(max(1, round(width * scale))))
    root.set("height", str(max(1, round(height * scale))))
    data = ET.tostring(root)
    if os.environ.get("PIXEL_FORGE_RENDERER") == "qt":
        from .qt_render import render as qt_render

        return qt_render(data)
    try:
        import cairosvg
    except (ImportError, OSError):
        cairosvg = None
    if cairosvg:
        from io import BytesIO

        return Image.open(BytesIO(cairosvg.svg2png(bytestring=data))).convert("RGBA")
    # Ubuntu fallback used for the original samples; avoids gi-cairo integration.
    try:
        import gi

        gi.require_version("Rsvg", "2.0")
        from gi.repository import Rsvg
    except (ImportError, ValueError):
        from .qt_render import render as qt_render

        return qt_render(data)
    pixbuf = Rsvg.Handle.new_from_data(data).get_pixbuf()
    mode = "RGBA" if pixbuf.get_has_alpha() else "RGB"
    return Image.frombytes(
        mode,
        (pixbuf.get_width(), pixbuf.get_height()),
        pixbuf.get_pixels(),
        "raw",
        mode,
        pixbuf.get_rowstride(),
    ).convert("RGBA")


def read_image(source):
    source = Path(source)
    if source.suffix.lower() == ".svg":
        return render(source.read_bytes(), 1)
    if source.suffix.lower() in RASTER_EXTENSIONS:
        with Image.open(source) as image:
            if source.suffix.lower() in (".jpg", ".jpeg"):
                from PIL import ImageOps

                return ImageOps.exif_transpose(image).convert("RGBA")
            return image.convert("RGBA")
    raise ValueError(f"Expected a PNG, JPEG or SVG: {source}")


def result_path(source, operation, extension, output=None):
    source = Path(source)
    return (
        Path(output)
        if output is not None
        else source.with_name(f"{source.stem}.{operation}{extension}")
    )


def check_target(source, target, overwrite):
    if Path(source).resolve() == target.resolve():
        raise ValueError(f"Refusing to replace an input: {source}")
    if target.exists() and (not overwrite or not target.is_file()):
        raise ValueError(f"Output exists: {target}; choose another path or --overwrite")


def save_result(source, target, data, overwrite):
    check_target(source, target, overwrite)
    target.parent.mkdir(parents=True, exist_ok=True)
    report("Writing output")
    with target.open("wb" if overwrite else "xb") as stream:
        stream.write(data)
    return target.resolve()


def png_bytes(image):
    from io import BytesIO

    stream = BytesIO()
    report("Encoding PNG")
    image.save(stream, format="PNG")
    return stream.getvalue()


def pixelpure(input_file, output_file=None, *, overwrite=False):
    """PNG/JPEG/SVG → exact pixel rectangles in SVG. Return the output Path."""
    target = result_path(input_file, "pixelpure", ".svg", output_file)
    if target.suffix.lower() != ".svg":
        raise ValueError("pixelpure output must be SVG")
    check_target(input_file, target, overwrite)
    report("Loading input")
    image = read_image(input_file)
    return save_result(input_file, target, pixel_perfect(image), overwrite)


def nearest_neighbor(input_file, output_file=None, *, scale=4, overwrite=False):
    """Nearest-neighbor upscale; raster → lossless PNG, SVG → rectangle SVG. Return Path."""
    if not isinstance(scale, int) or scale < 1:
        raise ValueError("scale must be a positive integer")
    extension = ".svg" if Path(input_file).suffix.lower() == ".svg" else ".png"
    target = result_path(input_file, "nnup", extension, output_file)
    if target.suffix.lower() != extension:
        raise ValueError(
            "nearest_neighbor output must be SVG for SVG input, or PNG for raster input"
        )
    check_target(input_file, target, overwrite)
    report("Loading input")
    image = read_image(input_file)
    report("Resizing pixels (nearest-neighbor)")
    enlarged = image.resize(tuple(d * scale for d in image.size), Image.Resampling.NEAREST)
    data = pixel_perfect(enlarged) if extension == ".svg" else png_bytes(enlarged)
    return save_result(input_file, target, data, overwrite)


def positive_factor(value):
    factor = float(value)
    if not math.isfinite(factor) or factor <= 0:
        raise argparse.ArgumentTypeError("must be a finite positive scale factor")
    return factor


def validate_factor(factor):
    if isinstance(factor, bool):
        raise ValueError("factor must be a finite positive number")
    try:
        return positive_factor(factor)
    except (TypeError, ValueError, argparse.ArgumentTypeError) as exc:
        raise ValueError("factor must be a finite positive number") from exc


def scale(input_file, output_file=None, *, factor=4, overwrite=False):
    """Resize vector geometry without resampling; raster input becomes SVG first."""
    factor = validate_factor(factor)
    target = result_path(input_file, "scale", ".svg", output_file)
    if target.suffix.lower() != ".svg":
        raise ValueError("plain scale output must be SVG")
    check_target(input_file, target, overwrite)
    report("Loading vector source")
    if Path(input_file).suffix.lower() == ".svg":
        root = ET.fromstring(Path(input_file).read_bytes())
    else:
        root = ET.fromstring(pixel_perfect(read_image(input_file)))
    report("Scaling vector geometry")
    width, height = float(root.attrib["width"]), float(root.attrib["height"])
    if "viewBox" not in root.attrib:
        root.set("viewBox", f"0 0 {width:g} {height:g}")
    root.set("width", f"{width * factor:g}")
    root.set("height", f"{height * factor:g}")
    data = ET.tostring(root, encoding="utf-8", xml_declaration=True)
    return save_result(input_file, target, data, overwrite)


def resample_file(input_file, output_file, factor, method, token, overwrite):
    factor = validate_factor(factor)
    extension = ".svg" if Path(input_file).suffix.lower() == ".svg" else ".png"
    target = result_path(input_file, token, extension, output_file)
    if target.suffix.lower() != extension:
        raise ValueError(f"{token} output must be SVG for SVG input, or PNG for raster input")
    check_target(input_file, target, overwrite)
    report("Loading input")
    image = read_image(input_file)
    dimensions = tuple(max(1, round(d * factor)) for d in image.size)
    report("Resizing pixels (" + token.title() + ")")
    resized = image.resize(dimensions, method)
    data = pixel_perfect(resized) if extension == ".svg" else png_bytes(resized)
    return save_result(input_file, target, data, overwrite)


def bicubic(input_file, output_file=None, *, factor=4, overwrite=False):
    """Bicubic pixel resampling; raster → PNG, SVG → pixel-rectangle SVG."""
    return resample_file(
        input_file, output_file, factor, Image.Resampling.BICUBIC, "bicubic", overwrite
    )


def lanczos(input_file, output_file=None, *, factor=4, overwrite=False):
    """Lanczos pixel resampling; raster → PNG, SVG → pixel-rectangle SVG."""
    return resample_file(
        input_file, output_file, factor, Image.Resampling.LANCZOS, "lanczos", overwrite
    )


def pixel_art_file(input_file, output_file, method, factor, overwrite):
    extension = ".svg" if Path(input_file).suffix.lower() == ".svg" else ".png"
    target = result_path(input_file, method, extension, output_file)
    if target.suffix.lower() != extension:
        raise ValueError(f"{method} output must be SVG for SVG input, or PNG for raster input")
    check_target(input_file, target, overwrite)
    try:
        import scalerack
    except ImportError as exc:
        raise RuntimeError(
            "Pixel-art scaling requires scalerack==0.3.1; install requirements.txt"
        ) from exc
    if scalerack.__version__ != "0.3.1":
        raise RuntimeError("Use scalerack==0.3.1 for reproducible pixel-art scaling")
    report("Loading input")
    image = read_image(input_file)
    options = {"factor": factor} if method == "xbrz" else {}
    report("Scaling pixels (" + method + ")")
    resized = getattr(scalerack, method)(image, **options)
    if not isinstance(resized, Image.Image) or resized.mode != "RGBA":
        raise RuntimeError(f"{method} backend did not return an RGBA image")
    if resized.size != tuple(d * factor for d in image.size):
        raise RuntimeError(f"{method} backend returned unexpected dimensions")
    data = pixel_perfect(resized) if extension == ".svg" else png_bytes(resized)
    return save_result(input_file, target, data, overwrite)


def scale2x(input_file, output_file=None, *, overwrite=False):
    """Scale2x/EPX neighborhood rules; exactly 2×, preserving palette colors."""
    return pixel_art_file(input_file, output_file, "scale2x", 2, overwrite)


def scale4x(input_file, output_file=None, *, overwrite=False):
    """Scale4x: Scale2x applied twice; exactly 4×."""
    return pixel_art_file(input_file, output_file, "scale4x", 4, overwrite)


def hq2x(input_file, output_file=None, *, overwrite=False):
    """Maxim Stepin HQ2x pattern-table interpolation; exactly 2×, RGBA port."""
    return pixel_art_file(input_file, output_file, "hq2x", 2, overwrite)


def hq4x(input_file, output_file=None, *, overwrite=False):
    """Maxim Stepin HQ4x pattern-table interpolation; exactly 4×, RGBA port."""
    return pixel_art_file(input_file, output_file, "hq4x", 4, overwrite)


def xbrz(input_file, output_file=None, *, factor=4, overwrite=False):
    """xBRZ rule-based scaler; integer factors 2–6 (default 4)."""
    if not isinstance(factor, int) or isinstance(factor, bool) or factor not in range(2, 7):
        raise ValueError("xbrz factor must be an integer from 2 through 6")
    return pixel_art_file(input_file, output_file, "xbrz", factor, overwrite)


def depixelization(input_file, output_file=None, *, optimize=False, overwrite=False):
    """Kopf–Lischinski region/spline depixelization via Inkscape libdepixelize."""
    if not isinstance(optimize, bool):
        raise ValueError("optimize must be boolean")
    target = result_path(input_file, "depixelization", ".svg", output_file)
    if target.suffix.lower() != ".svg":
        raise ValueError("depixelization output must be SVG")
    check_target(input_file, target, overwrite)
    report("Loading input")
    image = read_image(input_file)
    if image.getchannel("A").getbbox() is None:
        return save_result(input_file, target, pixel_perfect(image), overwrite)
    from .runtime import node_binary

    node = node_binary()
    if node is None:
        raise RuntimeError(
            "Depixelization requires the bundled Node runtime or Node.js >=18 and npm ci"
        )
    bridge = Path(__file__).with_name("depixelize.mjs")
    report("Depixelizing regions and curves")
    try:
        result = subprocess.run(
            [
                node,
                str(bridge),
                str(image.width),
                str(image.height),
                str(optimize).lower(),
            ],
            input=image.tobytes(),
            capture_output=True,
            timeout=180,
            check=False,
        )
    except subprocess.TimeoutExpired as exc:
        raise RuntimeError("Depixelization timed out after 180 seconds") from exc
    if result.returncode:
        error = result.stderr.decode("utf-8", errors="replace").strip()
        raise RuntimeError(f"Depixelization failed; run npm ci in {bridge.parent}. {error}")
    report("Preparing vector output")
    root = ET.fromstring(result.stdout)
    if root.tag != f"{{{SVG}}}svg" or root.findall(f".//{{{SVG}}}image"):
        raise RuntimeError("Depixelization backend did not return vector SVG")
    root.set("width", str(image.width))
    root.set("height", str(image.height))
    root.set("viewBox", f"0 0 {image.width} {image.height}")
    # The library ships screen-resolution CSS that forces crisp rendering.
    # Keep its vector geometry, but let curves render smoothly at every scale.
    for style in list(root.findall(f"{{{SVG}}}style")):
        root.remove(style)
    root.set("shape-rendering", "geometricPrecision")
    return save_result(
        input_file,
        target,
        ET.tostring(root, encoding="utf-8", xml_declaration=True),
        overwrite,
    )


# Accept the spelling used in the original request without changing filenames.
depixalization = depixelization


# Retain the original API name and the established .nnup filename token.
nnup = nearest_neighbor


def smooth(input_file, output_file=None, *, preset="detail", pre_scale=1, overwrite=False):
    """Trace current pixels into curves without implicit enlargement. Return Path.

    preset='soft', pre_scale=3 reproduces the earlier bicubic trace experiment.
    """
    if preset not in ("detail", "soft"):
        raise ValueError("preset must be detail or soft")
    if not isinstance(pre_scale, int) or pre_scale < 1:
        raise ValueError("pre_scale must be a positive integer")
    target = result_path(input_file, "smooth", ".svg", output_file)
    if target.suffix.lower() != ".svg":
        raise ValueError("smooth output must be SVG")
    check_target(input_file, target, overwrite)
    mode = "upscale-trace" if preset == "detail" else "smooth"
    report("Loading input")
    image = read_image(input_file)
    return save_result(input_file, target, trace(image, mode, pre_scale), overwrite)


def render_file(input_file, output_file=None, *, scale=4, overwrite=False):
    """SVG → PNG preview at current dimensions × scale. Return Path."""
    if not isinstance(scale, int) or scale < 1:
        raise ValueError("scale must be a positive integer")
    if Path(input_file).suffix.lower() != ".svg":
        raise ValueError("render expects an SVG")
    target = result_path(input_file, f"render-{scale}x", ".png", output_file)
    if target.suffix.lower() != ".png":
        raise ValueError("render output must be PNG")
    check_target(input_file, target, overwrite)
    data = png_bytes(render(Path(input_file).read_bytes(), scale))
    return save_result(input_file, target, data, overwrite)


def discover(inputs, extensions):
    files = []
    for value in inputs:
        path = Path(value)
        if path.is_dir():
            files.extend(
                sorted(p for p in path.iterdir() if p.is_file() and p.suffix.lower() in extensions)
            )
        elif path.is_file() and path.suffix.lower() in extensions:
            files.append(path)
        else:
            raise ValueError(f"Expected {'/'.join(extensions)} file or directory: {path}")
    files = list(dict.fromkeys(p.resolve() for p in files))
    if not files:
        raise ValueError("No supported input files found")
    return files


def compare(input_file, output_directory=None, *, factor=4, overwrite=False):
    """Generate comparison recipes and a local gallery; return its index.html Path.

    Partial failures are recorded in comparison.json and the gallery; other
    independent recipes continue. The CLI exits nonzero for partial results.
    """
    if not isinstance(factor, int) or isinstance(factor, bool) or factor < 1:
        raise ValueError("comparison factor must be a positive integer")
    source = Path(input_file).resolve()
    image = read_image(source)
    folder = (
        Path(output_directory)
        if output_directory is not None
        else source.with_name(source.stem + ".compare")
    ).resolve()
    if folder.exists() and (not folder.is_dir() or (any(folder.iterdir()) and not overwrite)):
        raise ValueError(f"Comparison folder exists: {folder}; choose another or --overwrite")
    if (folder / source.name).resolve() == source:
        raise ValueError("Comparison folder must not contain the original input path")
    # All previews share this pixel size. Original pixels use nearest display
    # enlargement; SVGs are actually rendered to that size, not screenshot-scaled.
    dimensions = tuple(d * factor for d in image.size)
    folder.mkdir(parents=True, exist_ok=True)
    copied = save_result(source, folder / source.name, source.read_bytes(), overwrite)
    paths = {"original": copied}
    rows, failures = [], []

    def preview(label, path):
        if path.suffix.lower() == ".svg":
            root = ET.fromstring(path.read_bytes())
            rendered = render(path.read_bytes(), dimensions[0] / float(root.attrib["width"]))
        else:
            rendered = read_image(path).resize(dimensions, Image.Resampling.NEAREST)
        if rendered.size != dimensions:
            raise ValueError(f"Unexpected preview dimensions: {rendered.size}")
        filename = path.stem + ".preview.png"
        rendered.save(folder / filename)
        rows.append(
            dict(
                label=label,
                file=path.name,
                preview=filename,
                width=dimensions[0],
                height=dimensions[1],
            )
        )

    preview("Original (nearest-neighbor display enlargement)", copied)
    # Hidden intermediates are saved, but do not duplicate candidates in the gallery.
    recipes = [
        ("pure", "original", pixelpure, {}, "Pixelpure SVG"),
        ("smooth", "original", smooth, {}, "Smooth trace"),
        ("scale", "original", scale, {"factor": factor}, "Plain vector scale"),
        ("nnup", "original", nearest_neighbor, {"scale": factor}, "Nearest-neighbor"),
        ("bicubic", "original", bicubic, {"factor": factor}, "Bicubic"),
        ("lanczos", "original", lanczos, {"factor": factor}, "Lanczos"),
        ("scale2x", "original", scale2x, {}, "Scale2x (native 2×)"),
        ("scale4x", "original", scale4x, {}, "Scale4x (native 4×)"),
        ("hq2x", "original", hq2x, {}, "HQ2x (native 2×)"),
        ("hq4x", "original", hq4x, {}, "HQ4x (native 4×)"),
        ("xbrz", "original", xbrz, {"factor": 4}, "xBRZ (native 4×)"),
        (
            "depixelization",
            "original",
            depixelization,
            {},
            "Depixelization (vector splines)",
        ),
        ("pure_nnup", "pure", nearest_neighbor, {"scale": factor}, None),
        (
            "pure_nnup_smooth",
            "pure_nnup",
            smooth,
            {},
            "Pixelpure → nearest-neighbor → smooth",
        ),
        ("pure_scale", "pure", scale, {"factor": factor}, None),
        (
            "pure_scale_smooth",
            "pure_scale",
            smooth,
            {},
            "Pixelpure → plain scale → smooth",
        ),
        ("bicubic_smooth", "bicubic", smooth, {}, "Bicubic → smooth"),
        ("lanczos_smooth", "lanczos", smooth, {}, "Lanczos → smooth"),
        (
            "soft",
            "original",
            smooth,
            {
                "preset": "soft",
                "pre_scale": 3,
                "output_file": folder / (source.stem + ".soft.smooth.svg"),
            },
            "Soft bicubic-prepared trace",
        ),
    ]
    for key, parent, function, options, label in recipes:
        try:
            if parent not in paths:
                raise ValueError("Required intermediate conversion failed")
            path = function(paths[parent], overwrite=overwrite, **options)
            paths[key] = path
            if label:
                preview(label, path)
        except Exception as exc:
            failures.append(dict(recipe=key, label=label or key, error=str(exc)))
    report = dict(
        source=str(source),
        factor=factor,
        preview_size=dimensions,
        versions=rows,
        failures=failures,
    )
    (folder / "comparison.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    options = "".join(
        f'<option value="{i}">{html.escape(row["label"])}</option>' for i, row in enumerate(rows)
    )
    figures = "".join(
        f"<figure><figcaption>{html.escape(row['label'])}</figcaption>"
        f'<a href="{quote(row["preview"])}"><img loading="lazy" src="{quote(row["preview"])}"></a>'
        f'<a href="{quote(row["file"])}">Open conversion file</a></figure>'
        for row in rows
    )
    errors = "".join(
        f"<li>{html.escape(row['label'])}: {html.escape(row['error'])}</li>" for row in failures
    )
    # Only encoded filenames enter script data. Labels and errors are HTML-escaped.
    data = json.dumps([quote(row["preview"]) for row in rows])
    page = f"""<!doctype html><meta charset="utf-8"><title>Artwork comparison</title>
<style>body{{font:16px system-ui;background:#20242b;color:#eee;margin:24px}}a{{color:#83d8ff}}select{{max-width:100%;padding:8px}}.pair,.grid{{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:20px}}figure{{margin:0;padding:12px;background:#303640}}img{{display:block;max-width:100%;height:auto;background:#000;margin:12px 0}}figcaption{{margin-bottom:8px}}@media(max-width:700px){{.pair,.grid{{grid-template-columns:1fr}}}}</style>
<h1>{html.escape(source.name)}</h1><p>All previews: {dimensions[0]} × {dimensions[1]} pixels.
The page fits previews to the window; open an image to inspect full resolution.
The original uses nearest-neighbor display enlargement. Plain scaling and pixelpure may look identical.</p>
<p>Preview background: <select id="background"><option value="#000">Black</option><option value="#fff">White</option><option value="#888">Gray</option></select></p>
<div class="pair"><div><select id="left">{options}</select><a id="left-link"><img id="left-img"></a></div><div><select id="right">{options}</select><a id="right-link"><img id="right-img"></a></div></div>
<h2>All versions</h2><div class="grid">{figures}</div>
<h2>Conversion errors ({len(failures)})</h2><ul>{errors}</ul>
<script>const files={data};function update(side){{const file=files[document.getElementById(side).value];document.getElementById(side+'-img').src=file;document.getElementById(side+'-link').href=file;}}for(const side of ['left','right']){{document.getElementById(side).onchange=()=>update(side);}}document.getElementById('right').value=String(Math.min(2,files.length-1));update('left');update('right');document.getElementById('background').onchange=e=>document.querySelectorAll('img').forEach(img=>img.style.background=e.target.value);</script>"""
    gallery = folder / "index.html"
    gallery.write_text(page, encoding="utf-8")
    return gallery


def compare_command(args, cli):
    try:
        sources = discover(args.inputs, INPUT_EXTENSIONS)
        folders = [
            (
                (args.output / source.name)
                if args.output
                else source.with_name(source.stem + ".compare")
            ).resolve()
            for source in sources
        ]
        if len(set(folders)) != len(folders):
            raise ValueError("Inputs have colliding comparison folder names; use --output")
        for source, folder in zip(sources, folders):
            if folder.exists() and (
                not folder.is_dir() or (any(folder.iterdir()) and not args.overwrite)
            ):
                raise ValueError(
                    f"Comparison folder exists: {folder}; choose another or --overwrite"
                )
            if any(p == folder / source.name or folder in p.parents for p in sources):
                raise ValueError("Comparison folders must not contain input files")
    except (OSError, ValueError) as exc:
        cli.error(str(exc))
    failed = False
    for source, folder in zip(sources, folders):
        try:
            gallery = compare(source, folder, factor=args.scale, overwrite=args.overwrite)
            print(gallery)
            report = json.loads((folder / "comparison.json").read_text(encoding="utf-8"))
            for failure in report["failures"]:
                failed = True
                print(
                    f"FAILED {source.name} [{failure['recipe']}]: {failure['error']}",
                    file=sys.stderr,
                )
        except Exception as exc:
            failed = True
            print(f"FAILED {source}: {exc}", file=sys.stderr)
    return int(failed)


def parser():
    cli = argparse.ArgumentParser(description=__doc__)
    commands = cli.add_subparsers(dest="command", required=True)
    for name, aliases, description in [
        (
            "pixelpure",
            ["pixel-perfect"],
            "Convert current pixels to exact SVG rectangles",
        ),
        (
            "nearest-neighbor",
            ["nnup", "upscale"],
            "Nearest-neighbor upscale PNG, JPEG or SVG",
        ),
        ("scale", [], "Scale vector geometry without pixel resampling"),
        ("bicubic", [], "Scale pixels with bicubic interpolation"),
        ("lanczos", [], "Scale pixels with Lanczos interpolation"),
        ("scale2x", [], "Scale2x/EPX pixel-art scaling (fixed 2x)"),
        ("scale4x", [], "Scale4x pixel-art scaling (fixed 4x)"),
        ("hq2x", [], "HQ2x pixel-art interpolation (fixed 2x)"),
        ("hq4x", [], "HQ4x pixel-art interpolation (fixed 4x)"),
        ("xbrz", [], "xBRZ pixel-art scaling (2x through 6x)"),
        ("depixelization", ["depixalization"], "Kopf-Lischinski vector depixelization"),
        ("smooth", [], "Trace current pixels into SVG curves"),
        ("render", [], "Render SVG to PNG"),
    ]:
        command = commands.add_parser(name, aliases=aliases, help=description)
        command.set_defaults(mode="nnup" if name == "nearest-neighbor" else name)
        command.add_argument(
            "inputs", nargs="+", help="PNG/JPEG/SVG files or directories (nonrecursive)"
        )
        command.add_argument(
            "-o",
            "--output",
            type=Path,
            help="output file for one input, or directory; default: beside input",
        )
        command.add_argument("--overwrite", action="store_true")
        if name in ("nearest-neighbor", "render", "scale", "bicubic", "lanczos"):
            kind = positive_factor if name in ("scale", "bicubic", "lanczos") else positive
            command.add_argument("--scale", type=kind, default=4)
        if name == "xbrz":
            command.add_argument("--scale", type=int, choices=range(2, 7), default=4)
        if name == "depixelization":
            command.add_argument(
                "--optimize", action="store_true", help="enable extra curve relaxation"
            )
        if name == "smooth":
            command.add_argument("--preset", choices=["detail", "soft"], default="detail")
            command.add_argument(
                "--pre-scale",
                type=positive,
                default=1,
                help="optional trace preparation enlargement; default: none",
            )
    command = commands.add_parser(
        "compare", help="Generate conversion variants and comparison galleries"
    )
    command.set_defaults(mode="compare")
    command.add_argument("inputs", nargs="+")
    command.add_argument(
        "-o",
        "--output",
        type=Path,
        help="root output directory; one subfolder per input",
    )
    command.add_argument(
        "--scale",
        type=positive,
        default=4,
        help="enlargement and preview factor (default: 4)",
    )
    command.add_argument("--overwrite", action="store_true")
    return cli


def main(argv=None):
    cli = parser()
    args = cli.parse_args(argv)
    if args.mode == "compare":
        return compare_command(args, cli)
    try:
        sources = discover(args.inputs, (".svg",) if args.mode == "render" else INPUT_EXTENSIONS)
        jobs, destinations = [], set()
        for source in sources:
            extension = (
                (".svg" if source.suffix.lower() == ".svg" else ".png")
                if args.mode
                in (
                    "nnup",
                    "bicubic",
                    "lanczos",
                    "scale2x",
                    "scale4x",
                    "hq2x",
                    "hq4x",
                    "xbrz",
                )
                else (".png" if args.mode == "render" else ".svg")
            )
            token = f"render-{args.scale}x" if args.mode == "render" else args.mode
            default = result_path(source, token, extension)
            target = default
            if args.output:
                output_is_file = (
                    args.output.suffix.lower() in INPUT_EXTENSIONS and not args.output.is_dir()
                )
                if output_is_file:
                    if len(sources) != 1:
                        raise ValueError("An explicit output filename requires exactly one input")
                    target = args.output
                else:
                    target = args.output / default.name
            if target.suffix.lower() != extension:
                raise ValueError(f"Expected {extension} output: {target}")
            if target.resolve() in sources:
                raise ValueError(f"Refusing to replace an input: {target}")
            if target.resolve() in destinations:
                raise ValueError(f"Inputs have colliding output names: {target}")
            check_target(source, target, args.overwrite)
            destinations.add(target.resolve())
            jobs.append((source, target))
    except (OSError, ValueError) as exc:
        cli.error(str(exc))
    failed = 0
    for source, target in jobs:
        try:
            options = dict(overwrite=args.overwrite)
            if args.mode in ("nnup", "render"):
                options["scale"] = args.scale
            if args.mode in ("scale", "bicubic", "lanczos"):
                options["factor"] = args.scale
            if args.mode == "xbrz":
                options["factor"] = args.scale
            if args.mode == "depixelization":
                options["optimize"] = args.optimize
            if args.mode == "smooth":
                options.update(preset=args.preset, pre_scale=args.pre_scale)
            function = dict(
                pixelpure=pixelpure,
                nnup=nearest_neighbor,
                scale=scale,
                bicubic=bicubic,
                lanczos=lanczos,
                smooth=smooth,
                render=render_file,
                scale2x=scale2x,
                scale4x=scale4x,
                hq2x=hq2x,
                hq4x=hq4x,
                xbrz=xbrz,
                depixelization=depixelization,
            )[args.mode]
            print(function(source, target, **options))
        except Exception as exc:
            failed += 1
            print(f"FAILED {source}: {exc}", file=sys.stderr)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
