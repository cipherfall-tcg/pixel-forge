import sys

from . import __version__


def main():
    args = sys.argv[1:]
    if args == ["--internal-worker"]:
        from .worker import main as worker_main

        return worker_main()
    if args == ["--self-test"]:
        from .smoke import main as smoke_main

        return smoke_main()
    if args == ["--version"]:
        print(__version__)
        return 0
    from .artwork import main as artwork_main

    return artwork_main(args)


if __name__ == "__main__":
    raise SystemExit(main())
