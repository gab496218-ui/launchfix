import shutil
from pathlib import Path

import pytest
import vdf
import yaml

from launchfix.cli import main
from launchfix.validate import validate_file

ROOT = Path(__file__).parent
FIXTURE = ROOT / "fixtures/steam"
GOOD = {
    "appid": 123,
    "name": "Fixture Game",
    "launch_options": "SOME_FLAG=1 %command%",
    "notes": "A useful fix.",
    "source": "https://example.com/game",
    "tested": [{"date": "2026-12-14", "distro": "Linux", "by": "tester"}],
}


def write_fix(tmp_path, value=GOOD, name="123.yaml"):
    path = tmp_path / name
    path.write_text(yaml.safe_dump(value), encoding="utf-8")
    return path


def test_validate_good(tmp_path):
    assert validate_file(write_fix(tmp_path)) == []


@pytest.mark.parametrize("change", [
    lambda d: d.pop("name"),
    lambda d: d.update(notes=""),
    lambda d: d.update(notes="x" * 301),
    lambda d: d.update(launch_options="no token"),
    lambda d: d.update(gpu=["steamdeck"]),
    lambda d: d.update(source="not a url"),
    lambda d: d.update(tested=[]),
    lambda d: d.update(appid=124),
])
def test_validate_bad_cases(tmp_path, change):
    value = dict(GOOD)
    value["tested"] = [dict(GOOD["tested"][0])]
    change(value)
    assert validate_file(write_fix(tmp_path, value))


def steam_tree(tmp_path):
    root = tmp_path / "Steam"
    shutil.copytree(FIXTURE, root)
    return root


@pytest.fixture(autouse=True)
def steam_closed(monkeypatch):
    monkeypatch.setattr("launchfix.cli.steam_running", lambda: False)


def invoke(monkeypatch, *args):
    monkeypatch.setattr("sys.argv", ["launchfix", *map(str, args)])
    with pytest.raises(SystemExit) as exc:
        main()
    return exc.value.code


def test_scan_fixture(monkeypatch, capsys, tmp_path):
    import launchfix.cli as cli
    monkeypatch.setattr(cli, "FIXES", tmp_path / "fixes")
    cli.FIXES.mkdir()
    (cli.FIXES / "123.yaml").write_text(yaml.safe_dump(GOOD))
    assert invoke(monkeypatch, "scan", "--steam", steam_tree(tmp_path)) == 0
    assert "Fixture Game" in capsys.readouterr().out


def test_apply_writes_key_and_backup(monkeypatch, tmp_path):
    import launchfix.cli as cli
    monkeypatch.setattr(cli, "FIXES", tmp_path / "fixes")
    cli.FIXES.mkdir()
    (cli.FIXES / "123.yaml").write_text(yaml.safe_dump(GOOD))
    root = steam_tree(tmp_path)
    old = root / "userdata/7656119/config/localconfig.vdf"
    assert invoke(monkeypatch, "apply", "123", "--steam", root, "--user", "7656119") == 0
    data = vdf.load(old.open())
    assert data["UserLocalConfigStore"]["Software"]["Valve"]["Steam"]["apps"]["123"]["LaunchOptions"] == GOOD["launch_options"]
    assert list(old.parent.glob("localconfig.vdf.launchfix-*.bak"))


def test_apply_requires_replace(monkeypatch, tmp_path):
    import launchfix.cli as cli
    monkeypatch.setattr(cli, "FIXES", tmp_path / "fixes")
    cli.FIXES.mkdir()
    (cli.FIXES / "123.yaml").write_text(yaml.safe_dump(GOOD))
    root = steam_tree(tmp_path)
    path = root / "userdata/7656119/config/localconfig.vdf"
    data = vdf.load(path.open())
    data["UserLocalConfigStore"]["Software"]["Valve"]["Steam"]["apps"]["123"]["LaunchOptions"] = "existing"
    with path.open("w") as stream:
        vdf.dump(data, stream)
    assert invoke(monkeypatch, "apply", "123", "--steam", root, "--user", "7656119") == 1
    assert not list(path.parent.glob("localconfig.vdf.launchfix-*.bak"))


def test_revert_restores_only_that_game(monkeypatch, tmp_path):
    import launchfix.cli as cli
    monkeypatch.setattr(cli, "FIXES", tmp_path / "fixes")
    cli.FIXES.mkdir()
    (cli.FIXES / "123.yaml").write_text(yaml.safe_dump(GOOD))
    root = steam_tree(tmp_path)
    path = root / "userdata/7656119/config/localconfig.vdf"
    assert invoke(monkeypatch, "apply", "123", "--steam", root) == 0
    other = dict(GOOD, appid=999, launch_options="kept %command%")
    (cli.FIXES / "999.yaml").write_text(yaml.safe_dump(other))
    assert invoke(monkeypatch, "apply", "999", "--steam", root) == 0  # newer backup, made for a different game
    assert invoke(monkeypatch, "revert", "123", "--steam", root) == 0
    apps = vdf.load(path.open())["UserLocalConfigStore"]["Software"]["Valve"]["Steam"]["apps"]
    assert apps["123"]["LaunchOptions"] == ""
    assert apps["999"]["LaunchOptions"] == "kept %command%"
