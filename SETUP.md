# Setup

**The short way:** clone the repo, open your agent in the folder and tell it what you want. The `sports-setup` skill
walks you through everything below, starting with the slow part (the Strava archive), and keeps a setup page
(`guide.html`) showing where you are. This file is the reference, and the way to do it by hand.

## 1. What you need

**Required**: pacecraft can't work without it. **Recommended**: it works without, much better with. **Optional**: only if you use it.

| | | Needed for | Notes |
|---|---|---|---|
| **Python 3.12+** | **required** | everything | standard library only |
| **An AI agent** that runs Python and calls MCP servers | **required** | pulling data, reviews | e.g. [Claude Code](https://docs.claude.com/en/docs/claude-code), Codex CLI. It reads `AGENTS.md`; the skills are in `skills/` (Claude Code finds them through `.claude/skills`) |
| **Strava account** + your **Strava archive** (or your watch's own export, below) | **required**: one of the two | your run history | Strava → Settings → My Account → *Download or Delete Your Account* → *Request your archive* (it can take a few hours to arrive). Unzip it into `strava-export/` (step 3) |
| **Strava MCP** (`https://mcp.strava.com/mcp`) | recommended | new runs after the archive | needs a Strava subscription. Without it, new runs come from intervals.icu, COROS's MCP or a folder that fills itself ([docs/connectors.md](docs/connectors.md)), or re-download the archive now and then |
| COROS watch + **COROS MCP** (`https://mcpeu.coros.com/mcp`) | optional | Recovery page, FIT files, training effect, pushing workouts to the watch | `sources`: `coros_mcp` ([docs/connectors.md](docs/connectors.md)) |
| **intervals.icu** (free) + API key | optional | Recovery page for Garmin, Polar, Suunto, Apple Watch, Oura, WHOOP… | intervals.icu → Settings → Developer Settings; connect your watch to intervals.icu there; `sources.wellness: "intervals"` |
| **Garmin** personal API key | optional | new runs, files, Recovery for Garmin watches | Garmin Connect → Personal API → Create Key; `GARMIN_API_KEY`; `sources`: `garmin` ([docs/connectors.md](docs/connectors.md)) |
| **Polar** AccessLink client | optional | new runs (last 30 days), Recovery for Polar watches | admin.polaraccesslink.com → API client; then `python3 build/connectors.py pull polar --authorize` in a terminal; `POLAR_ACCESS_TOKEN` |
| **Hevy Pro** + API key | optional | Strength page | Hevy → Settings → Developer; `sources.strength: "hevy"` |
| Chrome or Chromium (+ `pip install pillow`) | optional | screenshots the agent uses to check the pages | `skills/sports-refresh/scripts/shot.sh` |

Any watch that syncs to Strava works for the running pages. The Recovery page comes from COROS or, for any other
watch, from intervals.icu (new). Workouts on the watch need COROS for now; Garmin through intervals.icu and importing a
watch's own export without Strava are planned. Per brand: [docs/integrations.md](docs/integrations.md).

## 2. Get the code

```bash
git clone https://github.com/mrivar/pacecraft.git
cd pacecraft
```

By default this folder is also your project folder: your `config.json`, `ATHLETE.md`, `data/` and the generated pages
live here and are ignored by git. To keep them elsewhere, set `SPORTS_ROOT=/path/to/your/folder`, or put pacecraft
inside your own project as a subfolder (e.g. a git submodule at `my-running/engine/`): with no `config.json` of its own,
the engine uses the folder above it, so `python3 engine/build/refresh.py` builds `my-running/`.

**Recommended: that second layout.** In a plain clone your plan and history are ignored by git, so they aren't backed
up. In `my-running/` with pacecraft as `engine/`, they're a git repo of their own (push it to a private remote) and
updates are a submodule update that never clashes. Setup offers to switch; any time later, "back up my data" or
`python3 build/make_project.py ../my-running` does it (it shows what it will do first; `--go` to do it).

## 3. Your Strava archive and the environment

Unzip the Strava archive into **`strava-export/`** in the project folder, so that `strava-export/activities.csv` and
`strava-export/activities/` exist (keeping `activities.zip` unextracted works too). The folder is ignored by git.
Streams and FIT files are cached in `.cache/`, also ignored. That is all most people need.

**No Strava?** Put your watch's own export in **`activity-files/`** instead: Garmin's data export as it comes, COROS's
bulk export, the Suunto app's export, or any FIT / GPX / TCX files. The next refresh finds the runs and imports them;
new runs later = new files in the same folder. What changes without Strava (no run names or shoes):
[docs/integrations.md](docs/integrations.md) → Without Strava.

Environment variables, all optional except the keys of the services you use:

| Variable | What | Default |
|---|---|---|
| `HEVY_API_KEY` | Hevy's API key | none: needed only for the strength module |
| `INTERVALS_API_KEY` | intervals.icu's API key | none: needed only for recovery from intervals.icu |
| `STRAVA_EXPORT_DIR` | the unzipped archive, if you keep it somewhere else | `strava-export/` |
| `SPORTS_CACHE_DIR` | streams and FIT files (a few hundred MB after years of runs) | `.cache/` |
| `SPORTS_ROOT` | your project folder, if not this one | this folder |

Set them where your agent can see them (shell profile, or the agent's settings: in Claude Code,
`.claude/settings.local.json` → `env`, which is ignored by git).

## 4. Connect the MCP servers

Claude Code:

```bash
claude mcp add --transport http strava https://mcp.strava.com/mcp
claude mcp add --transport http coros https://mcpeu.coros.com/mcp   # optional
```

then `/mcp` in Claude Code to sign in. Other agents: add the same URLs as HTTP MCP servers in their config.

## 5. Let the agent set you up

Tell your agent what you want: "set up pacecraft for me", or straight away "I want a plan for …" (any request in a
folder that isn't set up starts the `sports-setup` skill, and ends with what you asked for). It will:

1. welcome you, say the steps ahead, and ask for the Strava archive first (it takes Strava a few hours);
2. connect the apps you use, checking each one;
3. ask the essentials, three questions at a time with defaults: your running now, goal, races, days you can run,
   injuries, other sports, apps. Everything else gets a default you can change later ([docs/setup.md](docs/setup.md));
4. pull your recent runs from Strava and build the pages the same day (pages that need heart rate wait for the
   archive, unless your COROS watch provides it);
5. estimate your heart-rate zones and threshold pace from your runs (or take yours), and write `config.json`
   ([docs/config.md](docs/config.md)) and `ATHLETE.md` (your context, which every review reads first);
6. end with what you came for, usually a first plan (the `sports-plan` skill): you see a draft and agree it first.

When the archive arrives, tell the agent: it builds your full history and checks the zones and the plan again.
The agent opens `guide.html` in your browser: the steps and where you are. Stop any time and setup picks up where it
stopped. Once you're set up, the same page (the "?" at the top of every page) lists what you can ask the agent.

## 6. Keep it up to date

"update pacecraft" runs the `sports-upgrade` skill: it saves your current pages, pulls the new version, carries your
own changes over, rebuilds and compares (`build/check_same.py`), and tells you what changed. Your settings, data and
plugins are never touched; changes to the engine itself survive when they are logged
([docs/customising.md](docs/customising.md)). Don't edit the generated pages: the next build rewrites them.

## Publishing your own fork

Before pushing a fork anywhere, run `python3 build/scan_personal.py . --deny <your private list>`: it looks for
names, ids, emails, keys and coordinates. Your `data/`, `config.json` and `ATHLETE.md` are ignored by git already.
