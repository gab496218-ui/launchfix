# Contributing

Every contribution is welcome, and the easiest one is a single fix file.

## Adding or updating a fix
- Fastest way: `launchfix new <appid> --options "..." --source <link> --by <your name>` writes and validates the file for you (the game name comes from your Steam library, or pass `--name`).
- Or by hand, one file per game: `launchfix/fixes/<appid>.yaml`. The format is in `launchfix/fixes/_example.yaml.txt`.
- Only add launch options you ran yourself. Put your distro and the date under `tested:`.
- `source:` links to where the fix came from (ProtonDB report, forum post, wiki).
- If a fix already exists and worked for you too, add yourself under `tested:`. That counts as a contribution.
- Check locally (optional): `pip install -e .[test] && launchfix validate launchfix/fixes/`

## Code changes
- `pytest` must pass. Keep changes small and say in the PR what you tested.

Be kind in reviews. This project follows the [Contributor Covenant](https://www.contributor-covenant.org/version/2/1/code_of_conduct/).
