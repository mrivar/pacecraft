# pacecraft

**Your own running coach: analysis pages and AI-agent skills built from your Strava, watch and gym data.**

pacecraft turns your runs (a Strava export plus new runs through the Strava MCP) into a set of self-contained HTML
pages, and keeps a training plan that an AI agent (Claude Code, Codex or any agent that can run Python and call MCP
servers) reviews and adjusts with you every week. Your data stays on your machine.

![Overview](docs/img/overview.png)

## What you get

- **Overview:** this week vs the plan, a month calendar with done / missed sessions and readiness, the latest review,
  trends.
- **Plan:** the plan week by week, how each block went, paces and zones, the rules it follows.
- **Reviews:** every weekly review (score, easy-run discipline, load mix, what changed and why) and your observations
  (pain, illness, tests).
- **Load:** a 28-day low aerobic / high aerobic / anaerobic balance against the phase's target, time per HR zone.
- **Fitness:** pace at 150 bpm over time, heart rate at fixed paces, drift on long runs, recovery between reps.
- **Races:** goal races with race-day plans and a computed race rating, pace vs distance, PRs, build-ups, trail races.
- **History:** volume by week, season and year, breaks, shoes.
- Optional: **Recovery** (HRV, resting HR, sleep from a COROS watch) and **Strength** (Hevy gym logs: plan, main lifts,
  muscle balance, set-by-set heart rate).

![Fitness](docs/img/fitness.png)

Light and dark themes, phone-friendly, metric or imperial, no external dependencies: plain Python 3.12 (standard
library only) and static pages you open in a browser.

## Try the demo

An invented athlete with a year of synthetic runs:

```bash
python3 demo/make_demo.py
SPORTS_ROOT=demo STRAVA_EXPORT_DIR=demo/export SPORTS_CACHE_DIR=demo/cache python3 build/refresh.py
# then open demo/index.html
```

## Set it up for yourself

See **[SETUP.md](SETUP.md)**. In short: install an agent, connect the Strava MCP (and the COROS one if you have a
COROS watch), download your Strava archive, then ask the agent to run the **sports-setup** skill: it asks about you,
writes your `config.json` and `ATHLETE.md`, and builds your pages.

Then, week by week:

| You say | The agent runs | What happens |
|---|---|---|
| "update my running pages" | `sports-refresh` | pulls new runs and watch data, rebuilds the pages, checks them |
| "how did the week go?" | `sports-run-review` | compares the week with the plan, adjusts the next weeks with you, pushes workouts to the watch |
| "how's the gym going?" | `sports-strength-review` | reviews strength training against the plan (Hevy) |
| "update pacecraft" | `sports-upgrade` | pulls a new version and checks your pages didn't change by accident |

## How it works

The agent only does what needs an agent: it calls the MCP servers, writes their results as JSON snapshots
(formats in `schemas/`), and makes the coaching decisions with you. Scripts do everything else
(`build/refresh.py`: validate → pull plain APIs → extract → metrics → build). The coaching method is written down in
[docs/coaching.md](docs/coaching.md); every number on the pages is defined in [docs/metrics.md](docs/metrics.md).
Agents start at [AGENTS.md](AGENTS.md).

Personal content (your own analysis, extra trackers) goes in your data and in plugins
([docs/plugins.md](docs/plugins.md)), never in the engine, so upgrades don't touch it.

Not medical advice. The plans follow common endurance-training practice (mostly easy running by heart rate, one
quality session a week, gradual load increases); listen to your body and see a professional for pain or illness.

## License

MIT
