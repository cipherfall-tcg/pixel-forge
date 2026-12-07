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

## GUI: save and replay processing recipes

1. Build a chain on one image: generate an effect, select its result, choose
   **Use as next input**, and repeat. Repeatable batch editing operations can also
   be part of a chain. The effect checkboxes generate alternatives from one input;
   a recipe follows one selected history branch in order.
2. Select the last result and choose **Process → Recipes → Save selected chain as
   recipe…**. Give it a name. Saving an existing name asks before replacing it.
3. Open the images to process, check them in the Files panel, and set each image's
   current input. Choose **Process → Recipes → Apply recipe to checked images…**.
   To test one image first, use **Apply recipe to current input…**.
4. Select a saved recipe. **Show Details** lists the ordered steps and their saved
   parameters. The current effect checkboxes, scale and trace controls do not alter
   the recipe. General SVG editing needs explicit permission to rasterize at each
   SVG's displayed dimensions; Pixelpure SVG editing uses its exact source grid.
5. Apply the recipe. Every step consumes the preceding step's output for that
   image. Each intermediate result remains in history, and a completed chain's
   final variant becomes its chosen batch export result. Starting a recipe clears
   earlier export choices for those images, so a failed chain cannot export a
   stale choice. Original inputs remain
   unchanged. Use **File → Batch export → Export chosen results for checked files…**.

The current megapixel limit applies independently to every stage and is captured
when the run starts. If a step fails, its remaining steps are skipped for that
image; other images continue. Inspect the per-image status, then select the failed
image and use **Process → Retry failed effects** to retry the failed stage and
its remaining chain. Cancel keeps completed stages and stops pending stages.
Projects and recovery copies preserve completed results; queued recipes do not
restart when a project is opened or recovered.

Recipes persist across app sessions and projects in the local user data folder
under `cipherfall/pixel-forge/recipes.json`. **Process → Recipes → Delete saved
recipe…** removes a named recipe after confirmation. The recipe library is local
to this computer and is separate from `.pixelforge` project files. Freehand pixel
edits cannot be replayed on different images; keep those as image variants.
Palette recipes preserve the recorded mapping when it is available.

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

## GUI: physical card exports

For physical card exports in the GUI, mark each checked image's batch export
result, then use **File → Print-ready export… → Chosen results for checked images**.
Export a folder of DPI-tagged PNGs or one paginated PDF proof sheet. See the
[print guide](gui.md#print-ready-exports-and-proof-sheets) for bleed, safe areas,
paper layouts and actual-size printing.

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
