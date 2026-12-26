"""Check that a frozen build works: python packaging/smoke_test.py PATH_TO_PROGRAM

Runs `PROGRAM --self-test`, which scans a few books it writes itself, through the worker processes, and creates the main
window without showing it. The exit code decides: a windowed program has no console on Windows, so the "OK" may be lost.
"""
import os
import subprocess
import sys
import tempfile
import time


def main() -> int:
    program = os.path.abspath(sys.argv[1])
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as home:
        env = dict(os.environ, QT_QPA_PLATFORM="offscreen")
        # Nothing from the build machine may help the program: neither its Python nor its settings.
        for name in ("PYTHONPATH", "PYTHONHOME", "LD_LIBRARY_PATH", "SSL_CERT_FILE", "pythonLocation"):
            env.pop(name, None)
        for name in ("XDG_CONFIG_HOME", "XDG_DATA_HOME", "XDG_CACHE_HOME"):
            env[name] = home
        started = time.monotonic()
        result = subprocess.run([program, "--self-test"], env=env, cwd=home, timeout=240,
                                capture_output=True, text=True, encoding="utf-8", errors="replace")
    print(result.stdout, result.stderr, sep="\n")
    print(f"Exit code {result.returncode} after {time.monotonic() - started:.1f} s")
    if result.returncode == 0 and sys.platform != "win32" and "OK" not in result.stdout:
        print("The program ended without printing OK")  # e.g. it ignored the option
        return 1
    return result.returncode


if __name__ == "__main__":
    sys.exit(main())
