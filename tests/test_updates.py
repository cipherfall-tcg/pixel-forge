import hashlib
import io
import json
import shutil
import subprocess
import sys
import tarfile
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

from pixel_forge import updates


class Response(io.BytesIO):
    url = "https://release-assets.githubusercontent.com/fixture"


class UpdateTests(unittest.TestCase):
    def release_data(self, target="linux-x64"):
        name = (
            "pixel-forge-gui-v9.2.1-"
            + target
            + (".tar.gz" if target.startswith("linux") else ".zip")
        )
        return dict(
            tag_name="v9.2.1",
            draft=False,
            prerelease=False,
            assets=[
                dict(
                    name=name,
                    size=123,
                    digest="sha256:" + "a" * 64,
                    browser_download_url=f"{updates.RELEASES_URL}/download/v9.2.1/{name}",
                )
            ],
        )

    def test_stable_version_order_and_correct_product_cpu(self):
        self.assertLess(updates.version_key("0.1.9"), updates.version_key("0.1.10"))
        self.assertLess(updates.version_key("1.2.3-rc.1"), updates.version_key("1.2.3"))
        for system, cpu, target in [
            ("darwin", "arm64", "macos-arm64"),
            ("darwin", "x86_64", "macos-x64"),
            ("win32", "AMD64", "windows-x64"),
            ("linux", "x86_64", "linux-x64"),
        ]:
            self.assertEqual(updates.target_name(system, cpu), target)
            release = updates.release_from_json(self.release_data(target), "0.1.4", target)
            self.assertIn("-gui-", release.name)
            self.assertIn(target, release.name)
        with self.assertRaises(RuntimeError):
            updates.target_name("linux", "arm64")
        self.assertIsNone(updates.release_from_json(self.release_data(), "9.2.1", "linux-x64"))
        data = self.release_data()
        data["prerelease"] = True
        self.assertIsNone(updates.release_from_json(data, "0.1.4", "linux-x64"))

    def test_reject_missing_digest_wrong_origin_and_cli_asset(self):
        for key, value in [
            ("digest", ""),
            ("browser_download_url", "https://evil.test/a"),
            ("name", "pixel-forge-cli-v9.2.1-linux-x64.tar.gz"),
            ("size", -1),
        ]:
            data = self.release_data()
            data["assets"][0][key] = value
            with self.assertRaises((ValueError, RuntimeError)):
                updates.release_from_json(data, "0.1.4", "linux-x64")

    def test_optional_ci_credential_is_only_for_api_and_never_redirected(self):
        with patch.object(
            updates.urllib.request, "urlopen", return_value=Response(b"")
        ) as open_url:
            updates.request(updates.API_URL, token="test-only-token")
            request = open_url.call_args.args[0]
            self.assertEqual(request.get_header("Authorization"), "Bearer test-only-token")
            self.assertNotIn("Authorization", request.headers)
            redirect = updates.urllib.request.HTTPRedirectHandler().redirect_request(
                request, None, 302, "Moved", {}, "https://example.test/redirect"
            )
            self.assertIsNone(redirect.get_header("Authorization"))
            with self.assertRaisesRegex(ValueError, "download hosts"):
                updates.request("https://github.com/download", token="test-only-token")

    def test_mac_updater_keeps_zip_compatibility_when_dmg_is_preferred_manual_download(self):
        for target in ("macos-arm64", "macos-x64"):
            data = self.release_data(target)
            archive = data["assets"][0]
            image = dict(archive)
            image["name"] = image["name"].removesuffix(".zip") + ".dmg"
            image["browser_download_url"] = (
                image["browser_download_url"].removesuffix(".zip") + ".dmg"
            )
            data["assets"].insert(0, image)
            self.assertEqual(updates.release_from_json(data, "0.1.5", target).name, archive["name"])

    def test_extract_rejects_zip_traversal_and_symlink_writes(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            for index, filename in enumerate(["../outside", "/outside", "C:/outside", "a\\..\\b"]):
                archive = root / f"{index}.zip"
                with zipfile.ZipFile(archive, "w") as output:
                    output.writestr(filename, "bad")
                with self.assertRaises(ValueError):
                    updates.extract_archive(archive, root / f"out{index}")
            archive = root / "links.zip"
            with zipfile.ZipFile(archive, "w") as output:
                entry = zipfile.ZipInfo("package/link")
                entry.external_attr = 0o120777 << 16
                output.writestr(entry, "target")
                output.writestr("package/link/file", "bad")
            with self.assertRaises(ValueError):
                updates.extract_archive(archive, root / "links")

    def test_extract_rejects_tar_traversal_and_devices(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            for index, name in enumerate(["../outside", "device"]):
                archive = root / f"{index}.tar.gz"
                with tarfile.open(archive, "w:gz") as output:
                    entry = tarfile.TarInfo(name)
                    if name == "device":
                        entry.type = tarfile.CHRTYPE
                    output.addfile(entry)
                with self.assertRaises(ValueError):
                    updates.extract_archive(archive, root / f"out{index}")

    def test_download_failure_leaves_installation_untouched_and_cleans_stage(self):
        with tempfile.TemporaryDirectory() as temp:
            target = Path(temp) / "app"
            target.mkdir()
            (target / "original").write_text("keep")
            release = updates.Release("9.2.1", "test.zip", "https://github.com/test", "a" * 64, 3)
            with patch.object(updates, "request", return_value=Response(b"bad")):
                with self.assertRaisesRegex(ValueError, "SHA-256"):
                    updates.prepare_update(release, target)
            self.assertEqual([p.name for p in Path(temp).iterdir()], ["app"])
            self.assertEqual((target / "original").read_text(), "keep")

    def test_verified_package_is_staged_and_probed_before_install(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            target = root / "installed"
            target.mkdir()
            archive = root / "fixture.zip"
            with zipfile.ZipFile(archive, "w") as output:
                output.writestr(
                    "package/build-info.json",
                    json.dumps(
                        dict(product="gui", version="9.2.1", platform="linux", architecture="x64")
                    ),
                )
                output.writestr("package/pixel-forge-gui", "fixture")
            payload = archive.read_bytes()
            release = updates.Release(
                "9.2.1",
                "fixture.zip",
                "https://github.com/test",
                hashlib.sha256(payload).hexdigest(),
                len(payload),
            )

            def probe(command, **kwargs):
                Path(command[-1]).write_text(
                    json.dumps(dict(product="gui", version="9.2.1", frozen=True))
                )
                return subprocess.CompletedProcess(command, 0)

            with (
                patch.object(updates.sys, "platform", "linux"),
                patch.object(updates, "request", return_value=Response(payload)),
                patch.object(updates, "target_name", return_value="linux-x64"),
                patch.object(updates.subprocess, "run", side_effect=probe),
            ):
                folder, staged = updates.prepare_update(release, target)
            self.assertTrue((staged / "pixel-forge-gui").is_file())
            self.assertTrue(target.is_dir())
            shutil.rmtree(folder)

    @unittest.skipIf(sys.platform == "win32", "POSIX installer integration")
    def test_real_installer_replaces_and_restarts_with_quoted_paths(self):
        with tempfile.TemporaryDirectory(prefix="forge ' $(literal) ") as temp:
            root = Path(temp)
            target = root / "Pixel Forge"
            staged = root / "candidate"
            target.mkdir()
            staged.mkdir()
            marker = root / "restarted"
            (target / "old").write_text("previous")
            entry = staged / "pixel-forge-gui"
            entry.write_text(
                '#!/bin/sh\nif [ "$1" = "--update-probe" ]; then echo "{}" > "$3"; exit 0; fi\n'
                + "touch "
                + updates.shlex.quote(str(marker))
                + "\n"
            )
            entry.chmod(0o755)
            script = root / "install.sh"
            with patch.object(updates.sys, "platform", "linux"):
                script.write_text(updates.installer_script(target, staged, 2147483647, folder=root))
            subprocess.run(["/bin/sh", str(script)], check=True, timeout=10)
            import time

            for _ in range(100):
                if marker.exists():
                    break
                time.sleep(0.01)
            self.assertTrue(marker.exists())
            self.assertFalse(staged.exists())
            backups = list(root.glob("Pixel Forge.previous-*"))
            self.assertEqual((backups[0] / "old").read_text(), "previous")

    @unittest.skipIf(sys.platform == "win32", "POSIX installer integration")
    def test_failed_replacement_restores_previous_installation(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            target = root / "installed"
            target.mkdir()
            (target / "pixel-forge-gui").write_text("#!/bin/sh\nexit 0\n")
            (target / "pixel-forge-gui").chmod(0o755)
            script = root / "install.sh"
            with patch.object(updates.sys, "platform", "linux"):
                script.write_text(
                    updates.installer_script(target, root / "missing", 2147483647, folder=root)
                )
            result = subprocess.run(["/bin/sh", str(script)], timeout=10)
            self.assertEqual(result.returncode, 1)
            self.assertTrue((target / "pixel-forge-gui").is_file())

    def test_powershell_paths_are_literal_and_wait_precedes_replacement(self):
        script = updates.installer_script(
            Path("C:/Pixel 'Forge"), Path("C:/staged"), 1234, windows=True
        )
        self.assertIn("Pixel ''Forge", script)
        self.assertLess(script.index("Wait-Process"), script.index("Move-Item"))
        self.assertIn("Move-Item -LiteralPath $backup -Destination $target", script)

    def test_source_checkout_cannot_be_replaced(self):
        with patch.object(updates.sys, "frozen", False, create=True):
            with self.assertRaisesRegex(RuntimeError, "packaged"):
                updates.install_location()
