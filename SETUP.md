# Setup

## 1. What you need

| | Needed for | Notes |
|---|---|---|
| **Python 3.12+** | everything | standard library only |
| **An AI agent** that runs Python and calls MCP servers | pulling data, reviews | e.g. [Claude Code](https://docs.claude.com/en/docs/claude-code), Codex CLI. It reads `AGENTS.md`; the skills are in `skills/` (Claude Code finds them through `.claude/skills`) |
| **Strava account** + your **Strava archive** (or your watch's own export, below) | your run history | Strava → Settings → My Account → *Download or Delete Your Account* → *Request your archive* (it can take a few hours to arrive). Unzip it into `strava-export/` (step 3) |
| **Strava MCP** (`https://mcp.strava.com/mcp`) | new runs after the archive | needs a Strava subscription. Without it, re-download the archive when you want to refresh |
| COROS watch + **COROS MCP** (`https://mcpeu.coros.com/mcp`) | optional: Recovery page, FIT files, training effect, pushing workouts to the watch | `modules.recovery: "coros"` |
| **intervals.icu** (free) + API key | optional: Recovery page for Garmin, Polar, Suunto, Apple Watch, Oura, WHOOP… | intervals.icu → Settings → Developer Settings; connect your watch to intervals.icu there; `modules.recovery: "intervals"` |
| **Hevy Pro** + API key | optional: Strength page | Hevy → Settings → Developer; `modules.strength: "hevy"` |
| Chrome or Chromium (+ `pip install pillow`) | optional: screenshots the agent uses to check the pages | `skills/sports-refresh/scripts/shot.sh` |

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

Ask your agent: **"set up pacecraft for me"** (the `sports-setup` skill). It will:

1. check Python, the Strava archive and the MCP servers;
2. interview you, a few questions at a time: your running, the sports to track, your apps and devices (and which to
   connect now), goals, races, the days you can train, injuries, and how you'd like to be coached. The full list,
   and where each answer goes, is in [docs/setup.md](docs/setup.md);
3. estimate your heart-rate zones and threshold pace from your data (or take yours), and write `config.json`
   ([docs/config.md](docs/config.md)) and `ATHLETE.md` (your context, which every review reads first);
4. pull your recent runs and build the pages for the first time.

Then ask for a first review ("how is my training going?"): with no plan yet, the run review builds one with you.

## 6. Keep it up to date

"update pacecraft" runs the `sports-upgrade` skill: it saves your current pages, pulls the new version, carries your
own changes over, rebuilds and compares (`build/check_same.py`), and tells you what changed. Your settings, data and
plugins are never touched; changes to the engine itself survive when they are logged
([docs/customising.md](docs/customising.md)). Don't edit the generated pages: the next build rewrites them.

## Publishing your own fork

Before pushing a fork anywhere, run `python3 build/scan_personal.py . --deny <your private list>`: it looks for
names, ids, emails, keys and coordinates. Your `data/`, `config.json` and `ATHLETE.md` are ignored by git already.
