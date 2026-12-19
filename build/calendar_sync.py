"""The plan in the athlete's calendar app (docs/calendar.md): plan.json + what was done → one event per session.

    python3 calendar_sync.py            # writes assets/plan.ics and data/calendar_state.json (build.py runs it last)
    python3 calendar_sync.py --list     # the events, one line each, and what changed since the last run

Every route reads the same events: the .ics file (a download on plan.html; a feed later) and the push connectors
(CalDAV, Google Calendar). Each event's UID is `<date>-<slot>-<n>@pacecraft`, where the slot is the session's group
(run, legs, gym, a team sport): a session whose text changes keeps its event, so the calendar updates it and nothing is
duplicated. A session moved to another day becomes a new event on that day, and the old one goes. data/calendar_state.json
keeps each event's content hash and SEQUENCE, so the file only changes when an event does, and SEQUENCE goes up on every change.

Planned sessions are named the way the athlete names them on Strava and the watch (Easy 35' + 4 strides, Long Easy 13km,
CV 3x2km, Threshold 5×5': skills/sports-run-review/references/coros-workouts.md), unless the session has its own `name`.
Past days turn into results: ✓ done (the run's numbers), ✗ missed, ↷ done another day of the week, and unplanned
activities as ✓ events of their own (pages/overview.py → day_items decides each state, as on the overview calendar).
"""

import hashlib
import json
import re
import sys
from datetime import date, datetime, timedelta, timezone
from html import unescape

sys.dont_write_bytecode = True
from config import CFG, LOCAL_TZ  # noqa: E402
from pages.common import DATA, DAYS, PACE_U, PLAN, RACES_DOC, ROOT, RUNS, TEAM, UPDATED, PHASES, activity_url, day, dist_txt, pace  # noqa: E402
from pages.overview import day_items, goal_race_items, race_day_note  # noqa: E402
from pages.weeks import RUN_SESSIONS, plan_week, week_days  # noqa: E402

DEFAULTS = {"name": "Pacecraft", "color": "#e8710a", "include": ["runs", "races", "gym"], "times": {}, "url": ""}
SET = {**DEFAULTS, **CFG.get("calendar_sync", {})}  # config.json → calendar_sync (docs/config.md)
ICS = ROOT / "assets" / "plan.ics"
STATE = DATA / "calendar_state.json"
DOMAIN = "pacecraft"
RULE = "------"

ICON = {"easy": "🏃", "long": "🏃", "run": "🏃", "quality": "⚡", "race": "🏁", "legs": "🏋", "gym": "🏋", "upper": "🏋"}
OTHER_ICON = {"climbing": "🧗", "padel": "🎾", "swim": "🏊", "swimming": "🏊", "boxing": "🥊", "cycling": "🚴", "yoga": "🧘"}
# quality sessions: the short name (the athlete's) → the summary line's long name, and the paces table row with its targets
QUALITY = {"CV": ("Critical Velocity Run", "10K pace"), "Threshold": ("Threshold Run", "Threshold"),
           "HMP": ("Half-Marathon Pace Run", "Half-marathon"), "MP": ("Marathon Pace Run", "Steady / marathon")}
MARK = {"done": "✓ ", "extra": "✓ ", "miss": "✗ ", "moved": "↷ ", "todo": ""}


# ── what a session is called ─────────────────────────────────────────────────────

def kind_of(t: str) -> str:
    """The include group (config.json → calendar_sync.include) of a session or activity type."""
    if t in ("easy", "long", "quality", "run"):
        return "runs"
    if t == "race":
        return "races"
    if t in ("legs", "gym", "upper"):
        return "gym"
    return t.removeprefix("other ")  # a team sport's name (football) or another sport's (climbing)


def icon_of(t: str) -> str:
    if t in ICON:
        return ICON[t]
    if t in TEAM:
        return TEAM[t]["emoji"]
    return OTHER_ICON.get(t.removeprefix("other "), "•")


def _num(s: str) -> str:
    return s.replace(",", ".").rstrip("0").rstrip(".") if "." in s or "," in s else s


def quality_kind(txt: str, unit: str) -> str:
    """CV, Threshold, HMP or MP, from the words around the reps (distance reps default to CV, minute reps to Threshold)."""
    low = txt.lower()
    if "half-marathon" in low or "half marathon" in low:
        return "HMP"
    if "marathon pace" in low:
        return "MP"
    if "threshold" in low:
        return "Threshold"
    if "cv" in low.split() or "critical" in low or "10k pace" in low:
        return "CV"
    return "Threshold" if unit == "'" else "CV"


REPS = re.compile(r"(\d+)\s*[×x]\s*(\d+(?:[.,]\d+)?)\s*(km|m\b|')")


def easy_name(head: str, part: str, strides=True) -> tuple[str, str | None]:
    """Easy 35' + 4 strides, Long Easy 13km, Long Easy 70': the first duration or distance in the text, wherever it is
    ("35' easy", "Easy 40'", "Long run 12 km, easy"), and the strides. Returns (name, number of strides)."""
    d = re.search(r"(\d+)\s*'|(\d+(?:[.,]\d+)?)\s*km\b", part)
    st = re.search(r"(\d+)\s*strides", part) if strides else None
    size = (f" {d[1]}'" if d[1] else f" {_num(d[2])}km") if d else ""
    return head + size + (f" + {st[1]} strides" if st else ""), st[1] if st else None


def session_name(x: dict, dd: date) -> tuple[str, str]:
    """(name, summary): the name as the athlete writes it on Strava, the summary as the description's first line.
    A session's own `name` / `summary` (plan.json) win."""
    t, txt = x["t"], x.get("txt", "")
    parts = [p.strip() for p in txt.split(" · ") if p.strip()]
    name, summary = None, None
    if t == "race":
        g = goal_of(dd)
        name = g["race"] if g else (parts[1] if len(parts) > 1 and parts[0].upper() == "RACE" else txt)
        summary = f"Race · {name}"
    elif t == "easy" or t == "quality" and not REPS.search(txt):  # a quality day without reps (strides only) reads like an easy run
        name, strides = easy_name("Easy", parts[0] if parts else "")
        summary = ("Quality · " if t == "quality" else "") + "Easy Run" + (" with strides" if strides else "")
    elif t == "long":
        name, _ = easy_name("Long Easy", parts[0] if parts else "", strides=False)
        steady = len(parts) > 1 and re.search(r"steady|pace|at \d", " ".join(parts[1:]))
        summary = "Long Easy Run" + (" with a faster finish" if steady else "")
    elif t == "quality":
        m = REPS.search(txt)
        q = quality_kind(txt[m.start():], m[3])
        reps = f"{m[1]}x{_num(m[2])}{m[3]}" if m[3] != "'" else f"{m[1]}×{m[2]}'"
        name, summary = f"{q} {reps}", f"Quality {QUALITY[q][0]}"
    elif t == "legs":
        name = "Legs " + x.get("variant", "A")
        summary = "Leg session " + x.get("variant", "A") + (f" · {parts[0].split(': ', 1)[-1]}" if parts else "")
    elif t == "gym":
        name = parts[0] if parts else "Gym"
        summary = f"Gym · {txt}"
    elif t in TEAM:
        name = TEAM[t]["label"]
        summary = txt or name
    return x.get("name") or name or txt or t.capitalize(), x.get("summary") or summary or txt


def session_steps(x: dict) -> list[str]:
    """The workout's lines, between the description's rules: the session's own `steps` (plan.json), else its text split on
    " · ", with the first easy part as the warm-up and the last as the cool-down around reps, and the recovery on a line of its own."""
    if x.get("steps"):
        return list(x["steps"])
    parts = [p.strip() for p in x.get("txt", "").split(" · ") if p.strip()]
    if x["t"] == "race" and parts and parts[0].upper() == "RACE":
        return parts[2:]
    has_reps = any(REPS.match(p) for p in parts)
    out, seen = [], False
    for i, p in enumerate(parts):
        easy = re.fullmatch(r"(\d+)'\s*easy", p)
        if easy and has_reps:
            out.append(f"{easy[1]}' {'cool down' if seen else 'warm-up'}")
            continue
        rep = re.match(r"(\d+)\s*[×x]\s*(.+?)\s*(?:/|,)\s*(\d[^,/]*\b(?:jog|walk|easy|rest|recovery)\b.*)$", p)
        if rep:
            seen = True
            rec = re.sub(r"(\d)'(\d+)(?!['\"])", r"\1'\2''", rep[3])  # 2'30 → 2'30''
            out += [f"{rep[1]}×{rep[2]}", f"{rep[1]}×{rec}"]
            continue
        seen = seen or bool(REPS.match(p))
        out.append(p)
    return out


def _plain(s: str) -> str:
    return re.sub(r"\*\*(.+?)\*\*", r"\1", re.sub(r"<[^>]+>", "", unescape(s or ""))).strip()


def targets(x: dict, name: str) -> str:
    """The paces table's row for the session (plan.json → paces → rows: [name, pace, HR, use]), as one line."""
    rows = PLAN.get("paces", {}).get("rows", [])
    if x["t"] in ("easy", "long"):
        key = "Easy"
    elif x["t"] == "quality":
        key = QUALITY.get(name.split()[0], (None, None))[1]
    else:
        return ""
    row = next((r for r in rows if key and _plain(r[0]).lower().startswith(key.lower())), None)
    if not row:
        return ""
    paced = re.search(r"\d:\d\d", " ".join(session_steps(x)))  # the steps give the pace already: the row's could differ (1 km reps vs 10K pace)
    bits = [f"pace {_plain(row[1])}" if _plain(row[1]) not in ("", "–") and not paced else "",
            f"HR {_plain(row[2])}" if _plain(row[2]) not in ("", "–") else ""]
    return "Targets: " + " · ".join(b for b in bits if b) if any(bits) else ""


def goal_of(dd: date):
    return next((g for g in RACES_DOC["goals"] if g["date"] == dd.isoformat()), None)


def week_context(w) -> list[str]:
    """The plan week behind a session: phase, planned km, its note."""
    if not w:
        return []
    ph = PHASES.get(w["phase"])
    head = f"Week of {date.fromisoformat(w['start']).strftime('%-d %b')} · {ph.name}" + (f" · {dist_txt(w['km'], 'g')} planned" if w.get("km") else "")
    n = w.get("note")
    note = n if isinstance(n, str) else "\n".join(f"{p['k']}: {p['v'] if isinstance(p['v'], str) else '; '.join(p['v'])}" for p in n or [])
    return [head] + ([_plain(note)] if note else [])


# ── results ──────────────────────────────────────────────────────────────────────

def run_result(r) -> str:
    """10.9 km · 58' · 5:22/km · 154 bpm, in the athlete's units (config.json → units)."""
    km = (r.get("distance") or 0) / 1000
    mt = r.get("moving_time") or 0
    bits = [dist_txt(km, ".1f")]
    if mt:
        bits.append(f"{round(mt / 60)}'")
        if km:
            bits.append(pace(mt / km) + PACE_U)
    if r.get("hr_med"):
        bits.append(f"{r['hr_med']} bpm")
    return " · ".join(bits)


def run_title_bits(r) -> str:
    km = (r.get("distance") or 0) / 1000
    mt = r.get("moving_time") or 0
    return f" · {dist_txt(km, '.1f')}" + (f" · {pace(mt / km)}{PACE_U}" if km and mt else "")


def clean_name(n: str) -> str:
    """A Strava name without its leading emoji (🏃 Easy 40' → Easy 40'): the calendar adds its own."""
    return re.sub(r"^[^\w(]+", "", n or "").strip() or n


# ── the events ───────────────────────────────────────────────────────────────────

def _time(x, t, dd):
    """(start datetime, minutes) for a timed event, else (None, None): a session's own `time`, then config.json →
    calendar_sync.times → <group> → <weekday>, then a goal race's `start` (races.json)."""
    kind = kind_of(t)
    hm = x.get("time") if x else None
    hm = hm or SET["times"].get(kind, {}).get(DAYS[dd.weekday()])
    if not hm and t == "race" and (g := goal_of(dd)):
        hm = g.get("start")
    if not hm or not re.fullmatch(r"\d{1,2}:\d{2}", hm):
        return None, None
    h, m = map(int, hm.split(":"))
    km = (x or {}).get("km") or 0
    mins = (x or {}).get("minutes") or {"runs": max(30, km * 6 + 10), "races": max(60, km * 5.5 + 45), "gym": 60}.get(kind, 90)
    return datetime(dd.year, dd.month, dd.day, h, m, tzinfo=LOCAL_TZ), int(-(-mins // 15) * 15)


def events():
    """Every event from the plan's first week to its end or the last goal race, whichever is later."""
    weeks = PLAN.get("weeks", [])
    if not weeks:
        return []
    today = date.fromisoformat(UPDATED)  # the last day with data: a day after it is still to come (as on the overview)
    first = date.fromisoformat(weeks[0]["start"])
    last = max([date.fromisoformat(weeks[-1]["start"]) + timedelta(days=6)]
               + [date.fromisoformat(g["date"]) for g in RACES_DOC["goals"] if g.get("status") != "done"])
    include = set(SET["include"])
    out = []
    dd = first
    while dd <= last:
        w = plan_week(dd - timedelta(days=dd.weekday()))
        days = week_days(w) if w else {d: [] for d in DAYS}
        raw = days[DAYS[dd.weekday()]]
        planned = [race_day_note(x, dd) for x in raw if x["t"] != "rest"] + goal_race_items(dd, raw)
        items = day_items(dd, planned, today) if dd <= today else [(x["t"], "", "todo", "", None, None, None) for x in planned]
        matched = [x for x in planned if x["t"] in RUN_SESSIONS or x["t"] in TEAM or x["t"] in ("legs", "gym")]
        runs = [r for r in RUNS if day(r) == dd]
        ri, slots = 0, {}
        for i, it in enumerate(items):
            t, _, state, _, line, url, _ = it
            state = state.split()[0]  # "done hot" → done
            x = matched[i] if i < len(matched) else None
            if kind_of(t) not in include:
                if t in RUN_SESSIONS and state == "done" or x is None and t in ("run", "race"):
                    ri += 1
                continue
            group = "run" if t in RUN_SESSIONS else t
            if x is None:  # done, not planned: its own event, keyed by the activity where known
                group = "x" + re.sub(r"\W", "", t)
            n = slots.get(group, 0)
            slots[group] = n + 1
            run = None
            if (t in RUN_SESSIONS and state == "done") or (x is None and t in ("run", "race")):
                run = runs[ri] if ri < len(runs) else None
                ri += 1
            out.append(event(dd, f"{dd.isoformat()}-{group}-{n}@{DOMAIN}", t, state, x, line, url, run, w))
        dd += timedelta(days=1)
    return out


def event(dd, uid, t, state, x, line, url, run, w):
    desc = []
    if x is not None:
        name, summary = session_name(x, dd)
        steps = session_steps(x)
        title = f"{MARK[state]}{icon_of(t)} {name}"
        if state == "done" and run:
            title += run_title_bits(run)
            desc += [f"✓ Done: {run_result(run)}", clean_name(run.get("name", "")), ""]
        elif state == "done" and line:
            desc += [f"✓ Done: {line}", ""]
        elif state == "miss":
            desc += ["✗ Not done", ""]
        elif state == "moved":
            desc += ["↷ Done another day this week", ""]
        desc.append(summary)
        if steps:
            desc += [RULE, *steps, RULE]
        if tg := targets(x, name):
            desc.append(tg)
        if t == "race" and (g := goal_of(dd)):
            desc += [f"Target: {g['target']}" if g.get("target") else "", _plain(g.get("summary", "")), "", _plain(g.get("plan", ""))]
        if desc and desc[-1] != "":
            desc.append("")
        desc += week_context(w)
    else:  # an unplanned activity
        if run:
            nm = clean_name(run.get("name") or "Run")
            title = f"✓ {icon_of(t)} {nm}{run_title_bits(run)}"
            desc += [f"✓ Done (not planned): {run_result(run)}"]
        else:
            title = f"✓ {icon_of(t)} {(line or t).split(' · ')[0]}"
            desc += [f"✓ Done (not planned): {line or t}"]
    if url:
        desc += ["", f"Activity: {url}"]
    if SET["url"]:
        desc += [f"Plan: {SET['url'].rstrip('/')}/plan.html"]
    start, minutes = _time(x, t, dd)
    return {"uid": uid, "date": dd.isoformat(), "start": start.isoformat() if start else None, "minutes": minutes,
            "title": title, "description": "\n".join(desc).strip(), "url": url or "", "kind": kind_of(t), "state": state}


# ── state: SEQUENCE and when each event last changed ──────────────────────────────

def digest(e) -> str:
    return hashlib.sha256(json.dumps([e[k] for k in ("date", "start", "minutes", "title", "description", "url")],
                                     ensure_ascii=False).encode()).hexdigest()[:16]


def with_state(evs, now=None):
    """Adds seq and modified to each event from data/calendar_state.json, and returns (events, changes, new state).
    changes = {"new": [uid], "changed": [uid], "gone": [uid]}."""
    now = (now or datetime.now(timezone.utc)).strftime("%Y%m%dT%H%M%SZ")
    old = read_state().get("events", {})
    state, ch = {}, {"new": [], "changed": [], "gone": []}
    for e in evs:
        h, o = digest(e), old.get(e["uid"])
        if not o:
            s = {"hash": h, "seq": 0, "modified": now}
            ch["new"].append(e["uid"])
        elif o["hash"] != h:
            s = {"hash": h, "seq": o["seq"] + 1, "modified": now}
            ch["changed"].append(e["uid"])
        else:
            s = o
        state[e["uid"]] = s
        e["seq"], e["modified"] = s["seq"], s["modified"]
    ch["gone"] = [u for u in old if u not in state]
    return evs, ch, {"events": state}


def read_state() -> dict:
    return json.loads(STATE.read_text()) if STATE.exists() else {}


def write_state(part: dict):
    """Updates some keys of data/calendar_state.json and keeps the rest: `events` is this file's, each push connector keeps
    its own key (google_calendar, caldav)."""
    STATE.write_text(json.dumps({**read_state(), **part}, indent=1, ensure_ascii=False) + "\n")

# ── iCalendar (RFC 5545) ─────────────────────────────────────────────────────────

def esc(s: str) -> str:
    return s.replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace("\r\n", "\n").replace("\n", "\\n")


def fold(line: str) -> str:
    """Lines longer than 75 octets go on in the next line, which starts with a space; never inside a UTF-8 character."""
    b, out, limit = line.encode(), [], 75
    while len(b) > limit:
        cut = limit
        while cut and (b[cut] & 0xC0) == 0x80:
            cut -= 1
        out.append(b[:cut])
        b, limit = b[cut:], 74
    out.append(b)
    return "\r\n ".join(x.decode() for x in out)


def vevent(e) -> list[str]:
    lines = ["BEGIN:VEVENT", f"UID:{e['uid']}", f"DTSTAMP:{e['modified']}", f"LAST-MODIFIED:{e['modified']}", f"SEQUENCE:{e['seq']}"]
    if e["start"]:
        s = datetime.fromisoformat(e["start"]).astimezone(timezone.utc)
        lines += [f"DTSTART:{s:%Y%m%dT%H%M%SZ}", f"DTEND:{s + timedelta(minutes=e['minutes']):%Y%m%dT%H%M%SZ}"]
    else:  # all-day, and free: it doesn't block the day in the athlete's other calendars
        d = date.fromisoformat(e["date"])
        lines += [f"DTSTART;VALUE=DATE:{d:%Y%m%d}", f"DTEND;VALUE=DATE:{d + timedelta(days=1):%Y%m%d}", "TRANSP:TRANSPARENT"]
    lines += [f"SUMMARY:{esc(e['title'])}", f"DESCRIPTION:{esc(e['description'])}", f"CATEGORIES:{esc(e['kind'])}"]
    if e["url"]:
        lines.append(f"URL:{e['url']}")
    return lines + ["END:VEVENT"]


def ics(evs) -> str:
    lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//pacecraft//training plan//EN", "CALSCALE:GREGORIAN", "METHOD:PUBLISH",
             f"X-WR-CALNAME:{esc(SET['name'])}", f"X-APPLE-CALENDAR-COLOR:{SET['color']}", f"X-WR-TIMEZONE:{CFG['timezone']}",
             "REFRESH-INTERVAL;VALUE=DURATION:PT1H", "X-PUBLISHED-TTL:PT1H"]
    for e in evs:
        lines += vevent(e)
    lines.append("END:VCALENDAR")
    return "".join(fold(x) + "\r\n" for x in lines)


def main():
    evs = events()
    if not evs:
        if ICS.exists():
            ICS.unlink()
        return
    evs, ch, state = with_state(evs)
    ICS.parent.mkdir(exist_ok=True)
    ICS.write_bytes(ics(evs).encode())  # bytes: CRLF line ends kept as they are on every OS
    write_state(state)
    summary = ", ".join(f"{len(v)} {k}" for k, v in ch.items() if v) or "no changes"
    print(f"wrote {ICS.relative_to(ROOT)} ({len(evs)} events; {summary})")
    if "--list" in sys.argv:
        for e in evs:
            print(f"  {e['date']} {e['start'][11:16] if e['start'] else 'all-day'}  {e['title']}")


if __name__ == "__main__":
    main()
