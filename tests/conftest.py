import pytest

from scope.cli import app


@pytest.fixture(autouse=True)
def isolated_environment(monkeypatch, tmp_path_factory):
    home = tmp_path_factory.mktemp("home")
    for name in ("HOME", "USERPROFILE", "XDG_CONFIG_HOME", "XDG_DATA_HOME"):
        monkeypatch.setenv(name, str(home))
    monkeypatch.setenv("SCOPE_CONFIG", str(home / "config.toml"))
    monkeypatch.setattr(app, "open_batch", lambda settings: None)
