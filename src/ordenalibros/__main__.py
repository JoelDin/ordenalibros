"""Entry point: `ordenalibros [folder]`."""
import multiprocessing
import sys

from ordenalibros import __version__


def _say(text: str) -> None:
    """Windowed Windows builds have no console: sys.stdout is None there."""
    if sys.stdout is not None:
        try:
            print(text, flush=True)
        except (OSError, ValueError):
            pass


def main() -> int:
    multiprocessing.freeze_support()  # the packaged Windows and macOS apps start their workers through here
    args = sys.argv[1:]
    if "--version" in args:
        _say(f"OrdenaLibros {__version__}")
        return 0
    if "--help" in args or "-h" in args:
        _say("usage: ordenalibros [--version] [--self-test] [folder]")
        return 0
    if "--self-test" in args:
        from ordenalibros.selftest import run as self_test

        return self_test(_say)
    from ordenalibros.gui.app import run

    # macOS may add arguments of its own (-psn_...): only a path is of interest
    return run(next((a for a in args if not a.startswith("-")), None))


if __name__ == "__main__":
    sys.exit(main())
