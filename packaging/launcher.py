"""Entry point of the frozen app. PyInstaller's freeze_support() also serves the worker processes."""
import sys
from multiprocessing import freeze_support

if __name__ == "__main__":
    freeze_support()  # must run before anything else: in a worker process it does not return
    from ordenalibros.__main__ import main

    sys.exit(main())
