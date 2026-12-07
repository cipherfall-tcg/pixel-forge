# Command-line and Python guide

Download the separate **pixel-forge-cli-…** archive for your OS and CPU.
It includes `pixel-forge` (`pixel-forge.exe` on Windows) and does not require the GUI.
On Mac, keep the `pixel-forge` launcher beside **Pixel Forge CLI.app** and run
`./pixel-forge --help` in Terminal. That background app bundle holds the signed,
notarized CLI runtime; it is not the desktop GUI.
From a source checkout, prefix examples with `uv run`.

```sh
pixel-forge --version
pixel-forge --help
pixel-forge pixelpure --help
```

Each command accepts one or more PNG/JPEG/generated-SVG files or nonrecursive
input folders. Results go beside inputs by default. `-o` accepts a directory or
an exact output filename for a single input. Existing results require
`--overwrite`; input files cannot be replaced. Diagnostics go to stderr; stdout
contains one absolute result path per successful conversion. A batch continues
after individual failures and exits nonzero if any fail.

## Methods

| Command | Default / options | Filename token | Output |
| --- | --- | --- | --- |
| `pixelpure` | Exact RGBA rectangles | `.pixelpure` | SVG |
| `smooth` | `--preset detail`; optional `soft`, `--pre-scale 1` | `.smooth` | SVG |
| `nearest-neighbor` | `--scale 4`, positive integer | `.nnup` | PNG or rectangle SVG |
| `scale` | `--scale 4`, positive fractional factors allowed | `.scale` | SVG |
| `bicubic` | `--scale 4`, fractional factors allowed | `.bicubic` | PNG or rectangle SVG |
| `lanczos` | `--scale 4`, fractional factors allowed | `.lanczos` | PNG or rectangle SVG |
| `scale2x` | Fixed 2× | `.scale2x` | PNG or rectangle SVG |
| `scale4x` | Fixed 4× | `.scale4x` | PNG or rectangle SVG |
| `hq2x` | Fixed 2× | `.hq2x` | PNG or rectangle SVG |
| `hq4x` | Fixed 4× | `.hq4x` | PNG or rectangle SVG |
| `xbrz` | `--scale 4`, integer 2–6 | `.xbrz` | PNG or rectangle SVG |
| `depixelization` | Optional `--optimize` | `.depixelization` | SVG |
| `render` | `--scale 4`, positive integer | `.render-4x` | PNG |
| `compare` | `--scale 4` comparison size | dedicated folder | HTML and variants |

For the five pixel-art scalers, nearest-neighbor, bicubic and Lanczos: raster
input produces lossless PNG; SVG input is sampled at its current dimensions and
rebuilt as vector pixel rectangles. JPEG inputs honor EXIF orientation and retain
decoded compression artifacts. JPEG enlargement writes PNG to avoid recompression.

Aliases: `pixel-perfect` → `pixelpure`, `nnup` / `upscale` → `nearest-neighbor`,
`depixalization` → `depixelization`.

## Chain files

```sh
pixel-forge pixelpure original.png
pixel-forge nearest-neighbor original.pixelpure.svg --scale 4
pixel-forge smooth original.pixelpure.nnup.svg
pixel-forge render original.pixelpure.nnup.smooth.svg --scale 1
```

The final SVG is `original.pixelpure.nnup.smooth.svg`, already four times the
original dimensions. Render at scale 1 to preview that size, not 4 (which would
produce a 16× preview). The original file is unchanged.

```sh
pixel-forge scale original.smooth.svg --scale 1.5
pixel-forge hq4x original.png -o output
pixel-forge depixelization original.png -o output
```

Keep different parameter experiments in separate output folders: tokens record
operations, not parameter values. In Bash, chain only successful conversions:

```sh
pure=$(pixel-forge pixelpure original.png) &&
large=$(pixel-forge nearest-neighbor "$pure" --scale 4) &&
pixel-forge smooth "$large"
```

## Compare automatically

```sh
pixel-forge compare original.png -o comparisons --scale 4
pixel-forge compare originals-folder -o comparisons
```

Open `comparisons/original.png/index.html`. It includes the original plus
seventeen variants, synchronized-size previews, two dropdowns, a grid, and
conversion-file links. Native 2× outputs remain 2× files; only their display
preview is enlarged to the common comparison size. Some methods look identical
on pixel art. No automatic quality winner is imposed.

`comparison.json` records methods, filenames, preview sizes and failures. A
missing dependency yields partial results and nonzero CLI status, not a silently
substituted method. Nonempty comparison folders require `--overwrite`.

## Python API

```python
from pixel_forge.artwork import pixelpure, nearest_neighbor, smooth, hq4x

pure = pixelpure("original.png")
large = nearest_neighbor(pure, scale=4)
finished = smooth(large)
alternative = hq4x(pure)
```

Functions return `pathlib.Path`, take an optional exact output filename as their
second argument, and accept `overwrite=True`. `scale`, `bicubic`, `lanczos` and
`xbrz` use the Python keyword `factor`; nearest_neighbor uses `scale`. Fixed-size
methods need no factor. `depixelization(..., optimize=True)` enables relaxation.
The compatibility module `artwork.py` preserves earlier imports and commands.

## Pixel editing commands

![Editing CLI transcript](screenshots/cli-edit.png)

Editing commands read PNG, JPEG, or SVG inputs and write lossless PNG variants.
They accept files or nonrecursive directories, `-o FILE_OR_DIRECTORY`,
`--overwrite`, and `--max-mp` (default 16, maximum 128). Originals are never
replaced. Colors accept quoted `#RRGGBB` or `#RRGGBBAA` values; quote hex strings
in shells so `#` is not treated as a comment. Run any command with `--help`.

```sh
pixel-forge remove-background examples/robot.png --color '#ffffff' -o output
pixel-forge add-outline examples/robot.png --color '#ffbd2e' --width 2 -o output
pixel-forge remove-outline output/robot.add-outline.png --color '#ffbd2e' --width 2 -o output
pixel-forge color-swap examples/robot.png --color '#152035' --replacement '#cc00ff80' -o output
pixel-forge palette examples/robot.png --count 8 -o palette.json
pixel-forge reduce-palette examples/robot.png --mapping palette.json -o output
pixel-forge set-background examples/robot.png --color '#203040' -o output
pixel-forge trim examples/robot.png -o output
pixel-forge pad examples/robot.png --padding 4 -o output
pixel-forge crop examples/robot.png --bounds 0 0 32 32 -o output
```

The color-swap example is safe even when a source color is absent; no matching
pixels change. Use the GUI eyedropper or palette table to choose the actual color
you want. `palette` emits a reusable JSON mapping, not an image. `--keep '#RRGGBB'`
may be repeated to lock existing palette colors. Source/replacement RGB hex strings
are mapping keys/values; alpha remains unchanged.

| Command | Options and behavior |
| --- | --- |
| `add-outline` | `--color`, `--width 1..32`, `--no-expand`; outside silhouette, excluding holes |
| `remove-outline` | `--color`, `--width`, `--tolerance 0..100`; matching outer boundary only |
| `remove-background` | `--color`, `--tolerance`, `--all-matching`; edge-connected by default |
| `set-background` | `--color`; composite onto an opaque background |
| `color-swap` | `--color`, `--replacement`, `--tolerance`, `--replace-alpha` |
| `reduce-palette` | `--count 1..256`, repeated `--keep`, or `--mapping palette.json` |
| `palette` | Suggest and save a mapping with `--count` and repeated `--keep` |
| `trim` | Crop transparent margins; a completely empty image becomes 1×1 transparent |
| `pad` | `--padding 0..4096`, optional `--color`; defaults to transparent |
| `crop` | `--bounds LEFT TOP RIGHT BOTTOM`; right/bottom are exclusive |

Tolerance is CIE Lab ΔE76, with 0 meaning exact RGB equality. Color swaps and
palette reduction preserve alpha by default and ignore fully transparent colors.
Mapped colors are replaced simultaneously, so A→B and B→C never turns A into C.
Unmapped visible colors snap to the nearest retained mapping color.

Pixelpure SVGs retain their exact native pixel grid. General SVGs require
`--raster-size WIDTH HEIGHT` explicitly before editing; the result is a PNG.
After editing, run `pixelpure` to produce exact scalable pixel shapes:

```sh
pixel-forge add-outline examples/robot.png --color '#ffffff' -o output
pixel-forge pixelpure output/robot.add-outline.png -o output
```

![Original and outline/palette outputs](screenshots/edit-results.png)

For consistent palettes across a collection, create one mapping and pass it to
all inputs. Without a mapping, color reduction analyzes each image separately.
See [Batch tools](batch.md). The importable Python functions live in
`pixel_forge.editing` and follow `function(input_file, output_file=None, **options)`:
`add_outline`, `remove_outline`, `remove_background`, `set_background`,
`reduce_palette`, and `color_swap`. Each returns the output `Path` and can be chained.

On Windows PowerShell, use `.\pixel-forge.exe` from the extracted CLI folder,
or add that folder to PATH. Single quotes in these examples work in PowerShell,
Bash and Zsh; Command Prompt users should use double quotes instead.

For images with more than 65,536 distinct visible colors, palette analysis uses
those with the highest pixel counts. Rarer colors are mapped to the nearest
retained color. An explicit `--keep` color can still lock a rare existing color.
This bounds analysis memory for photographic/JPEG inputs; the GUI reports the cap.

For multiple inputs, per-image editing failures are reported on stderr and other
images continue. A nonzero exit status indicates a partial or failed batch.
Output-name collisions and attempts to overwrite inputs fail during preflight.
