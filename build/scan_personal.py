"""Look for personal data in a folder before publishing it (e.g. a fork of the engine you are about to push).

    python3 scan_personal.py FOLDER [--deny FILE]

Checks every text file (in a git repo: only the files git would publish, ignored ones skipped) for
- the patterns in FILE, one case-insensitive regular expression per line (# comments allowed): names, places, ids,
  shoe nicknames… Keep that file private, outside the folder you publish;
- email addresses, API keys and tokens, home-folder paths, GPS coordinates, and long numeric ids (Strava activity ids,
  watch label ids), wherever they appear.
Prints file:line and the match; exit code 1 when anything is found. Matches on a line containing `scan: ok` are allowed
(for deliberate examples).
"""

import argparse
import re
import subprocess
import sys
from pathlib import Path

GENERIC = [
    ("email", r"[\w.+-]+@[\w-]+\.[\w.-]+"),
    ("api key", r"\b(?:sk-[A-Za-z0-9]{20,}|ghp_[A-Za-z0-9]{20,}|xox[bp]-[A-Za-z0-9-]{20,}|AKIA[0-9A-Z]{16})\b"),
    ("uuid key", r"\b[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\b"),
    ("home path", r"/(?:home|Users)/[A-Za-z][\w.-]+"),
    ("coordinates", r"-?\b\d{1,2}\.\d{4,}\s*,\s*-?\d{1,3}\.\d{4,}\b"),
    ("long id", r"(?<![./\d])\b\d{11,19}\b(?!\.\d)"),  # not inside a DOI or URL path (…/JSC.0000000000001049)
]
TEXT = {".py", ".md", ".json", ".txt", ".html", ".js", ".css", ".sh", ".toml", ".yml", ".yaml", ".csv", ""}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("folder")
    ap.add_argument("--deny", help="file with private patterns, one regex per line")
    args = ap.parse_args()
    rules = [(n, re.compile(p)) for n, p in GENERIC]
    if args.deny:
        rules += [("denylist", re.compile(line.strip(), re.I)) for line in Path(args.deny).read_text().splitlines()
                  if line.strip() and not line.startswith("#")]
    hits = 0
    root = Path(args.folder)
    try:  # in a git repo, only what git would publish (tracked + untracked, not ignored)
        names = subprocess.check_output(["git", "ls-files", "--cached", "--others", "--exclude-standard"], cwd=root, text=True,
                                        stderr=subprocess.DEVNULL).splitlines()
        files = [root / n for n in names]
    except (subprocess.CalledProcessError, FileNotFoundError):
        files = list(root.rglob("*"))
    for f in sorted(files):
        if not f.is_file() or ".git" in f.parts or f.suffix not in TEXT or "__pycache__" in f.parts:
            continue
        try:
            lines = f.read_text().splitlines()
        except UnicodeDecodeError:
            continue
        for i, line in enumerate(lines, 1):
            if "scan: ok" in line:
                continue
            for name, rx in rules:
                for m in rx.finditer(line):
                    hits += 1
                    print(f"{f.relative_to(args.folder)}:{i}: {name}: {m.group(0)!r}")
    print(f"{hits} finding(s)")
    sys.exit(1 if hits else 0)


if __name__ == "__main__":
    main()
