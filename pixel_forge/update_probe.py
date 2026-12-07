"""Explicit CI-only live HTTPS probe; never invoked by normal app startup."""

import os
import sys
from pathlib import Path
from urllib.parse import urlsplit

import certifi

from . import __version__, updates
from .smoke_result import emit


def main():
    bundle = Path(certifi.where()).resolve()
    if not bundle.is_file():
        raise RuntimeError("Bundled update CA certificates are missing")
    frozen = bool(getattr(sys, "frozen", False))
    if frozen:
        # Mac BUNDLE relocates data to Resources and symlinks it from Frameworks
        # (_MEIPASS). Both live inside the same signed Contents directory.
        runtime = (
            Path(sys.executable).resolve().parents[1]
            if sys.platform == "darwin"
            else Path(sys._MEIPASS).resolve()
        )
        if not bundle.is_relative_to(runtime):
            raise RuntimeError("Update certificates must come from the app runtime")
    # Use an old version so this exercises metadata/asset discovery even when
    # the tested build is already the latest release. Do not install anything.
    token = (
        os.environ.get("PIXEL_FORGE_PROBE_GITHUB_TOKEN")
        if os.environ.get("GITHUB_ACTIONS") == "true"
        else None
    )
    release = (
        updates.check_latest("0.0.0", api_token=token) if token else updates.check_latest("0.0.0")
    )
    if release is None:
        raise RuntimeError("Live release API returned no stable GUI package")
    # GitHub redirects asset downloads to a different TLS host. Check that path
    # too, reading only a prefix rather than downloading/installing a whole app.
    with updates.request(release.url) as response:
        host = urlsplit(response.url)
        if host.scheme != "https" or not response.read(1024):
            raise RuntimeError("Live update download did not return HTTPS data")
    emit(
        dict(
            ok=True,
            product="gui",
            version=__version__,
            frozen=frozen,
            bundled_ca_verified=True,
            release_api_tls_verified=True,
            download_tls_verified=True,
            download_host=host.hostname,
        )
    )
    return 0
