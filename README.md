# Cipherfall Pixel Forge

Native desktop pixel-art conversion and visual comparison, with chainable CLI tools.

Pixel Forge runs locally. Add one or several images in the Files panel, generate
effects, compare A/B,
choose a result as the next input, and repeat. Each file keeps its own history and
choices. Process files individually or batch effects across checked files, then
export your chosen outputs or shortlists.

- [Download releases](https://github.com/cipherfall-tcg/pixel-forge/releases)
- [GUI guide](docs/gui.md) · [CLI guide](docs/cli.md)
- [Algorithms](docs/algorithms.md) · [Examples](examples/README.md)
- [Mac signing setup](docs/macos-signing.md)
- [Development and releases](docs/development.md) · [Third-party notices](THIRD_PARTY.md)

## Source setup

Python 3.12+, Node.js 22+, and npm are required for development (not packaged apps).

```sh
uv sync --group dev
npm ci --ignore-scripts
uv run pixel-forge-gui
uv run pixel-forge --help
```

GUI and CLI are separate downloads for each OS/CPU:

- **`pixel-forge-gui-…`**: desktop app, with no public CLI executable.
- **`pixel-forge-cli-…`**: terminal commands, with no desktop GUI launcher.

Each archive includes its own Python/Node runtime and conversion libraries.
Extract the entire archive; keep each product and its runtime files together.
Both Mac products are signed and notarized in release builds.

## CLI quick start

```sh
pixel-forge pixelpure original.png
pixel-forge nearest-neighbor original.pixelpure.svg --scale 4
pixel-forge smooth original.pixelpure.nnup.svg
pixel-forge compare original.png -o comparisons
```

Inputs: PNG, JPEG and generated SVG. Operations preserve originals and append
operation tokens to output filenames. A public synthetic example is provided in
`examples/`; no Cipherfall card artwork is included.

## License

Copyright (C) 2026 Cipherfall. The project's own code and documentation are
licensed under GNU AGPL-3.0-or-later. Dependencies retain their licenses; see
[LICENSE](LICENSE) and [THIRD_PARTY.md](THIRD_PARTY.md).

Packaged GUI builds include **Help → Check for updates…** with daily update
notifications, verified downloads, and user-approved installation/restart. See
[the GUI update guide](docs/gui.md#updating-pixel-forge).
