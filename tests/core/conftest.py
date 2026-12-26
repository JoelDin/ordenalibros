import sys
from pathlib import Path

import pytest

sys.path[:0] = [str(Path(__file__).parent), str(Path(__file__).resolve().parents[2] / "src")]


@pytest.fixture(autouse=True)
def isolated(tmp_path_factory, monkeypatch):
    """Neither the user's data nor the network."""
    import socket

    from ordenalibros.i18n import set_language

    home = tmp_path_factory.mktemp("home")
    for name in ("XDG_CONFIG_HOME", "XDG_DATA_HOME", "XDG_CACHE_HOME", "APPDATA", "HOME"):
        monkeypatch.setenv(name, str(home))

    def refuse(self, address):
        if self.family in (socket.AF_INET, socket.AF_INET6):
            raise AssertionError("a test tried to use the network")
        return connect(self, address)

    connect = socket.socket.connect
    monkeypatch.setattr(socket.socket, "connect", refuse)
    set_language("en")
