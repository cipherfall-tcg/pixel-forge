import base64
import hashlib
import io
import json
import os
import plistlib
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from scripts import macos_signing as signing
from scripts.package_layout import expected_archives
from scripts.publish_release import verify_macos_notarization


class MacSigningTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.folder = Path(self.temp.name)
        self.app = self.folder / "Pixel Forge.app"
        self.app.mkdir()
        self.env = {
            "RUNNER_TEMP": str(self.folder),
            "PIXEL_FORGE_SIGNING_IDENTITY": "A" * 40,
            "PIXEL_FORGE_SIGNING_KEYCHAIN": str(self.folder / "signing.keychain-db"),
            "PIXEL_FORGE_NOTARY_PROFILE": "test-profile",
            "PIXEL_FORGE_TEAM_ID": "ABCDE12345",
        }

    def tearDown(self):
        self.temp.cleanup()

    def test_release_gate_and_missing_credentials_fail_closed(self):
        tag = dict(GITHUB_REF_TYPE="tag", GITHUB_REF_NAME="v0.2.0")
        self.assertTrue(signing.signing_required("macos", tag))
        self.assertFalse(signing.signing_required("linux", tag))
        self.assertFalse(signing.signing_required("macos", {"GITHUB_REF_TYPE": "branch"}))
        self.assertFalse(signing.signing_required("macos", {}))
        with patch.dict(os.environ, {}, clear=True):
            with self.assertRaisesRegex(RuntimeError, "Mac releases require GitHub secrets"):
                signing.prepare()
            with self.assertRaisesRegex(RuntimeError, "not prepared"):
                signing.signing_environment()

    def test_prepare_and_cleanup_use_ephemeral_keychain_and_remove_raw_keys(self):
        github_env = self.folder / "github-env"
        env = dict(
            self.env,
            GITHUB_ENV=str(github_env),
            MACOS_CERTIFICATE_P12_BASE64=base64.b64encode(b"fake certificate").decode(),
            MACOS_CERTIFICATE_PASSWORD="private-password",
            APPLE_TEAM_ID="ABCDE12345",
            APPLE_API_KEY_P8_BASE64=base64.b64encode(b"fake API key").decode(),
            APPLE_API_KEY_ID="KEY123",
            APPLE_API_ISSUER_ID="issuer-uuid",
        )
        calls = []

        def command(args, **kwargs):
            calls.append((args, kwargs))
            output = ""
            if args[1:3] == ["list-keychains", "-d"] and "-s" not in args:
                output = '"/Users/runner/Library/Keychains/login.keychain-db"'
            if "create-keychain" in args:
                Path(args[-1]).touch()
            if "find-identity" in args:
                output = "1) " + "A" * 40 + ' "Developer ID Application: Test (ABCDE12345)"'
            return subprocess.CompletedProcess(args, 0, output, "")

        with (
            patch.dict(os.environ, env),
            patch.object(signing, "command", side_effect=command),
            patch.object(signing, "install_intermediates"),
            patch.object(signing, "inspect_import"),
        ):
            signing.prepare()
            folder = signing.credential_folder()
            self.assertFalse((folder / "certificate.p12").exists())
            self.assertFalse((folder / "AuthKey.p8").exists())
            exported = github_env.read_text()
            self.assertIn("PIXEL_FORGE_SIGNING_IDENTITY=" + "A" * 40, exported)
            self.assertNotIn("private-password", exported)
            self.assertNotIn("fake API key", exported)
            self.assertTrue(
                all(kwargs.get("sensitive") for args, kwargs in calls if "private-password" in args)
            )
            signing.cleanup()
            self.assertFalse(folder.exists())
        self.assertTrue(any("delete-keychain" in args for args, _ in calls))

    def test_intermediates_are_pinned_and_do_not_override_trust(self):
        data = b"test public intermediate"
        expected = hashlib.sha256(data).hexdigest()
        with (
            patch.object(signing, "INTERMEDIATE_CERTIFICATES", [("test.cer", expected)]),
            patch.object(signing.urllib.request, "urlopen", return_value=io.BytesIO(data)),
            patch.object(signing, "command") as run,
        ):
            signing.install_intermediates(self.folder, self.folder / "keychain")
        run.assert_called_once_with(
            [
                "security",
                "add-certificates",
                "-k",
                str(self.folder / "keychain"),
                str(self.folder / "test.cer"),
            ]
        )
        with (
            patch.object(signing, "INTERMEDIATE_CERTIFICATES", [("test.cer", "wrong")]),
            patch.object(signing.urllib.request, "urlopen", return_value=io.BytesIO(data)),
            patch.object(signing, "command") as run,
        ):
            with self.assertRaisesRegex(RuntimeError, "checksum mismatch"):
                signing.install_intermediates(self.folder, self.folder / "keychain")
            run.assert_not_called()

    def test_import_diagnostics_report_counts_without_subjects_or_key_values(self):
        pem = "-----BEGIN CERTIFICATE-----public-----END CERTIFICATE-----"

        def command(args, **kwargs):
            if args[:2] == ["openssl", "pkcs12"]:
                return subprocess.CompletedProcess(
                    args, 0, "", "Certificate bag\nShrouded Keybag\n"
                )
            if args[0] == "security":
                return subprocess.CompletedProcess(args, 0, pem, "")
            return subprocess.CompletedProcess(
                args, 0, "subject=CN=Developer ID Application: Private Person (ABCDE12345)", ""
            )

        with (
            patch.object(signing, "command", side_effect=command),
            patch.object(signing, "ROOT", self.folder),
            patch("builtins.print") as output,
        ):
            record = signing.inspect_import(
                self.folder / "cert.p12",
                self.folder / "keychain",
                "ABCDE12345",
                subprocess.CompletedProcess([], 0, "1 identity imported.", ""),
            )
        self.assertEqual(record["certificate_bags"], 1)
        self.assertEqual(record["private_key_bags"], 1)
        self.assertEqual(record["developer_id_matching_team"], 1)
        self.assertNotIn("Private Person", str(output.call_args))
        self.assertNotIn("ABCDE12345", str(output.call_args))
        self.assertNotIn(
            "Private Person", (self.folder / "dist/signing-preflight.json").read_text()
        )

    def test_credential_errors_and_timeouts_never_expose_arguments(self):
        args = ["security", "import", "-P", "private-password"]
        with patch.object(
            signing.subprocess,
            "run",
            return_value=subprocess.CompletedProcess(
                args, 1, "private-password", "private-password"
            ),
        ):
            with self.assertRaises(RuntimeError) as error:
                signing.command(args, sensitive=True)
            self.assertNotIn("private-password", str(error.exception))
        with patch.object(
            signing.subprocess, "run", side_effect=subprocess.TimeoutExpired(args, 1)
        ):
            with self.assertRaises(RuntimeError) as error:
                signing.command(args, sensitive=True)
            self.assertNotIn("private-password", str(error.exception))

    def test_inside_out_signing_includes_node_and_no_symlink_resigning(self):
        node = self.app / "Contents/Resources/vendor/node/node"
        node.parent.mkdir(parents=True)
        node.write_bytes(bytes.fromhex("cffaedfe") + b"node")
        library = self.app / "Contents/Frameworks/QtCore.framework/Versions/A/QtCore"
        library.parent.mkdir(parents=True)
        library.write_bytes(bytes.fromhex("cffaedfe") + b"library")
        if os.name != "nt":
            (self.app / "link").symlink_to(node)
        (self.app / "readme").write_text("data")
        self.assertEqual(set(signing.macho_files(self.app)), {node, library})
        calls = []

        def command(args, **kwargs):
            calls.append(args)
            if args[0] == "file":
                return subprocess.CompletedProcess(args, 0, "Mach-O 64-bit executable", "")
            return subprocess.CompletedProcess(args, 0, "", "")

        with (
            patch.dict(os.environ, self.env),
            patch.object(signing, "command", side_effect=command),
            patch.object(signing, "verify_app") as verify,
        ):
            signing.sign_app(self.app)
        signed = [args for args in calls if args[0] == "codesign"]
        self.assertEqual(signed[-1][-1], str(self.app))
        self.assertIn(str(node), [args[-1] for args in signed])
        framework = next(
            i for i, args in enumerate(signed) if args[-1].endswith("QtCore.framework")
        )
        self.assertGreater(
            framework, next(i for i, args in enumerate(signed) if args[-1] == str(library))
        )
        self.assertTrue(all("--timestamp" in args and "runtime" in args for args in signed))
        verify.assert_called_once_with(self.app, notarized=False)
        entitlements = plistlib.loads(
            (signing.ROOT / "packaging/macos/entitlements.plist").read_bytes()
        )
        self.assertTrue(entitlements["com.apple.security.cs.allow-jit"])
        self.assertNotIn("com.apple.security.cs.disable-library-validation", entitlements)

    def test_notarization_acceptance_stapling_and_archive_evidence(self):
        signing_folder = self.folder / "pixel-forge-signing"
        signing_folder.mkdir()
        record = dict(id="submission-123", status="Accepted")
        calls = []

        def command(args, **kwargs):
            calls.append(args)
            if args[0] == "ditto":
                Path(args[-1]).write_bytes(b"submission")
            output = json.dumps(record) if "submit" in args else ""
            return subprocess.CompletedProcess(args, 0, output, "")

        evidence = self.folder / "evidence.json"
        with (
            patch.dict(os.environ, self.env),
            patch.object(signing, "command", side_effect=command),
            patch.object(signing, "verify_app", return_value="ABCDE12345") as verify,
        ):
            result = signing.notarize_app(self.app, evidence)
        verify.assert_called_once_with(self.app)
        self.assertTrue(result["stapled"])
        self.assertTrue(any("staple" in args for args in calls))
        archive = self.folder / "pixel-forge-v0.2.0-macos-arm64.zip"
        archive.write_bytes(b"final stapled archive")
        signing.archive_evidence(archive, result)
        audit = json.loads(archive.with_suffix(".notarization.json").read_text())
        self.assertEqual(audit["sha256"], hashlib.sha256(archive.read_bytes()).hexdigest())
        self.assertFalse((signing_folder / "notary-submission.zip").exists())

    def test_notarization_rejection_prevents_stapling(self):
        evidence = self.folder / "rejected.json"

        def command(args, **kwargs):
            return subprocess.CompletedProcess(
                args, 0, json.dumps({"id": "bad", "status": "Invalid"}), ""
            )

        with (
            patch.dict(os.environ, self.env),
            patch.object(signing, "command", side_effect=command) as run,
        ):
            with self.assertRaisesRegex(RuntimeError, "not accepted"):
                signing.notarize_app(self.app, evidence)
        self.assertFalse(any("staple" in call.args[0] for call in run.call_args_list))
        self.assertTrue(any("log" in call.args[0] for call in run.call_args_list))

    def test_verify_team_hardened_runtime_ticket_and_gatekeeper(self):
        details = (
            "Authority=Developer ID Application: Test (ABCDE12345)\n"
            "TeamIdentifier=ABCDE12345\nflags=0x10000(runtime)\n"
        )
        calls = []

        def command(args, **kwargs):
            calls.append(args)
            return subprocess.CompletedProcess(args, 0, "", details)

        with (
            patch.dict(os.environ, self.env),
            patch.object(signing, "command", side_effect=command),
        ):
            self.assertEqual(signing.verify_app(self.app), "ABCDE12345")
            self.assertTrue(any(args[:3] == ["xcrun", "stapler", "validate"] for args in calls))
            self.assertTrue(any(args[0] == "spctl" for args in calls))
            with patch.dict(os.environ, {"PIXEL_FORGE_TEAM_ID": "WRONG12345"}):
                with self.assertRaisesRegex(RuntimeError, "expected team"):
                    signing.verify_app(self.app)
            details = details.replace(
                "flags=0x10000(runtime)", "Executable=/runtime/app\nflags=0x0(none)"
            )
            with self.assertRaisesRegex(RuntimeError, "hardened-runtime"):
                signing.verify_app(self.app)

    def test_publisher_requires_both_architectures_and_exact_archive_hashes(self):
        packages = []
        for name in expected_archives("v0.2.1"):
            if "-macos-" in name:
                archive = self.folder / name
                archive.write_bytes(b"package " + name.encode())
                signing.archive_evidence(
                    archive,
                    dict(
                        id="accepted",
                        status="Accepted",
                        team_id="ABCDE12345",
                        stapled=True,
                        signature_verified=True,
                        gatekeeper_verified=True,
                    ),
                )
                packages.append(archive)
        self.assertEqual(len(verify_macos_notarization(packages)), 6)
        with self.assertRaisesRegex(RuntimeError, "All six"):
            verify_macos_notarization(packages[:2])
        packages[0].write_bytes(b"changed after verification")
        with self.assertRaisesRegex(RuntimeError, "invalid Mac signing evidence"):
            verify_macos_notarization(packages)
