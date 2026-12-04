# Public examples

These original synthetic fixtures were created for Pixel Forge and are included
under the project's AGPL-3.0-or-later license. They contain no Cipherfall card art
or third-party character designs. Regenerate them with
`uv run python scripts/generate_examples.py`.

| File | What to inspect |
| --- | --- |
| `robot.png` | Character outlines, eyes, transparent background |
| `diagonals.png` | Stair steps, circle contours, transparent hole |
| `lettering.png` | Small text distortion; no algorithm repairs spelling |
| `scene.png` | Multiple colors, repeated windows, outlines |
| `scene.jpg` | JPEG artifacts compared with the PNG source |

## GUI walkthrough

1. Add `robot.png` in the Files drop zone, leave scale at 4, and Generate effects.
2. Inspect HQ4x, xBRZ and depixelization at the same view size.
3. Review starts automatically; prefer a candidate, tie another, then undo the tie.
4. Use Add to shortlist below the variants, then Use as next input.
5. Generate another round with Pixelpure and Smooth checked.
6. Click an earlier breadcrumb and explore a different branch.
7. Use File → Export selected image to keep its SVG/PNG format, or Export selected as PNG at a chosen width.

## CLI walkthrough

From the repository root:

```sh
uv run pixel-forge pixelpure examples/robot.png -o output
uv run pixel-forge nearest-neighbor output/robot.pixelpure.svg --scale 4 -o output
uv run pixel-forge smooth output/robot.pixelpure.nnup.svg -o output
uv run pixel-forge render output/robot.pixelpure.nnup.smooth.svg --scale 1 -o output
uv run pixel-forge compare examples/robot.png -o output/comparisons
```

Open `output/comparisons/robot.png/index.html`. Substitute `diagonals.png` or
`lettering.png` to see why a different method may work better for another image.
`uv run python scripts/verify_examples.py` executes these commands in temporary
folders as part of CI.
