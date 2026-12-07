import sys

from . import __version__


def main():
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")
    args = sys.argv[1:]
    if args == ["--internal-worker"]:
        from .worker import main as worker_main

        return worker_main()
    if args[:1] == ["--self-test"]:
        from .cli_smoke import main as smoke_main

        return smoke_main()
    if args == ["--version"]:
        print(__version__)
        return 0
    from .editing import OPERATIONS

    if args and args[0] in [o.replace("_", "-") for o in OPERATIONS] + ["palette"]:
        from .editing import main as editing_main

        return editing_main(args)
    if args in (["--help"], ["-h"]):
        from .artwork import parser

        cli = parser()
        cli.epilog = (
            "Editing commands: "
            + ", ".join(o.replace("_", "-") for o in OPERATIONS)
            + ", palette. Use pixel-forge COMMAND --help for options."
        )
        cli.print_help()
        return 0
    from .artwork import main as artwork_main

    return artwork_main(args)


if __name__ == "__main__":
    raise SystemExit(main())
