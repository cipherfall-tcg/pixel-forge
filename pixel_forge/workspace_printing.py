"""Desktop print export commands and high-resolution layered PNG exports."""

import copy
import uuid
from pathlib import Path

from PySide6.QtGui import QAction
from PySide6.QtWidgets import QFileDialog, QMessageBox

from .model import unique_path
from .print_ui import PrintExportDialog
from .printing import PrintSpec


class PrintMixin:
    def install_print_commands(self):
        self.print_settings = PrintSpec().state()
        action = QAction("Print-ready export…", self)
        action.triggered.connect(self.print_export)
        self.menus["File"].insertAction(self.command_actions["close"], action)
        self.command_actions["print_export"] = action
        self.save_button.menu().addAction(action)

    def print_asset(self, workspace, node):
        asset = dict(source=str(node.path), label=workspace.source.stem + " - " + node.label)
        state = workspace.layer_documents.get(node.id)
        if state:
            folder = Path(workspace.temp.name) / uuid.uuid4().hex
            folder.mkdir()
            source = folder / "artwork-without-text.png"
            source.write_bytes(state["image"])
            asset.update(source=str(source), layers=copy.deepcopy(state.get("text_layers", [])))
        return asset

    def print_export(self):
        if self.process or self.queue:
            return
        node = self.session.nodes.get(self.session.selected)
        if node is None:
            return
        try:
            dialog = PrintExportDialog(
                self.print_asset(self.workspace, node),
                self.print_settings,
                self,
                max_mp=self.limit.value(),
            )
            try:
                if not dialog.exec():
                    return
                spec = dialog.settings.spec()
                if dialog.scope.currentData() == "checked":
                    workspaces = self.selected_workspaces()
                    missing = [w.source.name for w in workspaces if w.chosen not in w.session.nodes]
                    if not workspaces or missing:
                        QMessageBox.information(
                            self,
                            "Choose print results",
                            "Choose a batch export result for every checked image first.\n"
                            + "\n".join(missing),
                        )
                        return
                    items = [(w, w.session.nodes[w.chosen]) for w in workspaces]
                else:
                    items = [(self.workspace, node)]
                assets = [self.print_asset(w, n) for w, n in items]
                if dialog.format.currentData() == "pdf":
                    target, _ = QFileDialog.getSaveFileName(
                        self, "Save PDF proof sheet", "proof-sheet.pdf", "PDF (*.pdf)"
                    )
                    if not target:
                        return
                    target = target if target.lower().endswith(".pdf") else target + ".pdf"
                    jobs = [(assets, target, "pdf")]
                elif len(items) == 1:
                    target, _ = QFileDialog.getSaveFileName(
                        self, "Save print PNG", node.path.stem + ".print.png", "PNG (*.png)"
                    )
                    if not target:
                        return
                    target = target if target.lower().endswith(".png") else target + ".png"
                    jobs = [(assets, target, "png")]
                else:
                    folder = QFileDialog.getExistingDirectory(self, "Export print PNGs")
                    if not folder:
                        return
                    jobs = []
                    reserved = set()
                    for index, ((workspace, _), asset) in enumerate(zip(items, assets), 1):
                        target = unique_path(Path(folder) / (workspace.source.stem + ".print.png"))
                        while target in reserved:
                            target = unique_path(
                                target.with_name(f"{workspace.source.stem}.{index}.print.png")
                            )
                            index += 1
                        reserved.add(target)
                        jobs.append(([asset], str(target), "png"))
                originals = {
                    n.path.resolve()
                    for w in self.workspaces.values()
                    for n in w.session.nodes.values()
                }
                originals.update(w.source.resolve() for w in self.workspaces.values())
                if any(Path(target).resolve() in originals for _, target, _ in jobs):
                    raise ValueError(
                        "A print export cannot replace source artwork or a history variant"
                    )
                self.print_settings = spec.state()
                self.mark_project_dirty()
                for job_assets, target, kind in jobs:
                    self.enqueue(
                        dict(
                            kind="print-export",
                            source=job_assets[0]["source"],
                            assets=job_assets,
                            target=target,
                            format=kind,
                            spec=spec.state(),
                            max_mp=self.limit.value(),
                        ),
                        dict(
                            kind="export",
                            label="Print " + kind.upper(),
                            dependent_workspaces=[w.id for w, _ in items],
                        ),
                    )
            finally:
                dialog.deleteLater()
        except (OSError, ValueError) as error:
            QMessageBox.warning(self, "Print export could not start", str(error))
