from pathlib import Path

import jsonschema
import yaml
from datetime import date, datetime

SCHEMA = Path(__file__).resolve().parent / "schema" / "fix.schema.json"


def validate_file(path: Path) -> list[str]:
    errors = []
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
    except (OSError, yaml.YAMLError) as exc:
        return [str(exc)]
    try:
        schema = __import__("json").loads(SCHEMA.read_text(encoding="utf-8"))
        if isinstance(data, dict) and isinstance(data.get("tested"), list):
            for entry in data["tested"]:
                if isinstance(entry, dict) and isinstance(entry.get("date"), (date, datetime)):
                    entry["date"] = entry["date"].isoformat()
        jsonschema.validate(data, schema, format_checker=jsonschema.FormatChecker())
    except jsonschema.ValidationError as exc:
        errors.append(exc.message)
    except (OSError, ValueError) as exc:
        errors.append(str(exc))
    if isinstance(data, dict):
        try:
            filename_appid = int(path.stem)
        except ValueError:
            errors.append("filename must be <appid>.yaml")
        else:
            if data.get("appid") != filename_appid:
                errors.append("appid does not match filename")
        if not isinstance(data.get("launch_options"), str) or "%command%" not in data["launch_options"]:
            errors.append("launch_options must contain %command%")
    return errors


def fix_files(paths: list[Path]) -> list[Path]:
    files = []
    for path in paths:
        if path.is_dir():
            files.extend(sorted(path.glob("*.yaml")))
        elif path.is_file():
            files.append(path)
    return files
