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

From the repository root (packaged CLI users replace `uv run pixel-forge` with
their `pixel-forge` launcher):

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

## Editing and project walkthrough

1. Open `editing-demo.pixelforge` from File → Open project. It embeds the robot
   and a palette-reduction draft; the original files do not need to be beside it.
2. Open Edit selected image, then undo/redo the draft's palette change.
3. Use the eyedropper to sample an existing color. Change alpha and paint a few
   pixels. Try a rectangular selection and Fill.
4. Preview a gold outline, Apply preview, then Apply as new variant.
5. Compare it, use it as the next conversion input, and save the project.

```sh
uv run pixel-forge reduce-palette examples/robot.png --mapping examples/palette.json -o output
uv run pixel-forge add-outline output/robot.reduce-palette.png --color '#ffbd2e' --width 2 -o output
uv run pixel-forge pixelpure output/robot.reduce-palette.add-outline.png -o output
uv run pixel-forge remove-background examples/scene.jpg --color '#1b3850' --tolerance 10 -o output
```

For batches, use the same mapping file for multiple input files or a directory.
PNG outputs retain transparency; general SVGs need explicit `--raster-size` for
pixel editing. See the GUI, CLI and Batch guides in `docs/` for practical examples.
