# GUI guide

![Pixel Forge workspace](screenshots/workspace.png)

The workspace uses Cipherfall’s navy, cyan, magenta, and gold palette. Cyan marks
actions and selections, the B badge uses magenta, and gold identifies shortlisted
versions. Artwork viewing backgrounds remain neutral.

## Add files and generate

Launch **Pixel Forge** (`pixel-forge-gui` from a source installation). Drag one or
several PNG, JPEG, or generated SVG files onto the window, or use **Add images** /
Ctrl+O and select several files. Source launches also accept multiple filenames:

```sh
pixel-forge-gui examples/robot.png examples/scene.jpg
```

The **Files** browser shows thumbnails, status, and batch-selection checkboxes.
Click a filename to switch workspaces; checking a file selects it for batch actions.
Each image keeps its own history, current input, shortlist, chosen output, and A/B
progress. Adding more files preserves your work. Duplicate filenames are supported.
Unsupported files are reported together; an unreadable image shows a Failed status
without preventing other imports.

**Remove** removes the active file; **Clear** removes all files. Generated histories
require confirmation before removal. Removal is disabled for files with pending
jobs; finish or cancel those jobs first.

The current input is named above the image panes. Choose effects in the right
panel, set the Scale factor (default 4), and press **Generate effects**. Each
checked effect runs independently on that input. Fixed Scale2x/HQ2x methods stay
2× and Scale4x/HQ4x stay 4×. xBRZ accepts integer factors 2–6. Invalid or oversized
choices are skipped with an explanation. Hover an effect to see estimated size.

Effects are grouped into Vector, Scaling, and Pixel Art sections. Use **All** or
**None** to select a starting set. Expand **Advanced settings** for the pixel limit,
trace preset, and depixelization optimization. Only the settings scroll; generation,
comparison, and Save controls remain visible.

### Batch processing

New files are checked for batch actions by default. **Generate for selected files
(N)** runs the checked effects on each checked file’s **current input**, using the
settings captured when you click the button. It does not automatically choose a
new input or export choice. To extend chains, choose **Use selected as input**
within each file, then run another batch. Settings are shared across the window.

Switch files while a batch is running to inspect completed results. A/B choices
remain within one image. The progress bar covers the queued jobs across all files;
each file shows its own status. **Cancel pending work** cancels the active worker
and the entire remaining queue, preserving completed results and cached results.
Use **Retry failed methods** in a file’s workspace to retry its failed effects.

For example, add `examples/robot.png` and `examples/scene.jpg`, check both files,
choose Pixelpure SVG and HQ2x, then generate for selected files. Review each image
individually, select a result, and click **Choose as output**. Finally use the Save
menu to save the chosen outputs for both files.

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

The cyan **Save image** split button is always visible at the bottom of the right
panel. Its arrow menu contains PNG, shortlist, and multi-file export options.

- **Save image** opens a native dialog and copies the selected file in its actual
  format, retaining SVG vectors or existing PNG/JPEG bytes. Output names keep
  the operation chain. Choose **Export PNG** to change a vector result to raster.
- **Export PNG** asks for a width and preserves aspect ratio and transparency.
  Raster resizing uses Lanczos; SVG output is rendered at that resolution.
- **Export shortlist** copies shortlisted results into a chosen folder. If a
  filename already exists, a result ID is added rather than overwriting it.

**Choose as output** explicitly marks the selected result for that file. It is
independent of **Use selected as input**, and inspecting other results does not
change the chosen output. The Files browser marks files with an output choice.

Check the files you want to export and use the Save menu:

- **Save chosen outputs for selected files** saves one explicitly chosen result
  per checked file. Files with no chosen output are listed in the export report.
- **Export shortlists for selected files** saves every shortlisted result per
  checked file. Files with empty shortlists are listed in the export report.

Each bulk export creates a folder named after the source image. Existing folders
and files receive numeric suffixes, so repeated exports and duplicate source names
never replace earlier exports. Files keep their operation chains and actual formats.
The export report lists the saved count, missing choices, and any write errors.

Exports are the only persistent user data. Closing the app cancels outstanding
work and discards temporary history, branches, comparison choices and caches.
Save images you want before closing. The original file is never modified.
