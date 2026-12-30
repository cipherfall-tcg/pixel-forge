# Changelog

## Unreleased

- Added live stage details and task/stage elapsed timers for conversions, recipe
  steps, exports, editor previews, and palette analysis. Measured row, rectangle,
  color, and PDF-card counts appear where available; queue percentages retain
  their completed-task meaning.

## 0.3.1

- Fixed Windows headless text/font discovery for editable layers and print exports.

- Added 1–128 px brushes, line/rectangle drawing with live previews, selection
  move/copy/cut/paste/clear, and horizontal/vertical flips and 90-degree rotations.
  Canvas transforms preserve editable lettering, with project/recovery support.
- Added print-ready PNG exports with physical card sizes, DPI metadata, bleed and
  safe-area previews, plus paginated A4/Letter/A3 PDF proof sheets with crop marks.
- Added editable text layers with font/style/color/position controls and undo/redo.
  Applied layers persist in projects and recovery; print exports re-render lettering
  at the destination resolution and keep vector text in PDF proofs.
- Added named processing recipes that preserve effect order and parameters, replay
  whole chains on current or checked inputs, and keep per-stage history and results.
- Added automatic recovery snapshots for projects and open editing drafts, with
  startup recovery after a crash, preserved undo/redo, and per-instance protection.
- Redesigned the Mac installer background with the forge icon, a navy pixel grid,
  cyan/magenta accents, readable icon cards, and numbered installation instructions.

## 0.2.7

- Fixed packaged Mac update checks/downloads failing with CERTIFICATE_VERIFY_FAILED
  by bundling CA roots and explicitly loading them for verified HTTPS requests.
- Added real TLS tests for valid roots, redirects, untrusted issuers and hostname
  mismatches, plus live frozen-app GitHub API/download checks without host CA files.
- Added actionable manual-download guidance for certificate failures.
- Moved Apple Silicon builds to the current macOS 26 runner after repeated
  macOS 15 runner capacity failures, with checks that launcher deployment targets
  remain macOS 15 or earlier and reports of upstream library target metadata.

## 0.2.2

- Added signed, Apple-notarized Mac GUI disk images for Apple Silicon and Intel,
  with a styled Finder window and an Applications shortcut for drag-and-drop installation.
- Kept GUI ZIPs for existing in-app updates and kept CLI downloads separate.
- Added native checks that mount each DMG, copy the app to a temporary Applications
  folder, verify signing/tickets, and launch the installed copy through Finder.
- Updated installation, packaging and release documentation for DMG downloads.
- Kept Finder presentation metadata off the signed app so copying it preserves
  strict code-signature verification. The 0.2.1 candidate was not published.

## 0.2.0

- Added a dedicated RGBA pixel editor with pencil, eraser, eyedropper, fill,
  selections, grid/zoom/pan, alpha controls and bounded patch-based undo/redo.
- Added previews for outlines, flat-color backgrounds, palette reduction and
  color swaps; added crop, trim, and transparent padding.
- Added portable whole-workspace projects, resumable editing drafts, comparison
  history and save/discard/cancel protection, including during app updates.
- Added shared Python/CLI editing functions and previewed multi-image editing
  with reusable, alpha-preserving palette mappings.
- Updated GUI, batch and CLI documentation, public examples, screenshots,
  offline packaged guides, and native editor/project acceptance checks.

- Split native packaging into individually visible fetch, compile, stage, sign,
  smoke-test, notarize, Finder-launch and archive steps for GUI and CLI.
- Added stage timing/status summaries and per-attempt diagnostic artifacts.

## 0.1.5

- Organized File/Edit/View/Process/Compare/Help menus with shared export actions,
  standard open/close/undo shortcuts, and context-aware command availability.
- Moved variant chaining/shortlist actions beside variants and separated effect
  processing, batch-result selection, and immediate image exports.

- Added richer Cipherfall color gradients, cyan/magenta A/B panels, colored effect
  groups, gold export controls, and accented sliders and progress states.

- Replaced the megapixel text input with a bounded 1–128 MP slider and live value.
- Added animated processing activity and a visible percentage of completed tasks.

- Added daily stable-release notifications and manual update checks in the GUI.
- Added cancellable, SHA-256-verified GUI downloads, platform/version checks,
  staged executable probes, and explicit installation/restart with a recovery backup.
- Mac updates additionally verify Developer ID team continuity and Gatekeeper.
- Native package checks now exercise updater staging against each built GUI archive.

## 0.1.4

- Split GUI and CLI release assets into eight independently usable downloads.
- Removed the public CLI from GUI packages; GUI processing now uses a private worker.
- Added separate CLI smoke tests, isolated archive checks, and independent Mac
  signing/notarization records for both products on both architectures.

- Added explicit checkbox checkmarks, balanced 12-point buttons and 11-point body text,
  centered Prefer buttons,
  a dedicated Files drop zone, and clickable effect-chain breadcrumbs.
- Made A/B reviews start automatically, prioritize/generate the next challenger,
  verify the final winner against earlier rivals, and end with a completion pane.
- Fixed votes and swap during thumbnail inspection, pending-result transitions,
  cancellation/resume, and fractional-zoom pixelpure preview seams.
- Added an original pixel-art forge icon with native Mac ICNS and Windows ICO
  packaging, runtime application icons, and Mac bundle icon validation.

- Fixed Finder launching the command-line executable instead of the GUI. Explicitly
  set the GUI bundle entry point and foreground mode, and added Launch Services
  smoke checks for built and extracted Mac apps.

- Added mandatory Developer ID signing, Apple notarization, ticket stapling, and
  Gatekeeper verification for both Mac release architectures.
- Added temporary CI keychain setup/cleanup, credential configuration instructions,
  signed-runtime smoke checks, and archive-bound notarization evidence.
- Blocked publication when Mac credentials, signing, notarization or verification
  are missing or fail. Existing published releases are unchanged.

## 0.1.3

- Added multi-file picker and drag/drop with independent histories, current inputs,
  A/B progress, shortlists, and explicit export choices.
- Added batch effects using each checked file’s current input, with file-owned jobs,
  global queue progress, cancellation, and per-file failure retries.
- Added chosen-output and shortlist bulk exports with collision-safe source folders.
- Updated the GUI guide, examples, screenshot, and native package smoke checks.

## 0.1.2

- Applied Cipherfall’s navy, cyan, magenta, and gold palette to the native GUI.
- Updated the app icon, empty previews, selections, progress bar, and guide screenshot.
- Kept artwork viewing backgrounds neutral for color comparison.

## 0.1.1

- Redesigned the native GUI with a dark studio palette, clear panel headings,
  framed A/B previews, and consistent thumbnail cards.
- Grouped effects by purpose, added All/None controls, and collapsed advanced
  settings to keep routine choices simple.
- Kept generation, comparison, and Save controls visible while settings scroll.
- Combined PNG and shortlist export options in the Save menu and refreshed the
  public GUI guide and screenshot.

## 0.1.0

- Standalone AGPL Pixel Forge desktop GUI and chainable CLI.
- Twelve individual conversion/scaling methods and eighteen-version HTML comparison.
- Nondestructive session branches, favorites, A/B choices, shortlist, cancellation,
  synchronized inspection and native export dialogs.
- Self-contained Linux, Windows and Apple Silicon/Intel Mac packages.
- Native CI tests, extracted-package smoke checks and atomic release publication.
