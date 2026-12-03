"""Private JSON worker for the desktop application, not a public CLI."""

import sys

from pixel_forge.worker import main

if len(sys.argv) != 1:
    raise SystemExit("This is an internal Pixel Forge worker, not the command-line tool.")
raise SystemExit(main())
