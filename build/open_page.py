"""Open a page in the web browser: never in whatever app happens to own .html files (often a text editor).

    python3 open_page.py guide.html          # a page of the project folder (or any path)
    python3 open_page.py guide.html --dry    # only print the command it would run

xdg-open / open / start pick the app registered for the *file type*, and on a developer's machine that is often an
editor. The web browser is the handler of https links, so this asks the system for that one:
1. $BROWSER, if set (the usual Unix override);
2. Linux: the https handler (xdg-mime / xdg-settings) through gtk-launch; else a browser found on the PATH;
3. macOS: the https handler from Launch Services (open -b); else plain open;
4. Windows and anything else: Python's webbrowser module.
Prints what it opened; exit code 1 if nothing could (then give the athlete the path).
"""

import os
import plistlib
import shutil
import subprocess
import sys
import webbrowser
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from guide import ROOT  # noqa: E402  (no config.json needed)

BROWSERS = ["google-chrome", "google-chrome-stable", "chromium", "chromium-browser", "firefox", "brave-browser",
            "microsoft-edge", "vivaldi", "opera", "x-www-browser", "sensible-browser"]


def out(cmd):
    try:
        return subprocess.run(cmd, capture_output=True, text=True, timeout=5).stdout.strip()
    except (OSError, subprocess.TimeoutExpired):
        return ""


def linux_commands(url):
    desktop = out(["xdg-mime", "query", "default", "x-scheme-handler/https"]) or out(["xdg-settings", "get", "default-web-browser"])
    if desktop.endswith(".desktop") and shutil.which("gtk-launch"):
        yield ["gtk-launch", desktop[:-len(".desktop")], url]
    for b in BROWSERS:
        if shutil.which(b):
            yield [b, url]


def mac_commands(url):
    plist = Path.home() / "Library/Preferences/com.apple.LaunchServices/com.apple.launchservices.secure.plist"
    try:
        handlers = plistlib.loads(plist.read_bytes()).get("LSHandlers", [])
        bundle = next((h.get("LSHandlerRoleAll") for h in handlers if h.get("LSHandlerURLScheme") == "https"), None)
    except (OSError, plistlib.InvalidFileException, ValueError):
        bundle = None
    if bundle:
        yield ["open", "-b", bundle, url]
    yield ["open", url]


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    dry = "--dry" in sys.argv
    if not args:
        sys.exit(__doc__)
    path = Path(args[0])
    path = (path if path.is_absolute() or path.exists() else ROOT / path).resolve()
    if not path.exists():
        sys.exit(f"{path} doesn't exist")
    url = path.as_uri()
    if os.environ.get("BROWSER"):
        cmds = [[b, url] for b in os.environ["BROWSER"].split(os.pathsep) if b]
    elif sys.platform.startswith("linux"):
        cmds = list(linux_commands(url))
    elif sys.platform == "darwin":
        cmds = list(mac_commands(url))
    else:
        cmds = []
    for cmd in cmds:
        if dry:
            print("would run:", " ".join(cmd))
            return
        try:
            # detached: the browser keeps running after this script (and the agent's shell) ends
            subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
            print(f"opened {path} in the browser ({cmd[0] if cmd[0] != 'gtk-launch' else cmd[1]})")
            return
        except OSError:
            continue
    if dry:
        print("would run: webbrowser.open", url)
        return
    if webbrowser.open(url):
        print(f"opened {path}")
        return
    sys.exit(f"couldn't open a browser: open {path} yourself")


if __name__ == "__main__":
    main()
