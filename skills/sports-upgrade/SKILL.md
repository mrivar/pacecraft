---
name: sports-upgrade
description: pacecraft skill. Say "Update pacecraft" - Upgrade pacecraft to a new version without losing anything the athlete made - catch hand edits to the pages, save the current pages, pull the new engine, carry the athlete's logged local changes forward by intent, rebuild, compare, and explain what changed. Use when the user asks to update or upgrade pacecraft, pull the latest version, or after they changed engine files themselves and want to sync.
---

Upgrade the engine while keeping everything the athlete made: their project (config.json, ATHLETE.md, data/,
plugins/, untouched by git) and their logged local changes to the engine. Read `docs/customising.md` first (where
changes live, the `local` branch, `LOCAL_CHANGES.md`), then `AGENTS.md` → Changing the engine.

## 1. What is the athlete's

- `git status`, `git branch --show-current`, `git log --oneline main..local` (if `local` exists) and
  `LOCAL_CHANGES.md`.
- **Uncommitted engine edits** (anything tracked: `build/`, `docs/`, `schemas/`, `skills/`): ask what each is for,
  then, with the athlete, move it to the first level of `docs/customising.md` that can hold it (config, data, an
  insight, a plugin), or make it a logged local change (a `local: …` commit on `local` + an entry). Never discard
  anything without a yes.
- **Commits on `local` without an entry**, or entries whose commits are gone: ask and fix the log before going on.
  The log is what the rebase relies on.

## 2. Catch hand edits to the pages

`python3 build/check_same.py --save <tmp>/before-rebuild`, then `python3 build/build.py`, then
`python3 build/check_same.py --against <tmp>/before-rebuild`. The engine hasn't changed yet, so any difference is a
hand edit to a generated file (or a build that wasn't run after a data change). Show them; for each edit the athlete
wants to keep, move it to an insight or a plugin (`docs/customising.md`) before going on: the next build would wipe
it anyway.

## 3. Reference

`python3 build/check_same.py --save <tmp>/reference`: the pages and data as they are now, with the athlete's changes.

## 4. Pull and carry the local changes forward

- `git fetch`, show the incoming commits (`git log --oneline main..origin/main`) in plain words.
- `git switch main && git merge --ff-only origin/main`. `main` holds no work of the athlete's, so this never
  conflicts; if it isn't a fast-forward, someone committed on `main`: stop and sort that out with the athlete
  (move those commits to `local`).
- `git switch local && git rebase main` (skip without a `local` branch).
- **Conflicts, by intent:** for each, read the entry (What, Why, Files) and the incoming commit that touched the same
  code. Re-apply the *intent* to the new code; don't stitch the two texts together. When the intent can't be carried
  over cleanly, explain the choice to the athlete and let them decide. Never `git rebase --skip`: the commit also
  holds its `LOCAL_CHANGES.md` entry.
- **Already upstream:** if the new version does what an entry wants, take the new version's code in the conflict
  (keep the entry). Often there is no conflict at all: git just finds nothing left to change. Either way, after the
  rebase `git log --stat main..local` shows such commits touching only `LOCAL_CHANGES.md`: mark those entries
  `Upstream: merged in <commit>`.

## 5. Check the inputs

`python3 build/validate.py`. A new schema may ask for a field the athlete's files lack: fix the files (with the
athlete) rather than the schema.

## 6. Rebuild and compare

`python3 build/build.py` (or `build/refresh.py` if new data is due), then
`python3 build/check_same.py --against <tmp>/reference`. Every difference must be explained by an incoming commit:
list them in plain words (new sections, changed numbers and why). An unexplained difference is a bug: stop and report
it.

## 7. The athlete's changes survived

- Every `LOCAL_CHANGES.md` entry: follow its **Check** on the pages. Not visible any more → the carry-over failed:
  fix it or tell the athlete.
- **Plugins and insights:** the build's `PLUGIN PROBLEMS` list must be empty (a "Plugin skipped" box on a page means
  the same). For each entry:
  - *needs plugin API N*: `api.VERSION` went up. Read the incoming changes to `build/pages/api.py` and
    `docs/plugins.md`, adapt the plugin, then set its `REQUIRES` to the new version;
  - *failed to load* / *failed*: read the error and the same two files, and fix the plugin;
  - *the slot "…" no longer exists*: move that plugin function or insight to the nearest slot that does
    (`python3 build/build.py --slots`), with the athlete.

  Rebuild until the list is empty and the pages show the plugin's content again.

## 8. Look and summarise

Look at the pages (`skills/sports-refresh/scripts/shot.sh`). Then tell the athlete: version before and after, what's
new, what changed on their pages, how each local change was carried over (kept / re-applied / now upstream), and
anything they need to do. Entries marked merged at the previous upgrade can now be deleted.

Commit the rebased `local` and the updated `LOCAL_CHANGES.md` only if the athlete asks; never push without a yes.
The athlete's own files are ignored by git and never committed.
