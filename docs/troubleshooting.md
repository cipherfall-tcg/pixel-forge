# Installation and troubleshooting

## Release packages

Choose the **GUI** or **CLI** download matching both OS and CPU from GitHub Releases.
Verify its SHA-256 against SHA256SUMS.txt if needed. Mac GUI downloads use a DMG;
all other downloads are archives. Extract archives completely; do not move a single
executable out of its runtime folder.

- **Linux x64:** run `./pixel-forge-gui`, or `./pixel-forge --help` for the CLI.
  A desktop display and the platform's normal graphics libraries are required.
  Ubuntu 24.04 is the tested baseline.
- **Windows x64:** run `pixel-forge-gui.exe`; use `pixel-forge.exe` in a terminal.
- **macOS GUI:** choose arm64 for Apple Silicon (M-series), or x64 for Intel.
  Open the **.dmg**, drag **Pixel Forge.app** onto **Applications**, eject the image,
  and open the app from Applications. If replacing an older copy, quit it first and
  confirm Finder's replacement prompt. Keep saved projects outside the app bundle.
  The signed, notarized GUI ZIP remains available for older in-app updaters.
- **macOS CLI:** extract the separate CLI ZIP and keep its `pixel-forge` shell
  launcher beside **Pixel Forge CLI.app**.

Current Mac apps and GUI disk images are Developer ID signed and Apple-notarized;
`release-info.json` contains their notarization records. A normal first-open
confirmation may still appear. Versions through v0.1.3 were unsigned.

Windows packages remain unsigned, so SmartScreen may flag an unfamiliar app.
For legacy unsigned Mac packages, consult your OS's normal app-approval process;
do not globally disable security protections. Managed computers may require an
administrator's approval.

GUI and CLI downloads are independently usable. The GUI includes an internal
processing worker, not a public command-line tool. Python and Node are bundled. Source installations instead require the documented
Python/Node setup and `npm ci --ignore-scripts`.

## Mac app exits immediately when opened from Finder

v0.1.3 and earlier selected the console executable as the app bundle’s Finder
entry point. Opening the nested GUI executable directly works around that
packaging issue: in Finder, right-click **Pixel Forge.app → Show Package Contents**,
open **Contents → MacOS**, and launch **pixel-forge-gui**.

Current releases explicitly select the GUI entry point and check it using
Launch Services in both the built app and the extracted release ZIP. This is
separate from Gatekeeper approval/signing; approving an older app does not fix
its entry point. Do not edit a signed app’s Info.plist, as that invalidates its signature.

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

## Update check fails with CERTIFICATE_VERIFY_FAILED

Mac releases through v0.2.2 could rely on certificate paths from the build machine,
causing update checks or downloads to fail on another Mac. v0.2.7 bundles the CA
roots and loads them explicitly while retaining certificate and hostname checks.

An affected app cannot download its own fix. Download the latest GUI DMG through
**View GitHub releases** or your browser, quit Pixel Forge, drag the new app into
Applications and replace the existing copy. Reopen it and use **Help → Check for
updates**. Saved projects outside the app bundle are preserved.

If the corrected version still fails, check your Mac's date/time and whether a
managed network requires a private CA. Include the app version and certificate
error in a report; do not disable HTTPS verification.

## An app update did not install

Download and verification errors leave the current installation untouched. Check
your network connection and free disk space, then retry from Help → Check for
updates. Keep the packaged app in a writable, dedicated installation directory;
Mac users should move the app out of Downloads translocation or a disk image and
into Applications. Close any other Pixel Forge instances before installing.

Installation keeps a uniquely named `.previous-…` backup beside the app. If the
app cannot reopen, rename the new installation out of the way and restore that
backup to the original name. The `.pixel-forge-update-…/install.log` file beside
the installation records installer errors. Once the new version works, old
backups and update staging folders can be deleted. Downloads can also be
installed manually from the GitHub release page.

## Editing and projects

Use **Keep draft and close** to retain uncommitted edits, then **Save project** to
write them to disk. Exporting a PNG/SVG does not save editable history. Finish or
cancel active processing before saving a project. New/Open project and app updates
resolve unsaved changes before continuing. If saving fails, the existing project
file is retained. Unsupported project schemas, unsafe archive paths, oversized
assets, missing references and corrupt images are rejected before replacing the
current workspace.

If a background removal erases too much, undo, lower the tolerance and leave
all-matching mode off. Remove a flat background before outlining an opaque image.
Outline removal cannot recover pixels hidden beneath an imported outline: preview
its boundary/color match carefully. Palette reduction preserves alpha and ignores
fully transparent pixels. General SVGs require an explicit rasterization size;
Pixelpure SVGs expose their native source grid.

The editor's undo memory budget is 256 MiB of changed pixels. Very large edits can
discard oldest undo records; an indicator appears. Save projects and keep source
variants before making broad changes. Projects embed at most 3 GiB of assets.
