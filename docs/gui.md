# GUI guide

![Pixel Forge workspace](screenshots/workspace.png)

The workspace uses Cipherfall’s navy, cyan, magenta, and gold palette. Cyan marks
actions and selections, the B badge uses magenta, and gold identifies shortlisted
versions. Artwork viewing backgrounds remain neutral.

## Open and generate

Launch **Pixel Forge** (`pixel-forge-gui` from a source installation). Drag one
PNG, JPEG, or generated SVG onto the window, or use **Open image** / Ctrl+O.
Opening another image replaces the current temporary session after confirmation.

The current input is named above the image panes. Choose effects in the right
panel, set the Scale factor (default 4), and press **Generate effects**. Each
checked effect runs independently on that input. Fixed Scale2x/HQ2x methods stay
2× and Scale4x/HQ4x stay 4×. xBRZ accepts integer factors 2–6. Invalid or oversized
choices are skipped with an explanation. Hover an effect to see estimated size.

Effects are grouped into Vector, Scaling, and Pixel Art sections. Use **All** or
**None** to select a starting set. Expand **Advanced settings** for the pixel limit,
trace preset, and depixelization optimization. Only the settings scroll; generation,
comparison, and Save controls remain visible.

A single worker runs at a time. Completed results appear progressively. Use
**Cancel pending work** to stop the current worker and remaining queue; completed
results stay available. Failed conversions show an error and can be retried with
**Retry failed methods**. If a dependency is unavailable, see Troubleshooting.

## Inspect and choose

Click a candidate or history node to inspect it beside the current input. Both
panes share normalized artwork bounds, even when actual pixel dimensions differ.
Scroll to zoom and drag to pan; both views follow the same detail area. **Fit**
returns to the full image. **1:1 pixels** sets the selected/right image to native
pixel scale and synchronizes the other pane. This is a viewing control: it does
not change the file or add a processing step.

Choose black, white, gray, or checkerboard backgrounds to check transparency.
Viewing backgrounds are not burned into exports. **Original** and
**Previous step** provide direct reference comparisons.

## A/B selection

After generation finishes (or you cancel the remaining jobs), press **Start / resume A/B**. The current input starts as favorite and each generated result gets
a turn as challenger. This finds a favorite plus alternatives, not a full ranking.

| Control | Effect |
| --- | --- |
| A / Prefer A | Keep the image displayed in pane A |
| B / Prefer B | Keep the image displayed in pane B |
| T / Tie | Keep the favorite and shortlist both alternatives |
| S / Skip | Leave the challenger undecided and move on |
| Ctrl+Z / Undo | Restore the preceding comparison state |
| Swap A/B | Swap display positions without changing the candidates |
| Hide A/B labels | Hide pane labels during comparison |

Comparison progress is retained within the session: inspect another result, then
use Start / resume A/B to continue that round. All candidates remain in the history tree. Select any candidate to inspect or
shortlist it. **Shortlist ★** marks the selection; **Shortlist only**
filters the candidate grid. A/B choices do not automatically start processing.

## Build another branch

Select a result and press **Use selected as input**. Adjust settings and press
Generate again. This creates a new branch beneath that result. Earlier rounds
remain in the tree, so you can explore alternatives without deleting anything.
Revisiting an identical operation reuses its completed result within the session.
**Copy recipe** copies the readable chain and parameters.

Repeated upscaling multiplies dimensions and can quickly become expensive. The
candidate limit defaults to 16 megapixels; reduce scaling or deliberately raise
the limit if needed. The limit is per output, not a claim about total memory use.

## Save images

The mint **Save image** split button is always visible at the bottom of the right
panel. Its arrow menu contains PNG and shortlist export options.

- **Save image** opens a native dialog and copies the selected file in its actual
  format, retaining SVG vectors or existing PNG/JPEG bytes. Output names keep
  the operation chain. Choose **Export PNG** to change a vector result to raster.
- **Export PNG** asks for a width and preserves aspect ratio and transparency.
  Raster resizing uses Lanczos; SVG output is rendered at that resolution.
- **Export shortlist** copies shortlisted results into a chosen folder. If a
  filename already exists, a result ID is added rather than overwriting it.

Exports are the only persistent user data. Closing the app cancels outstanding
work and discards temporary history, branches, comparison choices and caches.
Save images you want before closing. The original file is never modified.
