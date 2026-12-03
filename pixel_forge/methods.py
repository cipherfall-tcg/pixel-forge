"""Shared method registry for GUI controls, workers and output estimates."""

from dataclasses import dataclass

from . import artwork


@dataclass(frozen=True)
class Method:
    id: str
    label: str
    token: str
    factor: int | None = None
    variable: bool = False


METHODS = [
    Method("pixelpure", "Pixelpure SVG", "pixelpure", 1),
    Method("smooth", "Smooth trace", "smooth", 1),
    Method("scale", "Plain vector scale", "scale", variable=True),
    Method("nearest_neighbor", "Nearest-neighbor", "nnup", variable=True),
    Method("bicubic", "Bicubic", "bicubic", variable=True),
    Method("lanczos", "Lanczos", "lanczos", variable=True),
    Method("scale2x", "Scale2x", "scale2x", 2),
    Method("scale4x", "Scale4x", "scale4x", 4),
    Method("hq2x", "HQ2x", "hq2x", 2),
    Method("hq4x", "HQ4x", "hq4x", 4),
    Method("xbrz", "xBRZ", "xbrz", variable=True),
    Method("depixelization", "Depixelization", "depixelization", 1),
]
BY_ID = {method.id: method for method in METHODS}


def parameters(method_id, factor=4, optimize=False, preset="detail"):
    if method_id not in BY_ID:
        raise ValueError("Unknown method")
    if factor <= 0:
        raise ValueError("Scale must be positive")
    if method_id in ("nearest_neighbor", "xbrz") and int(factor) != factor:
        raise ValueError("Nearest-neighbor and xBRZ require integer scaling")
    if method_id == "xbrz" and not 2 <= factor <= 6:
        raise ValueError("xBRZ requires a factor from 2 through 6")
    if method_id == "nearest_neighbor":
        return {"scale": int(factor)}
    if method_id == "xbrz":
        return {"factor": int(factor)}
    if BY_ID[method_id].variable:
        return {"factor": factor}
    if method_id == "smooth":
        return {"preset": preset}
    if method_id == "depixelization":
        return {"optimize": optimize}
    return {}


def dimensions(method_id, size, params):
    method = BY_ID[method_id]
    factor = method.factor or params.get("factor", params.get("scale", 1))
    return tuple(max(1, round(d * factor)) for d in size)


def dispatch(method_id, source, target, params):
    if method_id not in BY_ID:
        raise ValueError("Unknown method")
    return getattr(artwork, method_id)(source, target, **params)


def extension(method_id, input_path):
    if method_id in ("pixelpure", "smooth", "scale", "depixelization"):
        return ".svg"
    return ".svg" if input_path.suffix.lower() == ".svg" else ".png"
