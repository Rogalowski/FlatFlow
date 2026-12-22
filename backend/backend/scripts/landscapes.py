"""``python scripts/landscapes.py`` (cwd ``backend``): the landscape illustrations of the app and
of the public pages (L1 of stage 11) as SVG files in ``frontend/public/illustrations/``.

Layered hills, mountains over a lake, a forest band and a dawn scene, drawn from fixed seeds in
the FlatFlow palette (Biophilic Modern and its lighter tints), so a new run gives the same files.
Plain SVG attributes only (no ``style``): the pages' Content-Security-Policy allows no inline
styles. Run it again after changing a scene; the files are committed.
"""

import math
import random
from collections.abc import Callable
from pathlib import Path

OUT = Path(__file__).resolve().parents[2] / "frontend" / "public" / "illustrations"
W = 1600  # every scene is 1600 wide; the pages crop it (preserveAspectRatio slice)

FOREST = "#1B4332"
SAGE = "#2D6A4F"
LEAF = "#E8F3EE"
CANVAS = "#F7F9F8"
GRAY = "#5C6B64"
AMBER = "#D97706"
# Lighter tints of Sage for the far layers, from the horizon to the front
TINTS = ["#DCEBE3", "#C6E0D2", "#A9CFBA", "#86BB9F", "#5C9C7D", SAGE, FOREST]


def drawing(seed: int) -> random.Random:
    """The shapes of one scene, the same on every run."""
    return random.Random(seed)  # noqa: S311 - drawing, not security


def n(value: float) -> str:
    return f"{value:.1f}".rstrip("0").rstrip(".")


def ridge(rng: random.Random, base: float, amp: float, waves: int, step: int = 16) -> list[float]:
    """Heights of a soft ridge at every ``step`` px: a few sines with random phases."""
    parts = [(rng.uniform(0, math.tau), rng.uniform(0.6, 1.6) * (i + 1)) for i in range(waves)]
    heights = []
    for x in range(0, W + step, step):
        y = base
        for i, (phase, freq) in enumerate(parts):
            y += amp / (i + 1) * math.sin(x / W * math.tau * freq + phase)
        heights.append(y)
    return heights


def area(heights: list[float], bottom: float, color: str, step: int = 16, extra: str = "") -> str:
    points = " ".join(f"{n(i * step)},{n(y)}" for i, y in enumerate(heights))
    return f'<path d="M{points} L{W},{n(bottom)} L0,{n(bottom)}Z" fill="{color}"{extra}/>'


def height_at(heights: list[float], x: float, step: int = 16) -> float:
    i = min(int(x // step), len(heights) - 2)
    t = (x - i * step) / step
    return heights[i] * (1 - t) + heights[i + 1] * t


def pine(x: float, y: float, h: float, color: str) -> str:
    """A fir of two overlapping tiers standing on (x, y)."""
    w = h * 0.36
    return (
        f'<path d="M{n(x)},{n(y - h)} L{n(x + w)},{n(y - h * 0.32)} L{n(x - w)},{n(y - h * 0.32)}Z'
        f" M{n(x)},{n(y - h * 0.74)} L{n(x + w * 1.25)},{n(y)} L{n(x - w * 1.25)},{n(y)}Z"
        f'" fill="{color}"/>'
    )


def round_tree(x: float, y: float, r: float, color: str) -> str:
    return (
        f'<rect x="{n(x - r * 0.12)}" y="{n(y - r * 0.9)}" width="{n(r * 0.24)}" '
        f'height="{n(r * 0.9)}" fill="{GRAY}"/>'
        f'<circle cx="{n(x)}" cy="{n(y - r * 1.25)}" r="{n(r)}" fill="{color}"/>'
    )


def house(x: float, y: float, s: float) -> str:
    """A small house (white walls, a Forest roof, a lit window)."""
    return (
        f'<rect x="{n(x)}" y="{n(y - s)}" width="{n(s * 1.3)}" height="{n(s)}" fill="#FFFFFF"/>'
        f'<path d="M{n(x - s * 0.15)},{n(y - s)} L{n(x + s * 0.65)},{n(y - s * 1.6)} '
        f'L{n(x + s * 1.45)},{n(y - s)}Z" fill="{FOREST}"/>'
        f'<rect x="{n(x + s * 0.25)}" y="{n(y - s * 0.7)}" width="{n(s * 0.3)}" '
        f'height="{n(s * 0.3)}" fill="#F6D49A"/>'
    )


def sky(name: str, top: str, bottom: str, height: int, hold: float = 0) -> str:
    """A vertical gradient; ``hold`` keeps the top colour down to that fraction of the height."""
    return (
        f'<defs><linearGradient id="{name}" x1="0" y1="0" x2="0" y2="1">'
        f'<stop offset="{n(hold)}" stop-color="{top}"/><stop offset="1" stop-color="{bottom}"/>'
        f'</linearGradient></defs><rect width="{W}" height="{height}" fill="url(#{name})"/>'
    )


def clouds(rng: random.Random, count: int, top: float, bottom: float) -> str:
    out = []
    for _ in range(count):
        x, y, s = rng.uniform(80, W - 80), rng.uniform(top, bottom), rng.uniform(0.7, 1.4)
        out.append(
            f'<g fill="#FFFFFF" opacity="0.75"><ellipse cx="{n(x)}" cy="{n(y)}" '
            f'rx="{n(70 * s)}" ry="{n(16 * s)}"/><ellipse cx="{n(x - 25 * s)}" '
            f'cy="{n(y - 10 * s)}" rx="{n(32 * s)}" ry="{n(18 * s)}"/><ellipse '
            f'cx="{n(x + 20 * s)}" cy="{n(y - 14 * s)}" rx="{n(26 * s)}" ry="{n(16 * s)}"/></g>'
        )
    return "".join(out)


def birds(rng: random.Random, count: int, x0: float, y0: float) -> str:
    out = []
    for _ in range(count):
        x, y, s = x0 + rng.uniform(-90, 90), y0 + rng.uniform(-40, 40), rng.uniform(6, 11)
        out.append(
            f"M{n(x - s)},{n(y)} Q{n(x - s / 2)},{n(y - s * 0.6)} {n(x)},{n(y)} "
            f"Q{n(x + s / 2)},{n(y - s * 0.6)} {n(x + s)},{n(y)}"
        )
    return (
        f'<path d="{" ".join(out)}" fill="none" stroke="{GRAY}" stroke-width="2" '
        f'stroke-linecap="round" opacity="0.7"/>'
    )


def trees_on(
    rng: random.Random, heights: list[float], count: int, size: float, color: str, pines: float
) -> str:
    out = []
    for _ in range(count):
        x = rng.uniform(20, W - 20)
        y = height_at(heights, x) + 4
        h = size * rng.uniform(0.75, 1.3)
        out.append(pine(x, y, h, color) if rng.random() < pines else round_tree(x, y, h / 3, color))
    return "".join(out)


def svg(height: int, body: str) -> str:
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {height}" '
        f'preserveAspectRatio="xMidYMid slice">{body}</svg>\n'
    )


def hills() -> str:
    """Rolling hills under a morning sun, with woods and a few houses."""
    rng, h = drawing(11), 640
    body = [sky("s", LEAF, CANVAS, h)]
    body.append('<circle cx="1230" cy="170" r="78" fill="#F6D49A" opacity="0.85"/>')
    body.append(clouds(rng, 4, 90, 230))
    body.append(birds(rng, 4, 420, 150))
    layers = [(330, 26), (380, 30), (430, 34), (490, 36), (560, 30), (610, 20)]
    for i, (base, amp) in enumerate(layers):
        heights = ridge(rng, base, amp, 3)
        body.append(area(heights, h, TINTS[i + 1]))
        if i == 3:
            for x in (310, 352, 1010):
                body.append(house(x, height_at(heights, x) + 6, 26))
        if i >= 2:
            tree = TINTS[min(i + 3, 6)]
            body.append(trees_on(rng, heights, 8 + i * 4, 26 + i * 9, tree, 0.55))
    return svg(h, "".join(body))


def mountains() -> str:
    """Mountains with snow over a calm lake and a forest shore."""
    rng, h = drawing(23), 640
    body = [sky("s", "#DDEDE5", CANVAS, h), clouds(rng, 3, 80, 200)]
    for i, (base, amp, color) in enumerate(((330, 120, TINTS[1]), (380, 95, TINTS[3]))):
        step = 40
        xs = list(range(0, W + step, step))
        ys = [
            base
            - abs(amp * math.sin(x / W * math.tau * (1.3 + i) + rng.uniform(0, 0.6)))
            - rng.uniform(0, 30)
            for x in xs
        ]
        points = " ".join(f"{x},{n(y)}" for x, y in zip(xs, ys, strict=True))
        body.append(f'<path d="M{points} L{W},470 L0,470Z" fill="{color}"/>')
        for k in range(1, len(xs) - 1):
            x, y = xs[k], ys[k]
            peak = y < ys[k - 1] and y < ys[k + 1] and y < base - amp * 0.6
            if peak:  # snow only on the real peaks
                body.append(
                    f'<path d="M{x},{n(y)} L{n(x + 26)},{n(y + 30)} L{n(x + 8)},{n(y + 24)} '
                    f'L{n(x - 6)},{n(y + 34)} L{n(x - 24)},{n(y + 28)}Z" fill="#FFFFFF" '
                    f'opacity="0.9"/>'
                )
    body.append(f'<rect y="470" width="{W}" height="{h - 470}" fill="#D6EBE1"/>')
    for i in range(7):  # glints on the lake
        glint = rng.uniform(100, 1300)
        body.append(
            f'<rect x="{n(glint)}" y="{490 + i * 18}" width="{n(rng.uniform(120, 300))}" '
            f'height="3" rx="1.5" fill="#FFFFFF" opacity="0.7"/>'
        )
    shore = ridge(rng, 478, 6, 2)
    body.append(area(shore, 490, TINTS[4]))
    for x in range(10, W, 26):
        size = rng.uniform(34, 70)
        body.append(pine(x + rng.uniform(-8, 8), 484, size, TINTS[5] if x % 3 else FOREST))
    front = ridge(rng, 600, 14, 2)
    body.append(area(front, h, FOREST))
    body.append(trees_on(rng, front, 14, 60, "#163828", 0.8))
    return svg(h, "".join(body))


def forest() -> str:
    """A band of firs for the side bar and the page footers (transparent above)."""
    rng, h = drawing(37), 300
    body = []
    for i, (color, base, size) in enumerate(((TINTS[3], 200, 70), (TINTS[5], 240, 90))):
        heights = ridge(rng, base, 10, 2)
        body.append(area(heights, h, color, extra=' opacity="0.9"' if i == 0 else ""))
        for x in range(0, W + 20, 22 + i * 8):
            jitter = rng.uniform(-6, 6)
            y = height_at(heights, min(max(x + jitter, 0), W - 1)) + 6
            body.append(pine(x + jitter, y, size * rng.uniform(0.7, 1.25), color))
    body.append(area(ridge(rng, 280, 6, 2), h, FOREST))
    return svg(h, "".join(body))


def dawn() -> str:
    """Warm sky over the hills: the closing band of the home page, under a section of the same
    colour as its top half (Amber tint) and over the Forest footer, which its last ridge meets."""
    rng, h = drawing(41), 500
    body = [sky("s", "#FDF3E4", LEAF, h, hold=0.5)]
    body.append(f'<circle cx="800" cy="330" r="120" fill="{AMBER}" opacity="0.18"/>')
    body.append('<circle cx="800" cy="330" r="78" fill="#F6D49A" opacity="0.9"/>')
    for i, (base, amp) in enumerate(((330, 24), (380, 28), (430, 26), (470, 16))):
        heights = ridge(rng, base, amp, 3)
        body.append(area(heights, h, TINTS[i + 2]))
        if i >= 2:
            body.append(trees_on(rng, heights, 10 + i * 5, 24 + i * 8, TINTS[min(i + 4, 6)], 0.6))
    body.append(area(ridge(rng, 486, 4, 2), h, FOREST))
    return svg(h, "".join(body))


SCENES: dict[str, Callable[[], str]] = {
    "hills": hills,
    "mountains": mountains,
    "forest": forest,
    "dawn": dawn,
}


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    for name, scene in SCENES.items():
        path = OUT / f"{name}.svg"
        path.write_text(scene(), encoding="utf-8", newline="\n")
        print(f"{path.name}: {path.stat().st_size // 1024} KB")


if __name__ == "__main__":
    main()
