import pytest

from scope.configuration.settings import ConfigError, Settings, load_settings


def test_missing_file_uses_defaults(tmp_path):
    assert load_settings(tmp_path / "none.toml") == Settings()


def test_file_overrides_defaults(tmp_path):
    path = tmp_path / "config.toml"
    path.write_text("timeout = 30\n")
    assert load_settings(path).timeout == 30


@pytest.mark.parametrize(
    "content", ["timeout = 0", "retries = true", "unknown = 1", "data_dir = 3", "="]
)
def test_invalid_configuration_is_rejected(tmp_path, content):
    path = tmp_path / "config.toml"
    path.write_text(content)
    with pytest.raises(ConfigError):
        load_settings(path)


def test_byte_order_mark_and_retired_keys_are_accepted(tmp_path):
    path = tmp_path / "config.toml"
    path.write_text("variation_limit = 5\ntimeout = 9\n", "utf-8-sig")
    assert load_settings(path).timeout == 9
