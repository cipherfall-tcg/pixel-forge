# GUI guide

Download **pixel-forge-gui-…** for your OS/CPU. The CLI is an independent
download and is not required.

### Install on Mac

1. Download the **.dmg**: **macos-arm64** for Apple Silicon (M-series), or
   **macos-x64** for Intel. Find your chip in **Apple menu → About This Mac**.
2. Double-click the DMG and drag **Pixel Forge.app** onto the **Applications** shortcut.
3. Eject the Pixel Forge disk image in Finder.
4. Open **Applications → Pixel Forge**. Confirm the normal first-open prompt if shown.

Install into Applications before saving projects or installing updates. GUI ZIPs
remain available for existing in-app updates; manual Mac installs should use the DMG.
On Windows, extract the archive and run **pixel-forge-gui.exe**; on Linux, extract
and run **pixel-forge-gui**. Keep their runtime folders intact.

![Pixel Forge workspace](screenshots/workspace.png)

The workspace uses Cipherfall’s navy, cyan, magenta, and gold palette. Cyan marks
actions and selections, the B badge uses magenta, and gold identifies shortlisted
versions. Artwork viewing backgrounds remain neutral.

## Menus and workspace layout

- **File:** Create/open/save projects, recover autosaved work, open images, export
  the selected image/PNG/shortlist, batch export, close images, and quit.
  Export commands save images; save a project to keep the editable workspace.
- **Edit:** Undo a comparison, copy a processing recipe, and manage the shortlist.
- **View:** Fit to window and actual size (100%). Preview backgrounds are beside
  the comparison heading and never affect exported images.
- **Process:** Generate effects for the current image or checked images, use a
  variant as the next input, save/apply named recipes, retry failed effects, and
  cancel processing. See the [batch recipe workflow](batch.md#gui-save-and-replay-processing-recipes).
- **Compare:** Prefer A/B, tie, skip, swap, compare with reference images, and hide
  method labels.
- **Help:** Check for updates and view the app version/license.

The main toolbar contains open/export and zoom controls. The left panel contains
files and history. Comparison controls stay under the previews. Select a variant,
then use **Use as next input** or **Add to shortlist** directly below the variants.
The right panel contains effect settings, generation/progress, then a separate
Export section. **Set as batch export result** remembers a result for that file;
**Export selected image…** immediately exports the currently selected variant.

Common shortcuts include Ctrl/Cmd+O (open), Ctrl/Cmd+W (close image), Ctrl/Cmd+Z
(undo comparison), Ctrl+E (export), Ctrl+Shift+E (PNG), Ctrl+0 (fit), Ctrl+1 (actual
size), and Ctrl+Enter (generate). A/B/T/S remain comparison shortcuts.

## Autosave and crash recovery

Pixel Forge writes a separate recovery copy about five seconds after workspace
changes. This includes imported images, completed variants, comparisons, settings,
kept drafts, and committed edits in an editor that is still open, with undo/redo.
Autosave also works before you first save a named project. Recovery copies stay
on your computer in the user data folder under `cipherfall/pixel-forge/recovery`.
Your named `.pixelforge` file changes only when you use **Save project**.

After an unexpected exit, the next launch offers **Recover**, **Discard recovery
copy**, or **Later**. Recover restores the workspace with unsaved changes; save
the project to keep it. Interrupted jobs and unaccepted operation previews are
not resumed. Work completed since the most recent successful snapshot may be lost.
If several interrupted sessions exist, recover the newest first; other copies
remain available through **File → Recover autosaved project…** or on the next launch.
Work in another running Pixel Forge instance is excluded from recovery prompts.

Saving, explicitly discarding/replacing a project, or closing normally removes
that window's recovery copy. Canceling an editor discards that editing session
and preserves any previously kept draft. Autosave failures appear in the workspace
status and are retried after 30 seconds; use **Save project** to save manually.

## Drawing, transforms and pixel selections

Open **Edit → Edit selected image…**. Choose Pencil, Eraser, Line, or Rectangle
and set **Brush / stroke** from 1–128 pixels. Brushes have a square footprint;
lines use the same stroke size. Rectangles use an inward outline, or enable
**Filled rectangle**. Ink and alpha apply directly to the pixels. Drawing is
clipped to the active pixel selection when one exists.

Drag to preview a line or rectangle, then release to commit it as one undo step.
Escape cancels the unfinished gesture. Pencil/eraser drags also form one undo step.

- **Select:** drag a rectangular region. Drag inside it to move its pixels, or use
  **Move selection**. Movement stays inside the canvas. Arrow keys nudge by one
  pixel; Shift+arrow moves ten pixels.
- **Copy / Cut / Paste / Clear pixels:** use the side-panel buttons or the standard
  Ctrl/Cmd+C, X, V and Delete shortcuts while the canvas has focus. Ctrl/Cmd+A
  selects the whole canvas; Escape deselects. Text fields keep their own shortcuts.
- Copy uses the system image clipboard, so images can be pasted between editors
  or from another app. Paste starts at the selection's top-left, or at canvas
  origin when deselected, then switches to Move selection. Oversized pasted content
  is clipped to the canvas; the image size is also checked against the MP limit.
  Transparent pixels composite over the destination.
- **Flip horizontal / vertical** and **Rotate left / right** transform the
  selected pixels. Deselect to transform the entire canvas, including editable
  text layers. Whole-canvas quarter-turns swap width and height. A rotated selection
  must fit inside the existing canvas.

Pixel selections affect the artwork pixels; text layers remain separate. When
the whole canvas is transformed, text keeps its font, content and editable data,
with the corresponding orientation shown in its controls. Undo/redo preserves
both pixels and text orientation. Unfinished drawing/move previews are excluded
from autosave; release the drag to keep them. Apply a variant or keep a draft,
then save the project to preserve completed edits and undo history.

## Editable text layers

Finish the conversion chain on artwork without lettering, then select its final
variant and choose **Edit → Edit selected image…**. Choose **Add text layer**,
type the lettering, and choose an installed font, size in artwork
pixels, RGBA color, bold/italic style, text-box width and alignment. X/Y place the
top-left of the text box. Text wraps inside that width; manual line breaks work.
Use **Raise**/**Lower** to change stacking and **Visible** to hide a layer.
The **Orientation** control also lets you inspect or change rotated/mirrored text.

Text remains separate from artwork pixels. Pixel operations affect the artwork;
crop, trim, padding and expanded outlines move the text boxes with the artwork.
Undo/redo includes layer edits, deletion, ordering and geometry changes. **Show
print guides** overlays the current print-export geometry in the
editor without changing the image. Set the physical layout in print export first.

**Apply as new variant** saves a rendered result and preserves its editable layers.
Reopen that variant in the editor to change the lettering. **Keep draft and close**
keeps unfinished text without changing the applied variant or its exports. Projects
and autosave recovery retain both applied layers and unfinished drafts. Project
schema 3 stores text orientation; older schema 1 and 2 projects still open.

**Export selected as PNG…** re-renders applied lettering at the requested pixel
width. Image files contain flattened artwork; save a `.pixelforge` project to keep
layers editable. Further conversion effects create flattened result variants;
return to the layered variant to edit its text. Fonts use the installed system
fonts: projects store font names, so install the same fonts on another computer
to preserve the intended appearance.

## Print-ready exports and proof sheets

Choose **File → Print-ready export…** or the export button's menu. Set trim width
and height in millimeters, DPI, bleed on each edge and a safe-area inset measured
from the trim line. The preview shows cyan trim and gold safe-area guides. Content
outside trim is bleed. For example, a 63 × 88 mm card with 3 mm bleed exports a
69 × 94 mm image, or 815 × 1110 pixels at 300 DPI.

**Fill bleed area** scales uniformly and crops edges to cover the full bleed area.
**Fit whole image** preserves all artwork with transparent margins. Review the
preview so important content stays within the safe area. Nearest-neighbor artwork
scaling is the default; **Smooth artwork scaling** changes interpolation. Text is
drawn again at export resolution rather than enlarged from a flattened preview.

- **PNG with DPI metadata** writes the full bleed dimensions and resolution
  metadata. Preview guides are omitted from PNG artwork.
- **PDF proof sheet with crop marks** lays out cards at their physical size on
  A4, Letter or A3, with page orientation, margin and spacing controls. Crop marks
  stay outside the artwork. Trim/safe-area overlays on the proof are optional.
  Lettering remains vector text in the PDF. Print at **100% / actual size**.
- **Chosen results for checked images** exports each checked image's chosen batch
  result. Choose a result for every checked image first. Multiple PNGs use an
  output folder and distinct names; PDF output automatically adds pages.

The megapixel limit applies to each rasterized card. Print setup is saved with the
project and included in recovery. Exports preserve original artwork and history
files. Output is RGB PNG or a PDF proof sheet; these are not CMYK/PDF-X press files.

## Add files and generate

Launch **Pixel Forge** (`pixel-forge-gui` from a source installation). Drag one or
several PNG, JPEG, or generated SVG files onto the **Add images / Drop files here**
box in the Files panel, or use **Add images** /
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

**Close image** closes the active file; **Close all** closes all files. Generated histories
require confirmation before removal. Removal is disabled for files with pending
jobs; finish or cancel those jobs first.

The current input is named above the image panes. Choose effects in the right
panel, set the Scale factor (default 4), and press **Generate effects**. Each
checked effect runs independently on that input. Fixed Scale2x/HQ2x methods stay
2× and Scale4x/HQ4x stay 4×. xBRZ accepts integer factors 2–6. Invalid or oversized
choices are skipped with an explanation. Hover an effect to see estimated size.

Effects are grouped into Vector, Scaling, and Pixel Art sections. A checkmark
inside a cyan box means selected; an empty box means unselected. Use **All** or
**None** to select a starting set. Expand **Advanced settings** for the pixel limit,
trace preset, and depixelization optimization. Only the settings scroll; generation,
comparison, and export controls remain visible.

### Batch processing

New files are checked for batch actions by default. **Generate for checked images
(N)** runs the checked effects on each checked file’s **current input**, using the
settings captured when you click the button. It does not automatically choose a
new input or export choice. To extend chains, choose **Use as next input**
within each file, then run another batch. Settings are shared across the window.

Switch files while a batch is running to inspect completed results. A/B choices
remain within one image. The progress bar covers the queued jobs across all files;
each file shows its own status. **Cancel processing** cancels the active worker
and the entire remaining queue, preserving completed results and cached results.
Use **Process → Retry failed effects** to retry a file’s failed effects.

For example, add `examples/robot.png` and `examples/scene.jpg`, check both files,
choose Pixelpure SVG and HQ2x, then generate for checked images. Review each image
individually, select a result, and click **Set as batch export result**. Finally use **File → Batch export**
to export the chosen results for both files.

A single worker runs at a time. Completed results appear progressively. Use
**Cancel processing** to stop the current worker and remaining queue; completed
results stay available. Failed conversions show an error and can be retried with
**Process → Retry failed effects**. If a dependency is unavailable, see Troubleshooting.

Below the task counter, live processing details identify the image/effect (and
recipe step), current stage, elapsed task time, and elapsed time in that stage.
The timers keep running during long backend calls. Pixelpure reports scanned rows
and SVG rectangles; palette suggestions report selected/mapped colors; PDF proof
sheets report rendered cards. Counts describe only that stage. Backends that
provide no measurable intermediate work show their stage and timing instead.
The percentage remains the fraction of finished tasks, with no estimated effect
percentage or time remaining. Completion, failure, or cancellation stops the timer
and retains the task's elapsed time until the next task starts. Editor previews,
batch previews, palette dialogs, and queued exports use the same feedback.

## Inspect and choose

Click a candidate or history node to inspect it beside the current input. Both
panes share normalized artwork bounds, even when actual pixel dimensions differ.
Scroll to zoom and drag to pan; both views follow the same detail area. **Fit**
returns to the full image. **Actual size (100%)** sets the selected/right image to native
pixel scale and synchronizes the other pane. This is a viewing control: it does
not change the file or add a processing step.

Choose black, white, gray, or checkerboard backgrounds to check transparency.
Viewing backgrounds are not burned into exports. Pixelpure SVGs use an exact
pixel preview in Qt, avoiding anti-aliased seams between adjoining rectangles
at fractional zoom; saved SVGs retain their vector geometry and transparency. **Compare → Compare with original** and
**Compare → Compare with previous step** provide direct reference comparisons.

## A/B selection

The original is shown once in A when a file opens. B stays empty until there is
an effect to compare. Press **Generate effects**, or **Prefer A** to begin using
the checked effects. Review starts automatically as candidates arrive; there is
no Start / Resume step.

**Prefer A** and **Prefer B** are centered directly under their respective images.
Each choice keeps the image you actually see on that side, advances immediately
to the next challenger, and returns the winner to A. If the next effect is still
queued, it is prioritized; B shows **Generating next challenger…** until it is
ready. Voting pauses while the challenger is unavailable, preserving the last vote.
A canceled pending comparison resumes when you press a Prefer button.

A new winner is compared with earlier versions that it has not personally beaten.
When it has beaten all remaining candidates, A keeps the winner and B shows
**Complete!**. Tied/skipped candidates are explicitly noted in the completion
message. Changing preferences can revisit earlier candidates; Tie or Skip lets
you set an ambiguous comparison aside. This finds a preferred version rather
than assigning every candidate a numerical rank.

| Control | Effect |
| --- | --- |
| A / Prefer A | Keep the image displayed in pane A and show the next comparison |
| B / Prefer B | Keep the image displayed in pane B and show the next comparison |
| T / Tie | Shortlist both and set this comparison aside |
| S / Skip | Set this challenger aside without choosing it |
| Ctrl+Z / Undo | Restore the preceding vote and comparison |
| Swap A/B | Exchange the visible images; the Prefer buttons still refer to their displayed sides |
| Compare → Hide method labels | Hide method labels during review |

Progress is retained for each file. Selecting a thumbnail lets you inspect that
variant; voting then uses the visible pair and continues through the remaining
effects. All candidates remain in the history tree. The **★** button adds/removes
the selected version from the shortlist; **Shortlist only** filters the grid.

The clickable breadcrumbs above A/B show the selected version’s processing chain,
for example **Original → Pixelpure SVG → Plain vector scale → Depixelization
(current)**. Click an earlier step to view it and use it as input for a new branch.
While a file is processing, a breadcrumb can still preview history; finish or
cancel that file’s jobs before changing its input. Later branches are retained.

![Completed chain and review](screenshots/completed-chain.png)

## Build another branch

Select a result and press **Use as next input**. Adjust settings and press
Generate again. This creates a new branch beneath that result. Earlier rounds
remain in the tree, so you can explore alternatives without deleting anything.
Revisiting an identical operation reuses its completed result within the session.
**Edit → Copy processing recipe** copies the readable chain and parameters.

Repeated upscaling multiplies dimensions and can quickly become expensive. The
candidate limit defaults to 16 megapixels; reduce scaling or deliberately raise
the limit if needed. The limit is per output, not a claim about total memory use.

## Export images

The gold **Export selected image…** button is always visible in the right-hand
Export section. Its arrow menu contains only image, PNG, shortlist, and batch
exports. The same export commands are available under **File**. Processing
retries live under **Process**; recipe copying lives under **Edit**.

- **Export selected image…** opens a native dialog and copies the selected file in its actual
  format, retaining SVG vectors or existing PNG/JPEG bytes. Output names keep
  the operation chain. Choose **Export PNG** to change a vector result to raster.
- **Export PNG** asks for a width and preserves aspect ratio and transparency.
  Raster resizing uses Lanczos; SVG output is rendered at that resolution.
- **Export shortlist** copies shortlisted results into a chosen folder. If a
  filename already exists, a result ID is added rather than overwriting it.

**Set as batch export result** explicitly marks the selected result for that file. It is
independent of **Use as next input**, and inspecting other results does not
change the chosen output. The Files browser marks files with an output choice.

Check the files you want to export and choose **File → Batch export**:

- **Export chosen results for checked files…** saves one explicitly chosen result
  per checked file. Files with no chosen output are listed in the export report.
- **Export shortlists for checked files…** saves every shortlisted result per
  checked file. Files with empty shortlists are listed in the export report.

Each bulk export creates a folder named after the source image. Existing folders
and files receive numeric suffixes, so repeated exports and duplicate source names
never replace earlier exports. Files keep their operation chains and actual formats.
The export report lists the saved count, missing choices, and any write errors.

Save a project to preserve editable workspace history and choices. Export images
for printing/sharing. The original file is never modified.

## Updating Pixel Forge

Packaged GUI builds check GitHub for a newer stable release at most once a day.
An update button appears in the status bar when one is available. Use **Help →
Check for updates…** at any time; the same dialog lets you turn automatic checks
off. Prereleases and CLI packages are excluded.

Choose **Download update** to fetch the GUI for your operating system and CPU.
The download runs in the background and can be canceled. Pixel Forge checks the
SHA-256 digest supplied by GitHub, extracts the package into a staging directory,
checks its product/version/platform, and starts a version probe before offering
installation. Mac updates must also pass strict signature and Gatekeeper checks
and use the same Apple developer team as the installed app.

After exporting your results, choose **Install and restart…**. Save your project before continuing; the update resolves unsaved-change prompts
before it starts. Installation waits for the app to exit, keeps the
old installation beside it as a uniquely named `.previous-…` backup, replaces the
app and reopens it. If replacement or the installed executable probe fails, the
installer restores the previous installation. You can remove old backups after
confirming the new app works. The adjacent `.pixel-forge-update-…` directory
contains `install.log` for troubleshooting and may also be removed afterward.

On Mac, move **Pixel Forge.app** to a writable Applications folder before
updating. On Windows/Linux, keep the complete app in its own extracted
`pixel-forge-gui-v…` folder (or a dedicated `Pixel Forge` folder), including
`_internal` and `build-info.json`. Close other instances before installing.
Read-only or managed installations can use **View GitHub releases** for a manual
update; the updater never requests administrator privileges. Source checkouts
also use the release link rather than replacing project files.

Versions before 0.1.5 need one manual GUI download to receive the updater.
The GUI updater does not replace project files, artwork exports, or the separate CLI.

The advanced output limit uses a **1–128 MP slider** with a live value. The
processing bar shows the percentage and count of finished tasks; its moving
highlight continues while a conversion is running. Individual conversions do
not report internal completion percentages, so the displayed percentage advances
when each task finishes. Canceling stops the animation and retains the completed
task count.

## Pixel editing workspace

Choose **Edit → Edit selected image…** (or the toolbar Edit action). A dedicated
canvas leaves the A/B workspace intact. Zoom to inspect individual pixels, enable
Grid at high zoom, and drag with the middle mouse button to pan. The inspector
shows the pixel coordinate, RGBA channels, and `#RRGGBBAA` value under the pointer.

![Pixel editor](screenshots/editor.png)

- **Pencil** replaces exact pixel RGBA values; each stroke is one undo action.
- **Eraser** writes fully transparent pixels.
- **Eyedropper** samples existing RGB and alpha. Click the ink button for the full
  color picker; the alpha slider changes the next painted pixel's opacity.
- **Fill** replaces a four-connected region of identical RGB (or connected fully
  transparent pixels). Select a rectangle to restrict drawing, fill, and color edits.
- **Select** creates a rectangular selection. Deselect, Select all, Crop to
  selection, and Trim transparency manage the editable area and canvas.
- **Before** shows the original editing source. Undo/Redo work inside the editor;
  comparison undo remains a separate command in the main workspace.

Changes are kept in the editor until **Apply as new variant**. This produces a PNG
by default, or an exact Pixelpure SVG when selected, without modifying the source.
The variant can be compared, exported, or used as another conversion input.
**Keep draft and close** stores the editable draft and undo history in the workspace.
Reopening the same variant resumes it. Cancel asks before discarding changes from
that editing session. The oldest undo records are dropped with an indicator if
changed-region history exceeds 256 MiB.

Pixelpure SVGs edit their source grid without anti-aliasing. For other SVGs, choose
a raster width explicitly; the aspect ratio is preserved. SVG exports from exact
Pixelpure sources retain the original display scale per source pixel. Canvas-size
changes update display dimensions proportionally, preventing stretched outlines.

### Outlines, backgrounds, and color swaps

Select an operation on the right, set its parameters, then **Preview operation**.
Preview does not change pixels. **Apply preview** commits one undoable operation;
**Discard preview / cancel work** returns to the current draft. Operations run in
an isolated worker so slow previews can be canceled.

![Outline preview](screenshots/outline-preview.png)

Add Outline supports 1–32 source pixels and expands the canvas by default. It
outlines the outer silhouette without filling enclosed transparent holes. Remove
Outline removes the picked color only within the chosen outside boundary band;
review it carefully because a flattened image cannot distinguish an intentional
outline from similarly colored edge details.

Remove Background defaults to edge-connected color removal. Set tolerance to 0
for exact matching; higher values match perceptually similar RGB colors (ΔE76).
Use all-matching mode only when enclosed matching colors should also disappear.
Set Background composites the artwork onto an opaque chosen color. Color Swap
preserves each pixel's alpha unless **Replace alpha** is checked. Padding defaults
to transparent. Deselect before changing canvas dimensions.

### Palette reduction

![Palette review](screenshots/palette.png)

Choose Reduce Palette and **Review palette / load mapping…**. The table lists
source swatches, pixel counts, coverage, locked Keep colors, and replacements.
Choose a target count and **Suggest merges**. Similar colors are assigned by
perceptual color distance, with distinct/common colors favored. Locks preserve
selected colors; the target must accommodate them. Double-click a replacement
swatch to use the full color picker, or edit its hex value.

Export mappings as JSON for reproducible CLI and batch work. Apply the mapping
through the operation preview before committing. Fully transparent pixels are
ignored; alpha is preserved and no dithering is introduced.

Try **Help → Open example project** for a portable robot palette-editing example.

## Editable projects

**File → Save project** writes a portable `.pixelforge` workspace, separate from
image exports. It embeds all loaded images, history variants, processing chains,
shortlists, chosen export results, comparison progress, editor drafts and bounded
undo/redo history. It also records shared effect settings. You can move the project
without retaining the original input paths.

Use **File → New project**, **Open project…**, **Save project**, and **Save project
as…**. A project can also be passed to `pixel-forge-gui artwork.pixelforge`.
Finish or cancel pending work before saving. Opening a project does not restart
interrupted jobs. Save/Discard/Cancel prompts protect unsaved project changes on
close, project replacement, and app updates. Project writes replace the destination
atomically; malformed, oversized, or unsupported project archives are rejected.

Projects have a 3 GiB embedded-asset limit. Export PNG/SVG images for printing and
sharing; use projects to continue editing later. They are not interchangeable.

For very large palettes, the table/suggestions use the 65,536 most frequent
visible RGB colors and report that limit; rarer colors snap to the retained
palette when applying. Pixel painting and the eyedropper still support every
8-bit RGBA color. Palette analysis and suggestions run in cancellable workers.
