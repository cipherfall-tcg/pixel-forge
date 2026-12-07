# Batch tools

Batch processing uses the checkboxes in the Files panel. Clicking a filename changes
which image you inspect; checking it includes it in batch work. Each image retains
its own input, history, shortlist, and chosen export result.

![Batch editing preview](screenshots/batch-edit.png)

## GUI: edit many images

1. Open several PNG/JPEG/SVG files and check the ones to process.
2. Inspect a representative image, then choose **Process → Edit checked images…**.
3. Choose Outline, Background, Color Swap, Palette Reduction, Trim, or Padding.
   Click the representative image to sample an existing RGBA color.
4. Set the parameters and choose **Preview on current image**. Adjust and preview
   again until the result looks right.
5. Choose **Apply to checked images**. Results appear as new variants under each
   image's current input. Originals and previous branches remain available.
6. Review results individually. Use **Use as next input** to extend a chain, or
   **Set as batch export result** to remember a result for export.
7. Use **File → Batch export** to export chosen results or shortlists into separate
   per-image folders. Missing choices and write errors appear in the report.

For conversion batches, use **Generate for checked images**. Editing operations
are deliberately separate from the conversion effects checklist.

### Color consistency

For palette reduction, use **Review palette / load mapping…**. Lock important
colors, suggest merges, and inspect replacements. The preview freezes one mapping
for the entire batch. Colors absent from the representative image are assigned to
the nearest retained color using perceptual distance, preserving alpha. Export the
mapping JSON to reuse it in the CLI or a later batch. A different representative
image can produce different suggestions: review first rather than accepting a
palette blindly.

General SVGs require explicit rasterization permission in the batch dialog; their
individual displayed dimensions are used. Pixelpure SVGs use their exact source
grid. The MP limit applies independently to every result, including outline padding.

## CLI: reproducible folder workflows

The separate CLI download includes its own runtime. Use `pixel-forge.exe` on
Windows, `./pixel-forge` on Linux, or the `pixel-forge` launcher beside **Pixel Forge
CLI.app** on Mac. Examples below assume that command is on PATH.

```sh
pixel-forge palette examples/robot.png --count 8 -o palette.json
pixel-forge reduce-palette examples/robot.png examples/diagonals.png --mapping palette.json -o reduced
pixel-forge add-outline reduced --color '#ffffff' --width 2 -o outlined
pixel-forge pixelpure outlined -o vectors
```

Use `--keep '#RRGGBB'` to lock a color actually present in the reference image. Palette mappings use
`{"#sourceRGB": "#replacementRGB"}` entries. The same mapping is applied to all
inputs. Without `--mapping`, `reduce-palette --count N` makes suggestions separately
for each image; use a mapping when cross-image color consistency matters.

Directories are nonrecursive. Multiple inputs need an output directory. Colliding
names, existing outputs, and attempts to overwrite an input fail before processing.
`--overwrite` permits replacing output files, never originals.

![CLI editing commands](screenshots/cli-edit.png)

## Practical suggestions

- Test one representative image before processing a whole collection.
- Remove a flat background before outlining; an opaque canvas has no separate
  subject silhouette. Preserve enclosed matching details with edge-connected removal.
- Lock brand colors and important skin/highlight colors before reducing a palette.
- Save a `.pixelforge` project before exploring another branch. Finish or cancel
  queued work before saving; interrupted jobs are not resumed on project open.
- Use PNG when transparency matters. Export Pixelpure SVG after editing when exact
  scalable pixel shapes are needed.
- Canceling preserves completed variants. Retry failed work from **Process → Retry
  failed effects**, then inspect the per-image status before exporting.
