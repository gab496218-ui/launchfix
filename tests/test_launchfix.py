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


def test_apply_dry_run_does_not_write(monkeypatch, tmp_path):
    import launchfix.cli as cli
    monkeypatch.setattr(cli, "FIXES", tmp_path / "fixes")
    cli.FIXES.mkdir()
    (cli.FIXES / "123.yaml").write_text(yaml.safe_dump(GOOD))
    root = steam_tree(tmp_path)
    path = root / "userdata/7656119/config/localconfig.vdf"
    original = path.read_bytes()
    backups_before = set(path.parent.glob("localconfig.vdf.launchfix-*.bak"))
    assert invoke(monkeypatch, "apply", "123", "--steam", root, "--user", "7656119", "--dry-run") == 0
    assert path.read_bytes() == original
    assert set(path.parent.glob("localconfig.vdf.launchfix-*.bak")) == backups_before


def test_replace_then_revert_restores_original_options(monkeypatch, tmp_path):
    import launchfix.cli as cli
    monkeypatch.setattr(cli, "FIXES", tmp_path / "fixes")
    cli.FIXES.mkdir()
    (cli.FIXES / "123.yaml").write_text(yaml.safe_dump(GOOD))
    root = steam_tree(tmp_path)
    path = root / "userdata/7656119/config/localconfig.vdf"
    data = vdf.load(path.open())
    apps = data["UserLocalConfigStore"]["Software"]["Valve"]["Steam"]["apps"]
    apps["123"]["LaunchOptions"] = "ORIGINAL=1 %command%"
    with path.open("w") as stream:
        vdf.dump(data, stream)
    assert invoke(monkeypatch, "apply", "123", "--steam", root, "--user", "7656119", "--replace") == 0
    assert invoke(monkeypatch, "revert", "123", "--steam", root, "--user", "7656119") == 0
    restored = vdf.load(path.open())
    assert restored["UserLocalConfigStore"]["Software"]["Valve"]["Steam"]["apps"]["123"]["LaunchOptions"] == "ORIGINAL=1 %command%"


def test_revert_refuses_changed_options_unless_forced(monkeypatch, tmp_path, capsys):
    import launchfix.cli as cli
    monkeypatch.setattr(cli, "FIXES", tmp_path / "fixes")
    cli.FIXES.mkdir()
    (cli.FIXES / "123.yaml").write_text(yaml.safe_dump(GOOD))
    root = steam_tree(tmp_path)
    path = root / "userdata/7656119/config/localconfig.vdf"
    assert invoke(monkeypatch, "apply", "123", "--steam", root, "--user", "7656119") == 0
    data = vdf.load(path.open())
    data["UserLocalConfigStore"]["Software"]["Valve"]["Steam"]["apps"]["123"]["LaunchOptions"] = "USER_EDIT=1"
    with path.open("w") as stream:
        vdf.dump(data, stream)
    assert invoke(monkeypatch, "revert", "123", "--steam", root, "--user", "7656119") == 1
    assert "pass --force" in capsys.readouterr().out
    assert vdf.load(path.open())["UserLocalConfigStore"]["Software"]["Valve"]["Steam"]["apps"]["123"]["LaunchOptions"] == "USER_EDIT=1"
    assert invoke(monkeypatch, "revert", "123", "--steam", root, "--user", "7656119", "--force") == 0


def test_launch_options_rejects_non_map_intermediate_node():
    from launchfix.steam import launch_options
    data = {"UserLocalConfigStore": "malformed"}
    with pytest.raises(ValueError, match="must be a map"):
        launch_options(data, "123")
    assert data["UserLocalConfigStore"] == "malformed"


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


def test_new_writes_valid_fix_from_steam_manifest_and_refuses_overwrite(monkeypatch, tmp_path):
    from datetime import date
    import launchfix.cli as cli

    monkeypatch.setattr(cli, "FIXES", tmp_path / "fixes")
    root = steam_tree(tmp_path)
    rc = invoke(
        monkeypatch,
        "new",
        "--by",
        "tester",
        "123",
        "--steam",
        root,
        "--options",
        "PROTON_ENABLE_NVAPI=1 %command%",
        "--source",
        "https://www.protondb.com/app/123",
        "--distro",
        "CachyOS",
        "--gpu",
        "nvidia",
    )
    assert rc == 0
    created = cli.FIXES / "123.yaml"
    assert created.exists()
    assert validate_file(created) == []
    data = yaml.safe_load(created.read_text(encoding="utf-8"))
    assert data["appid"] == 123
    assert data["name"] == "Fixture Game"
    assert data["launch_options"] == "PROTON_ENABLE_NVAPI=1 %command%"
    assert data["gpu"] == ["nvidia"]
    assert data["tested"][0]["date"] == date.today().isoformat()
    assert data["tested"][0]["distro"] == "CachyOS"

    # Existing fix file must not be overwritten.
    assert invoke(
        monkeypatch,
        "new",
        "--by",
        "tester",
        "123",
        "--name",
        "Other Name",
        "--options",
        "OTHER=1 %command%",
        "--source",
        "https://www.protondb.com/app/123",
    ) == 1
    assert yaml.safe_load(created.read_text(encoding="utf-8"))["name"] == "Fixture Game"


def test_new_rejects_invalid_fix_and_unknown_uninstalled_name(monkeypatch, tmp_path):
    import launchfix.cli as cli

    monkeypatch.setattr(cli, "FIXES", tmp_path / "fixes")
    root = steam_tree(tmp_path)
    # Appid not in installed fixture and no --name provided.
    assert invoke(
        monkeypatch,
        "new",
        "--by",
        "tester",
        "999999",
        "--steam",
        root,
        "--options",
        "FOO=1 %command%",
        "--source",
        "https://www.protondb.com/app/999999",
    ) == 1
    assert not (cli.FIXES / "999999.yaml").exists()

    # Invalid launch_options (missing %command%) must fail validation and clean up.
    assert invoke(
        monkeypatch,
        "new",
        "--by",
        "tester",
        "999999",
        "--name",
        "Custom Game",
        "--options",
        "FOO=1",
        "--source",
        "https://www.protondb.com/app/999999",
    ) == 1
    assert not (cli.FIXES / "999999.yaml").exists()


def test_update_downloads_valid_fixes_only(tmp_path):
    import io, tarfile
    from launchfix import cli
    good = (cli.FIXES / "1091500.yaml").read_bytes() if (cli.FIXES / "1091500.yaml").exists() else next(cli.FIXES.glob("*.yaml")).read_bytes()
    good_name = next(cli.FIXES.glob("*.yaml")).name
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz") as tar:
        for name, data in ((f"x/launchfix/fixes/{good_name}", good), ("x/launchfix/fixes/999.yaml", b"nope: 1")):
            info = tarfile.TarInfo(name); info.size = len(data); tar.addfile(info, io.BytesIO(data))
    archive = tmp_path / "a.tar.gz"; archive.write_bytes(buf.getvalue())
    dest = tmp_path / "out"
    assert cli.update(archive.as_uri(), dest) == 0
    assert [p.name for p in dest.iterdir()] == [good_name]
