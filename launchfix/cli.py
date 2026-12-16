import argparse
import json
import shutil
import tarfile
import tempfile
import urllib.request
from datetime import date, datetime
from pathlib import Path

import vdf
import yaml

from .steam import installed_games, launch_options, localconfig, steam_dir
from .validate import fix_files, validate_file

FIXES = Path(__file__).resolve().parent / "fixes"
USER_FIXES = Path.home() / ".local/share/launchfix/fixes"  # downloaded by `launchfix update`, wins over the bundled copy
TARBALL = "https://github.com/gab496218-ui/launchfix/archive/refs/heads/main.tar.gz"


def fixes():
    paths = {p.stem: p for folder in (FIXES, USER_FIXES) for p in folder.glob("*.yaml")}
    return {stem: (path, yaml.safe_load(path.read_text(encoding="utf-8"))) for stem, path in paths.items()}


def update(url: str = TARBALL, dest: Path | None = None) -> int:
    dest = dest or USER_FIXES
    dest.mkdir(parents=True, exist_ok=True)
    count = 0
    with urllib.request.urlopen(url, timeout=30) as resp, tarfile.open(fileobj=resp, mode="r|gz") as tar:
        for member in tar:
            name = Path(member.name)
            if not member.isfile() or name.parent.name != "fixes" or name.suffix != ".yaml" or name.stem.startswith("_"):
                continue
            with tempfile.TemporaryDirectory() as stage:  # the validator wants the real <appid>.yaml name
                tmp = Path(stage) / name.name
                tmp.write_bytes(tar.extractfile(member).read())
                if validate_file(tmp):
                    continue  # skip a fix that fails validation instead of trusting it
                shutil.copyfile(tmp, dest / name.name)
            count += 1
    print(f"updated {count} fixes in {dest}")
    return 0


def choose_user(root: Path, user: str | None) -> str:
    userdata = root / "userdata"
    users = sorted(path.parent.parent.name for path in userdata.glob("*/config/localconfig.vdf") if path.parent.parent.name != "0")
    if user:
        if user not in users:
            raise ValueError(f"Steam user {user} not found; available: {', '.join(users)}")
        return user
    if len(users) != 1:
        raise ValueError(f"specify --user; available users: {', '.join(users)}")
    return users[0]


def steam_running() -> bool:
    return any(comm.read_text(errors="ignore").strip() == "steam" for comm in Path("/proc").glob("*/comm"))


def load(path: Path) -> dict:
    with path.open(encoding="utf-8") as stream:
        return vdf.load(stream)


def run(args) -> int:
    if args.command == "update":
        return update()
    db = fixes()
    if args.command == "validate":
        paths = [Path(p) for p in args.paths] or [FIXES]
        failed = False
        for path in fix_files(paths):
            for error in validate_file(path):
                print(f"{path}: {error}")
                failed = True
        return int(failed)
    if args.command == "list":
        for appid, (_, item) in sorted(db.items(), key=lambda pair: int(pair[0])):
            print(f"{appid}\t{item['name']}")
        return 0
    if args.command == "show":
        if args.appid not in db:
            raise ValueError(f"no fix for appid {args.appid}")
        print(yaml.safe_dump(db[args.appid][1], sort_keys=False), end="")
        return 0
    if args.command == "scan":
        root = steam_dir(args.steam)
        user = choose_user(root, args.user)
        config = load(localconfig(root, user)) if localconfig(root, user).exists() else {}
        for appid, (name, _) in sorted(installed_games(root).items()):
            if appid in db:
                current = launch_options(config, appid)[1]
                suggested = db[appid][1]["launch_options"]
                print(f"{appid}\t{name}\tcurrent: {current or '(empty)'}\tsuggested: {suggested}")
        return 0
    if args.command == "apply":
        if args.appid not in db:
            raise ValueError(f"no fix for appid {args.appid}")
        if not args.force and steam_running():
            raise ValueError("Steam is running; close it or pass --force")
        root = steam_dir(args.steam)
        user = choose_user(root, args.user)
        path = localconfig(root, user)
        data = load(path) if path.exists() else {}
        node, current = launch_options(data, args.appid)
        suggested = db[args.appid][1]["launch_options"]
        if current and not args.replace:
            print(f"Current: {current}\nSuggested: {suggested}")
            raise ValueError("existing launch options; pass --replace")
        if args.dry_run:
            print(f"Would set LaunchOptions: {suggested}")
            return 0
        path.parent.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S-%f")
        backup = path.with_name(path.name + f".launchfix-{args.appid}-{stamp}.bak")
        backup.write_bytes(path.read_bytes() if path.exists() else b"")
        key = next((key for key in node if key.casefold() == "launchoptions"), "LaunchOptions")
        node[key] = suggested
        with path.open("w", encoding="utf-8") as stream:
            vdf.dump(data, stream, pretty=True)
        print(f"LaunchOptions for {args.appid} set to: {suggested}\nBackup: {backup.name}")
        return 0
    if args.command == "revert":
        # Only this game's LaunchOptions go back; restoring the whole file would undo everything Steam saved since.
        if not args.force and steam_running():
            raise ValueError("Steam is running; close it or pass --force")
        root = steam_dir(args.steam)
        path = localconfig(root, choose_user(root, args.user))
        backups = sorted(path.parent.glob(f"localconfig.vdf.launchfix-{args.appid}-*.bak"))
        if not backups:
            raise ValueError("no launchfix backup found")
        previous = launch_options(load(backups[-1]) if backups[-1].stat().st_size else {}, args.appid)[1]
        data = load(path)
        node, current = launch_options(data, args.appid)
        applied = db.get(args.appid, (None, {}))[1].get("launch_options")
        if not args.force and (applied is None or current != applied):
            raise ValueError(
                f"current launch options changed since apply (current: {current or '(empty)'}); "
                "pass --force to restore the backup anyway"
            )
        key = next((key for key in node if key.casefold() == "launchoptions"), "LaunchOptions")
        node[key] = previous
        with path.open("w", encoding="utf-8") as stream:
            vdf.dump(data, stream, pretty=True)
        print(f"LaunchOptions for {args.appid} restored to: {previous or '(empty)'}")
        return 0
    if args.command == "new":
        try:
            appid_int = int(args.appid)
        except ValueError as exc:
            raise ValueError(f"appid must be a positive integer: {args.appid}") from exc
        if appid_int <= 0:
            raise ValueError(f"appid must be a positive integer: {args.appid}")
        appid_str = str(appid_int)
        out = FIXES / f"{appid_str}.yaml"
        if out.exists():
            raise ValueError(f"fix file already exists: {out}")
        name = args.name
        if not name:
            games = installed_games(steam_dir(args.steam))
            if appid_str not in games or not games[appid_str][0]:
                raise ValueError(f"game name not found for appid {appid_str}; pass --name")
            name = games[appid_str][0]
        record: dict[str, object] = {
            "appid": appid_int,
            "name": name,
            "launch_options": args.options,
        }
        if args.proton:
            record["proton"] = args.proton
        if args.gpu:
            record["gpu"] = list(dict.fromkeys(args.gpu))
        record["notes"] = args.notes
        record["source"] = args.source
        record["tested"] = [{"date": date.today().isoformat(), "distro": args.distro, "by": args.by}]
        FIXES.mkdir(parents=True, exist_ok=True)
        out.write_text(yaml.safe_dump(record, sort_keys=False), encoding="utf-8")
        errors = validate_file(out)
        if errors:
            out.unlink(missing_ok=True)
            raise ValueError("; ".join(errors))
        print(f"Created {out}")
        return 0
    return 1


def main() -> None:
    parser = argparse.ArgumentParser(prog="launchfix")
    sub = parser.add_subparsers(dest="command", required=True)
    validate = sub.add_parser("validate")
    validate.add_argument("paths", nargs="*")
    sub.add_parser("list")
    sub.add_parser("update", help="download the latest fixes from GitHub")
    show = sub.add_parser("show")
    show.add_argument("appid")
    scan = sub.add_parser("scan")
    scan.add_argument("--steam")
    scan.add_argument("--user")
    apply = sub.add_parser("apply")
    apply.add_argument("appid")
    apply.add_argument("--steam")
    apply.add_argument("--user")
    apply.add_argument("--dry-run", action="store_true")
    apply.add_argument("--replace", action="store_true")
    apply.add_argument("--force", action="store_true")
    revert = sub.add_parser("revert")
    revert.add_argument("appid")
    revert.add_argument("--steam")
    revert.add_argument("--user")
    revert.add_argument("--force", action="store_true")
    new = sub.add_parser("new")
    new.add_argument("appid")
    new.add_argument("--options", required=True)
    new.add_argument("--source", required=True)
    new.add_argument("--name")
    new.add_argument("--steam")
    new.add_argument("--notes", default="Verified launch options fix.")
    new.add_argument("--proton")
    new.add_argument("--gpu", nargs="+", choices=["nvidia", "amd", "intel", "any"])
    new.add_argument("--distro", default="Linux")
    new.add_argument("--by", required=True, help="your name or GitHub username")
    args = parser.parse_args()
    try:
        raise SystemExit(run(args))
    except (ValueError, OSError, json.JSONDecodeError, yaml.YAMLError) as exc:
        print(f"launchfix: {exc}")
        raise SystemExit(1)


if __name__ == "__main__":
    main()
