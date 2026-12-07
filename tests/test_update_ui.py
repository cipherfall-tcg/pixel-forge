import os
import ssl
from urllib.error import URLError

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from PySide6.QtCore import QSettings
from PySide6.QtWidgets import QApplication, QMessageBox

from pixel_forge.gui import Window
from pixel_forge.updates import Release

app = QApplication.instance() or QApplication([])


class UpdateUiTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.settings = QSettings(
            str(Path(self.temp.name) / "settings.ini"), QSettings.Format.IniFormat
        )
        with patch("pixel_forge.update_ui.QSettings", return_value=self.settings):
            self.window = Window()
        self.controller = self.window.updates
        self.release = Release("9.0.0", "fixture.zip", "https://github.com/test", "a" * 64, 100)

    def tearDown(self):
        self.window.close()
        app.processEvents()
        self.temp.cleanup()

    def wait(self):
        deadline = time.monotonic() + 5
        while self.controller.busy and time.monotonic() < deadline:
            app.processEvents()
            time.sleep(0.005)
        self.assertFalse(self.controller.busy)

    def test_background_check_announces_release_without_opening_dialog(self):
        with patch("pixel_forge.updates.check_latest", return_value=self.release):
            self.controller.check(manual=False)
            self.wait()
        self.assertFalse(self.controller.notice.isHidden())
        self.assertFalse(self.controller.dialog.isVisible())
        self.assertIn("9.0.0", self.controller.menu_action.text())
        self.assertIn("Source checkout", self.controller.message.text())
        self.controller.automatic.setChecked(False)
        self.assertFalse(self.settings.value("updates/automatic", True, type=bool))

    def test_network_failure_is_reported_and_can_be_retried(self):
        with patch("pixel_forge.updates.check_latest", side_effect=RuntimeError("offline")):
            self.controller.check(manual=True)
            self.wait()
        self.assertIn("offline", self.controller.message.text())
        self.assertTrue(self.controller.button.isEnabled())
        with patch("pixel_forge.updates.check_latest", return_value=None):
            self.controller.check(manual=True)
            self.wait()
        self.assertIn("up to date", self.controller.message.text())

    def test_install_requires_no_jobs_and_explicit_consent(self):
        folder = Path(self.temp.name) / "staging"
        folder.mkdir()
        self.controller.prepared = (folder, folder / "candidate")
        self.controller.target = Path(self.temp.name) / "installed"
        with (
            patch("pixel_forge.updates.launch_installer") as launch,
            patch.object(QMessageBox, "information"),
            patch.object(
                QMessageBox, "question", return_value=QMessageBox.StandardButton.Cancel
            ) as consent,
        ):
            self.window.queue.append("pending")
            self.controller.install()
            consent.assert_not_called()
            self.window.queue.clear()
            self.controller.install()
            launch.assert_not_called()
        with (
            patch("pixel_forge.updates.launch_installer") as launch,
            patch.object(QMessageBox, "question", return_value=QMessageBox.StandardButton.Yes),
            patch.object(self.window, "close") as close,
        ):
            self.controller.install()
            launch.assert_called_once()
            close.assert_called_once()
            self.assertIsNone(self.controller.prepared)
            self.assertTrue(folder.exists())

    def test_certificate_failure_explains_manual_recovery_and_allows_retry(self):
        error = URLError(ssl.SSLCertVerificationError("unable to get local issuer certificate"))
        with patch("pixel_forge.updates.check_latest", side_effect=error):
            self.controller.check(manual=True)
            self.wait()
        self.assertIn("View GitHub releases", self.controller.message.text())
        self.assertIn("unchanged", self.controller.message.text())
        self.assertTrue(self.controller.button.isEnabled())

    def test_prepared_download_is_removed_when_app_closes_without_install(self):
        folder = Path(self.temp.name) / "staging"
        folder.mkdir()
        self.controller.prepared = (folder, folder / "candidate")
        self.window.close()
        self.assertFalse(folder.exists())
