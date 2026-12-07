"""One JSON request per isolated process. Successful replies are JSON only."""

import json
import os
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

from PIL import Image

from . import artwork
from .methods import dispatch


def preview(path, target, max_side=256):
    if Path(path).suffix.lower() == ".svg":
        root = ET.fromstring(Path(path).read_bytes())
        width, height = float(root.attrib["width"]), float(root.attrib["height"])
        ratio = max_side / max(width, height)
        image = artwork.render(Path(path).read_bytes(), ratio)
    else:
        image = artwork.read_image(path)
        ratio = max_side / max(image.size)
        image = image.resize(
            tuple(max(1, round(d * ratio)) for d in image.size),
            Image.Resampling.NEAREST,
        )
    image.save(target)


def execute(request):
    os.environ["PIXEL_FORGE_RENDERER"] = "qt"
    kind = request.get("kind", "convert")
    source = Path(request["source"])
    extra = {}
    if kind == "print-export":
        from .printing import PrintSpec, export_pdf, export_png

        spec = PrintSpec.from_dict(request["spec"])
        if request["format"] == "pdf":
            return export_pdf(
                request["assets"], request["target"], spec, max_mp=request.get("max_mp", 128)
            )
        if request["format"] != "png" or len(request["assets"]) != 1:
            raise ValueError("Invalid print export format")
        path = export_png(
            request["assets"][0], request["target"], spec, max_mp=request.get("max_mp", 128)
        )
        return dict(path=str(path), size=list(spec.pixels))
    elif kind == "convert":
        path = dispatch(
            request["method"],
            source,
            Path(request["target"]),
            request.get("params", {}),
        )
    elif kind in ("palette_analyze", "palette_suggest"):
        from . import editing

        image = editing.load(source, max_mp=request.get("max_mp", 128))
        data = (
            editing.palette(image)
            if kind == "palette_analyze"
            else editing.suggest_palette(image, request.get("count", 16), request.get("keep", []))
        )
        target = Path(request["target"])
        target.write_text(json.dumps(data), encoding="utf-8")
        return dict(path=str(target), size=list(image.size), preview=None)
    elif kind == "edit":
        from .editing import edit_file, load, suggest_palette

        params = dict(request.get("params", {}))
        if request["operation"] == "reduce_palette" and "mapping" not in params:
            params["mapping"] = suggest_palette(
                load(source, size=request.get("raster_size"), max_mp=request.get("max_mp", 16)),
                int(params.get("count", 16)),
                params.get("keep", []),
            )
        extra["edit_params"] = params
        path = edit_file(
            source,
            request["target"],
            operation=request["operation"],
            max_mp=request.get("max_mp", 16),
            raster_size=request.get("raster_size"),
            **params,
        )
    elif kind == "export-png":
        target = Path(request["target"])
        if request.get("text_layers"):
            from .text_layers import render

            base = artwork.read_image(source)
            height = max(1, round(base.height * request["width"] / base.width))
            image = render(
                base,
                request["text_layers"],
                (request["width"], height),
                smooth=True,
                max_mp=request.get("max_mp", 128),
            )
        elif source.suffix.lower() == ".svg":
            root = ET.fromstring(source.read_bytes())
            ratio = request["width"] / float(root.attrib["width"])
            image = artwork.render(source.read_bytes(), ratio)
        else:
            image = artwork.read_image(source)
            height = max(1, round(image.height * request["width"] / image.width))
            image = image.resize((request["width"], height), Image.Resampling.LANCZOS)
        image.save(target, format="PNG")
        path = target
    elif kind == "inspect":
        path = source
    else:
        raise ValueError("Unknown worker request")
    if path.suffix.lower() == ".svg":
        root = ET.fromstring(path.read_bytes())
        size = [max(1, round(float(root.attrib[k]))) for k in ("width", "height")]
    else:
        size = list(artwork.read_image(path).size)
    if request.get("preview"):
        preview(path, Path(request["preview"]))
    return dict(
        path=str(path),
        size=size,
        bytes=path.stat().st_size,
        preview=request.get("preview"),
        **extra,
    )


def main():
    try:
        request = json.loads(sys.stdin.buffer.read())
        result = execute(request)
        print(json.dumps(dict(ok=True, **result)), flush=True)
        return 0
    except Exception as exc:
        print(json.dumps(dict(ok=False, error=str(exc))), flush=True)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
