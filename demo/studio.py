"""The demo athletes, picked on a page: an index with the options of demo/athletes.py (and the scenarios of
build/check_pages.py), and behind it the real pages of the athlete picked.

    python3 demo/studio.py               # http://127.0.0.1:8050/, opened in the browser; Ctrl+C stops it
    python3 demo/studio.py --port 9000 --no-open

Each athlete is built when it's picked (a couple of seconds) and kept in demo/scenarios/.studio/, the newest KEEP of them.
Reloading one of its pages after an edit to the engine builds it again, so a change shows with a reload. After an edit to
athletes.py or check_pages.py (an option, a scenario), start the studio again. Only synthetic data, only this computer.
"""

import argparse
import hashlib
import html
import json
import mimetypes
import shutil
import sys
import threading
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qsl, unquote, urlencode, urlsplit

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "build")]
import athletes  # noqa: E402
import check_pages  # noqa: E402
import guide  # noqa: E402

KEPT = athletes.SHOWN / ".studio"
KEEP = 12  # ~16 MB each
MADE = ".made.json"  # in each athlete: the engine it was built with, and what the checks every page gets said
LOADED = [(HERE / "athletes.py").read_text(), Path(check_pages.__file__).read_text()]  # as this process runs them
BUILDING = threading.Lock()
E = html.escape


def pick(query: str):
    """(scenario to start from or None, {option: answer}) from a query string; ValueError says what's wrong."""
    q = dict(parse_qsl(query))
    start = q.pop("start", None)
    if start and start not in {s.name for s in check_pages.SCENARIOS}:
        raise ValueError(f"no scenario {start!r}")
    return start, athletes.picked(f"{k}={v}" for k, v in q.items())


def query_of(start, options) -> str:
    return urlencode({**({"start": start} if start else {}), **options})


def made(start, options) -> tuple[str, list]:
    """Build that athlete unless it's there and current. Returns (its name, what's wrong with its pages)."""
    s = check_pages.custom([f"{k}={v}" for k, v in options.items()], start)
    root = KEPT / s.name
    with BUILDING:
        now = [athletes.fingerprint(), hash_of(LOADED)]
        try:
            was = json.loads((root / MADE).read_text())
        except (OSError, ValueError):
            was = {}
        if was.get("with") != now:
            print(f"making {s.name}", flush=True)
            fails = check_pages.check(s, root)
            if not athletes.first_page(root):
                shutil.rmtree(root, ignore_errors=True)
                raise athletes.DemoError("; ".join(fails))
            was = {"with": now, "fails": fails, "query": query_of(start, options)}
            (root / MADE).write_text(json.dumps(was))
            others = sorted((d for d in KEPT.iterdir() if d != root), key=lambda d: d.stat().st_mtime, reverse=True)
            for d in others[KEEP - 1:]:
                shutil.rmtree(d, ignore_errors=True)
    return s.name, was["fails"]


def hash_of(texts) -> str:
    return hashlib.sha256("\0".join(texts).encode()).hexdigest()[:16]


# ── the pages it adds ────────────────────────────────────────────────────────

CSS = """
fieldset{border:0;border-top:1px solid var(--rule);margin:0;padding:12px 0;display:grid;grid-template-columns:130px 1fr;gap:6px 14px;align-items:baseline}
legend{float:left;font-weight:600;padding:0}.opts{display:flex;flex-wrap:wrap;gap:6px}
.opts label{border:1px solid var(--rule);border-radius:8px;padding:5px 11px;font-size:14px;cursor:pointer;background:var(--card);color:var(--ink-2)}
.opts input{position:absolute;opacity:0}.opts label:hover{border-color:var(--ink-3)}
.opts label:has(:checked){border-color:var(--s1);box-shadow:0 0 0 1px var(--s1);color:var(--ink)}.opts label:has(:focus-visible){outline:2px solid var(--s1);outline-offset:3px}
.go{display:flex;gap:14px;align-items:center;flex-wrap:wrap;border-top:1px solid var(--rule);padding-top:16px}
button{font:inherit;font-weight:600;border:0;border-radius:9px;padding:9px 18px;background:var(--ink);color:var(--bg);cursor:pointer}button:disabled{opacity:.5;cursor:wait}
.sc{columns:2 320px;column-gap:14px}.sc section{break-inside:avoid;border:1px solid var(--rule);border-radius:12px;background:var(--card);padding:12px 16px;margin:0 0 14px}
.sc h3{margin:0;font-size:16px}.sc p{margin:0 0 6px}.sc ol{margin:0;padding-left:22px;font-size:14.5px}.sc li{padding:3px 0}.sc li::marker{color:var(--ink-3)}.sc .adj{float:right;font-size:12.5px;color:var(--ink-2);border:1px solid var(--rule);border-radius:7px;padding:1px 9px;text-decoration:none}.sc .adj:hover{border-color:var(--ink-3)}
.sc span{display:block;font-size:12.5px;color:var(--ink-3)}
.bad{border-left:3px solid var(--caution);background:var(--soft);padding:10px 14px;border-radius:0 10px 10px 0}
@media(max-width:560px){fieldset{grid-template-columns:1fr}}
"""
JS = """
const f=document.querySelector('form'),b=f.querySelector('button'),c=document.getElementById('cmd');
const say=()=>{const w=[...f.querySelectorAll('input:checked:not([data-own])')].map(i=>i.name+'='+i.value).join(' ');c.textContent='make show-demo WITH="'+(w||'runs=year')+'"'};
f.onchange=say;say();
const busy=on=>{b.disabled=on;b.textContent=on?'Making the pages…':'Show the pages'};
f.onsubmit=()=>busy(true);document.querySelectorAll('.sc a').forEach(a=>a.addEventListener('click',()=>busy(true)));
addEventListener('pageshow',()=>{busy(false);say()});
"""


def own_url(options: str) -> str:
    """The index with these options set ("runs=1 hr=none"), at the form."""
    return "/" + ("?" + options.replace(" ", "&") if options else "") + "#own"


def adjust(s) -> str:
    """The button that sets the options to a scenario's; nothing when the options can't say it."""
    return "" if s.options is None else f'<a class="adj" href="{E(own_url(s.options))}" title="Set the options above to this athlete">Adjust</a>'


def index_page(query="", problem="") -> str:
    try:
        _, options = pick(query)
    except ValueError as e:
        options, problem = {}, problem or str(e)
    rows = ""
    for k, (title, answers) in athletes.OPTIONS.items():
        own = next(iter(answers))
        on = options.get(k, own)
        rows += f'<fieldset><legend>{E(title)}</legend><div class="opts">' + "".join(
            f'<label><input type="radio" name="{k}" value="{a}"{" checked" if a == on else ""}{" data-own" if a == own else ""}>{E(what)}</label>'
            for a, (what, _) in answers.items()) + "</div></fieldset>"
    sc = "".join(f'<section><h3>{E(group)}</h3><p class="small">{E(what)}</p><ol>' + "".join(
        f'<li><a href="/make?start={s.name}" title="{s.name}">{E(s.title)}</a>{adjust(s)}{f"<span>{E(s.about)}</span>" if s.about else ""}</li>' for s in scenarios)
        + "</ol></section>" for group, what, scenarios in check_pages.GROUPS)
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Demo athletes · pacecraft</title><style>{guide.STANDALONE_CSS}{CSS}</style></head><body><main><p class="brand">pacecraft</p>
<h1>Demo athletes</h1><p class="lede">Pick what the athlete has and see the real pages they'd get. All the data is invented.</p>
{f'<p class="bad"><b>That one can’t be made.</b> {E(problem)}</p>' if problem else ""}
<h2 id="own">Make your own</h2><p class="sub">Change what you need, or press “Adjust” next to a ready-made athlete below to start from it.</p>
<form action="/make">{rows}<div class="go"><button>Show the pages</button><a href="/#own">Back to the full demo</a><code id="cmd"></code></div></form>
<h2>Ready-made</h2><p class="sub">From an athlete with nothing to one with everything, then the odd plans. Every page is checked on these.</p>
<div class="sc">{sc}</div>
</main><script>{JS}</script></body></html>"""


def bar(root_info: dict, fails: list) -> str:
    """The strip at the bottom of an athlete's pages: who this is, and the way back."""
    q = root_info["query"]
    what = " · ".join(next(s.title for s in check_pages.SCENARIOS if s.name == v) if k == "start" else f"{athletes.OPTIONS[k][0]}: {athletes.OPTIONS[k][1][v][0]}" for k, v in parse_qsl(q)) or "the full demo"
    start = next((s for s in check_pages.SCENARIOS if q == f"start={s.name}" and s.options is not None), None)
    change = f'<a href="{E(own_url(start.options))}">Adjust</a>' if start else ""
    warn = f'<span style="color:var(--caution)" title="{E(chr(10).join(fails))}">⚠ {len(fails)} problem{"" if len(fails) == 1 else "s"}</span>' if fails else ""
    return (f'<div style="position:fixed;left:12px;bottom:12px;z-index:99;display:flex;gap:10px;flex-wrap:wrap;max-width:calc(100vw - 24px);padding:7px 13px;border-radius:10px;'
            f'background:var(--card);border:1px solid var(--ink-3);box-shadow:0 2px 10px #0003;font-size:13px"><a href="/{E("" if not q or q.startswith("start=") else f"?{q}#own")}">← Pick another</a><span>{E(what)}</span>{change}{warn}</div>')


class Handler(BaseHTTPRequestHandler):
    def send(self, body, kind="text/html; charset=utf-8", code=200):
        body = body.encode() if isinstance(body, str) else body
        self.send_response(code)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def go(self, to):
        self.send_response(303)
        self.send_header("Location", to)
        self.send_header("Content-Length", "0")
        self.end_headers()

    def do_GET(self):
        url = urlsplit(self.path)
        path = unquote(url.path)
        if "\0" in path:
            return self.send("not here", "text/plain", 404)
        if path == "/":
            return self.send(index_page(url.query))
        if path == "/make":
            try:
                name, _ = made(*pick(url.query))
            except (ValueError, athletes.DemoError) as e:
                return self.send(index_page(url.query, str(e)), code=400)
            return self.go(f"/athlete/{name}/{athletes.first_page(KEPT / name)}")
        if path.startswith("/athlete/"):
            return self.athlete(path.removeprefix("/athlete/"))
        self.send("not here", "text/plain", 404)

    def athlete(self, rel):
        """A file of an athlete that was made: its pages (with the bar, built again if the engine changed) and assets/."""
        name, _, inside = rel.partition("/")
        f = (KEPT / name / inside).resolve()
        page = f.suffix == ".html" and f.parent == KEPT / name
        asset = f.parent == KEPT / name / "assets"
        if not (page or asset) or (KEPT / name).parent != KEPT or not (KEPT / name / MADE).is_file():
            return self.send("not here", "text/plain", 404)
        if page:
            info = json.loads((KEPT / name / MADE).read_text())
            try:
                _, fails = made(*pick(info["query"]))
            except athletes.DemoError as e:
                return self.send(index_page(info["query"], str(e)), code=500)
            if not f.is_file():
                return self.send("this athlete doesn't have that page", "text/plain", 404)
            text = f.read_text()
            i = text.rindex("</body>")
            return self.send(text[:i] + bar(info, fails) + text[i:])
        if not f.is_file():
            return self.send("not here", "text/plain", 404)
        self.send(f.read_bytes(), mimetypes.guess_type(f.name)[0] or "application/octet-stream")

    def log_message(self, *args):
        pass


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--port", type=int, default=8050)
    ap.add_argument("--no-open", action="store_true", help="don't open the browser")
    args = ap.parse_args()
    KEPT.mkdir(parents=True, exist_ok=True)
    try:
        server = ThreadingHTTPServer(("127.0.0.1", args.port), Handler)
    except OSError as e:
        sys.exit(f"port {args.port}: {e.strerror}. Another one: --port {args.port + 1}")
    url = f"http://127.0.0.1:{args.port}/"
    print(f"demo athletes on {url} (Ctrl+C stops it)", flush=True)
    if not args.no_open:
        webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
