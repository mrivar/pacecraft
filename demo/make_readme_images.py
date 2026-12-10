"""The README's pictures, from the demo: docs/img/overview-dark.png and docs/img/tour.gif.

    python3 demo/make_demo.py && SPORTS_ROOT=demo python3 build/refresh.py   # the demo's pages first
    python3 demo/make_readme_images.py                                       # then the pictures

tour.gif goes through the pages in the header's order (template.NAV_GROUPS: Overview, Plan, … History), then the guide
(the "?"), each the top of the page in light mode, held about two seconds with a short crossfade to the next.
overview-dark.png is the overview's top in dark mode. Needs Google Chrome (headless) and Pillow, like
skills/sports-refresh/scripts/shot.sh; a developer tool, not part of a build.
"""
import os
import subprocess
import sys
import tempfile
from pathlib import Path

from PIL import Image

HERE = Path(__file__).resolve().parent
ENGINE = HERE.parent
IMG = ENGINE / "docs" / "img"
os.environ["SPORTS_ROOT"] = str(HERE)
sys.path.insert(0, str(ENGINE / "build"))
sys.dont_write_bytecode = True
from template import NAV_GROUPS  # noqa: E402  (the header as the demo's config builds it)

VIEW = (1440, 900)  # each tour frame: the top of the page in a common laptop window (wide enough for the side index)…
FRAME = (960, 600)  # …scaled to this
HOLD_MS, FADE_MS, FADES = 2000, 120, 1


def shot(page: str, size: tuple[int, int], dark: bool, out: Path) -> Image.Image:
    dark_flags = ["--force-dark-mode", "--blink-settings=preferredColorScheme=0"] if dark else []
    subprocess.run(["timeout", "90", "google-chrome", "--headless=new", "--disable-gpu", "--hide-scrollbars", *dark_flags,
                    f"--window-size={size[0]},{size[1]}", "--virtual-time-budget=4000", f"--screenshot={out}",
                    (HERE / page).as_uri()], check=True, capture_output=True)
    return Image.open(out).convert("RGB")


def main():
    missing = [p for p in ["index.html", "guide.html"] if not (HERE / p).exists()]
    if missing:
        sys.exit(f"build the demo first (no {', '.join(missing)}): python3 demo/make_demo.py && SPORTS_ROOT=demo python3 build/refresh.py")
    pages = [p for _, group in NAV_GROUPS for p, _ in group] + ["guide.html"]
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        shot("index.html", (1200, 1125), True, tmp / "overview.png").quantize(colors=256, method=Image.Quantize.MEDIANCUT).save(
            IMG / "overview-dark.png", optimize=True)
        stills = [shot(p, VIEW, False, tmp / f"{i}.png").resize(FRAME, Image.Resampling.LANCZOS) for i, p in enumerate(pages)]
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
