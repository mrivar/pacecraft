"""What the connectors share: HTTP with retries, saved answers for tests, activity files, run rows, snapshots.

Not a connector (the leading underscore keeps the registry from loading it). Stdlib only.
"""
import gzip
import io
import json
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import zipfile
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import snapshots
from config import CACHE_DIR, EXPORT_DIR, LOCAL_TZ

# Some APIs sit behind Cloudflare, which may refuse Python's default user agent
USER_AGENT = "Mozilla/5.0 (compatible; pacecraft)"


class Refused(Exception):
    """The service refused the credentials (401 / 403): the connector says which key to check."""


class Http:
    """GET (and POST) against one API: retries on network errors and 5xx, waits out 429 (Retry-After)."""

    def __init__(self, base: str, headers: dict, pause: float = 0.0):
        self.base, self.headers, self.pause = base, {"User-Agent": USER_AGENT, "Accept": "*/*", **headers}, pause

    def request(self, path: str, query: dict | None = None, data: bytes | None = None, headers: dict | None = None) -> bytes | None:
        """The body, or None on 404 / 204. Raises Refused on 401 / 403."""
        url = self.base + path + ("?" + urllib.parse.urlencode({k: v for k, v in query.items() if v is not None}, doseq=True) if query else "")
        req = urllib.request.Request(url, data=data, headers={**self.headers, **(headers or {})}, method="POST" if data is not None else "GET")
        if self.pause:
            time.sleep(self.pause)
        for attempt in range(4):
            try:
                with urllib.request.urlopen(req, timeout=60) as r:
                    return None if r.status == 204 else r.read()
            except urllib.error.HTTPError as e:
                if e.code in (401, 403):
                    raise Refused(f"{e.code} on {path}") from e
                if e.code in (404, 204):
                    return None
                if e.code == 429:
                    time.sleep(min(int(e.headers.get("Retry-After") or 30), 300))
                    continue
                if e.code < 500 or attempt == 3:
                    raise
            except OSError as e:
                if attempt == 3:
                    raise
                print(f"retrying {path}: {e}", file=sys.stderr)
            time.sleep(2 * (attempt + 1))
        raise OSError(f"{path}: still limited after retries")

    def json(self, path: str, query: dict | None = None):
        body = self.request(path, query)
        return json.loads(body) if body else None


class Saved:
    """Saved answers in a folder instead of the API (tests, offline runs): `<name>.json` per call, `files/<id>.*`."""

    def __init__(self, folder: Path):
        self.folder = Path(folder)

    def json(self, name: str, default=None):
        p = self.folder / f"{name}.json"
        return json.loads(p.read_text()) if p.exists() else default

    def file(self, activity_id: str) -> bytes | None:
        p = next(iter(sorted((self.folder / "files").glob(f"{activity_id}.*"))), None)
        return p.read_bytes() if p else None


# ── Activity files ───────────────────────────────────────────────────────────

def sniff(raw: bytes) -> str | None:
    """A file's kind from its bytes: FIT has '.FIT' at byte 8; TCX and GPX are XML."""
    if raw[8:12] == b".FIT":
        return ".fit"
    head = raw[:2000].decode("utf-8", "replace")
    return ".tcx" if "TrainingCenterDatabase" in head else ".gpx" if "<gpx" in head else None


def unpack(raw: bytes | None) -> bytes | None:
    """An activity file as downloaded (gzipped, zipped or plain) → the file itself (a zip's first FIT / TCX / GPX)."""
    if not raw:
        return None
    if raw[:2] == b"\x1f\x8b":
        raw = gzip.decompress(raw)
    if raw[:2] == b"PK":
        with zipfile.ZipFile(io.BytesIO(raw)) as z:
            names = sorted(z.namelist(), key=lambda n: (not n.lower().endswith(".fit"), n))
            return next((z.read(n) for n in names if n.lower().endswith((".fit", ".tcx", ".gpx"))), None)
    return raw


def have_file(run_id: str) -> bool:
    return any((CACHE_DIR / "fit").glob(f"{run_id}.*"))


def save_file(run_id: str, raw: bytes | None) -> bool:
    """Store a run's original file as $SPORTS_CACHE_DIR/fit/<id>.<ext> (extract.py reads it). False if it isn't one."""
    raw = unpack(raw)
    ext = sniff(raw) if raw else None
    if not ext:
        return False
    (CACHE_DIR / "fit").mkdir(parents=True, exist_ok=True)
    (CACHE_DIR / "fit" / f"{run_id}{ext}").write_bytes(raw)
    return True


# ── Runs and snapshots ───────────────────────────────────────────────────────

def history_end() -> date | None:
    """The day of the history's last run (the Strava archive or the activity-file table), or None."""
    import csv
    p = EXPORT_DIR / "activities.csv"
    if not p.exists():
        return None
    with open(p, newline="") as fh:
        days = [datetime.strptime(r["Activity Date"], "%b %d, %Y, %I:%M:%S %p").replace(tzinfo=timezone.utc)
                for r in csv.DictReader(fh) if r["Activity Type"] == "Run"]
    return max(days).astimezone(LOCAL_TZ).date() if days else None


def newest(kind: str, source: str):
    """A source's newest snapshot of a kind, as a document, or None."""
    for s in reversed(snapshots.files(kind)):
        doc = json.loads(s.read_text())
        if doc.get("source") == source:
            return doc
    return None


def runs_from(source: str, today: date, first_days: int = 120, back: int = 30) -> date:
    """Where a runs pull starts: the last pull minus `back` days (renames and shoe changes come back), else the history's
    last run (`first_days` back with no history)."""
    last = newest("runs", source)
    if last:
        return date.fromisoformat(last["fetched"][:10]) - timedelta(days=back)
    end = history_end()
    return end - timedelta(days=1) if end else today - timedelta(days=first_days)


def run_name(start_utc: datetime) -> str:
    """A name for a run whose source has none: the time of day (as Strava names them)."""
    h = start_utc.astimezone(LOCAL_TZ).hour
    part = "Morning" if 5 <= h < 11 else "Lunch" if h < 14 else "Afternoon" if h < 18 else "Evening" if h < 22 else "Night"
    return f"{part} Run"


def row(run_id: str, name: str, start_local: str, distance, moving, **more) -> dict:
    """A row of schemas/snapshot.runs.json. Values that are None are left out (the build fills them from the file)."""
    r = {"id": run_id, "name": name or "Run", "start_local": start_local[:19].replace(" ", "T"),
         "distance": round(distance or 0, 1), "moving_time": int(moving or 0), "tags": more.pop("tags", [])}
    r.update({k: v for k, v in more.items() if v is not None})
    return r


def write(kind: str, connector: str, source: str, today: date, body: dict) -> Path:
    """data/snapshots/<kind>_<connector>_<today>.json with source and fetched."""
    out = snapshots.path_for(kind, today.isoformat(), connector)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps({"source": source, "fetched": today.isoformat(), **body}, indent=1, ensure_ascii=False) + "\n")
    return out


def days_of(records: dict[str, dict]) -> list[dict]:
    """{date: day record} → the snapshot's `days`, sorted, without days that hold nothing but their date."""
    return [{"date": d, **v} for d, v in sorted(records.items()) if v]
