# GUI guide

Download the **pixel-forge-gui-…** archive for your OS/CPU. On Mac, open
**Pixel Forge.app**; on Windows run **pixel-forge-gui.exe**; on Linux run
**pixel-forge-gui**. The CLI is an independent download and is not required.

![Pixel Forge workspace](screenshots/workspace.png)

The workspace uses Cipherfall’s navy, cyan, magenta, and gold palette. Cyan marks
actions and selections, the B badge uses magenta, and gold identifies shortlisted
versions. Artwork viewing backgrounds remain neutral.

## Menus and workspace layout

- **File:** Open images, export the selected image/PNG/shortlist, batch export,
  close images, and quit. Export commands save files; sessions remain temporary.
- **Edit:** Undo a comparison, copy a processing recipe, and manage the shortlist.
- **View:** Fit to window and actual size (100%). Preview backgrounds are beside
  the comparison heading and never affect exported images.
- **Process:** Generate effects for the current image or checked images, use a
  variant as the next input, retry failed effects, and cancel processing.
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

Exports are the only persistent user data. Closing the app cancels outstanding
work and discards temporary history, branches, comparison choices and caches.
Save images you want before closing. The original file is never modified.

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

After exporting your results, choose **Install and restart…**. This closes your
images and processing history. Installation waits for the app to exit, keeps the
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

Versions released before the updater was added need one manual GUI download to
receive this feature. Artwork exports and the separate CLI installation are not
updated by the GUI updater.

The advanced output limit uses a **1–128 MP slider** with a live value. The
processing bar shows the percentage and count of finished tasks; its moving
highlight continues while a conversion is running. Individual conversions do
not report internal completion percentages, so the displayed percentage advances
when each task finishes. Canceling stops the animation and retains the completed
task count.
