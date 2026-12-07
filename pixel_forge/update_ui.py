"""Nonblocking update checks and an explicit download/install dialog."""

import shutil
import sys
import time

from PySide6.QtCore import QObject, QSettings, QThread, QTimer, QUrl, Signal
from PySide6.QtGui import QAction, QDesktopServices
from PySide6.QtWidgets import (
    QCheckBox,
    QDialog,
    QLabel,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QVBoxLayout,
)

from . import __version__, updates


class UpdateTask(QThread):
    progress = Signal(int)

    def __init__(self, operation, parent):
        super().__init__(parent)
        self.operation = operation
        self.result = None
        self.error = None

    def run(self):
        try:
            self.result = self.operation()
        except Exception as error:
            self.error = updates.error_message(error)


class UpdateController(QObject):
    def __init__(self, window):
        super().__init__(window)
        self.window = window
        self.settings = QSettings("Cipherfall", "Pixel Forge")
        self.task = None
        self.release = None
        self.prepared = None
        self.target = None
        self.dialog = QDialog(window)
        self.dialog.setWindowTitle("Pixel Forge updates")
        self.dialog.setMinimumWidth(460)
        layout = QVBoxLayout(self.dialog)
        self.message = QLabel(f"Installed version: {__version__}")
        self.message.setWordWrap(True)
        layout.addWidget(self.message)
        self.progress = QProgressBar()
        self.progress.setObjectName("downloadProgress")
        self.progress.hide()
        layout.addWidget(self.progress)
        self.cancel_button = QPushButton("Cancel download")
        self.cancel_button.hide()
        self.cancel_button.clicked.connect(self.cancel_download)
        layout.addWidget(self.cancel_button)
        self.automatic = QCheckBox("Check for updates automatically")
        self.automatic.setChecked(self.settings.value("updates/automatic", True, type=bool))
        self.automatic.toggled.connect(
            lambda value: self.settings.setValue("updates/automatic", value)
        )
        layout.addWidget(self.automatic)
        self.button = QPushButton("Check for updates")
        self.button.clicked.connect(self.action)
        layout.addWidget(self.button)
        releases = QPushButton("View GitHub releases")
        releases.clicked.connect(lambda: QDesktopServices.openUrl(QUrl(updates.RELEASES_URL)))
        layout.addWidget(releases)
        self.menu_action = QAction("Check for updates…", window)
        self.menu_action.triggered.connect(self.show)
        window.help_menu.insertAction(window.help_menu.actions()[0], self.menu_action)
        self.notice = QPushButton("Update available")
        self.notice.clicked.connect(self.show)
        self.notice.hide()
        window.statusBar().addPermanentWidget(self.notice)
        self.timer = QTimer(self)
        self.timer.setInterval(60 * 60 * 1000)
        self.timer.timeout.connect(self.automatic_check)
        self.timer.start()
        if getattr(sys, "frozen", False) and "--self-test" not in sys.argv:
            from PySide6.QtWidgets import QApplication

            if QApplication.instance().platformName() == "offscreen":
                self.timer.stop()
                return
            QTimer.singleShot(5000, self.automatic_check)

    @property
    def busy(self):
        return self.task is not None

    def show(self):
        self.dialog.show()
        self.dialog.raise_()
        if not self.release and not self.busy:
            self.check(manual=True)

    def automatic_check(self):
        if (
            not getattr(sys, "frozen", False)
            or not self.automatic.isChecked()
            or self.busy
            or self.prepared is not None
        ):
            return
        last = self.settings.value("updates/last_check", 0, type=float)
        if time.time() - last >= 24 * 60 * 60:
            self.check(manual=False)

    def start(self, operation, finished):
        self.button.setEnabled(False)
        self.task = UpdateTask(operation, self)
        self.task.progress.connect(self.progress.setValue)
        self.task.finished.connect(lambda: self.finish(finished))
        self.task.start()

    def finish(self, callback):
        task, self.task = self.task, None
        self.button.setEnabled(True)
        self.progress.hide()
        self.cancel_button.hide()
        if task.error:
            self.message.setText("Update could not be completed. " + task.error)
        else:
            callback(task.result)
        task.deleteLater()

    def check(self, manual):
        if self.busy:
            return
        self.message.setText("Checking GitHub for a stable release…")
        self.settings.setValue("updates/last_check", time.time())
        self.start(
            lambda: updates.check_latest(__version__), lambda release: self.checked(release, manual)
        )

    def checked(self, release, manual):
        self.release = release
        if not release:
            self.message.setText(f"Pixel Forge {__version__} is up to date.")
            return
        self.notice.setText(f"Pixel Forge {release.version} available…")
        self.notice.show()
        self.menu_action.setText(f"Update to {release.version}…")
        self.message.setText(
            f"Pixel Forge {release.version} is available (installed: {__version__}).\n"
            f"GUI download: {release.size / 1024 / 1024:.1f} MB.\n"
            "Download first, then choose when to install and restart."
        )
        self.button.setText("Download update")
        if not getattr(sys, "frozen", False):
            self.message.setText(
                self.message.text()
                + "\nSource checkout: update with Git or download a packaged app."
            )
            self.button.setText("View release downloads")

    def action(self):
        if self.prepared:
            self.install()
        elif self.release:
            if not getattr(sys, "frozen", False):
                QDesktopServices.openUrl(QUrl(updates.RELEASES_URL))
                return
            try:
                self.target = updates.install_location()
            except Exception as error:
                self.message.setText(
                    str(error) + "\nUse View GitHub releases for a manual installation."
                )
                return
            self.progress.setRange(0, 100)
            self.progress.setValue(0)
            self.progress.show()
            self.cancel_button.show()
            self.message.setText("Downloading and verifying update… You can continue working.")
            self.start(
                lambda: updates.prepare_update(
                    self.release,
                    self.target,
                    lambda done, total: self.task.progress.emit(int(done * 100 / total)),
                    lambda: self.task.isInterruptionRequested(),
                ),
                self.downloaded,
            )
        else:
            self.check(manual=True)

    def cancel_download(self):
        if self.task:
            self.task.requestInterruption()
            self.message.setText("Canceling download…")

    def downloaded(self, prepared):
        self.prepared = prepared
        self.message.setText(
            "Update verified and ready. Save your project before installing and restarting.\n"
            "Your current images and processing history will close on restart."
        )
        self.button.setText("Install and restart…")

    def install(self):
        if self.window.process or self.window.queue:
            QMessageBox.information(
                self.dialog,
                "Processing in progress",
                "Finish or cancel image processing before installing the update.",
            )
            return
        choice = QMessageBox.question(
            self.dialog,
            "Install and restart?",
            "The app will resolve unsaved project changes, close the workspace, install the verified update, and restart Pixel Forge.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel,
            QMessageBox.StandardButton.Cancel,
        )
        if choice != QMessageBox.StandardButton.Yes:
            return
        if not self.window.confirm_project_close():
            return
        folder, staged = self.prepared
        try:
            updates.launch_installer(self.target, staged, folder)
        except Exception as error:
            self.message.setText("Could not start installation: " + str(error))
            return
        self.prepared = None  # The detached installer now owns these files.
        self.window.skip_close_prompt = True
        self.window.close()

    def cleanup(self):
        self.timer.stop()
        if self.prepared:
            shutil.rmtree(self.prepared[0], ignore_errors=True)
            self.prepared = None
