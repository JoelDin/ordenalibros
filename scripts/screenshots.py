"""Take the pictures of the README: python scripts/screenshots.py [--out docs/img] [--language en] [--theme light dark]

It works on a demo library in a temporary folder, with its own settings, and never opens a window.
"""
from __future__ import annotations

import argparse
import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def main() -> int:
    parser = argparse.ArgumentParser(description="Take the pictures of the README.")
    parser.add_argument("--out", type=Path, default=ROOT / "docs" / "img")
    parser.add_argument("--language", default="en")
    parser.add_argument("--theme", nargs="+", default=["light", "dark"], choices=["light", "dark"])
    options = parser.parse_args()

    with tempfile.TemporaryDirectory(prefix="ordenalibros-", ignore_cleanup_errors=True) as work:
        # Before importing anything from the app: neither the screen nor the settings of the user take part.
        os.environ["QT_QPA_PLATFORM"] = "offscreen"
        for name in ("XDG_CONFIG_HOME", "XDG_DATA_HOME", "XDG_CACHE_HOME", "APPDATA", "LOCALAPPDATA"):
            os.environ[name] = str(Path(work, "home"))
        sys.path.insert(0, str(ROOT / "src"))
        import make_demo

        from ordenalibros.gui.screenshots import render

        library = Path(work, "My books")  # this name is visible in the pictures
        make_demo.build(library)
        options.out.mkdir(parents=True, exist_ok=True)
        for theme in options.theme:
            render(library, options.out, options.language, theme)
    print(*sorted(path.name for path in options.out.glob("*.png")), sep="\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())  # the workers of the scan import this file again
