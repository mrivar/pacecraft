# Server mode: the pages on a server, with Refresh and Settings buttons

For an athlete who keeps the project on a server (a small VPS, an always-on box at home) and opens the pages from
anywhere: a phone on the way to a run, a laptop at work. `build/serve.py` serves the pages and adds a **Refresh**
button to their header, so the data can be brought up to date without opening a terminal or an agent.

Planning and reviews stay conversations with the agent (`sports-plan`, `sports-run-review`…): they need the athlete's
answers, and they write to the watch only after a yes. The server only refreshes data.

**The `sports-server` skill sets all of this up with the athlete** ("put my pages on a server"): it asks where it
will run and who needs to reach it, then follows the steps below. This doc is the reference behind it.

## What the button does

The button (a circular arrow, next to the theme switch) shows only when a page comes from `serve.py`; opened as a
file or in Obsidian the pages are unchanged. Its panel offers:

| Refresh | What runs | Covers | Cost |
|---|---|---|---|
| **Refresh** | `build/refresh.py` | the **script and files connectors** (Hevy, intervals.icu, Garmin, Polar, folders…), the athlete's extra scripts, then extract → metrics → build | none, a few seconds to a minute |
| **Refresh with the agent** (opt-in) | the agent command in `config.json → server.agent_command`, told to follow `skills/sports-refresh` without asking anything | also the **agent connectors** (Strava's MCP, COROS's MCP) | the agent's tokens; minutes |

The panel names, for each, what it pulls and what keeps its last pull. One refresh runs at a time; the page follows the
log and reloads when it's done, or shows the log when it (or its git sync) failed.

**Which to use.** With only script connectors (e.g. a watch synced to intervals.icu, Hevy), the plain Refresh is all
there is: nothing needs an agent. With MCP connectors (Strava's MCP, COROS's MCP), either turn on the agent refresh,
or let the plain one refresh the rest and pull the MCPs from a conversation now and then; the panel says which
sources were left. pacecraft has no Strava API connector: Strava's API policy forbids its data in any AI tool, a
context window included, except through Strava's own MCP ([integrations.md](integrations.md) → Why not Strava's API).

## The Settings button

Next to Refresh, a gear opens the **Settings** dialog over the page (`build/settings_ui.js` and `.css`, loaded from the
server the first time it's pressed; `build/settings.py` behind it). It changes the everyday part of `config.json`
without a terminal or an agent: heart rate (rest, max, LTHR, LT1, zones, reference HR, easy share), pace (threshold,
the paces of "HR at fixed paces"), body and recovery, shoe limits, display (units, time zone, season start, when the
day starts) and the start of three date ranges. On a phone it is a full-screen sheet: the groups as a list with their
current values, tapped into.

- **Help from the athlete's own data** where it has some: the 30-day resting HR, the highest HR of the last two years,
  the 10K races' heart rate and pace, LT1 ≈ 85% of LTHR (a rule of thumb, as on the pages), the reference HR's default
  (LT1 − 5). Each comes with a *Use* button; nothing is changed until the athlete saves.
- **Pictures for the values that are about the data:** the zones as a bar with draggable edges and LT1 marked (LT1
  and the top of Z1 are separate settings: only the three-zone model ties LT1 to a boundary), the paces over a
  histogram of the last 12 months' running (a pace with under 15 km near it is flagged: its line will be thin), the
  shoes as one bar each with the two limits as lines across them, and the date ranges over a timeline of monthly
  running with and without heart rate, each date naming the views it moves.
- **Saving:** the bar at the bottom lists the changes; *Review & save* shows each old → new with what else moves
  (LT1 re-sorts every run's easy share, the reference HR recomputes the whole trend…) and asks why (optional). The
  server checks every value, the values against each other (rest < LT1 < LTHR ≤ max, zones below max, amber below
  replace) and the schema, then, as one run like a refresh: git pull (with `git_sync`), writes `config.json`, appends
  to `data/settings_log.json`, `refresh.py --rebuild` (validate → metrics → build, nothing pulled), commit and push.
  The page follows the log and reloads. A value changed elsewhere since the dialog opened is refused, never overwritten.
- **The change log** (`data/settings_log.json`, also in the dialog) is read by the next run review, so a changed
  setting isn't taken for a change in fitness.
- **Not editable here:** sources, plugins, the athlete's extra scripts, the server's own settings, run-name patterns,
  sports, `rep_trace_from`, analyses and links. They run code or change how the data is read: by hand or by the
  agent. The server refuses any key outside `settings.py → FIELDS`, whatever a request asks.
- `config.json` is written in one fixed layout (two-space indent, anything that fits in 120 characters on one line;
  `python3 build/settings.py --format` applies it by hand). Keys keep their order.
- A page address ending in `#settings` opens the dialog, `#settings-<group>` on that group (`hr`, `pace`, `body`,
  `shoes`, `display`, `dates`, `log`).

## Where it can run

Anywhere with Python 3.12 that stays on: the same three pieces work on every host.

| Host | Keeps it running | Reached through |
|---|---|---|
| **A VPS** (any Linux with Python 3.12+, 1 GB of memory is plenty) | systemd (`serve.py --install`) | a private network, or a domain with HTTPS and the token |
| **A box at home** (Raspberry Pi, NAS with a shell, an old laptop running Linux) | systemd | a private network (no ports opened on the home router) |
| **A Mac that stays on** (a Mac mini) | launchd (`--install` writes a LaunchAgent) | a private network |
| **Windows** | Task Scheduler (`--install` writes a task; not tested yet) | a private network |
| **This computer only** | none needed: `python3 build/serve.py` when you want it | `http://127.0.0.1:8040` |

**Who can reach it.** These are health data. `serve.py` refuses to listen beyond the machine itself unless one of:

- **A private network** (`--no-auth`): [Tailscale](https://tailscale.com), ZeroTier, WireGuard… Only the athlete's
  own devices reach it and nothing is exposed to the internet: the simplest safe choice. With Tailscale, `serve.py`
  can stay on `127.0.0.1` (no flag needed) and `tailscale serve --bg 8040` publishes it to the tailnet with HTTPS, at
  `https://<machine>.<tailnet>.ts.net` (Tailscale's docs: *tailscale serve*).
- **A public address with a password**: `PACECRAFT_TOKEN` set (a long random password; `--install` makes one): every
  request then needs HTTP basic auth with it as the password (any user name); the browser asks once. Put HTTPS in
  front (Caddy, nginx, a Cloudflare tunnel), or the password travels in the clear; `serve.py` then listens on
  `127.0.0.1` and only the proxy is public.

A refresh is started with a POST carrying the header `X-Pacecraft: 1`, which another site's page can't send, so a page
elsewhere can't start one on the athlete's behalf. It serves only the pages (`*.html` in the project folder) and
`assets/`; `config.json`, `data/`, the athlete file, the archive and the cache are never served.

## Set up on a VPS, step by step

What the `sports-server` skill walks through. Commands run on the server unless they say otherwise; `~/sports` stands
for the project folder.

1. **The server.** Any provider's smallest Linux VPS is enough. Pick an image with **Python 3.12 or later** (Ubuntu
   24.04 has it; Debian 12 has 3.11, too old). Sign in over SSH with a key, make a normal user for the project (not
   root), turn on automatic security updates, and a firewall that lets in only SSH (plus 80 and 443 for the
   public-address route):

   ```bash
   sudo apt update && sudo apt install -y git python3 unattended-upgrades
   sudo ufw allow OpenSSH && sudo ufw enable        # add: sudo ufw allow 80,443/tcp   for Caddy
   ```

2. **The project.** It must be a git repo of its own (`build/make_project.py` makes one from a plain clone) pushed to a
   private remote. Give the server access with a deploy key (read-write if the server will push, step 7), then:

   ```bash
   git clone --recurse-submodules <the private repo> ~/sports
   ```

   What git doesn't carry, copy from the computer that has it (run there): the Strava archive and the stream cache,
   whose FIT files are the second-by-second data of every run pulled so far.

   ```bash
   rsync -a strava-export/ <server>:sports/strava-export/
   rsync -a .cache/ <server>:sports/.cache/        # or $SPORTS_CACHE_DIR, wherever it is
   ```

3. **The service.** `python3 engine/build/serve.py --install` (in a plain clone, `build/serve.py`). It writes:
   - the env file `~/.config/pacecraft/pacecraft.env` (readable only by you): a fresh `PACECRAFT_TOKEN`, the archive
     and cache folders, `PATH`, and every key this project's connectors read (`HEVY_API_KEY`, `INTERVALS_API_KEY`…),
     filled from the shell's environment where set. Fill in the empty ones by editing the file; never commit it.
   - the service, `~/.config/systemd/user/pacecraft.service`, and it prints the commands that start it:

   ```bash
   systemctl --user daemon-reload && systemctl --user enable --now pacecraft
   sudo loginctl enable-linger "$USER"      # keep it running with no one logged in
   journalctl --user -u pacecraft -f        # its output
   ```

   The first start builds the pages (they aren't in git); the page says so until they're ready. Pass the same
   `--host` / `--no-auth` you'll serve with: `--install --no-auth` for a private network (no token is made then).
   `--dry-run` shows the files without writing them; `--uninstall` removes the service (the env file stays).

4. **Reach it.** Either a private network: install Tailscale on the server (`curl -fsSL https://tailscale.com/install.sh | sh`,
   `sudo tailscale up`) and on the phone, then `sudo tailscale serve --bg 8040`; nothing else is opened. Or a domain:
   point its DNS at the server, install Caddy, and give it `/etc/caddy/Caddyfile`:

   ```
   sports.example.org {
       reverse_proxy 127.0.0.1:8040
   }
   ```

   Caddy fetches the HTTPS certificate itself. The token (step 3) is the password.

5. **Check it** from the phone: the pages load, the Refresh and Settings buttons are in the header, a Refresh runs and the page
   reloads with the new data. From a terminal: `curl -u x:$TOKEN https://…/api/status`.

6. **The agent refresh (optional),** for MCP sources. On the server: install the agent, sign it in for use without a
   person, add the MCP servers and sign in to them once, then set `config.json → server.agent_command`
   ([below](#settings-configjson--server)). With Claude Code: `claude setup-token` gives a long-lived sign-in for a
   subscription (`CLAUDE_CODE_OAUTH_TOKEN` in the env file), or an `ANTHROPIC_API_KEY` bills per use;
   `claude mcp add --scope user --transport http <name> <url>` adds each server, and `/mcp` in an interactive `claude`
   signs in to it (over SSH the sign-in page may need its port forwarded: `ssh -L <port>:localhost:<port> <server>`).
   Run `claude -p "$(python3 engine/build/serve.py --print-prompt)"` once by hand to see it work. Restart the service
   after changing `config.json → server`.

7. **Keep one set of data (optional): git sync.** When the athlete also keeps a copy elsewhere (a laptop where the
   agent conversations happen), set `config.json → server.git_sync: true`: before each refresh the server pulls (a
   changed plan, a new engine), after a good one it commits the project folder and pushes. The other copy only pulls.
   The server's deploy key needs write access. What git doesn't carry: see *Where the data lives* below.

## Settings (`config.json → server`)

| Key | What | Default |
|---|---|---|
| `host`, `port` | where it listens (the command line wins) | `127.0.0.1`, `8040` |
| `agent_command` | the agent refresh: the program and its arguments, `"{prompt}"` standing for the instructions. Without it, there is only the plain Refresh | none |
| `agent_timeout_min` | an agent refresh still running after this is stopped | 45 |
| `git_sync` | pull before each refresh, commit the project folder and push after a good one | `false` |
| `settings` | `false` hides the Settings button and refuses `api/settings` | `true` |

The agent runs in the project folder with the environment of `serve.py` (the env file included), and must work
**without a person present**: its sign-in and the MCP servers set up beforehand, and its permissions allowing what a
refresh needs (running Python in the project, writing `data/` and the cache, the MCPs' read tools) and nothing that
writes to an account. With Claude Code, for example:

```json
"server": {
  "agent_command": ["claude", "-p", "{prompt}",
                    "--allowedTools", "Read,Write,Edit,Glob,Grep,Bash(python3:*),Bash(cd:*),mcp__strava__*,mcp__coros__query*"]
}
```

(The MCP tool names are whatever the agent calls them; list the read-only ones. The instructions also tell the agent
not to write to accounts, change the plan or run git, but the permission list is what enforces it.) Any other agent
works the same way: a command that takes the instructions as an argument and exits when done.

## Where the data lives

Two copies that both refresh drift apart, so pick one of:

- **The server is the only copy.** Agent conversations happen there too (over SSH, with the agent installed on the
  server). Simplest; back up `data/` (and the cache) like any server data.
- **The server and a laptop, joined by git** (`git_sync`). The server refreshes and pushes; the laptop pulls before
  each conversation and pushes what the conversation changed (the plan, a review), which the server pulls at its next
  refresh. Git carries the project's inputs (snapshots, plan, reviews, races) and, depending on the project's
  `.gitignore`, the pages. It doesn't carry the **stream cache** (`.cache/` or `$SPORTS_CACHE_DIR`): new runs'
  second-by-second data stays on the server. A laptop that runs `refresh.py` itself needs the cache's `fit/` folder
  too (Syncthing, or `rsync` from the server); one that only pulls and talks to the agent can rebuild the pages with
  `build.py`.

## Logs, schedules, the API

- **Logs and the last runs**: `$SPORTS_CACHE_DIR/server/` (`scripts.log`, `agent.log`, `state.json`; `serve.log` under
  launchd and Windows).
- **A refresh on a schedule** needs no button: a cron job or systemd timer running `build/refresh.py` (or the agent
  command) does it; the panel only shows the runs it started.
- **The API**, all relative to the pages (so it works behind a proxy's sub-path):

| Call | What |
|---|---|
| `GET api/status` | `{built, running, last: {mode: {started, finished, exit, git}}, modes: {mode: {pulls, leaves}}}` |
| `GET api/log?mode=scripts` | the newest refresh's output, last 300 lines |
| `POST api/refresh?mode=scripts` or `agent` | start one: 202, 409 when one is running, 403 without `X-Pacecraft: 1` |
| `GET api/settings` | what the Settings dialog shows: groups, fields, values, hints and pictures from the data, the change log |
| `POST api/settings` | `{set: {key: value}, was: {key: value}, why}`: 202 and a `settings` run (its log: `api/log?mode=settings`); 400 `{errors}` when a value doesn't pass, 409 when `config.json` changed since (or a run is going). Same header |
