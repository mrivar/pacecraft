# Personal content: insights and plugins

The engine holds no text about a particular athlete. Personal content reaches the pages in three ways:

1. **Data** the pages render: `plan.json` (intro, idea, rules, paces, templates), `races.json` (race plans),
   `reviews.json`, `observations.json`, `strength_plans.json`. See [data.md](data.md).
2. **Insights** (`data/insights.json`): commentary boxes `{page, slot, kind, title, html}` shown at a named place
   on a page. For text the review skills write; no code. `kind` = note / tip / warn / abs.
3. **Plugins**: Python files listed in `config.json → plugins` (paths relative to the project folder), for content
   that needs computed numbers or its own charts, or a whole personal feature.

## Slots

`python3 build/build.py --slots` lists every page's slots. Every page has `top` (under the title and intro),
`section:<id>` at the end of each section (`<id>` = the section's anchor in the page index, e.g. `section:v150`,
`section:breaks`) and `end` (before Later on this page and Sources). Some pages add named slots inside a section (e.g. `races.html` →
`endurance`, `fitness.html` → `v150-reading`). A slot shows the insights for it first, then what each plugin returns;
an empty slot leaves the page unchanged. A slot inside a section that waits for data (docs/pages.md → Sections left
out) waits with it. A slot only marks a place: what a plugin needs, it gets from `api`.

## A plugin

```python
# plugins/my_notes.py
REQUIRES = 1                                 # the plugin API version it was written for

def races_endurance(api):
    exp = api.race_exponent("m")             # 10K best → marathon best
    if exp is None:
        return ""
    return api.box("note", "What the gap means", f"<p>Exponent {exp:.2f} …</p>")

SLOTS = {("races.html", "endurance"): races_endurance}
```

A slot function gets `api` and returns HTML, or `{"html": …, "data": {…}, "script": "…"}`: `data` is merged into the
page's `DATA` and `script` appended to the page's script, for a plugin's own charts (use `if($('#id'))` guards).

`ROUTINES = {routine key: fn(routine, api)}` rewrites one strength routine (on plan.html → Gym). `routine` = `{key, name, when, ex}`
(`ex` = `[(exercise, sets × reps, note)]`); `fn` returns any of `{"ex": rows, "after": HTML under the rows,
"cards": [(title, HTML)], "data", "script"}`. Each card is shown and hidden with its routine.

A plugin that reads its own snapshots or data files does so itself, from `api.DATA` (e.g. a pain score from a habit
tracker).

## The plugin API

`build/pages/api.py` is the contract: a plugin uses **only the names it lists** (as `api.<name>`, or
`from pages.api import …`) and **only the chart options below**. Everything else in `build/` is internal and can
change in any version. `api.VERSION` goes up when one of these is removed or changes meaning; new names and options
don't change it.

| Kind | Names |
|---|---|
| Data | `RUNS` (data/runs.json → runs), `HEALTH` (`days`, `fitness`, `fetched`), `STRENGTH` (Hevy sessions), `RACES` (races.json → races), `PLAN`, `CFG` (config.json), `DATA` (the data/ folder, a Path), `UPDATED` (date of the newest data, ISO), `IMPERIAL`, `DIST_KM` (`5k`, `10k`, `hm`, `m` → km) |
| Computed | `run(id)`, `best_efforts()` → `{key: (seconds, run)}`, `race_exponent(key)`, `km_in_window(end, weeks)` → `(runs, km)`, `trail_efforts()`, `by_period(fn, tag)` |
| Text | `pace(s_per_km)`, `dur(s)`, `dist_txt`, `elev_txt`, `wt_txt` (in the athlete's units), `ms(iso_date)` (chart x), `escape` |
| HTML | `box(kind, title, html)` (kind note / tip / warn / abs), `card(id, title, desc)` (a chart card), `chart(id)`, `grid(*items)`, `section(title, sub)`, `para(html, kind)`, `small(html)`, `pill(html, tag)`, `pick(name, items, on, label)` (tab buttons), `table(headers, rows, num_cols)`, `tiles(items)`, `details(summary, html)` |

Build markup with the HTML helpers, not with the engine's CSS class names: a class can be renamed, the helper follows.

**In a plugin's script** (it runs after the page's charts): `$(selector)`, `DATA` (what the plugin returned as
`data`), `fresh(box, draw)` (redraw a chart in place, e.g. on a tab click), and:

- `lineChart(el, opts)`: `height`, `x: {type: 'time', fmt, min, max}`, `y: {fmt, min, max, invert, ticks, title}`,
  `series: [{name, color, points: [{x, y, title, label, sub}], dots, r, line, hollow, back, noTip, label}]`,
  `hlines: [{y, text}]`, `bands: [{x0, x1, text}]`, `crosshair`, `legend`, `mr` (right margin for labels);
- `barChart(el, opts)`: `height`, `cats: [{key, label, title}]`, `series: [{name, color, values}]`,
  `y: {fmt, max, ticks}`, `hlines`;
- `fmt`: `int`, `num`, `pace`, `bpm`, `date`;
- colours: `var(--s1)` … `var(--s6)` (series), `var(--z1)` … `var(--z5)` (HR zones), `var(--good)`, `var(--warn)`,
  `var(--bad)`, `var(--ink-2)`, `var(--ink-3)`; text written by a script may use the classes `small` and `sub`.

## Examples

`examples/` holds plugins to **copy and adapt**, not plugins the engine maintains. Each follows the contract above
(`REQUIRES`, the api only), explains its choices in comments, and runs in every demo build (`demo/config.json`), so a
change to the engine that breaks one shows up there.

| Example | What it shows | Data |
|---|---|---|
| `examples/plugins/daily_score.py` | daily scores (a pain, soreness…) as bar charts with the limit line, on Recovery after Sleep | `data/scores.json` (`schemas/scores.json`): label, what it means, scale, limit, rule, how a missing day counts, the days. The agent writes it when the athlete reports a score (docs/coaching.md → Pain) |
| `examples/plugins/skill_progression.py` | a step ladder read from Hevy (handstand, pull-up…) under the strength routine of the same key: current step, the steps and tests, a chart per step against its test | `data/progressions/<name>.json` (`schemas/progression.json`); example ladder: `examples/data/progressions/handstand.json` (coaching practice, not trial-tested) |
| `examples/scripts/habitify_scores.py` | a `refresh` script: scores logged in an app (Habitify) → `data/scores.json`; the pattern for any app with an API | needs `HABITIFY_API_KEY` |

**To use one:** copy it into `plugins/` (or `scripts/`), add the path to `config.json → plugins` (or `refresh`),
write its data file, and change what this athlete needs: the page and slot, the texts, the rule. Once copied it is
the athlete's own plugin: an upgrade never changes it; the warning box and `PLUGIN PROBLEMS` tell when it needs
adapting. If several athletes end up with near-identical copies, that's the signal to turn it into a feature.

## When a plugin breaks

A plugin never stops the build, and it never disappears silently. One that declares no `REQUIRES` or another
version than `api.VERSION`, fails to load, or raises is skipped: a **"Plugin skipped"** warning box takes its place
(on each page it fills; on the overview if it didn't load), and `build.py` ends with a `PLUGIN PROBLEMS` list. The
list also names every slot a plugin or an insight uses that no longer exists. The sports-upgrade skill treats that
list as a failure to fix.

Build without plugins (to see the engine alone): `SPORTS_CONFIG=<a config without plugins> python3 build/build.py`.
