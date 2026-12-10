"""The README's pictures, from the demo: docs/img/overview-dark.png and docs/img/tour.gif.

    python3 demo/make_demo.py && SPORTS_ROOT=demo python3 build/refresh.py   # the demo's pages first
    python3 demo/make_readme_images.py                                       # then the pictures

tour.gif goes through the pages in the header's order (template.NAV_GROUPS: Overview, Plan, … History), then the guide
(the "?"), each the top of the page in light mode in a drawn browser window, held about two seconds with a short crossfade to the next.
overview-dark.png is the overview's top in dark mode, in the same window drawn dark. Needs Google Chrome (headless) and Pillow, like
skills/sports-refresh/scripts/shot.sh; a developer tool, not part of a build.
"""
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

HERE = Path(__file__).resolve().parent
ENGINE = HERE.parent
IMG = ENGINE / "docs" / "img"
os.environ["SPORTS_ROOT"] = str(HERE)
sys.path.insert(0, str(ENGINE / "build"))
sys.dont_write_bytecode = True
from template import NAV_GROUPS  # noqa: E402  (the header as the demo's config builds it)

# The README column on GitHub is about 880 px wide: pictures are made for it. A 1280 px window is the narrowest common
# desktop and still shows the side index (it appears from 1280), so the text shrinks as little as a desktop look allows.
VIEW = (1280, 800)  # each tour frame: the top of the page in this window…
FRAME_W = 880  # …drawn inside a browser window, and the whole picture scaled to this width
OVERVIEW_VIEW, OVERVIEW_SCALE, OVERVIEW_W = (1280, 960), 2, 1760  # overview-dark.png: the same window, taller (the calendar),
# shot at 2x and kept at twice the column's width, so it stays sharp on high-density screens
HOLD_MS, FADE_MS, FADES = 2000, 120, 1


def shot(page: str, size: tuple[int, int], dark: bool, out: Path, scale: int = 1) -> Image.Image:
    dark_flags = ["--force-dark-mode", "--blink-settings=preferredColorScheme=0"] if dark else []
    subprocess.run(["timeout", "90", "google-chrome", "--headless=new", "--disable-gpu", "--hide-scrollbars", *dark_flags, f"--force-device-scale-factor={scale}",
                    f"--window-size={size[0]},{size[1]}", "--virtual-time-budget=4000", f"--screenshot={out}",
                    (HERE / page).as_uri()], check=True, capture_output=True)
    return Image.open(out).convert("RGB")


def font(size: int, bold: bool = False) -> ImageFont.ImageFont:
    for name in (["NotoSans-Bold.ttf", "DejaVuSans-Bold.ttf"] if bold else ["NotoSans-Regular.ttf", "DejaVuSans.ttf"]):
        for d in ["/usr/share/fonts/truetype/noto", "/usr/share/fonts/truetype/dejavu", "/Library/Fonts", "C:/Windows/Fonts"]:
            if Path(d, name).exists():
                return ImageFont.truetype(str(Path(d, name)), size)
    return ImageFont.load_default(size)


THEMES = {  # browser window colours: backdrop, shadow, tab strip, tab and toolbar, address bar, text, faint text
    False: dict(back="#e4e2df", shadow="#9a958e", strip="#dcd9d5", tab="#f6f5f3", field="#e9e7e4", ink="#1c1b1a", ink2="#3d3c3a",
                faint="#a3a19c", dots="#bdb9b4", shade=70),
    True: dict(back="#2b2a28", shadow="#000000", strip="#121211", tab="#262624", field="#33322f", ink="#f2f1ee", ink2="#d6d4cf",
               faint="#6f6d68", dots="#4a4845", shade=140),
}


def in_window(page: str, shot_: Image.Image, width: int, dark: bool = False, scale: int = 1) -> Image.Image:
    """The screenshot inside a plain browser window (tab, address bar) on a backdrop, so it reads as a desktop, scaled to width.
    scale: the screenshot's pixels per CSS pixel (2 for a --force-device-scale-factor=2 shot), so the window matches it."""
    t = THEMES[dark]
    title = re.search(r"<title>(.*?)</title>", (HERE / page).read_text(encoding="utf-8"), re.S)
    title = title.group(1).strip() if title else page

    def k(*v):  # CSS pixels → the screenshot's pixels
        return tuple(round(x * scale) for x in v) if len(v) > 1 else round(v[0] * scale)

    w, h = shot_.size
    pad, tabs_h, bar_h, r = k(32), k(46), k(50), k(14)
    win_h = tabs_h + bar_h + h
    out = Image.new("RGB", (w + 2 * pad, win_h + 2 * pad), t["back"])
    shadow = Image.new("L", out.size, 0)
    ImageDraw.Draw(shadow).rounded_rectangle((pad, pad + k(8), pad + w, pad + win_h + k(8)), r, fill=t["shade"])
    out.paste(Image.new("RGB", out.size, t["shadow"]), mask=shadow.filter(ImageFilter.GaussianBlur(k(14))))
    mask = Image.new("L", (w, win_h), 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, w - 1, win_h - 1), r, fill=255)
    win = Image.new("RGB", (w, win_h), t["strip"])
    d = ImageDraw.Draw(win)
    for i in range(3):  # window buttons in grey: small colour dots go muddy in a GIF palette
        d.ellipse((k(20 + i * 22), tabs_h / 2 - k(7), k(34 + i * 22), tabs_h / 2 + k(7)), fill=t["dots"])
    tab = (k(100), k(8), k(360), tabs_h)
    d.rounded_rectangle(tab, k(10), fill=t["tab"])
    d.rectangle((tab[0], tabs_h - k(10), tab[2], tabs_h), fill=t["tab"])
    d.text((tab[0] + k(16), (tab[1] + tabs_h) / 2), title, font=font(k(15)), fill=t["ink"], anchor="lm")
    d.text((tab[2] - k(18), (tab[1] + tabs_h) / 2), "×", font=font(k(16)), fill=t["faint"], anchor="mm")
    d.rectangle((0, tabs_h, w, tabs_h + bar_h), fill=t["tab"])
    cy, lw = tabs_h + bar_h / 2, k(2)
    for x, sgn, c in [(k(26), -1, t["ink2"]), (k(60), 1, t["faint"])]:  # back, forward
        d.line((x - k(8), cy, x + k(8), cy), fill=c, width=lw)
        d.line((x + k(8) * sgn, cy, x + k(2) * sgn, cy - k(6)), fill=c, width=lw)
        d.line((x + k(8) * sgn, cy, x + k(2) * sgn, cy + k(6)), fill=c, width=lw)
    d.arc((k(86), cy - k(8), k(102), cy + k(8)), 300, 240, fill=t["ink2"], width=lw)  # reload
    d.polygon([(k(99), cy - k(11)), (k(103), cy - k(4)), (k(95), cy - k(4))], fill=t["ink2"])
    d.rounded_rectangle((k(130), tabs_h + k(9), w - k(24), tabs_h + bar_h - k(9)), k(16), fill=t["field"])
    d.text((k(150), tabs_h + bar_h / 2), f"pacecraft/{page}", font=font(k(15)), fill=t["ink2"], anchor="lm")
    win.paste(shot_, (0, tabs_h + bar_h))
    out.paste(win, (pad, pad), mask)
    return out.resize((width, round(out.height * width / out.width)), Image.Resampling.LANCZOS)


def main():
    missing = [p for p in ["index.html", "guide.html"] if not (HERE / p).exists()]
    if missing:
        sys.exit(f"build the demo first (no {', '.join(missing)}): python3 demo/make_demo.py && SPORTS_ROOT=demo python3 build/refresh.py")
    pages = [p for _, group in NAV_GROUPS for p, _ in group] + ["guide.html"]
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        # full colour: a 256-colour palette greys out the calendar's small marks (✓, the coloured session bars)
        in_window("index.html", shot("index.html", OVERVIEW_VIEW, True, tmp / "overview.png", OVERVIEW_SCALE), OVERVIEW_W,
                  dark=True, scale=OVERVIEW_SCALE).save(
            IMG / "overview-dark.png", optimize=True)
        stills = [in_window(p, shot(p, VIEW, False, tmp / f"{i}.png"), FRAME_W) for i, p in enumerate(pages)]
    frames, durations = [], []
    for i, still in enumerate(stills):
        frames.append(still)
        durations.append(HOLD_MS + (200 if i == 0 else 0))
        nxt = stills[(i + 1) % len(stills)]  # the last fades back to the first: the GIF loops
        for k in range(1, FADES + 1):
            frames.append(Image.blend(still, nxt, k / (FADES + 1)))
            durations.append(FADE_MS)
    pal = [f.quantize(colors=128, method=Image.Quantize.MEDIANCUT) for f in frames]  # pages are mostly flat colour: 128 is enough
    pal[0].save(IMG / "tour.gif", save_all=True, append_images=pal[1:], duration=durations, loop=0, optimize=True)
    size = (IMG / "tour.gif").stat().st_size / 1e6
    print(f"tour.gif: {len(pages)} pages ({', '.join(p.removesuffix('.html') for p in pages)}), {len(frames)} frames, "
          f"{size:.1f} MB; overview-dark.png")


if __name__ == "__main__":
    main()
