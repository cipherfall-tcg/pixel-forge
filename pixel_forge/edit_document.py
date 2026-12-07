"""Pixel edit drafts and bounded, changed-region undo history."""

from io import BytesIO

import numpy as np
from PIL import Image

from .artwork import png_bytes


class EditDocument:
    def __init__(self, image):
        self.image = image.convert("RGBA").copy()
        self.original = self.image.copy()
        self.undo_stack = []
        self.redo_stack = []
        self.history_limit = 256 * 1024 * 1024
        self.history_trimmed = False
        self.dirty = False

    def commit(self, before):
        if before.size == self.image.size:
            different = np.any(np.asarray(before) != np.asarray(self.image), axis=2)
            ys, xs = np.nonzero(different)
            if not len(xs):
                return False
            bounds = (int(xs.min()), int(ys.min()), int(xs.max() + 1), int(ys.max() + 1))
            a, b = before.crop(bounds), self.image.crop(bounds)
        else:
            bounds = None
            a, b = before, self.image
        record = dict(
            bounds=bounds,
            before=png_bytes(a),
            after=png_bytes(b),
            cost=(a.width * a.height + b.width * b.height) * 4,
        )
        self.undo_stack.append(record)
        self.redo_stack.clear()
        while sum(r["cost"] for r in self.undo_stack) > self.history_limit and self.undo_stack:
            self.undo_stack.pop(0)
            self.history_trimmed = True
        self.dirty = True
        return True

    def replace(self, image):
        before = self.image
        self.image = image.convert("RGBA")
        return self.commit(before)

    def travel(self, source, destination, side):
        if not source:
            return
        record = source.pop()
        with Image.open(BytesIO(record[side])) as image:
            image = image.convert("RGBA")
        if record["bounds"] is None:
            self.image = image
        else:
            self.image.paste(image, tuple(record["bounds"][:2]))
        destination.append(record)
        self.dirty = True

    def undo(self):
        self.travel(self.undo_stack, self.redo_stack, "before")

    def redo(self):
        self.travel(self.redo_stack, self.undo_stack, "after")

    def state(self):
        return dict(
            image=png_bytes(self.image),
            original=png_bytes(self.original),
            undo=[dict(record) for record in self.undo_stack],
            redo=[dict(record) for record in self.redo_stack],
            dirty=self.dirty,
            trimmed=self.history_trimmed,
        )

    @classmethod
    def restore(cls, state):
        def image(data):
            with Image.open(BytesIO(data)) as source:
                from .editing import check_size

                check_size(source.size, 128)
                return source.convert("RGBA")

        document = cls(image(state["image"]))
        document.original = image(state["original"])
        document.undo_stack = [dict(record) for record in state.get("undo", [])]
        document.redo_stack = [dict(record) for record in state.get("redo", [])]
        for record in document.undo_stack + document.redo_stack:
            actual_cost = 0
            for side in ("before", "after"):
                part = image(record[side])
                bounds = record.get("bounds")
                if bounds is not None:
                    if (
                        len(bounds) != 4
                        or any(type(v) is not int for v in bounds)
                        or not (
                            0 <= bounds[0] < bounds[2] <= 32768
                            and 0 <= bounds[1] < bounds[3] <= 32768
                        )
                    ):
                        raise ValueError("Invalid undo patch bounds")
                    if part.size != (bounds[2] - bounds[0], bounds[3] - bounds[1]):
                        raise ValueError("Undo patch dimensions do not match bounds")
                actual_cost += part.width * part.height * 4
            record["cost"] = actual_cost
            if not isinstance(record.get("cost"), int) or record["cost"] < 0:
                raise ValueError("Invalid editor history")
        if (
            sum(r["cost"] for r in document.undo_stack + document.redo_stack)
            > document.history_limit
        ):
            raise ValueError("Editor history exceeds memory budget")
        document.dirty = bool(state.get("dirty"))
        document.history_trimmed = bool(state.get("trimmed"))
        return document
