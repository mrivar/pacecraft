---
name: sports-upgrade
description: Upgrade pacecraft to a new version without losing anything - save the current pages, pull the new engine, rebuild, compare, and explain what changed. Use when the user asks to update or upgrade pacecraft, pull the latest version, or after they changed engine files themselves and want to sync.
---

Upgrade the engine while keeping the athlete's project (config.json, ATHLETE.md, data/, plugins/) untouched. Read
`AGENTS.md` → Changing the engine first.

1. **State:** `git status` and `git log -1`. Local changes to engine files (anything tracked: `build/`, `docs/`,
   `schemas/`, `skills/`)? List them and ask what to do: keep them (they'll be merged), drop them, or turn them into a
   plugin (`docs/plugins.md`) so future upgrades don't touch them. Never discard changes without a yes.
2. **Reference:** `python3 build/check_same.py --save <tmp folder>` (the current pages and data).
3. **Pull:** `git fetch`, show the incoming commits (`git log --oneline HEAD..@{u}`), then `git pull` (rebase or merge
   as the user prefers). Conflicts: explain each one and resolve it with the user.
4. **Check the inputs:** `python3 build/validate.py`. A new schema may ask for a field the athlete's files lack: fix
   the files (with the user) rather than the schema.
5. **Rebuild and compare:** `python3 build/refresh.py --against <tmp folder>` (or, without new data, `build.py` then
   `check_same.py --against`). Every difference should be explained by the incoming commits: list them in plain words
   (new sections, changed numbers and why). An unexplained difference is a bug: stop and report it.
6. **Plugins:** build once more if the athlete has plugins; a slot or `ctx` key may have changed (docs/plugins.md).
7. Look at the pages (`skills/sports-refresh/scripts/shot.sh`), then summarise: version before and after, what's new,
   what changed on their pages, anything they need to do.

Don't commit or push the athlete's files; they're ignored by git.
