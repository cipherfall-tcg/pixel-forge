# Development, packaging, and releases

## Environment

Use Python 3.12, uv 0.13.12, and Node 22.23.3 (npm included). Python dependency
versions are resolved for all supported platforms in `uv.lock`; Node package
versions and integrity digests are pinned in `package-lock.json`.

```sh
uv sync --frozen --group dev
npm ci --ignore-scripts
uv run pixel-forge-gui
```

The package is `pixel_forge`; the stable file-conversion API lives in
`pixel_forge.artwork`. `artwork.py` is a compatibility launcher. `methods.py` is
the GUI worker registry. `model.py` owns the temporary tree/cache and A/B state.
`gui.py` presents it; `worker.py` executes one JSON request per isolated process.
There is no network server or persistent user-project database.

## Test

```sh
QT_QPA_PLATFORM=offscreen PIXEL_FORGE_RENDERER=qt uv run python -m unittest discover -s tests -v
uv run python scripts/verify_examples.py
uv run pixel-forge --self-test
```

On PowerShell set `$env:QT_QPA_PLATFORM = 'offscreen'` and
`$env:PIXEL_FORGE_RENDERER = 'qt'` before running the test command.
GUI tests exercise actual QProcess workers, method generation, comparisons,
branching, caching, cancellation, selection and export. Core tests cover alpha,
exact geometry, algorithm reference cases, batch errors, and all file formats.
Smoke tests also run the same GUI worker flow from a frozen executable with PATH
cleared, proving the bundle does not locate system Python or Node.

## Build on the target platform

```sh
uv run python scripts/build.py
uv run python scripts/check_bundle.py
```

`build.py` downloads the official platform-specific Node archive and verifies its
SHA-256 against Node's published SHASUMS256.txt. It builds the two native launchers
with PyInstaller, collects runtime libraries and dependency notices, and tests
the packaged GUI/CLI before producing a release archive. `check_bundle.py` extracts
that archive into a separate folder, including spaces in its path, and runs the
frozen worker smoke test again. On macOS, both checks validate the Info.plist
GUI entry point and foreground flags, then launch the app through Launch Services
(`open`), collecting and verifying the launched app’s smoke-test result. Do not cross-compile these binaries.

The build targets are Linux x64 (Ubuntu 24.04), Windows x64 (Windows Server 2022
runner), macOS arm64 and macOS x64 (macOS 15 runners). Other OS versions are not
claimed as verified. Mac release tags require signing and notarization; see
[Mac credential setup](macos-signing.md). Development artifacts and Windows builds
remain unsigned.

## CI

Pull requests, main pushes, and manual runs execute the four hosted native build
jobs. Jobs install frozen dependencies, run tests and documented examples, build,
test extracted archives, and upload native packages plus screenshots as Actions
artifacts. Build jobs use read-only permissions. Only Mac release-tag signing
steps receive the configured Apple credentials; PR builds never import them. Public-fork
changes never run on the Cipherfall self-hosted machines.

The new repository intentionally uses GitHub-hosted runners. It does not inherit
or modify the design repository's self-hosted-only workflow policy. Official
Actions are pinned to full commit SHAs with release comments.

## Publish a release

First configure the six secrets in [Mac signing setup](macos-signing.md). Missing
credentials block a tagged release; unsigned Mac releases are no longer allowed.

1. Set the version in `pyproject.toml` and `pixel_forge/__init__.py`; update the
   lockfile if dependencies changed. The macOS bundle version is derived from metadata. Update CHANGELOG.md and run all checks.
2. Commit and push, then create and push `vVERSION` (for example `v0.1.0`).
3. The four native jobs rebuild and verify that tag. The publishing job waits for
   all of them. Mac packages must also have valid notarization evidence tied to
   their exact archive hashes. It verifies the four expected archive names, creates
   checksums and release metadata, uploads them to a draft release, checks the
   uploaded names, then publishes.
4. A suffix such as `-rc.1` marks a prerelease. The tag must match package metadata.

No partial release is published when a build fails. A rerun may replace assets
on the still-draft release, but the publisher refuses to overwrite a published
release. Use a new version for corrections after publication. The release job
alone has contents-write permission; it uses GitHub's scoped job token.

Each archive contains GUI/CLI launchers, a shared runtime, guides, examples,
LICENSE, dependency notices and build-info.json. Releases also include
SHA256SUMS.txt and release-info.json. GitHub supplies the tag's project-source
archives. See THIRD_PARTY.md for upstream corresponding-source locations.

## Hands-on acceptance checklist

In addition to automated native tests, check each OS package on a desktop:
launch, drop PNG/JPEG/SVG, generate, cancel, A/B swap/tie/undo, switch branches,
zoom/pan, native save dialog, transparency export, and shutdown. Check macOS
Finder launch and Windows Explorer launch in particular. Record which checks
were automated and which were actually performed manually; do not call a runner
smoke test a human desktop acceptance test.
