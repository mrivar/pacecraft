"""Connector: the plan → a Google Calendar of its own (docs/calendar.md → Phase 3).

refresh.py runs it after the build when `config.json → sources.calendar_out` names it: it sends the events
calendar_sync.py made (the plan's sessions, and the results of past days), only those that changed since the last push,
and deletes the ones that left the plan. It writes only to the calendar it made, never to another one.

    cd build
    python3 -m sources.google_calendar --setup     # sign in (browser), make the calendar, first push
    python3 -m sources.google_calendar             # push what changed (what refresh.py runs)
    python3 -m sources.google_calendar --status    # signed in? the calendar, events sent, changes waiting
    python3 -m sources.google_calendar --remove --yes   # delete the calendar and forget it

Sign-in: OAuth for installed apps (a loopback redirect on 127.0.0.1 with PKCE), once. The scope is
calendar.app.created: pacecraft can make calendars and change only those and their events, nothing else in the account.
The refresh token goes in ~/.config/pacecraft/google_calendar.json (readable only by you, outside the project, never
committed), or GOOGLE_CALENDAR_TOKEN in the environment, which wins (a server's env file). The calendar's id and what was
sent ({uid: hash}) are in data/calendar_state.json → google_calendar.

Events get ids pacecraft chooses (the UID in base32hex, which Google allows), so a push never searches and never
duplicates: insert, and on 409 (the id exists, maybe deleted) update; update, and on 404 insert. Stdlib only.
"""
import base64
import hashlib
import http.server
import json
import os
import secrets
import stat
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import webbrowser
from datetime import date, datetime, timedelta
from pathlib import Path

REQUIRES = 1
LABEL = "Google Calendar"
KIND = "script"
PROVIDES = {"calendar_out"}
ENV = ["GOOGLE_CLIENT_ID", "GOOGLE_CLIENT_SECRET"]
COST = "free"
OFFICIAL = True
TESTED = "sample"
SETUP = """The plan in a Google Calendar of its own, updated at every refresh, past days turned into results. Once: in
console.cloud.google.com make a project, enable the Google Calendar API, set up the OAuth consent screen (External, your
own address as a test user, then *Publish app* so the sign-in doesn't expire after 7 days), and create an OAuth client of
type Desktop app. Set its id and secret as GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET, add "calendar_out": "google_calendar"
to config.json → sources, and run `python3 -m sources.google_calendar --setup` in build/ to sign in."""

NAME = "google_calendar"
API = os.environ.get("GOOGLE_CALENDAR_API", "https://www.googleapis.com/calendar/v3")  # tests point these at a mock
TOKEN_URL = os.environ.get("GOOGLE_OAUTH_TOKEN_URL", "https://oauth2.googleapis.com/token")
AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
SCOPE = "https://www.googleapis.com/auth/calendar.app.created"
TOKEN_FILE = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "pacecraft" / "google_calendar.json"
DESCRIPTION = ("Training plan and results, kept in step by pacecraft at every refresh. Change the plan, not these events: "
               "a change made here is overwritten when the session changes.")


class Problem(Exception):
    """Something the athlete has to do (sign in again, set a key): said plainly, no traceback."""


# ── sign-in ──────────────────────────────────────────────────────────────────────

def client():
    cid, sec = os.environ.get("GOOGLE_CLIENT_ID"), os.environ.get("GOOGLE_CLIENT_SECRET")
    if not cid or not sec:
        raise Problem("GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET aren't set (docs/calendar.md → Phase 3)")
    return cid, sec


def refresh_token() -> str | None:
    if os.environ.get("GOOGLE_CALENDAR_TOKEN"):
        return os.environ["GOOGLE_CALENDAR_TOKEN"]
    return json.loads(TOKEN_FILE.read_text()).get("refresh_token") if TOKEN_FILE.exists() else None


def save_token(tok: str):
    TOKEN_FILE.parent.mkdir(parents=True, exist_ok=True)
    TOKEN_FILE.write_text(json.dumps({"refresh_token": tok, "scope": SCOPE, "saved": date.today().isoformat()}) + "\n")
    TOKEN_FILE.chmod(stat.S_IRUSR | stat.S_IWUSR)


def post_form(url, fields) -> dict:
    req = urllib.request.Request(url, data=urllib.parse.urlencode(fields).encode(), method="POST",
                                 headers={"Content-Type": "application/x-www-form-urlencoded"})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        try:
            return json.loads(e.read() or b"{}") | {"_status": e.code}
        except ValueError:
            return {"error": f"HTTP {e.code}", "_status": e.code}


def access_token() -> str:
    cid, sec = client()
    rt = refresh_token()
    if not rt:
        raise Problem("not signed in to Google Calendar: run `python3 -m sources.google_calendar --setup` in build/")
    r = post_form(TOKEN_URL, {"client_id": cid, "client_secret": sec, "refresh_token": rt, "grant_type": "refresh_token"})
    if "access_token" not in r:
        if r.get("error") == "invalid_grant":
            raise Problem("Google refused the saved sign-in (expired or revoked). Sign in again with --setup; if it keeps expiring "
                          "after 7 days, the OAuth app is still in Testing: publish it (docs/calendar.md → Phase 3)")
        raise Problem(f"Google's token endpoint said: {r.get('error_description') or r.get('error') or r}")
    return r["access_token"]


def sign_in():
    """The browser sign-in: a one-off server on 127.0.0.1 receives the code, exchanged for a refresh token (PKCE)."""
    cid, sec = client()
    verifier = secrets.token_urlsafe(64)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    state = secrets.token_urlsafe(16)
    got = {}

    class Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self):  # noqa: N802
            q = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
            if q.get("state", [""])[0] == state:
                got.update({k: v[0] for k, v in q.items()})
            ok = "code" in got
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.end_headers()
            self.wfile.write(("<p>Signed in: you can close this tab.</p>" if ok else
                              f"<p>Not signed in: {got.get('error', 'no code')}. Run the setup again.</p>").encode())

        def log_message(self, *a):
            pass

    srv = http.server.HTTPServer(("127.0.0.1", 0), Handler)
    redirect = f"http://127.0.0.1:{srv.server_port}"
    url = AUTH_URL + "?" + urllib.parse.urlencode({
        "client_id": cid, "redirect_uri": redirect, "response_type": "code", "scope": SCOPE, "state": state,
        "code_challenge": challenge, "code_challenge_method": "S256", "access_type": "offline", "prompt": "consent"})
    print(f"Sign in to Google in the browser. If it doesn't open, open this address (on a server: forward port "
          f"{srv.server_port} with ssh -L {srv.server_port}:127.0.0.1:{srv.server_port} first):\n\n{url}\n", flush=True)
    webbrowser.open(url)
    t = threading.Thread(target=lambda: [srv.handle_request() for _ in range(5) if "code" not in got and "error" not in got])
    t.start()
    t.join(timeout=300)
    srv.server_close()
    if "code" not in got:
        raise Problem(f"no sign-in received ({got.get('error', 'timed out after 5 minutes')})")
    r = post_form(TOKEN_URL, {"client_id": cid, "client_secret": sec, "code": got["code"], "code_verifier": verifier,
                              "redirect_uri": redirect, "grant_type": "authorization_code"})
    if not r.get("refresh_token"):
        raise Problem(f"Google gave no refresh token: {r.get('error_description') or r.get('error') or r}")
    save_token(r["refresh_token"])
    print(f"signed in; the sign-in is saved in {TOKEN_FILE} (only you can read it)")


# ── the API ──────────────────────────────────────────────────────────────────────

class Api:
    def __init__(self):
        self.token = access_token()

    def call(self, method, path, body=None, query=None):
        """(status, json). Retries rate limits and server errors with backoff; any other error is returned, not raised."""
        url = API + path + ("?" + urllib.parse.urlencode(query) if query else "")
        data = json.dumps(body).encode() if body is not None else None
        for attempt in range(6):
            req = urllib.request.Request(url, data=data, method=method,
                                         headers={"Authorization": f"Bearer {self.token}", "Content-Type": "application/json"})
            try:
                with urllib.request.urlopen(req, timeout=30) as r:
                    raw = r.read()
                    return r.status, json.loads(raw) if raw else {}
            except urllib.error.HTTPError as e:
                raw = e.read() or b""
                if e.code in (429, 500, 502, 503, 504) or e.code == 403 and b"ateLimitExceeded" in raw:
                    time.sleep(min(2 ** attempt, 30))
                    continue
                try:
                    return e.code, json.loads(raw) if raw else {}
                except ValueError:
                    return e.code, {"error": raw[:200].decode(errors="replace")}
            except urllib.error.URLError as e:
                if attempt == 5:
                    raise Problem(f"can't reach Google Calendar: {e.reason}") from e
                time.sleep(min(2 ** attempt, 30))
        return 429, {"error": "still rate-limited after retries"}


def gid(uid: str) -> str:
    """A Google event id from the UID: base32hex (0–9, a–v), which Google allows for ids the app chooses."""
    return base64.b32hexencode(uid.encode()).decode().rstrip("=").lower()


def body(e: dict, tz: str) -> dict:
    b = {"id": gid(e["uid"]), "summary": e["title"], "description": e["description"], "status": "confirmed",
         "extendedProperties": {"private": {"pacecraft": e["uid"]}}}
    if e["start"]:
        s = datetime.fromisoformat(e["start"])
        b["start"] = {"dateTime": s.isoformat(), "timeZone": tz}
        b["end"] = {"dateTime": (s + timedelta(minutes=e["minutes"])).isoformat(), "timeZone": tz}
        b["transparency"] = "opaque"
    else:  # all-day and free: it doesn't block the day in the athlete's other calendars
        d = date.fromisoformat(e["date"])
        b["start"], b["end"] = {"date": d.isoformat()}, {"date": (d + timedelta(days=1)).isoformat()}
        b["transparency"] = "transparent"
    if e["url"].startswith("https://"):
        b["source"] = {"title": "Activity", "url": e["url"]}
    return b


def err(code, r) -> str:
    return f"HTTP {code}: " + str((r.get("error") or {}).get("message") if isinstance(r.get("error"), dict) else r.get("error") or r)[:200]


# ── the calendar and the push ────────────────────────────────────────────────────

def ensure_calendar(api, st, cs) -> str:
    """The calendar pacecraft made: the saved one if it's still there, else a new one (named and coloured from
    config.json → calendar_sync), which starts empty, so everything is sent again."""
    cid = st.get("calendar_id")
    if cid:
        code, r = api.call("GET", f"/calendars/{urllib.parse.quote(cid)}")
        if code == 200:
            return cid
        if code not in (404, 410):
            raise Problem(f"can't read the calendar: {err(code, r)}")
        print(f"the calendar {cs.SET['name']!r} is gone from Google: making it again")
    code, r = api.call("POST", "/calendars", {"summary": cs.SET["name"], "description": DESCRIPTION, "timeZone": cs.CFG["timezone"]})
    if code != 200:
        raise Problem(f"can't make the calendar: {err(code, r)}")
    cid = r["id"]
    code, r2 = api.call("PATCH", f"/users/me/calendarList/{urllib.parse.quote(cid)}",
                        {"backgroundColor": cs.SET["color"], "foregroundColor": "#ffffff"}, {"colorRgbFormat": "true"})
    if code != 200:
        print(f"made the calendar, but its colour wasn't set ({err(code, r2)}); pick one in Google Calendar")
    st.clear()
    st.update({"calendar_id": cid, "made": date.today().isoformat(), "sent": {}})
    cs.write_state({NAME: st})
    print(f"made the calendar {cs.SET['name']!r}")
    return cid


def pending(cs, st):
    """(events, changed events, uids to delete) against what was sent. A UID that left the plan is deleted only inside the
    range the events cover (from the plan's first week), so an older plan's past weeks stay as they were."""
    evs = cs.events()
    sent = st.get("sent", {})
    hashes = {e["uid"]: cs.digest(e) for e in evs}
    first = min((e["date"] for e in evs), default="9999")
    changed = [e for e in evs if sent.get(e["uid"]) != hashes[e["uid"]]]
    gone = [u for u in sent if u not in hashes and u[:10] >= first]
    return evs, hashes, changed, gone


def push(cs, quiet=False):
    st = cs.read_state().get(NAME, {})
    api = Api()
    cid = ensure_calendar(api, st, cs)
    path = f"/calendars/{urllib.parse.quote(cid)}/events"
    evs, hashes, changed, gone = pending(cs, st)
    sent = st.setdefault("sent", {})
    tz = cs.CFG["timezone"]
    done, failed = 0, []
    for i, e in enumerate(changed):
        b = body(e, tz)
        if e["uid"] in sent:
            code, r = api.call("PUT", f"{path}/{b['id']}", b)
            if code in (404, 410):
                code, r = api.call("POST", path, b)
        else:
            code, r = api.call("POST", path, b)
            if code == 409:  # the id exists (sent before the state was lost, or deleted): update it, which also restores it
                code, r = api.call("PUT", f"{path}/{b['id']}", b)
        if code == 200:
            sent[e["uid"]] = hashes[e["uid"]]
            done += 1
        else:
            failed.append(f"{e['date']} {e['title']}: {err(code, r)}")
        if i % 20 == 19:  # a push cut short keeps what it sent
            cs.write_state({NAME: st})
    removed = 0
    for u in gone:
        code, r = api.call("DELETE", f"{path}/{gid(u)}")
        if code in (200, 204, 404, 410):
            sent.pop(u, None)
            removed += 1
        else:
            failed.append(f"delete {u}: {err(code, r)}")
    for u in [u for u in sent if u not in hashes]:  # outside the range: left in the calendar, no longer followed
        sent.pop(u)
    st["pushed"] = datetime.now().astimezone().isoformat(timespec="seconds")
    cs.write_state({NAME: st})
    if not quiet or done or removed or failed:
        print(f"Google Calendar: {done} sent, {removed} deleted, {len(evs) - len(changed)} unchanged"
              + (f", {len(failed)} failed" if failed else ""))
    for f in failed[:10]:
        print("  " + f)
    return not failed


def status(cs):
    st = cs.read_state().get(NAME, {})
    print(f"sign-in: {'saved' if refresh_token() else 'none (run --setup)'}"
          + (" (from GOOGLE_CALENDAR_TOKEN)" if os.environ.get("GOOGLE_CALENDAR_TOKEN") else f" ({TOKEN_FILE})" if TOKEN_FILE.exists() else ""))
    print(f"calendar: {st.get('calendar_id', 'not made yet')}" + (f", made {st['made']}" if st.get("made") else ""))
    _, _, changed, gone = pending(cs, st)
    print(f"events sent: {len(st.get('sent', {}))}; waiting: {len(changed)} to send, {len(gone)} to delete"
          + (f"; last push {st['pushed']}" if st.get("pushed") else ""))


def remove(cs):
    st = cs.read_state().get(NAME, {})
    if st.get("calendar_id"):
        code, r = Api().call("DELETE", f"/calendars/{urllib.parse.quote(st['calendar_id'])}")
        if code not in (200, 204, 404, 410):
            raise Problem(f"can't delete the calendar: {err(code, r)}")
        print(f"deleted the calendar {cs.SET['name']!r} from Google")
    cs.write_state({NAME: {}})
    print(f"forgot it here. The sign-in stays in {TOKEN_FILE}: delete that file, and remove access at "
          "myaccount.google.com/permissions, to undo it too")


def main():
    args = set(sys.argv[1:])
    sys.dont_write_bytecode = True
    import calendar_sync as cs  # here, not at the top: connectors.py imports every connector just to read its declaration
    try:
        if "--setup" in args:
            sign_in()
            ok = push(cs)
        elif "--status" in args:
            status(cs)
            ok = True
        elif "--remove" in args:
            if "--yes" not in args:
                raise Problem("--remove deletes the calendar and all its events from Google: add --yes")
            remove(cs)
            ok = True
        else:  # refresh.py: `google_calendar.py calendar_out`
            ok = push(cs, quiet=False)
    except Problem as e:
        print(f"Google Calendar: {e}")
        ok = False
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
