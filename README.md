<p align="center"><picture><source media="(prefers-color-scheme: dark)" srcset="brand/final/lockup-on-dark.svg"><img src="brand/final/lockup-color.svg" width="420" alt="launchfix"></picture></p>

# launchfix

Community-reported Steam launch options for Linux, one small YAML file per game, plus a CLI that applies them for you.

ProtonDB tells you *that* someone got a game running. launchfix stores *the exact line they used*, checks it in CI, and puts it into Steam with a backup.

![launchfix scan, apply and revert on a test Steam folder](brand/demo.gif)

```sh
pipx install git+https://github.com/gab496218-ui/launchfix
launchfix scan              # installed games that have a known fix
launchfix show 1091500      # see the fix
launchfix apply 1091500     # write it into Steam (close Steam first; a backup is made)
launchfix revert 1091500    # undo
launchfix update            # download the newest fixes without reinstalling
```

## Add a fix (5 minutes, no Python needed)

1. Run `launchfix new <appid> --options "..." --source <link> --by <your name>` (the appid is the number in the game's Steam store URL). It writes `launchfix/fixes/<appid>.yaml` and checks the format.
2. Use a launch option **you tested yourself**, and link where it came from.
3. Open a pull request. CI checks the format again.

Prefer to write the YAML yourself? Copy `launchfix/fixes/_example.yaml.txt` to `launchfix/fixes/<appid>.yaml` instead.

See [CONTRIBUTING.md](CONTRIBUTING.md). Looking for something to do? Check the [good first issues](../../issues?q=is%3Aopen+label%3A%22good+first+issue%22).

## Data

Fix files whose `tested` entries say `ProtonDB report` come from the public [ProtonDB data export](https://github.com/bdefore/protondb-data), made available under the [Open Database License](https://opendatacommons.org/licenses/odbl/). Each was picked because several reports said the game did not work out of the box and did work with that launch option. Those files are under the ODbL; the code is MIT. These entries are user reports, not something we tested ourselves, and Proton options change fast, so an entry can be outdated. If one is wrong, please open an issue or a PR to fix or remove it.

## Credits

Built by Gab with help from AI coding tools: [Claude Code](https://claude.com/claude-code) (Anthropic) and [Codex](https://openai.com/codex) (OpenAI) wrote and reviewed much of the code.

Thanks to [@ShashankS1011](https://github.com/ShashankS1011) for the first outside contribution, the `launchfix new` command ([#22](https://github.com/gab496218-ui/launchfix/pull/22)).

## License

MIT
