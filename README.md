# pacecraft

**Your own running coach: analysis pages and AI-agent skills built from your Strava, watch and gym data.**

pacecraft turns your runs into a set of static HTML pages, and keeps a training plan that an AI agent reviews and
adjusts with you every week. The agent can be Claude Code, Codex or any agent that runs Python and calls MCP servers.
Your data stays on your machine.

![The overview page: this week against the plan, readiness, and a month calendar of done and planned sessions](docs/img/overview.png)

## What you get

| Page | What it answers |
|---|---|
| **Overview** | How is this week going? This week vs the plan, a month calendar with done / missed sessions and readiness, the latest review, trends |
| **Plan** | What's next? The plan week by week, how each block went, paces and zones, the rules it follows |
| **Reviews** | What did the coach say? Every weekly review (score, easy-run discipline, load mix, what changed and why) and your observations (pain, illness, tests) |
| **Load** | Am I training the right way? A 28-day low aerobic / high aerobic / anaerobic balance against the phase's target, time per heart-rate zone |
| **Fitness** | Am I getting fitter? Pace at a fixed easy heart rate (yours, e.g. 150 bpm) over time, heart rate at fixed paces, drift on long runs, recovery between reps |
| **Races** | What can I run? Goal races with race-day plans, pace vs distance, PRs, build-ups, trail races |
| **History** | What have I done? Volume by week, season and year, breaks, shoes |
| **Recovery** *(optional)* | Am I absorbing it? HRV, resting HR and sleep against your own baseline (COROS, or any watch through intervals.icu) |
| **Strength** *(optional)* | How's the gym going? Plan, main lifts, muscle balance, set-by-set heart rate (Hevy) |

<table>
<tr>
<td width="50%"><img src="docs/img/plan.png" alt="Plan page: planned km per week by phase, and the longest run per week"></td>
<td width="50%"><img src="docs/img/reviews.png" alt="Reviews page: a weekly review with its score, runs, what went well and what to watch"></td>
</tr>
<tr>
<td><img src="docs/img/load.png" alt="Load page: the 28-day load mix against the phase's target and a verdict"></td>
<td><img src="docs/img/fitness.png" alt="Fitness page: pace at a fixed heart rate over a year, getting faster"></td>
</tr>
<tr>
<td><img src="docs/img/races.png" alt="Races page: next race with a pacing plan, bests, and race pace by distance"></td>
<td><img src="docs/img/recovery.png" alt="Recovery page: nightly HRV against its normal range, resting heart rate"></td>
</tr>
</table>

Light and dark themes, phone-friendly, metric or imperial. No external dependencies: plain Python 3.12 (standard
library only) and pages you open straight from disk.

<p align="center"><img src="docs/img/phone.png" width="560" alt="The overview on a phone, in light and dark themes"></p>

All screenshots show the demo athlete, who is invented.

## Try the demo

A made-up athlete with a year of synthetic runs, a plan, a review and a goal race. No accounts or agent needed:

```bash
git clone https://github.com/mrivar/pacecraft.git && cd pacecraft
python3 demo/make_demo.py
SPORTS_ROOT=demo python3 build/refresh.py
# then open demo/index.html in a browser
```

## Set it up for yourself

You need:

- an AI agent (e.g. [Claude Code](https://docs.claude.com/en/docs/claude-code) or Codex CLI)
- Python 3.12
- your Strava archive, unzipped into `strava-export/` (any watch that syncs to Strava works), or your watch's own
  export in `activity-files/`

Then:

1. **Get the code** and request your Strava archive (Strava → Settings → My Account → *Download or Delete Your
   Account*). It takes Strava a few hours to send it. Unzip it into `strava-export/`.
2. **Connect what you use:** the Strava MCP for new runs, the COROS MCP if you have a COROS watch, a Hevy API key if you log
   the gym there.
3. **Ask your agent: "set up pacecraft for me".** The `sports-setup` skill interviews you: the sports to track, your
   apps, goals, races, the days you can train, injuries, how you'd like to be coached. It estimates your heart-rate
   zones from your own runs, writes your `config.json` and `ATHLETE.md`, and builds your pages.

Step by step, with every option: **[SETUP.md](SETUP.md)**. What the interview asks and where each answer goes:
[docs/setup.md](docs/setup.md).

## Week by week

| You say | The agent runs | What happens |
|---|---|---|
| "update my running pages" | `sports-refresh` | pulls new runs and watch data, rebuilds the pages, checks them |
| "how did the week go?" | `sports-run-review` | compares the week with the plan, adjusts the next weeks with you, pushes workouts to the watch |
| "how's the gym going?" | `sports-strength-review` | reviews strength training against the plan (Hevy) |
| "update pacecraft" | `sports-upgrade` | pulls a new version, carries your own changes over, and checks your pages didn't change by accident |

With no plan yet, the first run review builds one with you.

## Your watch and apps

Your runs come in through Strava, so **any watch that syncs to Strava** works for every running page; without
Strava, your watch's own export works too. The extras depend on what else you connect:

| Watch | Running pages | Recovery (HRV, resting HR, sleep) | Workouts sent to the watch |
|---|---|---|---|
| COROS | ✓ | ✓ COROS MCP | ✓ COROS MCP |
| Garmin, Polar, Suunto, Apple Watch, others | ✓ | ✓ via intervals.icu (new) | Garmin: planned, via intervals.icu |

| Connection | Gives | Needs |
|---|---|---|
| Strava archive | your whole history | a Strava account |
| Strava MCP | new runs, renames, shoes | a Strava subscription (or re-download the archive) |
| COROS MCP | recovery, training effect, original files, workouts on the watch | a COROS watch |
| Hevy API | the Strength page | Hevy Pro |
| intervals.icu | recovery from Garmin, Polar, Suunto, Oura, WHOOP and more (new); workouts to Garmin (planned) | a free account |
| Activity-file folder | your history from a Garmin, COROS or Suunto export, without Strava (new) | nothing |

What each connection gives, per brand, and what's planned: [docs/integrations.md](docs/integrations.md).

## How it works

```
 MCP servers ──(agent)──► data/snapshots/*.json ──┐
 Strava archive, Hevy API ────────────────────────┼──► build/refresh.py ──► the pages (*.html)
 config.json, plan.json, races.json, reviews ─────┘
                                                       validate → pull → extract → metrics → build
```

- **The agent does only what needs an agent.** It calls the MCP servers, writes their results as JSON snapshots
  (formats in `schemas/`, checked before every build), and makes the coaching decisions with you.
- **Scripts do everything else**, the same way every time.
- **The coaching method is written down** in [docs/coaching.md](docs/coaching.md): mostly easy running by heart
  rate, one quality session a week, gradual load increases, and readiness judged against your own baseline. The skills
  follow it, so any agent coaches the same way.
- **Every number on the pages is defined** in [docs/metrics.md](docs/metrics.md).

Agents start at [AGENTS.md](AGENTS.md); the skills are in `skills/` (Claude Code finds them through `.claude/skills`).

## Make it yours

- **Settings** in `config.json` ([docs/config.md](docs/config.md)): zones, units, timezone, seasons, which modules
  and sports, run-name rules, shoe limits.
- **Your own notes, analysis and extra trackers** go in `data/` and plugins, at any section of any page, never in
  the engine, so upgrades don't touch them. When only an engine change will do, it is logged so the next upgrade
  carries it forward ([docs/customising.md](docs/customising.md)).
- **Your project can live elsewhere:** set `SPORTS_ROOT` and keep the code and your data apart.

## Docs

| | |
|---|---|
| [SETUP.md](SETUP.md) | installing, connecting, environment |
| [AGENTS.md](AGENTS.md) | instructions for any agent working in the project |
| [docs/setup.md](docs/setup.md) | the setup interview |
| [docs/pages.md](docs/pages.md) | what each page shows |
| [docs/metrics.md](docs/metrics.md) | how every number is computed |
| [docs/coaching.md](docs/coaching.md) | the coaching method the reviews follow |
| [docs/config.md](docs/config.md) | every setting |
| [docs/data.md](docs/data.md) | the data files and snapshot formats |
| [docs/integrations.md](docs/integrations.md) | every connection, what works with each watch, what's planned |
| [docs/sources.md](docs/sources.md) | how each source behaves in practice: limits and quirks |
| [docs/customising.md](docs/customising.md) | where each change goes, and how your own engine changes survive upgrades |
| [docs/plugins.md](docs/plugins.md) | extending the pages |

## Privacy

Your data, `config.json`, `ATHLETE.md` and the generated pages stay in your folder and are ignored by git. The only
outside connections are the ones you set up (Strava, COROS, Hevy) and your agent's. Before publishing a fork, run
`python3 build/scan_personal.py . --deny <your private list>`.

## Not medical advice

The plans follow common endurance-training practice. Listen to your body, and see a professional for pain or illness.

## License

[MIT](LICENSE)
