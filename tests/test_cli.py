import pytest
from rich.text import Text
from typer.testing import CliRunner

from scope.cli.app import app
from scope.models import Outcome, Result
from scope.storage.history import History

runner = CliRunner()


def plain(result):
    return Text.from_ansi(result.output).plain


@pytest.mark.parametrize("width", ["40", "100"])
def test_platform_list_at_different_widths(width):
    result = runner.invoke(app, ["platforms", "list"], env={"COLUMNS": width, "FORCE_COLOR": "1", "TERM": "xterm-256color"})
    assert result.exit_code == 0
    assert "Listed 191 of 191 registered" in plain(result)
    assert max(map(len, plain(result).splitlines())) <= int(width)


def test_platform_info():
    result = runner.invoke(app, ["platforms", "info", "github"])
    assert result.exit_code == 0
    assert "Scanning" in plain(result)


def test_unknown_platform_fails():
    assert runner.invoke(app, ["platforms", "info", "nothing"]).exit_code == 2


def test_status_filter_is_case_insensitive():
    result = runner.invoke(app, ["platforms", "list", "--status", "implemented"], env={"COLUMNS": "100"})
    assert result.exit_code == 0
    assert "Listed 9 of 191 registered" in plain(result)


def test_banner_without_command():
    result = runner.invoke(app, [])
    assert result.exit_code == 0
    assert "Developed by prejak" in plain(result)


def test_scan_without_integrations_requests_nothing(tmp_path):
    result = runner.invoke(app, ["scan", "prejak", "--platform", "discord"], env={"XDG_DATA_HOME": str(tmp_path)})
    assert result.exit_code == 0
    assert "Nothing to search" in plain(result)
    assert not list(tmp_path.iterdir())


@pytest.mark.parametrize(
    "arguments", [["a b"], ["prejak", "--platform", "nothing"], ["prejak", "--platform", "github", "--category", "gaming"]]
)
def test_scan_rejects_invalid_arguments(arguments):
    assert runner.invoke(app, ["scan", *arguments]).exit_code == 2


@pytest.mark.parametrize("command", [["ls"], ["i", "github"], ["cfg"]])
def test_short_commands(command):
    assert runner.invoke(app, command).exit_code == 0


def test_history_can_be_listed_opened_and_deleted(tmp_path):
    env = {"XDG_DATA_HOME": str(tmp_path), "COLUMNS": "80"}
    result = Result("github", "GitHub", "prejak", Outcome.FOUND, "https://github.com/prejak")
    with History(tmp_path / "scope") as history:
        identifier = history.save("prejak", [result])
    assert "prejak" in plain(runner.invoke(app, ["h"], env=env))
    assert "github.com/prejak" in plain(runner.invoke(app, ["show", str(identifier)], env=env))
    assert runner.invoke(app, ["rm", str(identifier)], env=env, input="n\n").exit_code == 1
    assert runner.invoke(app, ["rm", str(identifier), "-y"], env=env).exit_code == 0
    assert runner.invoke(app, ["show", str(identifier)], env=env).exit_code == 2


def test_delete_needs_one_target():
    assert runner.invoke(app, ["rm"]).exit_code == 2


def test_export_writes_every_format(tmp_path):
    env = {"XDG_DATA_HOME": str(tmp_path)}
    with History(tmp_path / "scope") as history:
        history.save("prejak", [Result("github", "GitHub", "prejak", Outcome.FOUND)])
    out = tmp_path / "out"
    result = runner.invoke(app, ["export", "-f", "all", "-o", str(out)], env=env)
    assert result.exit_code == 0
    assert sorted(path.suffix for path in out.iterdir()) == [".html", ".json", ".txt"]
    assert runner.invoke(app, ["export", "-f", "pdf"], env=env).exit_code == 2
