"""The plugin API: the only engine names a plugin may use (docs/plugins.md). Everything else in build/ is internal and
may change without notice.

A plugin gets this module as `api` (slot functions: fn(api); routine hooks: fn(routine, api)) and may also
`from pages.api import …`. It declares the version it was written for: `REQUIRES = 1`.

VERSION goes up when a name here is removed or changes meaning (arguments, return shape, the HTML it makes), and
when a chart option listed in docs/plugins.md is removed or renamed. Adding names or options keeps it.
"""

from html import escape

from config import CFG, IMPERIAL

from .common import (D_KM as DIST_KM, DATA, HEALTH, PLAN, RACES_DOC, RUNS, STRENGTH, UPDATED, best_efforts, box, by_period,
                     card, details, dist_txt, dur, elev_txt, km_in_window, ms, pace, race_exponent, table, tiles, wt_txt)
from .races import trail_efforts

VERSION = 1

RACES = RACES_DOC["races"]
_BY_ID = {r["id"]: r for r in RUNS}


def run(run_id):
    """One run from RUNS by its id (a string), or None."""
    return _BY_ID.get(run_id)


# ── HTML: build markup with these, not with the engine's class names ──────────────────────────────────────────

def section(title, sub=""):
    """A section heading with its grey subtitle (HTML)."""
    return f'<h2>{escape(title)}</h2>\n<p class="sub">{sub}</p>\n'


def grid(*items):
    """Cards side by side (two per row on wide screens, stacked on a phone)."""
    return '<div class="grid two">\n' + "\n".join(items) + "\n</div>"


def para(html, kind=""):
    """A paragraph: kind "" plain, "sub" grey, "small" small print, "routine" the text style inside a strength routine card."""
    cls = {"": "", "sub": "sub", "small": "small", "routine": "ri"}[kind]
    return f'<p class="{cls}">{html}</p>' if cls else f"<p>{html}</p>"


def small(html):
    """Small grey text inside a line (a span; para(html, "small") for a paragraph)."""
    return f'<span class="small">{html}</span>'


def pill(html, tag=""):
    """A small rounded label; tag "" grey, or "body", "signal", "test", "trail" for the coloured ones."""
    return f'<span class="pill{f" tag-{tag}" if tag else ""}">{html}</span>'


def pick(name, items, on=None, label=""):
    """A row of tab buttons [(value, label HTML)]; the one whose value == on is selected. Buttons carry data-<name>="<value>"
    and the row the class "<name>pick", for the plugin's script (document.querySelectorAll('.<name>pick button'))."""
    buttons = "".join(f'<button data-{name}="{v}"{" class=\"on\"" if v == on else ""}>{lbl}</button>' for v, lbl in items)
    return f'<div class="toggle wrap {name}pick" role="tablist" aria-label="{escape(label)}">{buttons}</div>'


def chart(cid):
    """An empty chart box for the plugin's script to draw in (lineChart / barChart)."""
    return f'<div class="chart" id="{cid}"></div>'


__all__ = ["VERSION", "CFG", "DATA", "DIST_KM", "HEALTH", "IMPERIAL", "PLAN", "RACES", "RUNS", "STRENGTH", "UPDATED",
           "best_efforts", "by_period", "km_in_window", "race_exponent", "run", "trail_efforts",
           "dist_txt", "dur", "elev_txt", "escape", "ms", "pace", "wt_txt",
           "box", "card", "chart", "details", "grid", "para", "pick", "pill", "section", "small", "table", "tiles"]
