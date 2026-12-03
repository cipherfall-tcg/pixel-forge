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
