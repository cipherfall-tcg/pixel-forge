"""Named, replayable effect chains and an atomic local recipe library."""

import json
import math
from pathlib import Path

from . import editing
from .methods import BY_ID, parameters

MAX_BYTES = 8 * 1024 * 1024
MAX_STEPS = 64


def library_path():
    from .recovery import recovery_directory

    return recovery_directory().parent / "recipes.json"


def validate_steps(steps):
    if not isinstance(steps, list) or not 1 <= len(steps) <= MAX_STEPS:
        raise ValueError(f"A recipe must contain 1–{MAX_STEPS} steps")
    # Round-trip to detach mutable history parameters and reject non-JSON values.
    try:
        steps = json.loads(json.dumps(steps, allow_nan=False))
    except (TypeError, ValueError) as error:
        raise ValueError("Invalid recipe parameters") from error
    for step in steps:
        if not isinstance(step, dict) or set(step) != {"method", "params"}:
            raise ValueError("Invalid recipe step")
        method, params = step["method"], step["params"]
        if not isinstance(method, str) or not isinstance(params, dict):
            raise ValueError("Invalid recipe effect or parameters")
        if method in BY_ID:
            factor = params.get("factor", params.get("scale", 4))
            if (
                isinstance(factor, bool)
                or not isinstance(factor, (int, float))
                or not math.isfinite(factor)
                or not 0.1 <= factor <= 16
            ):
                raise ValueError("Recipe scale must be between 0.1 and 16")
            expected = parameters(
                method, factor, params.get("optimize", False), params.get("preset", "detail")
            )
            if expected != params or params.get("preset", "detail") not in ("detail", "soft"):
                raise ValueError("Unsupported parameters for " + BY_ID[method].label)
            if "optimize" in params and not isinstance(params["optimize"], bool):
                raise ValueError("Optimize must be true or false")
            step["params"] = expected
        elif method in editing.OPERATIONS:
            allowed = {
                "color",
                "replacement",
                "width",
                "tolerance",
                "count",
                "keep",
                "mapping",
                "all_matching",
                "replace_alpha",
                "expand",
                "padding",
                "bounds",
            }
            if set(params) - allowed:
                raise ValueError("Unsupported editing parameters")
        else:
            raise ValueError(
                "This chain contains an effect that cannot be replayed: "
                + method
                + ". Freehand edits must be kept as image variants."
            )
    return steps


def capture(session, selected):
    steps, seen = [], set()
    while selected:
        if selected in seen or selected not in session.nodes:
            raise ValueError("Invalid processing history")
        seen.add(selected)
        node = session.nodes[selected]
        if node.parent is not None:
            steps.append(dict(method=node.method, params=node.params))
        selected = node.parent
    return validate_steps(list(reversed(steps)))


def step_label(step):
    method = step["method"]
    return BY_ID[method].label if method in BY_ID else method.replace("_", " ").title()


def describe(steps):
    return "\n".join(
        f"{i}. {step_label(step)}"
        + (" · " + json.dumps(step["params"], sort_keys=True) if step["params"] else "")
        for i, step in enumerate(steps, 1)
    )


def load(path=None):
    path = Path(path) if path is not None else library_path()
    if not path.exists():
        return {}
    if path.stat().st_size > MAX_BYTES:
        raise ValueError("Recipe library exceeds 8 MiB")
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict) or data.get("schema") != 1:
        raise ValueError("Unsupported recipe library version")
    recipes = data.get("recipes")
    if not isinstance(recipes, dict) or len(recipes) > 256:
        raise ValueError("Invalid recipe library")
    return {validate_name(name): validate_steps(steps) for name, steps in recipes.items()}


def validate_name(name):
    if not isinstance(name, str) or not name.strip() or len(name.strip()) > 100:
        raise ValueError("Recipe names must contain 1–100 characters")
    if any(ord(c) < 32 for c in name):
        raise ValueError("Recipe names cannot contain control characters")
    return name.strip()


def update(name, steps, *, replace=False, path=None):
    """Read-modify-write under one lock; None deletes a recipe."""
    from PySide6.QtCore import QIODevice, QLockFile, QSaveFile

    name = validate_name(name)
    steps = validate_steps(steps) if steps is not None else None
    path = Path(path) if path is not None else library_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    lock = QLockFile(str(path) + ".lock")
    lock.setStaleLockTime(0)
    if not lock.tryLock(0):
        raise OSError("Another window is updating recipes. Try again.")
    try:
        saved = load(path)
        if steps is None:
            saved.pop(name, None)
        else:
            if name in saved and not replace:
                raise FileExistsError("A recipe with that name already exists")
            saved[name] = steps
        if len(saved) > 256:
            raise ValueError("The library supports up to 256 recipes")
        data = json.dumps(dict(schema=1, recipes=saved), allow_nan=False, indent=2).encode()
        if len(data) > MAX_BYTES:
            raise ValueError("Recipe library exceeds 8 MiB")
        target = QSaveFile(str(path))
        if not target.open(QIODevice.OpenModeFlag.WriteOnly):
            raise OSError(target.errorString())
        if target.write(data) != len(data):
            target.cancelWriting()
            raise OSError(target.errorString())
        if not target.commit():
            raise OSError(target.errorString())
    finally:
        lock.unlock()
