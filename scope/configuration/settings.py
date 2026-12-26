import os
import tomllib
from dataclasses import dataclass, fields
from pathlib import Path


class ConfigError(Exception):
    pass


LIMITS = {
    "concurrency": (1, 50),
    "timeout": (1, 120),
    "retries": (0, 2),
    "cache_ttl": (0, 86400),
}


IGNORED = {"variation_limit"}


def xdg_path(variable: str, fallback: str) -> Path:
    return Path(os.environ.get(variable) or Path.home() / fallback) / "scope"


def config_path() -> Path:
    override = os.environ.get("SCOPE_CONFIG")
    if override:
        return Path(override).expanduser()
    return xdg_path("XDG_CONFIG_HOME", ".config") / "config.toml"


@dataclass(frozen=True, slots=True)
class Settings:
    concurrency: int = 10
    timeout: int = 10
    retries: int = 2
    cache_ttl: int = 3600
    data_dir: str = ""

    @property
    def data_path(self) -> Path:
        if self.data_dir:
            return Path(self.data_dir).expanduser()
        return xdg_path("XDG_DATA_HOME", ".local/share")


def load_settings(path: Path | None = None) -> Settings:
    path = path or config_path()
    try:
        values = tomllib.loads(path.read_text("utf-8-sig"))
    except FileNotFoundError:
        return Settings()
    except (OSError, UnicodeDecodeError, tomllib.TOMLDecodeError) as error:
        raise ConfigError(f"Cannot read {path}: {error}") from error

    values = {name: value for name, value in values.items() if name not in IGNORED}
    unknown = set(values) - {field.name for field in fields(Settings)}
    if unknown:
        raise ConfigError(f"Unknown settings: {', '.join(sorted(unknown))}")
    for name, value in values.items():
        if name == "data_dir":
            if not isinstance(value, str):
                raise ConfigError("data_dir must be a string")
            continue
        low, high = LIMITS[name]
        if type(value) is not int or not low <= value <= high:
            raise ConfigError(f"{name} must be an integer from {low} to {high}")
    return Settings(**values)
