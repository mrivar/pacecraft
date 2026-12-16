---
name: sports-server
description: pacecraft skill. Say "Put my pages on a server" - Set up server mode - the pages on a VPS, an always-on box at home or a Mac, opened from the phone anywhere, with a Refresh button (plain refresh, or the agent for MCP sources). Asks where it runs and who reaches it (private network or a public address with a password), installs the service (build/serve.py --install), sets up access, the optional agent refresh and git sync, then checks it from the phone. Use when the athlete wants their pages online, on a server, reachable from anywhere, or a refresh button; or to change, move or remove that setup.
---

Set up `build/serve.py` with the athlete. **Read `docs/server.md` first**: what the button does, the hosts, the
step-by-step VPS setup, the settings, where the data lives. Then the athlete file (`ATHLETE.md`, or `config.json →
athlete_file`): their accounts, sources and any setup already noted there.

The project must be set up and build (`sports-setup` first otherwise). Nothing here writes to the athlete's data
accounts; what it changes is their server, their `config.json → server` and their git remote.

## 1. Ask (a few at a time, in plain words)

- **Where will it run?** A VPS (have one, or which provider they lean to), a box at home, a Mac that stays on, or
  only this computer. Only this computer: `python3 build/serve.py`, open `http://127.0.0.1:8040`, done (step 7).
- **Who opens it, from where?** Only them, from their own devices → a private network (Tailscale is the simplest:
  recommend it). Others too, or devices they can't install an app on → a public address: a domain, HTTPS, the token.
- **Their sources** (`python3 build/connectors.py plan`): only script connectors → the plain Refresh covers
  everything. MCP connectors (Strava, COROS) → offer the agent refresh, and say plainly that it costs the agent's
  usage per click and takes minutes; or leave the MCPs to conversations (the panel says what the plain Refresh leaves).
- **Will another copy stay in use** (a laptop where they talk to the agent)? Yes → git sync (step 6), and explain
  what it doesn't carry (`docs/server.md` → Where the data lives). No → the server is the only copy; conversations
  happen there.

## 2. The machine and the project

Follow `docs/server.md` → Set up on a VPS, steps 1–2 (a box at home or a Mac: skip the provider and firewall parts).

- Python 3.12+ on the server: check `python3 --version` before anything else.
- The project as a git repo with a private remote: if it's a plain clone, `python3 build/make_project.py <folder>`
  first (`skills/sports-setup` → step 1b), with the athlete's yes for the remote.
- The agent may not be on the server. Then give the athlete the commands to run there, a few at a time, and read back
  what they paste. Never ask for passwords, keys or tokens in the conversation: they go straight into the env file
  on the server, typed by the athlete.

## 3. The service

`python3 build/serve.py --install` with the host and auth of step 1 (`--no-auth` for a private network). Show
`--dry-run` first if the athlete wants to see what it writes. It prints the env file (which keys are still empty) and
the start commands: the athlete fills in the keys, then runs them (`sudo loginctl enable-linger` needs their
password). `journalctl --user -u pacecraft -f` (Linux) shows it start and build the pages.

## 4. Access

`docs/server.md` → step 4: Tailscale on the server and the phone and `tailscale serve`, or Caddy with their domain
(DNS first; the firewall opens 80 and 443). The token is in the env file: tell the athlete where, not what.

## 5. The agent refresh (if chosen)

`docs/server.md` → step 6. Write `config.json → server.agent_command` with **only read tools** for the MCPs and the
file and Python tools a refresh needs; nothing that sends workouts or edits routines. Then a test run by hand on the
server, the service restarted, and one **Refresh with the agent** from the phone. Read its log with the athlete.

## 6. Git sync (if another copy stays in use)

`config.json → server.git_sync: true`, a deploy key with write access, the service restarted. Tell the athlete the
routine for the other copy: pull before a conversation, push after it. If that copy will run `refresh.py` itself,
set up the cache sync (`docs/server.md` → Where the data lives).

## 7. Check and note

- From the phone: the pages load (the password asked once, on the public route), the Refresh button shows, a Refresh
  runs and the page reloads with the new data; the panel's "Last" line says ✓ (and "git ✓" with git sync). The gear
  opens Settings with their values (show them it: `docs/server.md` → The Settings button; they may want it off:
  `config.json → server.settings: false`).
- Not reachable from outside the private network, or the password required: check from a device that shouldn't get
  in.
- Write in the athlete file what was set up: where it runs, how it's reached (no secrets: say "the token is in
  ~/.config/pacecraft/pacecraft.env on the server"), agent refresh on or off, git sync on or off.

**Changing or removing it:** `serve.py --uninstall` (same `--name`) prints how to stop it and removes the service
file; the env file stays until the athlete deletes it. Undo the access step too (`tailscale serve reset`, or the
Caddy site and the firewall rules).
