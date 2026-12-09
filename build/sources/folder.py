"""Connector: folders that fill themselves with new activity files → new runs.

For watches and apps with no API the engine can call: the phone's health app exports each workout as a FIT file into a
folder that syncs to this computer (HealthFit on an iPhone into Dropbox or Google Drive; Gadgetbridge on Android;
Syncthing; a watch's USB folder). The folders are `config.json → activity_folders` (paths absolute or relative to the
project folder). Each refresh reads the files it hasn't seen, keeps the runs, and writes:

    data/snapshots/runs_folder_<today>.json   the new runs (source "folder"), as every activities connector does
    $SPORTS_CACHE_DIR/fit/<id>.<ext>          each run's file (FIT, GPX or TCX), which extract.py reads

Ids are `file-<UTC start>`, as import_files.py gives them, so the same file in the history folder is the same run.
Names are the time of day ("Morning Run"): files carry the sport, not your title. What was read is remembered in
$SPORTS_CACHE_DIR/folder/seen.json. Stdlib only, from build/:

    python3 -m sources.folder               # new files only
    python3 -m sources.folder --rebuild     # read every file again
"""
import argparse
import json
import sys
from datetime import date, datetime, timezone
from pathlib import Path

sys.dont_write_bytecode = True

import snapshots  # noqa: E402
from config import CACHE_DIR, CFG, LOCAL_TZ, ROOT  # noqa: E402
from import_files import SAME_RUN_S, files_in, read_run, run_name  # noqa: E402

REQUIRES = 1
LABEL = "A folder that fills itself"
KIND = "files"
PROVIDES = {"activities"}
COST = "free (the phone app that exports may cost a little)"
OFFICIAL = True
TESTED = "sample"
SETUP = """For watches with no connection the engine can use (Xiaomi, Huawei…): let your phone's health app save
each workout as a file into a folder that syncs to this computer. iPhone: the HealthFit app → auto-export FIT files to
Dropbox or Google Drive. Android: Health Sync to Google Drive, or Gadgetbridge with Syncthing. Then add that folder's
path to config.json → activity_folders."""


def folders() -> list[Path]:
    return [p if (p := Path(f).expanduser()).is_absolute() else (ROOT / p) for f in CFG.get("activity_folders", [])]


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("capabilities", nargs="*", help="what to pull (only activities)")
    ap.add_argument("--rebuild", action="store_true", help="read every file again")
    ap.add_argument("--assume-run", action="store_true", help="GPX files that don't say their sport count as runs")
    args = ap.parse_args()
    dirs = folders()
    if not dirs:
        sys.exit("no folders: set config.json → activity_folders")
    seen_path = CACHE_DIR / "folder" / "seen.json"
    seen = {} if args.rebuild or not seen_path.exists() else json.loads(seen_path.read_text())
    fit_dir = CACHE_DIR / "fit"
    fit_dir.mkdir(parents=True, exist_ok=True)
    new, starts = [], {}
    for d in dirs:
        if not d.is_dir():
            print(f"folder not found: {d}", file=sys.stderr)
            continue
        for key, name, raw in files_in(d):
            key = f"{d}|{key}"
            if key in seen or raw is None:  # zips: the history folder's job (import_files.py), not a phone's export
                continue
            status, ext, raw, s = read_run(name, raw, args.assume_run)
            seen[key] = status
            if status != "run":
                continue
            if any(abs(t - s["start"]) <= SAME_RUN_S for t in starts):  # the same run twice in this pull
                seen[key] = "duplicate"
                continue
            start = datetime.fromtimestamp(s["start"], timezone.utc)
            rid = f"file-{start:%Y%m%dT%H%M%S}"
            starts[s["start"]] = rid
            (fit_dir / f"{rid}{ext}").write_bytes(raw)
            new.append({"id": rid, "name": run_name(start), "start_local": start.astimezone(LOCAL_TZ).strftime("%Y-%m-%dT%H:%M:%S"),
                        "distance": round(s["dist"] or 0, 1), "moving_time": round(s["moving"]), "elapsed_time": round(s["elapsed"]),
                        "elevation_gain": s["gain"], "avg_hr": s["avg_hr"], "max_hr": s["max_hr"]})
            seen[key] = rid
    seen_path.parent.mkdir(parents=True, exist_ok=True)
    seen_path.write_text(json.dumps(seen, separators=(",", ":")))
    if not new:
        print("folder: no new runs")
        return
    today = date.today().isoformat()
    out = snapshots.path_for("runs", today, "folder")
    old = json.loads(out.read_text()) if out.exists() else None
    runs = {r["id"]: r for r in (old or {}).get("runs", [])} | {r["id"]: r for r in new}
    doc = {"source": "folder", "fetched": today, "notes": f"{len(new)} new runs from {', '.join(map(str, dirs))}",
           "runs": sorted(runs.values(), key=lambda r: r["start_local"])}
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(doc, indent=1, ensure_ascii=False) + "\n")
    print(f"folder: {len(new)} new runs → {out.name}")


if __name__ == "__main__":
    main()
