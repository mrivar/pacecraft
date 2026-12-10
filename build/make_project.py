"""Move the athlete's files out of a plain clone of pacecraft into a project folder of their own, backed by git.

    python3 make_project.py ../my-running            # show what it would do (nothing changes)
    python3 make_project.py ../my-running --go       # do it

A plain clone keeps the athlete's files (config.json, ATHLETE.md, data/, plugins/) ignored by git: updates never
conflict, but nothing is backed up. This makes the layout that has both:

    my-running/              a git repo of its own: the athlete's files, versioned
      engine/                pacecraft as a git submodule (updates = a submodule update, never a conflict)
      config.json  ATHLETE.md  data/  plugins/  LOCAL_CHANGES.md (if any)       tracked
      *.html  assets/  .cache/  strava-export/  activity-files/  generated data  ignored (rebuilt or re-downloadable)
      AGENTS.md / CLAUDE.md  → engine/AGENTS.md;  .claude/skills → engine/skills

Steps: check the clone has no engine changes that only exist here (uncommitted, or commits not on its remote: those
must be pushed or logged first, docs/customising.md); create the folder and `git init`; add pacecraft as a submodule
at the same commit as this clone; move the athlete's files (never anything of the engine) into it; write .gitignore,
the agent files and the skills link; rebuild the pages there. It doesn't commit or push: the agent offers that, and
a remote only with the athlete's yes (private). The old clone is left in place, now holding only the engine: the
athlete can delete it once the new folder works.
"""

import argparse
import os
import shutil
import subprocess
import sys
from pathlib import Path

ENGINE = Path(__file__).resolve().parent.parent
# the athlete's files in a plain clone (everything .gitignore keeps out of the engine's repo)
MOVE = ["config.json", "ATHLETE.md", "data", "plugins", "archive", "LOCAL_CHANGES.md", ".cache", "assets", "strength-files"]
FOLDERS = ["strava-export", "activity-files"]  # their contents move; the engine keeps its README in each
GITIGNORE = """# Rebuilt at every update: the pages and the data generated from the inputs
/*.html
/assets/
/data/runs.json
/data/activities.json
/data/strength.json
/data/load.json
/data/health.json
/data/v150_pairs.json
# Big and re-downloadable: the run history and the stream cache
/strava-export/
/activity-files/
/strength-files/
/.cache/
# Keys and machine settings
.claude/settings.local.json
.env
__pycache__/
"""
AGENTS = """# Agent instructions

This is an athlete's pacecraft project: their settings and data here, the engine in `engine/` (a git submodule).
Follow `engine/AGENTS.md`; its commands run as `engine/build/…` from this folder, and its skills are in
`engine/skills/` (linked from `.claude/skills`). The athlete file is `ATHLETE.md`: read it first.
"""


def git(*args, cwd=ENGINE, check=True):
    r = subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True)
    if check and r.returncode:
        sys.exit(f"git {' '.join(args)} failed: {r.stderr.strip()}")
    return r.stdout.strip()


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("dest", help="the new project folder, e.g. ../my-running")
    ap.add_argument("--go", action="store_true", help="do it (without: only show what it would do)")
    a = ap.parse_args()
    dest = Path(a.dest).expanduser().resolve()

    if (ENGINE / ".git").is_file() or not (ENGINE / ".git").exists():
        sys.exit("The engine is already inside a project (a submodule): nothing to do")
    if dest == ENGINE or ENGINE in dest.parents:
        sys.exit("The project folder must be outside the engine's folder (e.g. ../my-running)")
    if dest.exists() and any(dest.iterdir()):
        sys.exit(f"{dest} exists and isn't empty: pick another folder")
    dirty = [l for l in git("status", "--porcelain").splitlines() if l]
    url = git("remote", "get-url", "origin", check=False)
    commit = git("rev-parse", "HEAD")
    if not url:
        sys.exit("This clone has no 'origin' remote to make the submodule from")
    on_remote = git("branch", "-r", "--contains", commit, check=False)
    problems = []
    if dirty:
        problems.append("engine files changed here and not committed:\n    " + "\n    ".join(dirty[:10]))
    if not on_remote:
        problems.append(f"this clone's commit {commit[:9]} isn't on {url}: push it (or log the change, "
                        "docs/customising.md) so the submodule can use it")
    if problems:
        sys.exit("Not yet: the engine has changes that only exist in this clone, and they'd be lost:\n  - "
                 + "\n  - ".join(problems))

    moves = [ENGINE / n for n in MOVE if (ENGINE / n).exists()]
    moves += [p for f in FOLDERS if (ENGINE / f).is_dir() for p in (ENGINE / f).iterdir() if p.name != "README.md"]
    pages = sorted(p.name for p in ENGINE.glob("*.html"))
    print(f"New project: {dest}")
    print(f"  git init; pacecraft as a submodule at engine/ ({url} @ {commit[:9]})")
    print("  move here: " + (", ".join(str(p.relative_to(ENGINE)) for p in moves) or "nothing yet"))
    if pages:
        print(f"  pages ({len(pages)}): removed from the clone and rebuilt in the new folder")
    print("  write: .gitignore, AGENTS.md, CLAUDE.md, .claude/skills → engine/skills")
    if not a.go:
        print("\nNothing changed. Run again with --go to do it.")
        return

    dest.mkdir(parents=True, exist_ok=True)
    git("init", "-q", cwd=dest)
    local = ["-c", "protocol.file.allow=always"] if Path(url).expanduser().exists() else []  # a clone of a local copy
    git(*local, "submodule", "add", "-q", url, "engine", cwd=dest)
    git("checkout", "-q", commit, cwd=dest / "engine")
    for p in moves:
        target = dest / p.relative_to(ENGINE)
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(p), str(target))
    for name in pages:
        (ENGINE / name).unlink()
    (dest / ".gitignore").write_text(GITIGNORE)
    (dest / "AGENTS.md").write_text(AGENTS)
    (dest / "CLAUDE.md").write_text("@AGENTS.md\n")
    (dest / ".claude").mkdir(exist_ok=True)
    os.symlink("../engine/skills", dest / ".claude" / "skills")
    settings = ENGINE / ".claude" / "settings.local.json"  # the athlete's keys: they belong with the project
    if settings.exists():
        shutil.move(str(settings), str(dest / ".claude" / "settings.local.json"))
    if (dest / "config.json").exists():
        env = {k: v for k, v in os.environ.items() if k != "SPORTS_ROOT"}
        r = subprocess.run([sys.executable, "engine/build/build.py"], cwd=dest, env=env, capture_output=True, text=True)
        print("  pages rebuilt" if r.returncode == 0 else f"  rebuild failed, run engine/build/refresh.py there:\n{r.stderr[-800:]}")
    print(f"\nDone. From now on, open your agent in {dest}. Nothing is committed yet: "
          f"`git -C {dest} add -A && git -C {dest} commit -m 'my training'` when you're ready.")


if __name__ == "__main__":
    main()
