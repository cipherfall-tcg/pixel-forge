"""Recipe library commands and dependent batch jobs for the desktop workspace."""

import uuid
from collections import deque
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QAction
from PySide6.QtWidgets import QCheckBox, QInputDialog, QMessageBox

from . import editing, recipes
from .methods import BY_ID, dimensions, extension


class RecipeMixin:
    def install_recipe_commands(self):
        menu = self.menus["Process"].addMenu("Recipes")
        for key, label, callback in (
            ("save_recipe", "Save selected chain as recipe…", self.save_recipe),
            ("run_recipe", "Apply recipe to current input…", lambda: self.choose_recipe(False)),
            ("batch_recipe", "Apply recipe to checked images…", lambda: self.choose_recipe(True)),
            ("delete_recipe", "Delete saved recipe…", self.delete_recipe),
        ):
            action = QAction(label, self)
            action.triggered.connect(callback)
            menu.addAction(action)
            self.command_actions[key] = action

    def save_recipe(self):
        try:
            steps = recipes.capture(self.session, self.session.selected)
            name, accepted = QInputDialog.getText(self, "Save processing recipe", "Recipe name")
            if not accepted:
                return
            name = recipes.validate_name(name)
            replace = name in recipes.load()
            if (
                replace
                and QMessageBox.question(
                    self,
                    "Replace recipe?",
                    f"Replace the saved recipe “{name}”?",
                    QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel,
                    QMessageBox.StandardButton.Cancel,
                )
                != QMessageBox.StandardButton.Yes
            ):
                return
            recipes.update(name, steps, replace=replace)
            self.status.setText(f"Saved recipe “{name}” ({len(steps)} steps).")
        except (OSError, ValueError) as error:
            QMessageBox.warning(self, "Recipe could not be saved", str(error))

    def select_recipe(self, title):
        saved = recipes.load()
        if not saved:
            QMessageBox.information(
                self, "No saved recipes", "Select a processed variant and save its chain first."
            )
            return None
        name, accepted = QInputDialog.getItem(self, title, "Recipe", sorted(saved), 0, False)
        return (name, saved[name]) if accepted else None

    def delete_recipe(self):
        try:
            selected = self.select_recipe("Delete saved recipe")
            if selected is None:
                return
            name, _ = selected
            if (
                QMessageBox.question(
                    self,
                    "Delete recipe?",
                    f"Delete the saved recipe “{name}”?",
                    QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel,
                    QMessageBox.StandardButton.Cancel,
                )
                == QMessageBox.StandardButton.Yes
            ):
                recipes.update(name, None)
                self.status.setText(f"Deleted recipe “{name}”.")
        except (OSError, ValueError) as error:
            QMessageBox.warning(self, "Recipe could not be deleted", str(error))

    def choose_recipe(self, batch):
        if self.process or self.queue:
            return
        try:
            selected = self.select_recipe("Apply processing recipe")
            if selected is None:
                return
            name, steps = selected
            workspaces = self.selected_workspaces() if batch else [self.workspace]
            usable = [w for w in workspaces if w.session.input in w.session.nodes]
            if not usable:
                self.status.setText("Choose images with usable current inputs first.")
                return
            prompt = QMessageBox(self)
            prompt.setTextFormat(Qt.TextFormat.PlainText)
            prompt.setWindowTitle("Apply processing recipe")
            noun = "image" if len(usable) == 1 else "images"
            prompt.setText(f"Apply “{name}” to {len(usable)} {noun}?")
            prompt.setInformativeText(
                "Each chain starts from that image's current input and uses its saved settings. "
                "Earlier batch export choices are cleared. "
                "The final result is selected for batch export."
            )
            prompt.setDetailedText(recipes.describe(steps))
            prompt.setStandardButtons(
                QMessageBox.StandardButton.Apply | QMessageBox.StandardButton.Cancel
            )
            prompt.setDefaultButton(QMessageBox.StandardButton.Cancel)
            rasterize = QCheckBox("Allow editing general SVGs at their displayed dimensions")
            if any(step["method"] in editing.OPERATIONS for step in steps):
                prompt.setCheckBox(rasterize)
            if prompt.exec() == QMessageBox.StandardButton.Apply:
                self.run_recipe(name, steps, usable, rasterize=rasterize.isChecked())
        except (OSError, ValueError) as error:
            QMessageBox.warning(self, "Recipe could not be applied", str(error))

    def run_recipe(self, name, steps, workspaces, *, rasterize=False):
        if self.process or self.queue:
            return
        steps = recipes.validate_steps(steps)
        for workspace in workspaces:
            parent = workspace.session.input
            if parent not in workspace.session.nodes:
                continue
            workspace.comparison = None
            workspace.review = None
            workspace.round_input = parent
            workspace.round_results = []
            workspace.failed = []
            workspace.chosen = None
            run = uuid.uuid4().hex
            for index, step in enumerate(steps, 1):
                node_id = uuid.uuid4().hex
                context = dict(
                    kind="recipe",
                    workspace=workspace.id,
                    parent=parent,
                    node_id=node_id,
                    method=step["method"],
                    params=step["params"],
                    label=recipes.step_label(step),
                    recipe_run=run,
                    recipe_name=name,
                    recipe_step=index,
                    recipe_count=len(steps),
                    rasterize=rasterize,
                    max_mp=self.limit.value(),
                )
                self.enqueue(dict(kind="recipe-step"), context)
                parent = node_id
        self.refresh_candidates()
        self.update_batch_controls()

    def recipe_request(self, workspace, context):
        """Resolve dependencies only after the preceding step has succeeded."""
        node = workspace.session.nodes[context["parent"]]
        method, params = context["method"], context["params"]
        folder = Path(workspace.temp.name) / context["node_id"]
        folder.mkdir(exist_ok=True)
        request = dict(source=str(node.path), params=params, preview=str(folder / "thumbnail.png"))
        if method in BY_ID:
            editing.check_size(dimensions(method, node.size, params), context["max_mp"])
            suffix = extension(method, node.path)
            request.update(kind="convert", method=method)
        else:
            suffix = ".png"
            request.update(kind="edit", operation=method, max_mp=context["max_mp"])
            if context["rasterize"] and node.path.suffix.lower() == ".svg":
                request["raster_size"] = node.size
        target = folder / (workspace.source.stem[:80] + f".step-{context['recipe_step']}" + suffix)
        request["target"] = str(target)
        # Retry writes to the same path, while preserving successful predecessors.
        target.unlink(missing_ok=True)
        return request

    def fail_recipe(self, workspace, request, context, message):
        tail = [(r, c) for r, c in self.queue if c.get("recipe_run") == context["recipe_run"]]
        self.queue = deque(
            (r, c) for r, c in self.queue if c.get("recipe_run") != context["recipe_run"]
        )
        context["recipe_tail"] = tail
        workspace.failed.append((request, context))
        workspace.status = (
            f"Recipe “{context['recipe_name']}” failed at step {context['recipe_step']}: {message}"
        )
        self.jobs_total -= len(tail)
        self.progress.setRange(0, self.jobs_total)
