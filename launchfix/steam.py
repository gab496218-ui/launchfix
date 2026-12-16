from pathlib import Path

import vdf


DEFAULT_STEAM_DIRS = [
    Path.home() / ".steam/steam",
    Path.home() / ".local/share/Steam",
    Path.home() / ".var/app/com.valvesoftware.Steam/.local/share/Steam",
]


def steam_dir(value: str | None) -> Path:
    if value:
        return Path(value).expanduser()
    for path in DEFAULT_STEAM_DIRS:
        if path.exists():
            return path
    raise ValueError("Steam directory not found; pass --steam DIR")


def libraries(root: Path) -> list[Path]:
    result = [root]
    file = root / "steamapps/libraryfolders.vdf"
    if file.exists():
        with file.open(encoding="utf-8") as stream:
            folders = vdf.load(stream).get("libraryfolders", {})
        for value in folders.values():
            path = value.get("path") if isinstance(value, dict) else value
            if path:
                library = Path(path).expanduser()
                if library not in result:
                    result.append(library)
    return result


def installed_games(root: Path) -> dict[str, tuple[str, str]]:
    games = {}
    for library in libraries(root):
        for manifest in (library / "steamapps").glob("appmanifest_*.acf"):
            with manifest.open(encoding="utf-8") as stream:
                app = vdf.load(stream).get("AppState", {})
            appid = str(app.get("appid", ""))
            if appid:
                games[appid] = (app.get("name", ""), app.get("UserConfig", {}).get("LaunchOptions", ""))
    return games


def localconfig(root: Path, user: str) -> Path:
    return root / "userdata" / user / "config/localconfig.vdf"


def launch_options(data: dict, appid: str) -> tuple[dict, str]:
    if not isinstance(data, dict):
        raise ValueError("invalid localconfig VDF: root node must be a map")

    def find(mapping, key):
        for existing, value in mapping.items():
            if existing.casefold() == key.casefold():
                return existing, value
        return key, {}

    node = data
    path = []
    for key in ("UserLocalConfigStore", "Software", "Valve", "Steam", "apps", appid):
        if not isinstance(node, dict):
            raise ValueError(f"invalid localconfig VDF: {'/'.join(path)} must be a map")
        actual, value = find(node, key)
        if actual not in node:
            node[actual] = {}
        if not isinstance(node[actual], dict):
            raise ValueError(f"invalid localconfig VDF: {'/'.join(path + [actual])} must be a map")
        node = node[actual]
        path.append(actual)
    if not isinstance(node, dict):
        raise ValueError(f"invalid localconfig VDF: {'/'.join(path)} must be a map")
    actual, value = find(node, "LaunchOptions")
    return node, str(value) if actual in node else ""
