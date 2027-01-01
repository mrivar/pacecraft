"""Serve the pages over HTTP, with a Refresh button in the header (server mode, docs/server.md).

    python3 serve.py                          # http://127.0.0.1:8040, this computer only
    python3 serve.py --host 0.0.0.0 --port 80 # reachable from other machines: needs PACECRAFT_TOKEN, or --no-auth
                                              # when something in front already restricts who can reach it (Tailscale)
    python3 serve.py --install [--dry-run]    # keep it running: a systemd / launchd / Task Scheduler service and an
                                              # env file for the keys (~/.config/pacecraft/<name>.env); --uninstall
    python3 serve.py --env-file PATH          # load the keys from that file first (what the service does)

For a server (a VPS, a box at home) the athlete opens now and then from anywhere. What it serves: the pages (*.html in
the project folder) and assets/, nothing else; config.json, data/, the athlete file and the cache stay private. The
header of every page shows a Refresh button when the page comes from this server (not from a file or Obsidian):

- **Refresh**: build/refresh.py, i.e. the script connectors (Hevy, intervals.icu, Garmin, Polar…), the athlete's
  extra scripts, then extract, metrics, build. No agent, no cost. Agent connectors (Strava's MCP, COROS's MCP) keep
  their last pull, and the panel says which.
- **Refresh with the agent** (opt-in, config.json → server.agent_command): runs an agent without a person present,
  told to follow skills/sports-refresh non-interactively (AGENT_PROMPT): the MCP pulls, then refresh.py. Costs what
  the agent costs; only one refresh runs at a time.

PACECRAFT_TOKEN set: every request needs HTTP basic auth with that token as the password (any user name); the browser
asks once. Behind a reverse proxy with its own sign-in, or on a private network such as Tailscale, start it with
--no-auth. Use HTTPS in front of it (Caddy, nginx, Tailscale serve) whenever it crosses the internet.

The API, all relative to the pages (works behind a proxy's sub-path):
    GET  api/status              {built, running, last: {mode: {started, finished, exit}}, modes: {…}}
    GET  api/log?mode=scripts    the newest refresh's output (its last 300 lines)
    POST api/refresh?mode=…      start one ("scripts" or "agent"); 202, or 409 when one is running. Needs the header
                                 X-Pacecraft: 1, which another site's page can't send (no cross-site posts)
    GET  api/settings            what the Settings dialog shows (settings.py → snapshot); api/settings.js, .css: the dialog
    POST api/settings            {set: {key: value}, was: {key: value}, why}: checked (400 with {errors}), refused when
                                 config.json changed meanwhile (409); else a "settings" run writes it after the git pull
                                 and rebuilds (refresh.py --rebuild). Same header. config.json → server.settings: false
                                 turns the dialog off.
config.json → server.git_sync: the project is a git repo with other copies (a laptop): pull before each refresh,
commit the project folder and push after a good one (class Git). Without pages yet (a fresh clone: they aren't in
git), the first thing it does is build them. Logs and the last runs: $SPORTS_CACHE_DIR/server/. Stdlib only.
"""

import argparse
import base64
import hmac
import ipaddress
import json
import mimetypes
import os
import platform
import secrets
import shlex
import subprocess
import sys
import threading
from datetime import datetime, timezone
from html import escape
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

sys.dont_write_bytecode = True


def read_env_file(path) -> dict:
    """KEY=VALUE lines (# comments, optional `export ` and quotes); empty values are placeholders and left out."""
    out = {}
    for line in Path(path).expanduser().read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = (x.strip() for x in line.split("=", 1))
        k = k.removeprefix("export ").strip()
        v = v[1:-1] if len(v) > 1 and v[0] == v[-1] and v[0] in "\"'" else v
        if v:
            out[k] = v
    return out


# --env-file is read before config.py, which takes the archive and cache folders from the environment
for _i, _a in enumerate(sys.argv):
    _f = sys.argv[_i + 1] if _a == "--env-file" and _i + 1 < len(sys.argv) else _a.partition("=")[2] if _a.startswith("--env-file=") else None
    if _f and Path(_f).expanduser().exists():
        os.environ.update(read_env_file(_f))

from config import CACHE_DIR, CFG, ISOLATED, ROOT  # noqa: E402
from connectors import env, refresh_steps, scripts_to_run  # noqa: E402
import settings  # noqa: E402

HERE = Path(__file__).resolve().parent
STATE_DIR = CACHE_DIR / "server"
SERVER = CFG.get("server", {})
TIMEOUT_MIN = {"scripts": 30, "agent": SERVER.get("agent_timeout_min", 45), "settings": 30}
SETTINGS_ON = SERVER.get("settings", True) is not False
LOG_LINES = 300

# The engine's folder as the agent sees it from the project folder: "engine/" when pacecraft is a submodule, "" when the
# project is the engine's own folder, its full path when SPORTS_ROOT points elsewhere.
_ENGINE = os.path.relpath(HERE.parent, ROOT)
ENGINE = "" if _ENGINE == "." else f"{HERE.parent}/" if _ENGINE.startswith("..") else _ENGINE + "/"

# What the agent is told when the pages' button starts it. No one is there to answer, so it asks nothing, and it only
# writes what a refresh writes (the skill's steps 0–7), never to the athlete's accounts.
AGENT_PROMPT = f"""Refresh this pacecraft project's data. You were started by the Refresh button of the pages served by
{ENGINE}build/serve.py, and no one is present to answer questions.

Read the athlete file and {ENGINE}AGENTS.md, then follow {ENGINE}skills/sports-refresh/SKILL.md steps 0 to 7, with these
changes:
- Ask nothing. Whatever needs the athlete (a missing key, an MCP that isn't connected, a new race's kind) is skipped
  and named in your final report. New races go into data/races.json with confirmed: false, as the skill says.
- Write only what a refresh writes: snapshots in data/snapshots/, FIT files in the cache, new races in
  data/races.json, and what {ENGINE}build/refresh.py writes. Never write to any account (no workouts to the watch, no Hevy
  routines), never change the plan, config.json or the athlete file, never run git.
- Skip the screenshots of step 8.
End with the short report of step 9."""


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class Git:
    """config.json → server.git_sync: the project is a git repo (build/make_project.py) and this server one of its
    copies. Before a refresh, pull (the plan or notes changed elsewhere, a new engine); after a good one, commit the
    project folder and push, so the other copies only pull. Only the project folder is committed (it may sit inside a
    bigger repo); a failure is written to the log and shown on the panel, never fatal."""

    def __init__(self, out):
        self.out = out

    def git(self, *args, check=True) -> subprocess.CompletedProcess:
        self.out.write(f"$ git {' '.join(args)}\n")
        self.out.flush()
        r = subprocess.run(["git", *self.ident(), *args], cwd=ROOT, stdout=self.out, stderr=subprocess.STDOUT,
                           stdin=subprocess.DEVNULL, env={**os.environ, "GIT_TERMINAL_PROMPT": "0"})
        if check and r.returncode:
            raise RuntimeError(f"git {args[0]} failed")
        return r

    def ident(self) -> list[str]:
        """A name for the commits when the server's git has none."""
        has = subprocess.run(["git", "config", "user.email"], cwd=ROOT, capture_output=True).returncode == 0
        return [] if has else ["-c", "user.name=pacecraft server", "-c", "user.email=pacecraft@localhost"]

    def pull(self) -> dict | None:
        """None when pulled (or nothing to pull); else what went wrong."""
        self.out.write("── git: pull\n")
        try:
            if subprocess.run(["git", "rev-parse", "--git-dir"], cwd=ROOT, capture_output=True).returncode:
                return {"ok": False, "say": "the project isn't a git repo (build/make_project.py)"}
            self.git("pull", "--rebase", "--autostash")
            self.git("submodule", "update", "--init", "--recursive")
        except RuntimeError as err:
            self.git("rebase", "--abort", check=False)
            return {"ok": False, "say": f"{err}: not pushed (see the log)"}
        return None

    def push(self, message: str) -> dict:
        self.out.write("── git: commit and push\n")
        try:
            self.git("add", "-A", "--", ".")
            if self.git("diff", "--cached", "--quiet", check=False).returncode == 0:
                return {"ok": True, "say": "nothing new to commit"}
            self.git("commit", "-q", "-m", message)
            if self.git("push", check=False).returncode:  # another copy pushed meanwhile: on top of it, once
                self.git("pull", "--rebase", "--autostash")
                self.git("push")
            head = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=ROOT, capture_output=True, text=True).stdout.strip()
            return {"ok": True, "say": f"pushed {head}"}
        except RuntimeError as err:
            self.git("rebase", "--abort", check=False)
            return {"ok": False, "say": f"{err}: committed here, not pushed (see the log)"}


class Jobs:
    """One refresh at a time; the last run of each mode is kept in state.json across restarts."""

    def __init__(self):
        STATE_DIR.mkdir(parents=True, exist_ok=True)
        self.lock = threading.Lock()
        self.running = None  # {"mode", "started"}
        self.path = STATE_DIR / "state.json"
        try:
            self.last = json.loads(self.path.read_text())
        except (OSError, ValueError):
            self.last = {}

    def command(self, mode: str):
        """(argv, working folder) for a mode, or None when it isn't available."""
        if mode == "scripts":
            return [sys.executable, str(HERE / "refresh.py")], HERE
        if mode == "settings":  # config.json changed: measure the runs again and rebuild, pulling nothing
            return [sys.executable, str(HERE / "refresh.py"), "--rebuild"], HERE
        cmd = SERVER.get("agent_command")
        if mode == "agent" and cmd:
            return [AGENT_PROMPT if a == "{prompt}" else a for a in cmd], ROOT
        return None

    def start(self, mode: str, before=None) -> str | None:
        """Starts a refresh in the background; returns why it can't, or None. before(log): runs after the git pull and
        before the command (the settings run writes config.json there) and returns the commit message; raising stops it."""
        cmd = self.command(mode)
        if not cmd:
            return f"no such refresh: {mode}"
        with self.lock:
            if self.running:
                return f"a refresh ({self.running['mode']}) is already running"
            self.running = {"mode": mode, "started": now()}
        threading.Thread(target=self._run, args=(mode, *cmd, before), daemon=True).start()
        return None

    def _run(self, mode, argv, cwd, before=None):
        log = STATE_DIR / f"{mode}.log"
        e = {**env(), "SPORTS_ROOT": str(ROOT), "PYTHONUNBUFFERED": "1"}
        code, git = None, None
        with log.open("w") as out:
            out.write(f"── {'settings change' if mode == 'settings' else mode + ' refresh'}, started {self.running['started']}\n")
            out.flush()
            sync = Git(out) if SERVER.get("git_sync") else None
            if sync:
                git = sync.pull()
            message = f"pacecraft: {mode} refresh {datetime.now().strftime('%Y-%m-%d %H:%M')}"
            if before and git:  # the pull failed: a change written now could clash with what the other copy has
                out.write("\n── not saved: the git pull failed (see above)\n")
                code = 1
            elif before:
                try:
                    message = before(out) or message
                except Exception as err:  # noqa: BLE001  (a conflict, a value that no longer passes: nothing is written)
                    out.write(f"\n── not saved: {err}\n")
                    code = 1
            if code is None:
                code = self._command(mode, argv, cwd, e, out)
            if sync and code == 0 and git is None:  # pulled cleanly: commit and push what the refresh changed
                git = sync.push(message)
            elif sync and git is None:
                git = {"ok": False, "say": "refresh failed, nothing pushed"}
            out.write(f"\n── finished {now()}, exit {code}" + (f" · git: {git['say']}" if git else "") + "\n")
        with self.lock:
            self.last[mode] = {"started": self.running["started"], "finished": now(), "exit": code}
            if git:
                self.last[mode]["git"] = git
            self.running = None
            self.path.write_text(json.dumps(self.last, indent=1))

    @staticmethod
    def _command(mode, argv, cwd, e, out) -> int:
        try:
            p = subprocess.Popen(argv, cwd=cwd, env=e, stdout=out, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL)
        except OSError as err:  # the agent's program isn't installed, say
            out.write(f"\n── couldn't start {argv[0]}: {err}\n")
            return 127
        try:
            return p.wait(timeout=TIMEOUT_MIN[mode] * 60)
        except subprocess.TimeoutExpired:
            p.kill()
            out.write(f"\n── stopped after {TIMEOUT_MIN[mode]} minutes\n")
            return p.wait()


def modes() -> dict:
    """What each refresh covers, for the panel: the script connectors it pulls, the agent connectors it leaves."""
    steps, _ = refresh_steps()
    scripts = [c.label + (f" ({why})" if (why := c.not_ready()) else "") for c, _ in scripts_to_run(steps)]
    if ISOLATED:  # a demo or test copy: refresh.py pulls nothing from the network (config.py → ISOLATED)
        scripts = ["the project's own files only (isolated project)"]
    agents = list(dict.fromkeys(c.label for _, c in steps if c.kind == "agent"))
    out = {"scripts": {"pulls": scripts, "leaves": agents}}
    if SERVER.get("agent_command"):
        out["agent"] = {"pulls": agents + scripts, "leaves": []}
    return out


def page_files() -> set[Path]:
    """The only files served: the pages and their assets."""
    return {p.resolve() for p in [*ROOT.glob("*.html"), *ROOT.glob("assets/*"), *ROOT.glob("assets/runs/*.js"), *ROOT.glob("assets/streets/*.js")] if p.is_file()}


class Handler(BaseHTTPRequestHandler):
    server_version = "pacecraft"
    jobs: Jobs
    token: str | None

    def log_message(self, fmt, *args):  # one line per request, without the noise of status polling
        if "api/status" not in self.path and "api/log" not in self.path:
            sys.stderr.write(f"{self.log_date_time_string()} {fmt % args}\n")

    def authorised(self) -> bool:
        if not self.token:
            return True
        h = self.headers.get("Authorization", "")
        if h.startswith("Basic "):
            try:
                pw = base64.b64decode(h[6:]).decode().partition(":")[2]
            except ValueError:
                pw = ""
            if hmac.compare_digest(pw.encode(), self.token.encode()):
                return True
        self.send_response(401)
        self.send_header("WWW-Authenticate", 'Basic realm="pacecraft", charset="UTF-8"')
        self.send_header("Content-Length", "0")
        self.end_headers()
        return False

    def send(self, code: int, body: bytes, ctype: str, extra: dict | None = None):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def json(self, code: int, obj):
        self.send(code, json.dumps(obj, ensure_ascii=False).encode(), "application/json; charset=utf-8")

    def route(self):
        u = urlsplit(self.path)
        parts = [p for p in u.path.split("/") if p]
        # the API sits next to the pages: …/api/status, whatever sub-path a proxy adds in front
        if len(parts) >= 2 and parts[-2] == "api":
            return parts[-1], parse_qs(u.query), None
        return None, None, "/".join(parts) or "index.html"

    def do_GET(self):
        if not self.authorised():
            return
        api, q, rel = self.route()
        if api == "status":
            idx = ROOT / "index.html"
            built = datetime.fromtimestamp(idx.stat().st_mtime, timezone.utc).isoformat(timespec="seconds") if idx.exists() else None
            return self.json(200, {"built": built, "running": self.jobs.running, "last": self.jobs.last, "modes": modes(),
                                   "settings": SETTINGS_ON})
        if api in ("settings", "settings.js", "settings.css"):
            if not SETTINGS_ON:
                return self.send(404, b"", "text/plain")
            if api == "settings":
                return self.json(200, settings.snapshot())
            kind = "javascript" if api.endswith(".js") else "css"
            return self.send(200, (HERE / f"settings_ui.{api.rsplit('.', 1)[1]}").read_bytes(), f"text/{kind}; charset=utf-8")
        if api == "log":
            mode = (q.get("mode") or ["scripts"])[0]
            log = STATE_DIR / f"{mode}.log"
            if mode not in TIMEOUT_MIN or not log.exists():
                return self.send(404, b"", "text/plain")
            lines = log.read_text(errors="replace").splitlines()[-LOG_LINES:]
            return self.send(200, "\n".join(lines).encode(), "text/plain; charset=utf-8")
        if api:
            return self.send(404, b"", "text/plain")
        path = (ROOT / rel).resolve()
        if rel == "index.html" and not path.exists() and self.jobs.running:
            return self.send(503, b"The pages are being built: reload in a minute.", "text/plain; charset=utf-8",
                             {"Retry-After": "30"})
        if path not in page_files():  # data/, config.json, the athlete file… are never served
            return self.send(404, b"Not found", "text/plain")
        ctype = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
        if ctype.startswith("text/") or ctype.endswith("javascript"):
            ctype += "; charset=utf-8"
        self.send(200, path.read_bytes(), ctype)

    do_HEAD = do_GET

    def do_POST(self):
        if not self.authorised():
            return
        api, q, _ = self.route()
        if api not in ("refresh", "settings") or (api == "settings" and not SETTINGS_ON):
            return self.send(404, b"", "text/plain")
        if self.headers.get("X-Pacecraft") != "1":  # a custom header: other sites' pages can't send it
            return self.json(403, {"error": "missing X-Pacecraft header"})
        if api == "settings":
            return self.save_settings()
        why = self.jobs.start((q.get("mode") or ["scripts"])[0])
        if why:
            return self.json(409 if "running" in why else 400, {"error": why})
        self.json(202, {"running": self.jobs.running})


    def save_settings(self):
        """The Settings dialog's Save: check now (so the dialog can show what's wrong), write after the git pull."""
        try:
            n = int(self.headers.get("Content-Length") or 0)
            body = json.loads(self.rfile.read(n)) if 0 < n <= 65536 else None
            new, was, why = body["set"], body["was"], str(body.get("why") or "")[:500]
            assert isinstance(new, dict) and isinstance(was, dict) and new
        except (ValueError, KeyError, TypeError, AssertionError):
            return self.json(400, {"error": "expected {set: {key: value}, was: {key: value}, why}"})
        cfg = settings.read()
        moved = [k for k in new if k in settings.BY_KEY and settings.value(cfg, k) != was.get(k)]
        if moved:
            return self.json(409, {"error": "config.json changed since the dialog opened: reopen it", "keys": moved})
        _, errs = settings.check_changes(new, was)
        if errs:
            return self.json(400, {"errors": errs})
        why_not = self.jobs.start("settings", before=lambda out: settings.summary(settings.apply(new, was, why, out)))
        if why_not:
            return self.json(409, {"error": why_not})
        self.json(202, {"running": self.jobs.running})


# ── --install: keep it running with the system's own service manager ──────────────────────────────────────────

def env_dir() -> Path:
    if os.name == "nt":
        return Path(os.environ.get("APPDATA", Path.home())) / "pacecraft"
    return Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "pacecraft"


def wanted_env(token: bool) -> list[tuple[str, str]]:
    """(key, comment) for the env file: the token, the folders and every key this project's script connectors read."""
    steps, _ = refresh_steps()
    keys = [("PACECRAFT_TOKEN", "the password of the pages (any user name); empty with --no-auth")] if token else []
    keys += [("STRAVA_EXPORT_DIR", "the Strava archive, when it isn't strava-export/ in the project"),
             ("SPORTS_CACHE_DIR", "the stream and FIT cache, when it isn't .cache/ in the project"),
             ("PATH", "where git and the agent are found (a service starts with a short PATH): this shell's at --install")]
    for c, _ in scripts_to_run(steps):
        keys += [(k, f"{c.label}") for k in c.env]
    return list(dict.fromkeys(keys))


def write_env_file(path: Path, token: bool) -> list[str]:
    """Creates or completes the env file (mode 600): new keys are added, from this shell's environment when set; the
    values already there are never changed. Returns the keys still empty."""
    have = read_env_file(path) if path.exists() else {}
    known = path.read_text() if path.exists() else (
        f"# pacecraft server for {ROOT}: keys for build/serve.py and the connectors.\n"
        "# Never commit this file. Add here any key your own refresh scripts (config.json → refresh) need.\n")
    lines = []
    for k, why in wanted_env(token):
        if k in have or f"\n{k}=" in "\n" + known:
            continue
        v = os.environ.get(k, "") or (secrets.token_urlsafe(24) if k == "PACECRAFT_TOKEN" else "")
        lines.append(f"# {why}\n{k}={v}")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(known.rstrip("\n") + "\n" + "".join(f"{x}\n" for x in lines))
    path.chmod(0o600)
    have = read_env_file(path)
    return [k for k, _ in wanted_env(token) if k not in have and k not in ("STRAVA_EXPORT_DIR", "SPORTS_CACHE_DIR", "PATH")]


def service_files(name: str, argv: list[str], system: str) -> tuple[Path, str, list[str]]:
    """(where, what, the commands that start it) for systemd (Linux), launchd (macOS) or Task Scheduler (Windows)."""
    logs = STATE_DIR / "serve.log"
    if system == "systemd":
        where = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "systemd/user" / f"{name}.service"
        quoted = " ".join('"' + a.replace('"', '\\"') + '"' for a in argv)
        text = (f"[Unit]\nDescription=pacecraft pages ({ROOT})\nAfter=network-online.target\nWants=network-online.target\n\n"
                f"[Service]\nWorkingDirectory={ROOT}\nExecStart={quoted}\nRestart=on-failure\nRestartSec=5\n\n"
                "[Install]\nWantedBy=default.target\n")
        return where, text, ["systemctl --user daemon-reload", f"systemctl --user enable --now {name}",
                             "loginctl enable-linger \"$USER\"   # keeps it running when you're logged out (a server)",
                             f"journalctl --user -u {name} -f   # its output"]
    if system == "launchd":
        label = f"org.pacecraft.{name}"
        where = Path.home() / "Library/LaunchAgents" / f"{label}.plist"
        args = "".join(f"<string>{escape(a)}</string>" for a in argv)
        text = ('<?xml version="1.0" encoding="UTF-8"?>\n<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" '
                '"http://www.apple.com/DTDs/PropertyList-1.0.dtd">\n<plist version="1.0"><dict>\n'
                f"<key>Label</key><string>{label}</string>\n<key>ProgramArguments</key><array>{args}</array>\n"
                f"<key>WorkingDirectory</key><string>{escape(str(ROOT))}</string>\n<key>RunAtLoad</key><true/>\n<key>KeepAlive</key><true/>\n"
                f"<key>StandardOutPath</key><string>{escape(str(logs))}</string>\n<key>StandardErrorPath</key><string>{escape(str(logs))}</string>\n"
                "</dict></plist>\n")
        return where, text, [f"launchctl bootstrap gui/$(id -u) {shlex.quote(str(where))}",
                             f"tail -f {shlex.quote(str(logs))}   # its output"]
    where = env_dir() / f"{name}.cmd"
    text = f'@echo off\r\ncd /d "{ROOT}"\r\n' + " ".join(f'"{a}"' for a in argv) + f' >> "{logs}" 2>&1\r\n'
    return where, text, [f'schtasks /Create /TN {name} /SC ONLOGON /TR "\\"{where}\\"" /F',
                         f"schtasks /Run /TN {name}"]


def stop_commands(name: str, system: str, where: Path) -> list[str]:
    return {"systemd": [f"systemctl --user disable --now {name}"],
            "launchd": [f"launchctl bootout gui/$(id -u) {shlex.quote(str(where))}"]}.get(system, [f"schtasks /Delete /TN {name} /F"])


def install(args) -> int:
    system = args.system or {"Linux": "systemd", "Darwin": "launchd", "Windows": "windows"}.get(platform.system())
    if not system:
        sys.exit(f"--install doesn't know {platform.system()}: pass --system systemd, launchd or windows")
    env_file = Path(args.env_file).expanduser() if args.env_file else env_dir() / f"{args.name}.env"
    argv = [sys.executable, str(Path(__file__).resolve()), "--env-file", str(env_file), "--host", args.host,
            "--port", str(args.port), *(["--no-auth"] if args.no_auth else [])]
    where, text, start = service_files(args.name, argv, system)
    if args.uninstall:
        print("Stop it, then delete the service file (the env file, with the keys, stays):")
        print("\n".join(f"  {c}" for c in stop_commands(args.name, system, where)))
        if where.exists() and not args.dry_run:
            where.unlink()
            print(f"deleted {where}")
        return 0
    if args.dry_run:
        print(f"── {where}\n{text}\n── then:\n" + "\n".join(start))
        return 0
    empty = write_env_file(env_file, token=not args.no_auth)
    where.parent.mkdir(parents=True, exist_ok=True)
    where.write_text(text)
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    print(f"wrote {where}\nkeys: {env_file} (only you can read it)" + (f"; still empty: {', '.join(empty)}" if empty else ""))
    if not args.no_auth:
        print(f"the password of the pages is PACECRAFT_TOKEN in {env_file}")
    print("start it (and at every boot):\n" + "\n".join(f"  {c}" for c in start))
    if system == "systemd" and SERVER.get("agent_command"):
        print("the agent refresh runs under the service: its sign-in and MCP servers must work for this user without you")
    return 0


def loopback(host: str) -> bool:
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return host == "localhost"


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--host", default=SERVER.get("host", "127.0.0.1"))
    ap.add_argument("--port", type=int, default=SERVER.get("port", 8040))
    ap.add_argument("--no-auth", action="store_true",
                    help="serve other machines without PACECRAFT_TOKEN (only behind a proxy with a sign-in, or Tailscale)")
    ap.add_argument("--env-file", metavar="PATH", help="KEY=VALUE lines loaded first: the token and the connectors' keys "
                    "(written by --install)")
    ap.add_argument("--print-prompt", action="store_true", help="print what the agent is told, and stop")
    g = ap.add_argument_group("keep it running (systemd on Linux, launchd on macOS, Task Scheduler on Windows)")
    g.add_argument("--install", action="store_true", help="write the service file and the env file, print how to start it")
    g.add_argument("--uninstall", action="store_true", help="print how to stop it, delete the service file")
    g.add_argument("--name", default="pacecraft", help="the service's name (one per project on a machine)")
    g.add_argument("--system", choices=["systemd", "launchd", "windows"], help="default: this machine's")
    g.add_argument("--dry-run", action="store_true", help="with --install: show the service file, write nothing")
    args = ap.parse_args()
    if args.print_prompt:
        print(AGENT_PROMPT)
        return
    if args.install or args.uninstall:
        sys.exit(install(args))
    token = os.environ.get("PACECRAFT_TOKEN") or None
    if not token and not args.no_auth and not loopback(args.host):
        sys.exit(f"Serving {args.host} would show the athlete's pages to anyone who reaches it. Set PACECRAFT_TOKEN "
                 "(a long random password; the browser asks for it once), or pass --no-auth when a proxy with a sign-in "
                 "or a private network (Tailscale) already restricts who reaches it.")
    Handler.jobs, Handler.token = Jobs(), token
    if not (ROOT / "index.html").exists():  # a fresh clone (the pages aren't in git): build them first
        print("no pages yet: building them (a plain refresh)", flush=True)
        Handler.jobs.start("scripts")
    srv = ThreadingHTTPServer((args.host, args.port), Handler)
    agent = "on" if SERVER.get("agent_command") else "off (config.json → server.agent_command)"
    print(f"pacecraft: serving {ROOT} on http://{args.host}:{args.port}/  ·  auth: {'token' if token else 'none'}  ·  "
          f"agent refresh: {agent}", flush=True)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
