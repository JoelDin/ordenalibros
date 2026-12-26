"""Runs before the frozen app starts, to fix two things that differ on the user's computer."""
import os
import sys


def _certificates() -> None:
    """The bundled OpenSSL looks for certificates where the build machine kept them, so say where they are."""
    if sys.platform == "win32" or os.environ.get("SSL_CERT_FILE"):
        return  # Windows uses the system store by itself
    candidates = (
        "/etc/ssl/certs/ca-certificates.crt",  # Debian, Ubuntu, Arch
        "/etc/pki/tls/certs/ca-bundle.crt",  # Fedora
        "/etc/ssl/ca-bundle.pem",  # openSUSE
        os.path.join(sys._MEIPASS, "certifi", "cacert.pem"),
    )
    found = next((path for path in candidates if os.path.exists(path)), None)
    if found:
        os.environ["SSL_CERT_FILE"] = found


def _library_path() -> None:
    """Programs we open (file manager, browser) must load the system libraries, not the bundled ones."""
    if not sys.platform.startswith("linux"):
        return
    original = os.environ.pop("LD_LIBRARY_PATH_ORIG", None)
    if original:
        os.environ["LD_LIBRARY_PATH"] = original
    else:
        os.environ.pop("LD_LIBRARY_PATH", None)


_certificates()
_library_path()
