import io
import os
import sys
import tempfile
import unittest
from contextlib import ExitStack
from pathlib import Path
from unittest.mock import patch

from pixel_forge import update_probe as probe
from pixel_forge.updates import Release


class Response(io.BytesIO):
    url = "https://release-assets.githubusercontent.com/fixture"


class UpdateProbeTests(unittest.TestCase):
    def test_ci_api_credential_is_not_sent_to_assets_or_written_to_evidence(self):
        release = Release("0.2.2", "gui.zip", "https://github.com/fixture", "a" * 64, 1024)
        with (
            patch.dict(
                os.environ, GITHUB_ACTIONS="true", PIXEL_FORGE_PROBE_GITHUB_TOKEN="test-only-token"
            ),
            patch.object(sys, "frozen", False, create=True),
            patch.object(probe.updates, "check_latest", return_value=release) as latest,
            patch.object(probe.updates, "request", return_value=Response(b"payload")) as request,
            patch.object(probe, "emit") as emit,
        ):
            self.assertEqual(probe.main(), 0)
            latest.assert_called_once_with("0.0.0", api_token="test-only-token")
            request.assert_called_once_with(release.url)
            self.assertNotIn("test-only-token", str(emit.call_args))

    def test_mac_certificate_data_in_resources_is_verified_inside_signed_bundle(self):
        with tempfile.TemporaryDirectory() as directory:
            contents = Path(directory).resolve() / "Pixel Forge.app/Contents"
            certificate = contents / "Resources/certifi/cacert.pem"
            certificate.parent.mkdir(parents=True)
            certificate.touch()
            release = Release("0.2.2", "gui.zip", "https://github.com/fixture", "a" * 64, 1024)
            with ExitStack() as stack:
                stack.enter_context(patch.object(sys, "frozen", True, create=True))
                stack.enter_context(
                    patch.object(sys, "_MEIPASS", str(contents / "Frameworks"), create=True)
                )
                stack.enter_context(
                    patch.object(sys, "executable", str(contents / "MacOS/pixel-forge-gui"))
                )
                stack.enter_context(patch.object(sys, "platform", "darwin"))
                stack.enter_context(
                    patch.object(probe.certifi, "where", return_value=str(certificate))
                )
                latest = stack.enter_context(
                    patch.object(probe.updates, "check_latest", return_value=release)
                )
                request = stack.enter_context(
                    patch.object(probe.updates, "request", return_value=Response(b"payload"))
                )
                emit = stack.enter_context(patch.object(probe, "emit"))
                self.assertEqual(probe.main(), 0)
                latest.assert_called_once_with("0.0.0")
                request.assert_called_once_with(release.url)
                self.assertTrue(emit.call_args.args[0]["bundled_ca_verified"])
                with patch.object(
                    sys, "executable", str(contents.parent.parent / "Other.app/Contents/MacOS/gui")
                ):
                    with self.assertRaisesRegex(RuntimeError, "app runtime"):
                        probe.main()

    def test_probe_rejects_insecure_redirect_without_reporting_success(self):
        response = Response(b"payload")
        response.url = "http://example.test/insecure"
        release = Release("0.2.2", "gui.zip", "https://github.com/fixture", "a" * 64, 1024)
        with (
            patch.object(sys, "frozen", False, create=True),
            patch.object(probe.updates, "check_latest", return_value=release),
            patch.object(probe.updates, "request", return_value=response),
            patch.object(probe, "emit") as emit,
        ):
            with self.assertRaisesRegex(RuntimeError, "HTTPS data"):
                probe.main()
            emit.assert_not_called()
