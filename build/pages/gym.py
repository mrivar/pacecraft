"""plan.html → Gym tab: what to do in the gym. The routines (strength_plans.json and the plan's leg routines), the leg
programme (plan.json → leg_rx, legs_text) and the strength plan's history. It needs no gym log: what was done is on
strength.html, which exists only once there is one."""

import re
from datetime import date
from html import escape

from .common import LEG_ROUTINES, PHASES, PLAN, STRENGTH, STRENGTH_ORDER, STRENGTH_PLANS, STRENGTH_REVIEWS, box, details, plugin_result, \
    plugin_routine, shown, table


def has_gym():
    """Is there anything for the Gym tab: a strength plan or leg routines?"""
    return bool(STRENGTH_PLANS or LEG_ROUTINES)


def routine_items(p=None):
    """Every routine on the Gym tab as {key, short, name, when, ex, intro, after}: the strength plan's (p, default the current
    one) and the plan's leg routines, in the athlete's order (strength_plans.json → order)."""
    p = p if p is not None else (STRENGTH_PLANS[-1] if STRENGTH_PLANS else {})
    items = [{"key": re.sub(r"[^a-z0-9]+", "-", name.split(" · ")[0].lower()).strip("-"), "short": name.split(" · ")[0],
              "name": name, "when": when, "ex": ex, "intro": "", "after": ""} for name, when, ex in p.get("routines", [])] + LEG_ROUTINES
    order = STRENGTH_ORDER
    return sorted(items, key=lambda r: order.index(r["key"]) if r["key"] in order else len(order))


def routine_of(variant=None, session=None):
    """The routine a gym session follows, as its key, or None: a planned leg session by its variant ("A", "B", "A + B": A
    leads), a logged session by its leg variant in the title ("Leg A · Light"), a routine's name in its title, or its focus
    (push / pull / shoulders, when a routine has that key)."""
    keys = {r["key"]: r for r in routine_items()}
    if session is not None:
        title = session.get("title") or ""
        if session.get("leg"):
            v = re.search(r"\bLegs?(?: Day)? (A ?\+ ?B|A|B)\b", title)
            variant = v.group(1) if v else None
        else:
            for k, r in keys.items():
                if re.search(rf"\b{re.escape(r['short'])}\b", title, re.I):
                    return k
            return session.get("focus") if session.get("focus") in keys else None
    if variant:
        k = "legs-b" if variant.strip() == "B" else "legs-a"
        return k if k in keys else None
    return None


def routine_link(key, text="routine →", page="plan.html"):
    """A link that opens one routine on plan.html → Gym (on that page it switches in place: ROUTINE_JS)."""
    return f'<a class="small" href="{page}#r-{key}" data-r="{key}">{text}</a>' if key else ""


def routine_rules(rules, ex_names, short):
    """The plan's rules that concern one routine, shown folded under it (all of them stay in the Rules box too)."""
    hand = short == "Handstand" or any(n.startswith("Handstand") for n in ex_names)
    tests = [(r"^<b>Handstand( progression|:)", hand),
             (r"^<b>Shoulder and wrist warning", hand or short in ("Push", "Pull", "Shoulders")),
             (r"^<b>Arms", short in ("Push", "Pull")),
             (r"^<b>Core:", short.startswith("Core"))]  # the general ones (reps, adding weight, rest, RPE) stay in the Rules box only
    return [r for r in rules if any(ok and re.search(pat, r) for pat, ok in tests)]


def routine_html(name, when, ex, intro="", after="", extra="", key=None, hidden=False):
    """One session as a card of exercise rows: name and sets × reps on one line, the note under it (side by side on wide cards).
    intro / after / extra are HTML; the rest is escaped, except a note given as {"html": …} (a link)."""
    rows = "".join(f'<li><span class="en">{escape(e)}</span><span class="sr">{escape(sr)}</span>'
                   + (f'<span class="nt">{n['html'] if isinstance(n, dict) else escape(n)}</span>' if n else "") + "</li>" for e, sr, n in ex)
    attrs = (f' id="r-{key}" data-r="{key}"' if key else "") + (" hidden" if hidden else "")
    return (f'<div class="card routine"{attrs}><h3>{escape(name)} <span class="small">· {escape(when)}</span></h3>'
            + (f'<p class="ri">{intro}</p>' if intro else "") + f'<ol class="ex">{rows}</ol>'
            + (f'<p class="ri">{after}</p>' if after else "") + extra + "</div>")


def routines_html(p):
    """The routines, phone first: a row of buttons (always the same order) picks one, the leg routines included in the same
    format; under them the week and all the rules folded. p: the current strength plan, or None (only the plan's leg routines)."""
    ul = lambda items: "<ul>" + "".join(f"<li>{x}</li>" for x in items) + "</ul>"
    prio = " &gt; ".join(f"<b>{escape(x)}</b>" if i == 0 else escape(x) for i, x in enumerate(p["priorities"])) if p and p.get("priorities") else ""
    why = {e: (a, g) for _, rows in (p or {}).get("why", []) for e, a, g in rows}
    items = routine_items(p or {})
    cards = []
    for i, r in enumerate(items):
        names = [e for e, _, _ in r["ex"]]
        extra = ""
        rr = routine_rules(p["rules"], names, r["short"]) if p else []
        if rr:
            extra += f'<details class="rr"><summary>Rules for this session ({len(rr)})</summary>{ul(rr)}</details>'
        wy = [(e, *why[e]) for e in names if e in why]
        if len(wy) >= 2:  # the core routines; a lone leg raise on Push / Shoulders needs no fold
            extra += ('<details class="rr"><summary>Why these exercises</summary><ul>'
                      + "".join(f"<li><b>{escape(e)}</b>: {escape(a)}. <i>For:</i> {escape(g)}.</li>" for e, a, g in wy) + "</ul></details>")
        # a plugin may rewrite the rows, add HTML under them and cards shown with the routine (docs/plugins.md)
        h = plugin_routine(r["key"], {k: r[k] for k in ("key", "name", "when", "ex")})
        plugin_result("plan.html", {"data": h.get("data"), "script": h.get("script")})
        cards.append(routine_html(r["name"], r["when"], h.get("ex", r["ex"]), r.get("intro", ""), h.get("after", r.get("after", "")), extra,
                                  key=r["key"], hidden=i > 0))
        cards.append(h.get("html", ""))  # the warning box when the plugin failed
        cards += [f'<div class="card routine" data-r="{r["key"]}"{" hidden" if i > 0 else ""}><h3>{escape(t)}</h3>{c}</div>' for t, c in h.get("cards", [])]
    on = ' class="on"'
    pick = "".join(f'<button data-r="{r["key"]}"{on if i == 0 else ""}>{escape(r["short"])}</button>' for i, r in enumerate(items))
    legs_note = ('<p class="small">Leg sessions: when to do them, the phases and heavy vs light weeks are in '
                 '<a href="#leg-programme">the leg programme</a> below.</p>' if leg_programme_html() else "")
    week_rules = (f"""<details class="full"><summary>The week and the rules</summary><div class="grid two">
{box("tip", "The week", ul(p["week"]))}
{box("note", "Rules", ul(p["rules"]))}
</div></details>""" if p and (p.get("week") or p.get("rules")) else "")
    return f"""{f'<p class="sub">Priorities, in order: {prio}.</p>' if prio else ""}
<span id="legs"></span><div class="toggle wrap rpick" role="tablist" aria-label="Routine">{pick}</div>
{"".join(cards)}
{legs_note}
{week_rules}"""


def leg_rx_rows():
    """The "A by phase" table, in the order of plan.json → leg_rx. Light is set by the weight rather than the feel: 4 RIR is hard to tell."""
    rows = [(p.name, *p.leg_rx) for p in map(PHASES.get, PLAN.get("leg_rx", {}))]
    return [[escape(name), f"{sets} × {reps} @ {rir} RIR", f"2 × {reps} @ 3+ RIR, heavy-day weights"] for name, sets, reps, rir in rows]


def leg_programme_html():
    """The leg programme around the leg routines: through the season, sets × reps by phase, heavy vs light, the plan's boxes
    (plan.json → legs_text, leg_rx). Empty without leg routines; each part only when the plan has it."""
    if not LEG_ROUTINES:
        return ""
    lt = PLAN.get("legs_text", {})  # plan.json → legs_text: the programme's own words (intro, phases table, light rows, boxes)
    legs = [x for x in STRENGTH if x["leg"]]
    since = date.fromisoformat(legs[0]["date"]).strftime("%b %Y") if legs else "your first leg session"
    rx = leg_rx_rows()
    parts = [
        f'<p class="sub">{lt["intro"]}</p>' if lt.get("intro") else "",
        f'<div class="card"><h3>Through the season</h3>\n{table(["Phase", "A · heavy", "B · short", "Notes"], lt["phases"])}</div>' if lt.get("phases") else "",
        ('<div class="card" id="leg-rx"><h3>A by phase: sets × reps @ RIR</h3><p class="desc">What the plan\'s leg-day labels mean. RIR = reps in reserve, '
         "the clean reps you could still do when you stop the set (3 RIR ≈ RPE 7). Light = 2 sets with the weights of the last heavy session, stopping "
         "with 3 or more clean reps left: no need to tell 3 from 4, just stay clearly away from 2.</p>\n"
         f'{table(["Phase", "Heavy", "Light"], rx)}</div>') if rx else "",
        ('<div class="card"><h3>Heavy vs light A</h3><p class="desc">Each week\'s A is marked heavy or light on the plan. Light keeps the strength while '
         f'the legs freshen up; it never builds it.</p>\n{table(["", "Heavy", "Light"], lt["light"])}</div>') if lt.get("light") else "",
        ('<div class="grid two">\n' + "".join(box(b["kind"], b["title"], b["html"].replace("{since}", since)) + "\n" for b in lt["boxes"]) + "</div>")
        if lt.get("boxes") else "",
    ]
    body = "\n".join(x for x in parts if x)
    return f'<h2 id="leg-programme">The leg programme</h2>\n{body}' if body else ""


def plan_history_html():
    """Every version of the strength plan, newest first, with a link to the strength review that set it (same date)."""
    if not STRENGTH_PLANS:
        return ""
    reviewed = {r["date"] for r in STRENGTH_REVIEWS} if shown("strength.html") else set()
    hist = table(["Set on", "Plan and what changed"], [[
        f'<span style="white-space:nowrap">{date.fromisoformat(v["date"]).strftime("%-d %b %Y")}</span>'
        + ('<br><a class="small" href="strength.html#reviews">review →</a>' if v["date"] in reviewed else ""),
        f'<b>{escape(v["summary"])}</b><ul style="margin:4px 0 0">' + "".join(f"<li>{x}</li>" for x in v["changes"]) + "</ul>"] for v in STRENGTH_PLANS[::-1]])
    return f"""<div class="card" id="plan-history"><h3>Plan history</h3>
<p class="small">Newest first: what each version changed. Every version is kept in full in <code>data/strength_plans.json</code>.</p>
{details(f"All {len(STRENGTH_PLANS)} versions" if len(STRENGTH_PLANS) > 1 else "The first version", hist)}</div>"""


def gym_tab():
    """The Gym tab's content ("" when there's nothing for it): the routines, the leg programme, the plan history."""
    if not has_gym():
        return ""
    p = STRENGTH_PLANS[-1] if STRENGTH_PLANS else None
    since = f' · since {date.fromisoformat(p["date"]).strftime("%-d %b %Y")}' if p else ""
    done = ('<p class="small">What you did in the gym, and the strength reviews, are on <a href="strength.html">Strength</a>.</p>'
            if shown("strength.html") else "")
    return f"""<h2 id="routines">Routines{since}</h2>
{routines_html(p)}
{done}
{leg_programme_html()}
{plan_history_html()}"""


# routine picker: one routine at a time, always opening on the first; #legs, #r-<key> or #<key> picks one
ROUTINE_JS = r"""
(function(){const bs=[...document.querySelectorAll('.rpick button')];if(!bs.length)return;
  const show=k=>{bs.forEach(b=>b.classList.toggle('on',b.dataset.r===k));document.querySelectorAll('.routine[data-r]').forEach(r=>r.hidden=r.dataset.r!==k)};
  bs.forEach(b=>b.onclick=()=>show(b.dataset.r));
  const go=()=>{const h=decodeURIComponent(location.hash.slice(1)),k=h==='legs'?'legs-a':h.replace(/^r-/,'');if(bs.some(b=>b.dataset.r===k))show(k)};
  document.addEventListener('click',e=>{const a=e.target.closest('a[data-r]');if(!a||!bs.some(b=>b.dataset.r===a.dataset.r))return;
    e.preventDefault();const sec=bs[0].closest('section[data-tab]');  // from another tab (a leg chip on Weeks): open Gym first
    if(sec&&sec.hidden)document.querySelector(`.tabs button[data-tab="${sec.dataset.tab}"]`)?.click();
    show(a.dataset.r);history.replaceState(null,'','#r-'+a.dataset.r);
    document.querySelector('.rpick').scrollIntoView({behavior:'smooth'})});
  addEventListener('hashchange',go);go()})();
"""
