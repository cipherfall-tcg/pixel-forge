"""Shared PyInstaller entrypoint for GUI and console executables."""

import sys
from pathlib import Path

if "gui" in Path(sys.executable).stem.lower():
    from pixel_forge.gui import main
else:
    from pixel_forge.cli import main
raise SystemExit(main())
