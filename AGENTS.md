# Agent rules for launchfix

- One YAML per game in `launchfix/fixes/`. Required fields are checked by `launchfix/validate.py`; run `.venv/bin/python -m pytest -q` before committing.
- Do not add or change a fix unless you can link a source. Entries from ProtonDB are reports, not tested fixes; label them that way. Check the option still exists in current Proton, DXVK and vkd3d-proton.
- Never post, comment, reply or message anyone on GitHub, Reddit, Discord or by email. Write drafts to a file and let the maintainer post.
- Never promote launchfix in other projects' issues or PRs, and never on merged or closed ones.
- Commit with the maintainer's GitHub noreply address. No AI co-author trailers.
