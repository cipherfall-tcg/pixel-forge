# Installation and troubleshooting

## Release packages

Download the archive matching both OS and CPU from GitHub Releases. Verify its
SHA-256 against SHA256SUMS.txt if needed. Extract the whole archive; do not move a
single executable out of its runtime folder.

- **Linux x64:** run `./pixel-forge-gui`, or `./pixel-forge --help` for the CLI.
  A desktop display and the platform's normal graphics libraries are required.
  Ubuntu 24.04 is the tested baseline.
- **Windows x64:** run `pixel-forge-gui.exe`; use `pixel-forge.exe` in a terminal.
- **macOS:** open `Pixel Forge.app`. The adjacent `pixel-forge` shell launcher is
  the CLI. Choose arm64 for Apple Silicon or x64 for an Intel Mac.

Initial packages are not publisher-signed or notarized. macOS Gatekeeper or
Windows SmartScreen may ask you to confirm the publisher or refuse an unfamiliar
app. Consult your OS's normal app-approval process; do not globally disable
security protections. Managed computers may require an administrator's approval.

Python and Node are bundled. Source installations instead require the documented
Python/Node setup and `npm ci --ignore-scripts`.

## Missing effects or errors

- An unavailable VTracer/Scalerack dependency or Node module is reported per
  effect. In source installations run `uv sync --frozen --group dev` and `npm ci`.
- xBRZ accepts integer 2–6; nearest-neighbor accepts positive integers. Other
  resamplers allow fractional factors. Fixed 2×/4× functions take no factor.
- An oversized candidate is skipped before processing. Repeated scaling can
  multiply memory and file size; lower the factor or raise the MP limit carefully.
- Depixelization can be slow for noisy, detailed images and times out after 180
  seconds. Disable optimization, try a PNG original, or use another method.
- Cancel stops the worker and its children; completed candidates remain available.
- The original PNG can look sharper than a trace on text or circuitry. This is a
  method tradeoff, not a reason to substitute a different algorithm silently.

## Output appearance

Viewing zoom and backgrounds do not modify files. SVGs retain their actual
vector geometry; PNG export is a raster rendering at the chosen size. A pixelpure
SVG retains square pixels even when enlarged. JPEG compression artifacts cannot
be reversed by pixelpure. For letter-perfect text, add text later in the layout.

## Report an issue

Include app version, OS/CPU, method, scale/settings, and the error text. A small
synthetic reproduction is preferable to confidential artwork. Do not post secrets
or private card images to a public issue. Build metadata and algorithm versions
are included in the archive's build-info.json.
