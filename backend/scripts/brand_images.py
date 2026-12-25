"""The icons and the share image of Mieszkownik (B7, B8 of stage 9; stage 13), drawn with Pillow
from the logo of the app (``frontend/src/components/BrandMark.vue``).

    .venv\\Scripts\\python.exe scripts\\brand_images.py      (cwd backend; rerun after a change)

The logo is Mieszko, the king in the name of the app, made of two homes: two houses under one wall,
whose lit windows are his eyes, a crown between the roofs and a moustache cut out of both walls. The
walls, the windows and the crown stand on whole, even numbers of the grid wherever they can, so that
the logo (40 x 32) and the tab icon (32, and 16 = half of it) have sharp edges.

Writes into ``frontend/public/`` (Vite copies it into the build, served under ``/static/``):
``favicon.svg``, ``favicon.ico``, ``apple-touch-icon.png``, ``icon-192.png``, ``icon-512.png``,
``icon-maskable.png``, ``og-image.jpg``, ``og-image-en.jpg``, ``site.webmanifest``. The files are
committed; the app does not run this. The share images need the font of the app
(``pnpm install``). Prints the paths for ``BrandMark.vue`` and
``config/templates/public/base.html``.
"""

import json
import math
from dataclasses import dataclass
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

FRONTEND = Path(__file__).resolve().parent.parent.parent / "frontend"
OUT = FRONTEND / "public"
# Latin only: "ó" is there, "ą" or "ł" are not (they sit in the latin-ext file)
FONT = FRONTEND / "node_modules/@fontsource-variable/figtree/files/figtree-latin-wght-normal.woff2"
AUBERGINE, CORAL, YELLOW, PINK = "#3b0f1c", "#ff5a3c", "#ffd75e", "#ffb8ce"
WHITE, CANVAS = "#ffffff", "#fbf4f3"
NAME = "Mieszkownik"
SUPERSAMPLING = 8  # Pillow draws slanted edges without smoothing: draw large, then scale down
Point = tuple[float, float]
Corner = tuple[float, float, float]  # x, y and how far from it the rounding starts


Cubic = tuple[Point, Point, Point]  # two control points and the end

# The right half of the moustache, from the dip under the nose to the one above the mouth, in units
# of half its width and of its height; the left half is its mirror image
DIP: Point = (0, 0.23)
MOUSTACHE: tuple[Cubic, ...] = (
    ((0.09, 0.05), (0.31, -0.02), (0.48, 0.19)),
    ((0.61, 0.37), (0.81, 0.43), (1, 0.11)),
    ((0.98, 0.66), (0.69, 1), (0.41, 0.98)),
    ((0.21, 0.95), (0.07, 0.83), (0, 0.61)),
)


@dataclass(frozen=True)
class King:
    """Two houses of the ``width``, the first with its corner at ``x``; the second covers the last
    unit of the first, so no light shows through the shared wall. The crown stands behind them."""

    x: float
    width: float
    top: float
    eaves: float
    foot: float
    window: tuple[float, float, float]  # its width, top and height
    crown: tuple[float, float, float, float]  # half its width; the middle point, the outer, between
    moustache: tuple[float, float, float]  # its width, top and height
    soft: float

    @property
    def middle(self) -> float:
        return self.x + self.width

    def walls(self) -> tuple[list[Corner], list[Corner]]:
        x, soft, shared, end = self.x, self.soft, self.middle, self.middle + self.width
        first = [
            (x, self.eaves, soft),
            (x + self.width / 2, self.top, soft),
            (shared, self.eaves, 0),
            (shared + 1, self.eaves, 0),
            (shared + 1, self.foot, 0),
            (x, self.foot, soft),
        ]
        second = [
            (shared, self.eaves, 0),
            (shared + self.width / 2, self.top, soft),
            (end, self.eaves, soft),
            (end, self.foot, soft),
            (shared, self.foot, 0),
        ]
        return first, second

    def crown_corners(self) -> list[Corner]:
        """Down to a point behind the walls: the roofs cut its lower edge."""
        half, top, side, valley = self.crown
        middle, soft, hidden = self.middle, self.soft / 2, self.top + 2
        return [
            (middle - half, side, soft),
            (middle - half / 2, valley, 0),
            (middle, top, soft),
            (middle + half / 2, valley, 0),
            (middle + half, side, soft),
            (middle + half, hidden, 0),
            (middle, self.eaves + 2, 0),
            (middle - half, hidden, 0),
        ]

    def windows(self) -> tuple[float, float]:
        first = self.x + (self.width - self.window[0]) / 2
        return first, first + self.width

    def whiskers(self) -> tuple[Point, list[Cubic]]:
        """The outline of the moustache: its start and the curves around it."""
        width, top, height = self.moustache

        def at(point: Point, side: int) -> Point:
            return self.middle + side * point[0] * width / 2, top + point[1] * height

        curves = [(at(a, 1), at(b, 1), at(end, 1)) for a, b, end in MOUSTACHE]
        starts = [DIP, *(end for _, _, end in MOUSTACHE[:-1])]
        for (a, b, _), start in reversed(list(zip(MOUSTACHE, starts, strict=True))):
            curves.append((at(b, -1), at(a, -1), at(start, -1)))
        return at(DIP, 1), curves


LOGO = King(
    x=2,
    width=18,
    top=7,
    eaves=15,
    foot=32,
    window=(4, 13, 6),
    crown=(8, 0, 2, 6),
    moustache=(33, 20.2, 9.6),
    soft=1.2,
)
ICON = King(  # on 32 x 32
    x=4,
    width=12,
    top=8,
    eaves=14,
    foot=28,
    window=(4, 13, 5),
    crown=(6, 2.5, 4, 7),
    moustache=(22, 19.4, 7),
    soft=0.8,
)


def _curves(corners: list[Corner]) -> list[tuple[Point, Point, Point]]:
    """Of each corner: where its rounding starts, the corner, where the rounding ends."""
    out: list[tuple[Point, Point, Point]] = []
    for i, (x, y, soft) in enumerate(corners):
        ends: list[Point] = []
        for px, py, _ in (corners[i - 1], corners[(i + 1) % len(corners)]):
            part = soft / math.hypot(px - x, py - y)
            ends.append((x + (px - x) * part, y + (py - y) * part))
        out.append((ends[0], (x, y), ends[1]))
    return out


def _n(value: float) -> str:
    return f"{value:.2f}".rstrip("0").rstrip(".")


def corner_path(corners: list[Corner]) -> str:
    parts: list[str] = []
    for start, corner, end in _curves(corners):
        parts.append(f"{'L' if parts else 'M'}{_n(start[0])} {_n(start[1])}")
        if start != end:
            parts.append("Q" + " ".join(_n(v) for v in (*corner, *end)))
    return "".join(parts) + "z"


def whiskers_path(mark: King) -> str:
    (x, y), curves = mark.whiskers()
    lines = ("C" + " ".join(_n(v) for point in curve for v in point) for curve in curves)
    return f"M{_n(x)} {_n(y)}{''.join(lines)}z"


def windows_path(mark: King) -> str:
    width, top, height = mark.window
    r, straight = _n(width / 2), _n(height - width / 2)
    return "".join(
        f"M{_n(x)} {_n(top + height)}v-{straight}a{r} {r} 0 0 1 {_n(width)} 0v{straight}z"
        for x in mark.windows()
    )


def paths(mark: King, first: str, background: str) -> str:
    """The ``first`` house has a colour of its own, the moustache that of the ``background``."""
    one, two = mark.walls()
    shapes = [
        (corner_path(mark.crown_corners()), YELLOW),
        (corner_path(one), first),
        (corner_path(two), CORAL),
        (windows_path(mark), YELLOW),
        (whiskers_path(mark), background),
    ]
    return "".join(f'<path d="{path}" fill="{colour}"/>' for path, colour in shapes)


SVG = (
    '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 32 32">'
    f'<rect width="32" height="32" rx="8" fill="{AUBERGINE}"/>'
    f"{paths(ICON, WHITE, AUBERGINE)}</svg>\n"
)


def draw_king(
    draw: ImageDraw.ImageDraw,
    mark: King,
    corner: Point,
    scale: float,
    first: str,
    background: str,
) -> None:
    """``paths()`` in pixels, with the grid's corner at ``corner``."""
    x, y = corner
    steps = [step / 16 for step in range(17)]  # the curves of the SVG in 16 pieces

    def fill(outline: list[Point], colour: str) -> None:
        points = [(x + px * scale, y + py * scale) for px, py in outline]
        # Pillow draws the last pixel too: one less keeps the edges on the grid
        end, foot = max(px for px, _ in points) - 1, max(py for _, py in points) - 1
        draw.polygon([(min(px, end), min(py, foot)) for px, py in points], fill=colour)

    one, two = mark.walls()
    for corners, colour in ((mark.crown_corners(), YELLOW), (one, first), (two, CORAL)):
        outline: list[Point] = []
        for (ax, ay), (bx, by), (cx, cy) in _curves(corners):
            for t in steps:
                a, b, c = (1 - t) ** 2, 2 * t * (1 - t), t * t
                outline.append((a * ax + b * bx + c * cx, a * ay + b * by + c * cy))
        fill(outline, colour)
    width, top, height = mark.window
    for left in mark.windows():
        arch = [math.pi * (1 + step / 32) for step in range(33)]
        middle, r = left + width / 2, width / 2
        outline = [(middle + r * math.cos(a), top + r + r * math.sin(a)) for a in arch]
        fill([*outline, (left + width, top + height), (left, top + height)], YELLOW)
    (px, py), curves = mark.whiskers()
    outline = []
    for (ax, ay), (bx, by), (cx, cy) in curves:
        for t in steps:
            p, a, b, c = (1 - t) ** 3, 3 * t * (1 - t) ** 2, 3 * t * t * (1 - t), t**3
            outline.append((p * px + a * ax + b * bx + c * cx, p * py + a * ay + b * by + c * cy))
        px, py = cx, cy
    fill(outline, background)


def icon(size: int, *, rounded: bool = True, part: float = 1) -> Image.Image:
    """The logo on an aubergine square: ``SVG`` in pixels. ``part``: how large the logo is in it."""
    full = size * SUPERSAMPLING
    scale = full / 32
    image = Image.new("RGBA", (full, full), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    radius = round(8 * scale) if rounded else 0
    draw.rounded_rectangle((0, 0, full - 1, full - 1), radius=radius, fill=AUBERGINE)
    margin = full * (1 - part) / 2
    draw_king(draw, ICON, (margin, margin), scale * part, WHITE, AUBERGINE)
    return image.resize((size, size), Image.Resampling.BOX)


def text_font(size: int, weight: int) -> ImageFont.FreeTypeFont:
    font = ImageFont.truetype(str(FONT), size)
    font.set_variation_by_axes([weight])
    return font


def share_image(lines: tuple[str, ...]) -> Image.Image:
    """1200 x 630 for link previews: the name, what the app is for, and the king standing on
    the lower edge."""
    big = Image.new("RGB", (2400, 1260), PINK)
    draw = ImageDraw.Draw(big)
    draw_king(draw, LOGO, (1430, 1260 - 32 * 22.5), 22.5, AUBERGINE, PINK)
    image = big.resize((1200, 630), Image.Resampling.LANCZOS)
    draw = ImageDraw.Draw(image)
    draw.text((72, 78), NAME, font=text_font(52, 800), fill=AUBERGINE)
    for number, line in enumerate(lines):
        draw.text((71, 318 + number * 74), line, font=text_font(62, 800), fill=AUBERGINE)
    return image


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "favicon.svg").write_text(SVG, encoding="utf-8", newline="\n")
    # Each size drawn on its own: a large one scaled down would blur the smallest
    largest, *smaller = (icon(size) for size in (48, 32, 16))
    sizes = [(48, 48), (32, 32), (16, 16)]
    largest.save(OUT / "favicon.ico", sizes=sizes, append_images=smaller)
    # iOS rounds the corners itself and shows no transparency
    icon(180, rounded=False).convert("RGB").save(OUT / "apple-touch-icon.png", optimize=True)
    for size in (192, 512):
        icon(size).save(OUT / f"icon-{size}.png", optimize=True)
    # Android cuts its own shape out of this one: only the circle of 80% in the middle is safe
    maskable = icon(512, rounded=False, part=0.75).convert("RGB")
    maskable.save(OUT / "icon-maskable.png", optimize=True)
    for name, *lines in (
        ("og-image", "Wszystko, co", "dotyczy mieszkania,", "w jednym miejscu"),
        ("og-image-en", "Everything", "about your home", "in one place"),
    ):
        share_image(tuple(lines)).save(OUT / f"{name}.jpg", quality=86, optimize=True)
    manifest = {
        "name": NAME,
        "short_name": NAME,
        # The app itself, not the home page for guests; somebody logged in goes on from there. The
        # id stays the same, or the browser would take it for another app (F7 of stage 15)
        "id": "/",
        "start_url": "/login",
        "scope": "/",
        "display": "standalone",
        "background_color": CANVAS,
        "theme_color": AUBERGINE,
        "icons": [
            {"src": "/static/icon-192.png", "sizes": "192x192", "type": "image/png"},
            {"src": "/static/icon-512.png", "sizes": "512x512", "type": "image/png"},
            {
                "src": "/static/icon-maskable.png",
                "sizes": "512x512",
                "type": "image/png",
                "purpose": "maskable",
            },
        ],
    }
    (OUT / "site.webmanifest").write_text(
        json.dumps(manifest, indent=2) + "\n", encoding="utf-8", newline="\n"
    )
    print(paths(LOGO, "var(--color-mark)", "var(--color-surface)"))
    print(f"Wrote the brand images to {OUT}")


if __name__ == "__main__":
    main()
