# Algorithm dependencies and attribution

Dependencies are installed separately, not vendored into these scripts. Keep
their license/notice files when distributing the installed packages themselves.

| Dependency | Pinned version | Use | Upstream license |
| --- | --- | --- | --- |
| [Scalerack](https://github.com/Luke100000/scalerack) | 0.3.1 | Scale2x/4x, HQ2x/4x and xBRZ ports, RGBA support | MPL-2.0 |
| [libdepixelize-wasm](https://github.com/emansom/libdepixelize-wasm) | 0.3.5 | Node/WebAssembly bindings for Inkscape libdepixelize | LGPL-2.1-or-later OR GPL-2.0-or-later |
| [VTracer](https://github.com/visioncortex/vtracer) | 1.0.0 | Existing smooth tracing | MIT |

The Python requirements also install Pillow, NumPy and CairoSVG; their own
licenses apply. The npm lockfile pins libdepixelize-wasm and its Comlink peer.

Algorithm references:

- [Andrea Mazzoleni's Scale2x rules and Scale4x composition](https://www.scale2x.it/algorithm).
- [Maxim Stepin's HQx algorithms, C port](https://github.com/grom358/hqx).
  HQx reference tests use values independently obtained with the
  [hqx 1.0 Python port](https://pypi.org/project/hqx/); the test allows one byte
  of difference from Scalerack's floating-point interpolation rounding.
- [Zenju's xBRZ](https://sourceforge.net/projects/xbrz/). This tool uses the
  Scalerack implementation, not the native C++ binary. RGBA interpolation may
  differ from other ports; the backend version is pinned for reproducibility.
- [Kopf and Lischinski, Depixelizing Pixel Art, SIGGRAPH 2011](https://johanneskopf.de/publications/pixelart/),
  implemented by [Inkscape libdepixelize](https://gitlab.com/inkscape/devel/libdepixelize).

The depixelization bridge requests `splines`, with curvesMultiplier 1,
islandsWeight 5, sparsePixelsMultiplier 1, sparsePixelsRadius 4, and optimize
false by default. It runs locally in a Node subprocess with a 180-second timeout.
It does not download code or models during conversion.

## Desktop distribution

Pixel Forge's own code and documentation: Copyright (C) 2026 Cipherfall,
GNU AGPL-3.0-or-later. See LICENSE. Bundled components retain their own licenses:

- PySide6 / Shiboken and Qt: LGPLv3 / GPLv3 / upstream component licenses.
  Shared Qt libraries are kept as separate replaceable files in the runtime.
- Pillow: HPND and component licenses; NumPy: BSD-3-Clause and bundled component
  licenses; psutil: BSD-3-Clause.
- Certifi: MPL-2.0; unmodified Mozilla CA root bundle for verified updater HTTPS.
  Source: https://github.com/certifi/python-certifi (version in build-info.json/uv.lock).
- Node.js: MIT plus bundled component notices (included in vendor/node/LICENSE).
- PyInstaller: GPL with its distribution exception for generated bootloaders.
- Comlink: Apache-2.0; its notice is included with the npm module.

Each built archive includes exact versions in build-info.json and the installed
Python distributions' license/notice files under dependency-licenses. npm module
files and their metadata are retained under the shared runtime's node_modules.
Node's license file remains beside the Node executable.

### Corresponding source locations

The release tag is the source for the application and build/bridge scripts;
GitHub's Source code archives are attached to each release. The unmodified
upstream components can be obtained from these locations at the exact versions
listed in build-info.json, uv.lock and package-lock.json:

- [Qt for Python source](https://code.qt.io/cgit/pyside/pyside-setup.git/): the
  `vVERSION` tag matching PySide6/Shiboken.
- [Qt Base source](https://code.qt.io/cgit/qt/qtbase.git/),
  [Qt SVG source](https://code.qt.io/cgit/qt/qtsvg.git/), and
  [Qt Image Formats source](https://code.qt.io/cgit/qt/qtimageformats.git/):
  the Qt `vVERSION` tag matching the bundled Qt libraries. Qt's license notices
  describe additional system/component libraries; their notices are retained.
- [libdepixelize-wasm source](https://github.com/emansom/libdepixelize-wasm),
  including its build scripts and Inkscape libdepixelize submodule, at the
  version/revision corresponding to npm 0.3.5. Use recursive submodule checkout.
- [Scalerack source](https://pypi.org/project/scalerack/0.3.1/#files),
  [VTracer source](https://github.com/visioncortex/vtracer),
  [Pillow source](https://github.com/python-pillow/Pillow),
  [NumPy source](https://github.com/numpy/numpy), and
  [psutil source](https://github.com/giampaolo/psutil): matching locked versions.
- [Node.js source](https://nodejs.org/dist/v22.23.3/node-v22.23.3.tar.gz), including
  component notices and build instructions for the bundled Node 22.23.3 runtime.

No source modifications are made to these dependencies. The GUI uses their
published libraries; the standalone depixelization bridge is included in this
repository and runs the published WASM module as a separate Node process.
