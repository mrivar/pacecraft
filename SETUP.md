# Setup

## 1. What you need

| | Needed for | Notes |
|---|---|---|
| **Python 3.12+** | everything | standard library only |
| **An AI agent** that runs Python and calls MCP servers | pulling data, reviews | e.g. [Claude Code](https://docs.claude.com/en/docs/claude-code), Codex CLI. It reads `AGENTS.md`; the skills are in `skills/` (Claude Code finds them through `.claude/skills`) |
| **Strava account** + your **Strava archive** | your run history | Strava → Settings → My Account → *Download or Delete Your Account* → *Request your archive*. Unzip it anywhere outside this folder |
| **Strava MCP** (`https://mcp.strava.com/mcp`) | new runs after the archive | needs a Strava subscription. Without it, re-download the archive when you want to refresh |
| COROS watch + **COROS MCP** (`https://mcpeu.coros.com/mcp`) | optional: Recovery page, FIT files, training effect, pushing workouts to the watch | `modules.recovery: "coros"` |
| **Hevy Pro** + API key | optional: Strength page | Hevy → Settings → Developer; `modules.strength: "hevy"` |
| Chrome or Chromium (+ `pip install pillow`) | optional: screenshots the agent uses to check the pages | `skills/sports-refresh/scripts/shot.sh` |

Other watches: runs from any watch that syncs to Strava work. The Recovery module needs COROS for now.

## 2. Get the code

```bash
git clone https://github.com/mrivar/pacecraft.git
cd pacecraft
```

By default this folder is also your project folder: your `config.json`, `ATHLETE.md`, `data/` and the generated pages
live here and are ignored by git. To keep them elsewhere, set `SPORTS_ROOT=/path/to/your/folder`.

## 3. Environment

| Variable | What |
|---|---|
| `STRAVA_EXPORT_DIR` | the unzipped Strava archive (with `activities.csv`) |
| `SPORTS_CACHE_DIR` | an empty folder outside the repo for streams and FIT files (can grow to a few hundred MB) |
| `HEVY_API_KEY` | Hevy's API key (strength module) |
| `SPORTS_ROOT` | optional: your project folder, if not this one |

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

1. check Python, the environment variables and the MCP servers;
2. ask about you: goal races, how many days a week you run, other sports, injuries, your watch, units;
3. estimate your heart-rate zones and threshold pace from your data (or take yours), and write `config.json`
   ([docs/config.md](docs/config.md)) and `ATHLETE.md` (your context, which every review reads first);
4. pull your recent runs and build the pages for the first time.

Then ask for a first review ("how is my training going?"): with no plan yet, the run review builds one with you.

## 6. Keep it up to date

"update pacecraft" runs the `sports-upgrade` skill: it saves your current pages, pulls the new version, rebuilds and
compares (`build/check_same.py`), and tells you what changed.

## Publishing your own fork

Before pushing a fork anywhere, run `python3 build/scan_personal.py . --deny <your private list>`: it looks for
names, ids, emails, keys and coordinates. Your `data/`, `config.json` and `ATHLETE.md` are ignored by git already.
