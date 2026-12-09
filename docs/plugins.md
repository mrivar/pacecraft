# Personal content: insights and plugins

The engine holds no text about a particular athlete. Personal content reaches the pages in three ways:

1. **Data** the pages render: `plan.json` (intro, idea, rules, paces, templates), `races.json` (race plans),
   `reviews.json`, `observations.json`, `strength_plans.json`. See [data.md](data.md).
2. **Insights** (`data/insights.json`): commentary boxes `{page, slot, kind, title, html}` shown at a named place
   on a page. For text the review skills write; no code. `kind` = note / tip / warn / abs.
3. **Plugins**: Python files listed in `config.json → plugins` (paths relative to the project folder), for content
   that needs computed numbers or its own charts, or a whole personal feature.

## Slots

Pages call `slot(page, name, ctx)` wherever personal content may go; `grep -rn 'slot("' build/pages` lists them
(e.g. `races.html` → `next-races`, `endurance`, `build-ups`, `trail`; `fitness.html` → `v150-sub`, `v150-reading`,
`hr-at-pace`, `drift-sub`, `laps-note`; `recovery.html` → `hrv`, `after-sleep`; `plan.html` → `sources`). A slot shows
the insights for it first, then what each plugin returns.

## A plugin

```python
# plugins/my_notes.py
def races_endurance(ctx, api):
    box, pace = api.box, api.pace          # api = build/pages/common.py (helpers and data)
    exp = ctx["exp_m"]                      # ctx = the page function's local variables at the slot
    return box("note", "What the gap means", f"<p>Exponent {exp:.2f} …</p>")

SLOTS = {("races.html", "endurance"): races_endurance}
```

A slot function returns HTML, or `{"html": …, "data": {…}, "script": "…"}`: `data` is merged into the page's `DATA`
and `script` appended to the page's script, for a plugin's own charts (use `if($('#id'))` guards).

`ROUTINES = {routine key: fn(routine, api)}` rewrites one strength routine: `fn` gets the routine (with `hidden`) and
returns any of `{"ex": rows, "after": HTML under the rows, "cards": HTML after the card, "data", "script"}`.

Plugins are loaded on first use, after `pages.common`, so they can `from pages.common import …`. A plugin that reads
its own snapshots or data files does so itself (e.g. a pain score from a habit tracker). `ctx` keys are the page
function's variable names: they can change between engine versions, so prefer `api` helpers and data files.

Build without plugins (to see the engine alone): `SPORTS_CONFIG=<a config without plugins> python3 build/build.py`.
