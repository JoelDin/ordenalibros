"""Run OrdenaLibros from a clone, without installing it: double-click, or `python ordenalibros.pyw`."""
import sys
from multiprocessing import freeze_support
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))

# Worker processes import this file again, so nothing may start outside this block.
if __name__ == "__main__":
    freeze_support()
    from ordenalibros.__main__ import main

    sys.exit(main())
