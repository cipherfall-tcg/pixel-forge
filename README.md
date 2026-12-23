# Cipherfall Pixel Forge

A local artwork studio for pixel editing, color cleanup, upscaling, vectorization,
and A/B comparison. Preserve originals, explore processing chains, and save
portable editable projects or print-ready image exports.

![Pixel editor](docs/screenshots/editor.png)

- [Download releases](https://github.com/cipherfall-tcg/pixel-forge/releases)
- **[GUI README and guide](docs/gui.md)** — pixel tools, editing previews, projects, comparison and exports
- **[Batch README and guide](docs/batch.md)** — named recipes, shared edits, consistent palettes and multi-image exports
- **[CLI README and guide](docs/cli.md)** — scriptable editing, conversions and chaining
- [Runnable examples](examples/README.md) · [Algorithms](docs/algorithms.md)
- [Troubleshooting](docs/troubleshooting.md) · [Development/releases](docs/development.md)

## Install the right download

GUI and CLI are separate, self-contained downloads for Windows x64, Linux x64,
Apple Silicon and Intel Mac. Choose `pixel-forge-gui-…` for the app, or
`pixel-forge-cli-…` for terminal commands. Python and Node are bundled.

On Mac, download the GUI **.dmg** for your CPU, open it, and drag **Pixel Forge.app**
onto **Applications**. Eject the disk image, then open Pixel Forge from Applications.
Mac apps and disk images are signed and notarized. The separate CLI ZIP keeps
**Pixel Forge CLI.app** beside its `pixel-forge` launcher. On Windows/Linux, extract
the full archive and keep the runtime files beside their launchers.
Packaged GUI builds support **Help → Check for updates…** for stable releases.

## GUI: edit, compare, and keep your work

1. Open or drop images into Files.
2. Use **Edit → Edit selected image…** for sized brushes, lines/rectangles,
   selection move/copy/paste, flip/rotate, color sampling, alpha, fill, outlines,
   backgrounds, color swaps, and palette cleanup.
3. Preview broad changes, then apply them as a new variant.
4. Generate conversion effects and choose A/B preferences. Use a result as the
   next input to extend the chain.
5. **Save project** preserves the whole workspace. **Export selected image**
   produces a PNG/SVG for printing or sharing.

Add clean lettering through **Editable text layers** in the editor. Applied layers
remain editable in projects and crash recovery. **File → Print-ready export…**
sets card dimensions, DPI, bleed and safe areas, then exports PNGs or PDF proof
sheets with crop marks. See the [GUI guide](docs/gui.md) for the full workflow.

## Batch: consistent results across a collection

Check multiple files, then choose **Process → Edit checked images…**. Preview on
one representative image and reuse the same parameters/mapping across the batch.
For palettes, lock important colors before suggesting merges. Review each result,
mark batch export choices, then use **File → Batch export**.

To reuse a whole processing chain, select its final variant and use **Process →
Recipes → Save selected chain as recipe…**. Apply that named recipe to the current
input or all checked images; each step uses the preceding result and saved settings.

![Batch preview](docs/screenshots/batch-edit.png)

## CLI: chainable file operations

```sh
pixel-forge palette examples/robot.png --count 8 -o palette.json
pixel-forge reduce-palette examples/robot.png --mapping palette.json -o output
pixel-forge add-outline output/robot.reduce-palette.png --color '#ffffff' --width 2 -o output
pixel-forge pixelpure output/robot.reduce-palette.add-outline.png -o output
pixel-forge nearest-neighbor output/robot.reduce-palette.add-outline.pixelpure.svg --scale 4 -o output
```

![CLI editing commands](docs/screenshots/cli-edit.png)

Outputs append operation names and preserve original files. Use PNG when alpha
matters, color-based background removal for flat backgrounds, and Pixelpure SVG
for exact scalable pixel shapes. Smooth tracing changes contours; compare before
choosing it. General SVGs need an explicit rasterization size for pixel editing.
See the guides for all options and [public synthetic examples](examples/README.md).
No Cipherfall card artwork is distributed with this repository.

## Develop from source

Python 3.12+, Node.js 22+, npm, and uv are required only for development:

```sh
uv sync --group dev
npm ci --ignore-scripts
uv run pixel-forge-gui
uv run pixel-forge --help
```

The project code/documentation are GNU AGPL-3.0-or-later. Copyright © 2026
Cipherfall. See [LICENSE](LICENSE), [THIRD_PARTY.md](THIRD_PARTY.md), and
[Mac signing setup](docs/macos-signing.md).

## Shared artwork library

Shared branding, digital icons, dice, card templates, fonts and marketing/print masters are cataloged in the [canonical Content artwork library](https://github.com/cipherfall-tcg/content/tree/222c3b921192f8b10c6a49b2718b670146123ea9/design/assets), with file-level provenance, hashes, previews and review notes. Keep shared originals there and derive product-specific exports from a pinned Content revision. See its follow-up issue register for planned integrations and outstanding font, mapping and print/export specifications.
