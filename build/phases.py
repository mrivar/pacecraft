"""The plan's phases: one place that answers "what applies in this phase?" for the pages and validate.py.

A plan names its phases as it likes (plan.json → weeks[].phase). Phases(plan).get(key) always returns a complete Phase:
each field comes from the first of these that has it,

    1. the plan's own entry for the phase (phases, load_targets, leg_rx)
    2. the standard phase it says it's `like` (plan.json → phases.<key>.like), or is, when the key is a standard one
    3. the base phase's load targets, marked `assumed` so the page can say so; no leg prescription (None)

Pure: it takes the plan as a dict and reads no files.
"""

import re
from dataclasses import dataclass, replace
from datetime import date, timedelta
from itertools import groupby

# The standard phases: name, description, and share of 28-day load per bucket (TRIMP-weighted: 80% of the time easy ≈ 65% of the load).
# The shape (mostly easy, a smaller share hard) rests on research; the exact numbers are this project's rule of thumb
# (docs/coaching.md → Load balance).
STANDARD = {
    "base": ("Base", "Easy running, building volume", {"low": [60, 75], "high": [20, 35], "anaerobic": [0, 8]}),
    "10k": ("10K block", "10K-specific work", {"low": [50, 65], "high": [25, 35], "anaerobic": [8, 15]}),
    "half": ("Half block", "Threshold and half-marathon pace", {"low": [55, 70], "high": [25, 40], "anaerobic": [0, 10]}),
    "marathon": ("Marathon block", "Marathon-specific work", {"low": [60, 75], "high": [20, 35], "anaerobic": [0, 8]}),
}
# Weeks labelled so (plan.json → weeks[].label) get no verdict on their load mix: they last 7 days and the mix 28, so it
# mostly shows the training before them. What matters in them (volume down, easy runs easy) has its own checks.
UNJUDGED_WEEKS = ("taper", "recovery")
THRESHOLD_FOCUS = ("10k", "half")  # built around threshold work: too little high aerobic load counts against the week
# Points outside a target that are still fine: said ("close to target") but not flagged. The targets aren't that precise, and
# neither is the mix: an LT1 set 3 bpm off moves the low / high aerobic shares by about this much.
MARGIN = {"low": 5, "high": 5, "anaerobic": 3}
COLOURS = [f"var(--s{i})" for i in range(1, 7)]


def fine_range(bucket: str, target) -> tuple:
    """A bucket's target with MARGIN on each side, within 0–100%."""
    return max(target[0] - MARGIN[bucket], 0), min(target[1] + MARGIN[bucket], 100)


@dataclass(frozen=True)
class Phase:
    key: str
    name: str
    desc: str
    like: str | None  # the standard phase it is or behaves like
    targets: dict  # {low / high / anaerobic: [from %, to %]}
    assumed: bool  # the targets are the base phase's, for want of any
    leg_rx: tuple | None  # leg day A: (heavy sets, reps, RIR = reps in reserve); None = the plan prescribes none
    week: str = ""  # "taper" or "recovery": such a week of this phase, whose mix isn't judged (UNJUDGED_WEEKS)

    @property
    def threshold_focus(self) -> bool:
        return self.like in THRESHOLD_FOCUS

    @property
    def swap_key(self) -> str:
        """Which of a team sport's swap texts applies (plan.json → swaps): "base" or "other"."""
        return "base" if self.like == "base" else "other"

    def status(self, bucket: str, share: float) -> str:
        """A bucket's share of load (%) against its target: "ok" inside it, "near_short" / "near_over" outside by MARGIN or
        less, "short" / "over" beyond. Whole points, as the pages show them."""
        (lo, hi), (fine_lo, fine_hi), v = self.targets[bucket], fine_range(bucket, self.targets[bucket]), round(share)
        if lo <= v <= hi:
            return "ok"
        side = "short" if v < lo else "over"
        return f"near_{side}" if fine_lo <= v <= fine_hi else side

    @property
    def slug(self) -> str:
        """The key as an HTML id."""
        return re.sub(r"[^\w-]+", "-", self.key)


@dataclass(frozen=True)
class Block:
    """Weeks in a row in the same phase. A phase the plan comes back to (base → 10k → base) has a block each time."""
    phase: Phase
    weeks: list
    n: int  # which of the phase's blocks this is, from 1
    of: int

    @property
    def name(self) -> str:
        return self.phase.name + (f" ({self.n} of {self.of})" if self.of > 1 else "")

    @property
    def slug(self) -> str:
        return self.phase.slug + (f"-{self.n}" if self.n > 1 else "")


def week_kind(weeks: list, i: int) -> str:
    """"taper" or "recovery" when week i is labelled so, "taper" for the race week that ends one, else ""."""
    if weeks[i].get("label") in UNJUDGED_WEEKS:
        return weeks[i]["label"]
    return "taper" if weeks[i].get("tag") == "race" and i > 0 and week_kind(weeks, i - 1) == "taper" else ""


class Phases:
    def __init__(self, plan: dict):
        self._plan = plan

    def get(self, key: str) -> Phase:
        own = (self._plan.get("phases") or {}).get(key, {})
        like = own.get("like") or (key if key in STANDARD else None)
        name, desc, _ = STANDARD.get(key, (key[:1].upper() + key[1:], "", None))
        targets = self._targets(key) or self._targets(like)
        rx = self._plan.get("leg_rx") or {}
        rx = rx.get(key) or rx.get(like)
        return Phase(key=key, name=own.get("name", name), desc=own.get("desc", desc), like=like,
                     targets=targets or self._targets("base"), assumed=targets is None,
                     leg_rx=(rx["sets"], rx["reps"], rx["rir"]) if rx else None)

    def _targets(self, key):
        return (self._plan.get("load_targets") or {}).get(key) or (STANDARD[key][2] if key in STANDARD else None)

    def used(self) -> list[Phase]:
        """The phases the plan's weeks are in, in plan order, whether or not plan.json → phases describes them."""
        return [self.get(k) for k in dict.fromkeys(w["phase"] for w in self._plan.get("weeks", []))]

    def blocks(self) -> list[Block]:
        """The plan's blocks, in order."""
        runs = [(k, list(ws)) for k, ws in groupby(self._plan.get("weeks", []), key=lambda w: w["phase"])]
        keys = [k for k, _ in runs]
        return [Block(self.get(k), ws, keys[:i + 1].count(k), keys.count(k)) for i, (k, ws) in enumerate(runs)]

    def block_of(self, week: dict) -> Block:
        return next(b for b in self.blocks() if any(w is week for w in b.weeks))

    def on(self, d: date) -> Phase:
        """The phase on a day, saying whether it's a taper or recovery week of it; before the plan the first phase, after it
        the last; without a plan, base."""
        weeks = self._plan.get("weeks", [])
        if not weeks:
            return self.get("base")
        if d < date.fromisoformat(weeks[0]["start"]):
            return self.get(weeks[0]["phase"])
        i = next((i for i, w in enumerate(weeks) if timedelta(0) <= d - date.fromisoformat(w["start"]) < timedelta(days=7)), None)
        if i is None:
            return self.get(weeks[-1]["phase"])
        return replace(self.get(weeks[i]["phase"]), week=week_kind(weeks, i))

    def warnings(self) -> list[str]:
        """What the plan leaves open, for whoever writes it: the pages build without it, with the fallbacks above."""
        out = []
        described = self._plan.get("phases") or {}
        for p in self.used():
            if p.assumed:
                out.append(f"phase {p.key!r} has no load targets: its load is compared with the base phase's. "
                           f"Set load_targets.{p.key}, or phases.{p.key}.like to {' / '.join(STANDARD)}")
            if p.key not in described and p.key not in STANDARD:
                out.append(f"phase {p.key!r} isn't described in phases: the pages show its key as its name")
        return out
