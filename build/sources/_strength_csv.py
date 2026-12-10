"""What the strength CSV connectors share (strong_csv, hevy_csv…): find the app's export, read it, write the snapshot.

Not a connector (the leading underscore keeps the registry from loading it). Gym apps without an API the engine can
call let the athlete export their whole log as a CSV file, one row per set. The athlete drops the export in
`strength-files/` in the project folder (or `config.json → strength_files`); each refresh reads the newest export of
each app there, and since an export holds everything, a session missing from it was deleted in the app
(strength_log.write_changes). A connector only says how its app's file looks: `Format` below. Stdlib only.

    python3 -m sources.strong_csv [file.csv]      # one app's connector, on the newest export or the file given
"""
import csv
import hashlib
import io
import re
import sys
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Callable

from config import CFG, IMPERIAL, ROOT

LB = 0.45359237
MILE = 1609.344


def folder() -> Path:
    p = Path(CFG.get("strength_files") or "strength-files").expanduser()
    return p if p.is_absolute() else ROOT / p


@dataclass
class Format:
    """How one app's export looks. `columns` maps the snapshot's fields to the header names the app uses (the first one
    present wins, so older and newer exports both read); `when` turns the date cell into an ISO local time."""
    connector: str                    # the connector's name: the snapshot's file name and the id prefix
    label: str                        # the app, as the pages name it
    columns: dict[str, tuple[str, ...]]
    when: Callable[[str], str]
    set_kind: Callable[[str], str | None] = lambda v: "working"  # the set-type cell → warmup / working / drop / failure; None = not a set
    signature: tuple[str, ...] = ()   # header names that tell this app's export from another's
    lb_columns: tuple[str, ...] = ()  # weight columns in pounds; a weight column in neither list follows a unit column, else the athlete's units
    kg_columns: tuple[str, ...] = ()  # weight columns in kg
    mile_columns: tuple[str, ...] = ()  # the same for distance: in miles
    km_columns: tuple[str, ...] = ()    # in km
    meter_columns: tuple[str, ...] = ()  # in metres
    parse: Callable[[bytes], list[dict]] | None = None  # an export that isn't one table of sets (JEFIT): its own reader
    detect: Callable[[bytes], bool] | None = None       # … and its own way to recognise the file
    notes: dict = field(default_factory=dict)


def read_rows(raw: bytes) -> tuple[list[str], list[dict]]:
    """A CSV export's header and rows, whatever its delimiter (Strong's older exports use ;) and BOM."""
    text = raw.decode("utf-8-sig", "replace")
    try:
        dialect = csv.Sniffer().sniff(text[:4000], delimiters=",;\t")
    except csv.Error:
        dialect = csv.excel
    rows = list(csv.DictReader(io.StringIO(text), dialect=dialect))
    header = list(rows[0].keys()) if rows else next(csv.reader(io.StringIO(text), dialect=dialect), [])
    # rows longer than the header put their extra cells under None (a list): left out
    return ([(h or "").strip() for h in header],
            [{k.strip(): (v or "").strip() for k, v in r.items() if k is not None and not isinstance(v, list)} for r in rows])


def matches(fmt: Format, header: list[str]) -> bool:
    return all(h in header for h in fmt.signature)


def is_export(fmt: Format, raw: bytes) -> bool:
    return fmt.detect(raw) if fmt.detect else matches(fmt, read_rows(raw)[0])


def newest_export(fmt: Format) -> Path | None:
    """The newest CSV in the folder that is this app's export (by its header), or None."""
    d = folder()
    found = []
    for p in sorted(d.glob("*.csv")) if d.is_dir() else []:
        if is_export(fmt, p.read_bytes()):
            found.append(p)
    return max(found, key=lambda p: p.stat().st_mtime) if found else None


def number(v: str):
    """'82.5', '82,5', '' → 82.5, 82.5, None."""
    v = (v or "").strip().replace(",", ".")
    try:
        x = float(v)
    except ValueError:
        return None
    return int(x) if x.is_integer() else x


def minutes_of(v: str):
    """A duration cell → minutes: '1h 5m', '45m', '3900' (seconds), '01:05:00'."""
    v = (v or "").strip()
    if not v:
        return None
    if m := re.fullmatch(r"(?:(\d+)\s*h)?\s*(?:(\d+)\s*m(?:in)?)?\s*(?:(\d+)\s*s)?", v):
        if any(m.groups()):
            h, mi, s = (int(x or 0) for x in m.groups())
            return round(h * 60 + mi + s / 60)
    if re.fullmatch(r"\d+:\d{2}(:\d{2})?", v):
        parts = [int(x) for x in v.split(":")]
        h, mi, s = parts if len(parts) == 3 else [0, *parts]
        return round(h * 60 + mi + s / 60)
    x = number(v)
    return round(x / 60) if x is not None else None


def col(row: dict, fmt: Format, name: str) -> str:
    return next((row[c] for c in fmt.columns.get(name, ()) if c in row), "")


def sessions(fmt: Format, raw: bytes) -> list[dict]:
    """An export → snapshot sessions (schemas/snapshot.strength.json), in kg and metres."""
    if fmt.parse:
        return fmt.parse(raw)
    header, rows = read_rows(raw)

    def fixed(name, yes, no):  # the column's own unit when its name says it, else None (a unit column or the athlete's units)
        c = next((c for c in fmt.columns.get(name, ()) if c in header), None)
        return True if c in yes else False if c in no else None
    col_lb, col_mi = fixed("kg", fmt.lb_columns, fmt.kg_columns), fixed("distance", fmt.mile_columns, fmt.km_columns)
    col_m = fixed("distance", fmt.meter_columns, ())
    by_session: dict[tuple, dict] = {}
    for r in rows:
        title = col(r, fmt, "title") or "Workout"
        start = fmt.when(col(r, fmt, "start"))
        s = by_session.get((start, title))
        if s is None:
            sid = f"{fmt.connector}-{start[:16]}-{hashlib.sha1(title.encode()).hexdigest()[:6]}"
            s = by_session[(start, title)] = {"id": sid, "start": start, "title": title, "exercises": []}
            if end := col(r, fmt, "end"):
                s["end"] = fmt.when(end)
            elif (m := minutes_of(col(r, fmt, "duration"))) is not None:
                s["minutes"] = m
            if notes := col(r, fmt, "session_notes"):
                s["notes"] = notes
        name = col(r, fmt, "exercise")
        if not name:
            continue
        ex = s["exercises"][-1] if s["exercises"] and s["exercises"][-1]["name"] == name else None
        if ex is None:
            ex = {"name": name, "sets": []}
            if n := col(r, fmt, "exercise_notes"):
                ex["notes"] = n
            if (sup := number(col(r, fmt, "superset"))) is not None:
                ex["superset"] = int(sup)
            s["exercises"].append(ex)
        unit, dunit = col(r, fmt, "weight_unit").lower(), col(r, fmt, "distance_unit").lower()
        lb = col_lb if col_lb is not None else unit.startswith("lb") if unit else IMPERIAL
        miles = col_mi if col_mi is not None else dunit.startswith("mi") if dunit else IMPERIAL
        kg, dist = number(col(r, fmt, "kg")), number(col(r, fmt, "distance"))
        kind = fmt.set_kind(col(r, fmt, "set_kind"))
        if kind is None:  # not a set (Strong's rest-timer rows)
            continue
        st = {"kind": kind,
              "kg": round(kg * LB if lb else kg, 2) if kg is not None else None,
              "reps": int(x) if (x := number(col(r, fmt, "reps"))) is not None else None,
              "seconds": number(col(r, fmt, "seconds")),
              "meters": (dist if col_m else round(dist * (MILE if miles else 1000), 1)) if dist else None,
              "rpe": number(col(r, fmt, "rpe"))}
        ex["sets"].append({k: v for k, v in st.items() if v not in (None, 0)})  # exports write 0 in empty cells
    return sorted(by_session.values(), key=lambda s: s["start"])


def run(fmt: Format, argv: list[str] | None = None):
    """A CSV connector's main(): the file given, else the newest export of the app in the folder → a snapshot."""
    import strength_log
    argv = sys.argv[1:] if argv is None else argv
    files = [a for a in argv if a.endswith(".csv")]
    p = Path(files[0]) if files else newest_export(fmt)
    if not p:
        print(f"{fmt.connector}: no {fmt.label} export in {folder()} (export the CSV from the app and put it there)")
        return
    ss = sessions(fmt, p.read_bytes())
    out = strength_log.write_changes(fmt.connector, fmt.label, ss)
    print(f"{fmt.connector}: {len(ss)} sessions in {p.name} → {out.name if out else 'no changes'}")
