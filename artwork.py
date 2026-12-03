"""Compatibility launcher and Python API; prefer pixel-forge for new scripts."""

from pixel_forge.artwork import *  # noqa: F403
from pixel_forge.artwork import main

if __name__ == "__main__":
    raise SystemExit(main())
