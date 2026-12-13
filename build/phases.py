"""The plan's phases: one place that answers "what applies in this phase?" for the pages and validate.py.

A plan names its phases as it likes (plan.json → weeks[].phase). Phases(plan).get(key) always returns a complete Phase:
each field comes from the first of these that has it,

    1. the plan's own entry for the phase (phases, load_targets, leg_rx)
    2. the standard phase it says it's `like` (plan.json → phases.<key>.like), or is, when the key is a standard one
    3. the base phase's load targets, marked `assumed` so the page can say so; no leg prescription (None)

Pure: it takes the plan as a dict and reads no files.
"""

import re
from dataclasses import dataclass
from datetime import date, timedelta

# The standard phases: name, description, and share of 28-day load per bucket (TRIMP-weighted: 80% of the time easy ≈ 65% of the load)
STANDARD = {
    "base": ("Base", "Easy running, building volume", {"low": [60, 75], "high": [20, 35], "anaerobic": [0, 8]}),
    "10k": ("10K block", "10K-specific work", {"low": [50, 65], "high": [25, 35], "anaerobic": [8, 15]}),
    "half": ("Half block", "Threshold and half-marathon pace", {"low": [55, 70], "high": [25, 40], "anaerobic": [0, 10]}),
    "marathon": ("Marathon block", "Marathon-specific work", {"low": [60, 75], "high": [20, 35], "anaerobic": [0, 8]}),
}
THRESHOLD_FOCUS = ("10k", "half")  # built around threshold work: too little high aerobic load counts against the week
COLOURS = [f"var(--s{i})" for i in range(1, 7)]


@dataclass(frozen=True)
class Phase:
    key: str
    name: str
    desc: str
    like: str | None  # the standard phase it is or behaves like
    targets: dict  # {low / high / anaerobic: [from %, to %]}
    assumed: bool  # the targets are the base phase's, for want of any
    leg_rx: tuple | None  # leg day A: (heavy sets, reps, RIR = reps in reserve); None = the plan prescribes none

    @property
    def threshold_focus(self) -> bool:
        return self.like in THRESHOLD_FOCUS

    @property
    def swap_key(self) -> str:
        """Which of a team sport's swap texts applies (plan.json → swaps): "base" or "other"."""
        return "base" if self.like == "base" else "other"

    @property
    def slug(self) -> str:
        """The key as an HTML id."""
        return re.sub(r"[^\w-]+", "-", self.key)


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

    def on(self, d: date) -> Phase:
        """The phase on a day: its week's, else the first (before the plan) or the last; without a plan, base."""
        weeks = self._plan.get("weeks", [])
        if not weeks:
            return self.get("base")
        if d < date.fromisoformat(weeks[0]["start"]):
            return self.get(weeks[0]["phase"])
        week = next((w for w in weeks if timedelta(0) <= d - date.fromisoformat(w["start"]) < timedelta(days=7)), weeks[-1])
        return self.get(week["phase"])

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
