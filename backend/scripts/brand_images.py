"""The icons and the share image of Mieszkownik (B7, B8 of stage 9; stage 13), drawn with Pillow
from the logo of the app (``frontend/src/components/BrandMark.vue``).

    .venv\\Scripts\\python.exe scripts\\brand_images.py      (cwd backend; rerun after a change)

The logo is two houses under one wall with the light in the doors: neighbours, or two homes in one
app; their roofs make the M of the name. Every wall and door stands on a whole, even number of the
grid, so that the logo (40 x 32) and the tab icon (32, and 16 = half of it) have sharp edges.

Writes into ``frontend/public/`` (Vite copies it into the build, served under ``/static/``):
``favicon.svg``, ``favicon.ico``, ``apple-touch-icon.png``, ``icon-512.png``, ``og-image.jpg``,
``site.webmanifest``. The files are committed; the app does not run this. The share image needs
the font of the app (``pnpm install``). Prints the paths for ``BrandMark.vue`` and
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


@dataclass(frozen=True)
class Houses:
    """Two houses of the ``width``, the first with its corner at ``x``; the second covers the last
    unit of the first, so no light shows through the shared wall."""

    x: float
    top: float
    eaves: float
    foot: float
    width: float
    door: float  # its width
    door_top: float
    soft: float

    def walls(self) -> tuple[list[Corner], list[Corner]]:
        x, soft = self.x, self.soft
        shared, end = x + self.width, x + 2 * self.width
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

    def doors(self) -> tuple[float, float]:
        first = self.x + (self.width - self.door) / 2
        return first, first + self.width


LOGO = Houses(x=0, top=0, eaves=14, foot=32, width=20, door=8, door_top=18, soft=1.4)
ICON = Houses(x=4, top=6, eaves=14, foot=26, width=12, door=4, door_top=17, soft=0.9)  # on 32 x 32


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


def wall_path(corners: list[Corner]) -> str:
    parts: list[str] = []
    for start, corner, end in _curves(corners):
        parts.append(f"{'L' if parts else 'M'}{_n(start[0])} {_n(start[1])}")
        if start != end:
            parts.append("Q" + " ".join(_n(v) for v in (*corner, *end)))
    return "".join(parts) + "z"


def door_path(mark: Houses) -> str:
    r = _n(mark.door / 2)
    straight = _n(mark.foot - mark.door_top - mark.door / 2)
    return "".join(
        f"M{_n(x)} {_n(mark.foot)}v-{straight}a{r} {r} 0 0 1 {_n(mark.door)} 0v{straight}z"
        for x in mark.doors()
    )


def paths(mark: Houses, first: str) -> str:
    one, two = mark.walls()
    return (
        f'<path d="{wall_path(one)}" fill="{first}"/><path d="{wall_path(two)}" fill="{CORAL}"/>'
        f'<path d="{door_path(mark)}" fill="{YELLOW}"/>'
    )


SVG = (
    '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 32 32">'
    f'<rect width="32" height="32" rx="8" fill="{AUBERGINE}"/>{paths(ICON, WHITE)}</svg>\n'
)


def draw_houses(
    draw: ImageDraw.ImageDraw, mark: Houses, x: float, y: float, scale: float, first: str
) -> None:
    """The houses with the grid's corner at ``x``, ``y``; the ``first`` one has the colour of the
    text."""

    def at(px: float, py: float) -> Point:
        return x + px * scale, y + py * scale

    for corners, colour in zip(mark.walls(), (first, CORAL), strict=True):
        outline: list[Point] = []
        for (ax, ay), (bx, by), (cx, cy) in _curves(corners):
            for step in range(9):  # the quadratic curve of the SVG in 8 pieces
                t = step / 8
                a, b, c = (1 - t) ** 2, 2 * t * (1 - t), t * t
                outline.append(at(a * ax + b * bx + c * cx, a * ay + b * by + c * cy))
        # Pillow draws the last pixel too: one less keeps the edges on the grid
        end, foot = max(px for px, _ in outline) - 1, max(py for _, py in outline) - 1
        draw.polygon([(min(px, end), min(py, foot)) for px, py in outline], fill=colour)
    for left in mark.doors():
        right, middle = left + mark.door, mark.door_top + mark.door / 2
        (x0, y0), (x1, y1) = at(left, mark.door_top), at(right, mark.door_top + mark.door)
        draw.ellipse((x0, y0, x1 - 1, y1 - 1), fill=YELLOW)
        (x0, y0), (x1, y1) = at(left, middle), at(right, mark.foot)
        draw.rectangle((x0, y0, x1 - 1, y1 - 1), fill=YELLOW)


def icon(size: int, *, rounded: bool = True) -> Image.Image:
    """The logo on an aubergine square: ``SVG`` in pixels."""
    full = size * SUPERSAMPLING
    scale = full / 32
    image = Image.new("RGBA", (full, full), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    radius = round(8 * scale) if rounded else 0
    draw.rounded_rectangle((0, 0, full - 1, full - 1), radius=radius, fill=AUBERGINE)
    draw_houses(draw, ICON, 0, 0, scale, WHITE)
    return image.resize((size, size), Image.Resampling.BOX)


def text_font(size: int, weight: int) -> ImageFont.FreeTypeFont:
    font = ImageFont.truetype(str(FONT), size)
    font.set_variation_by_axes([weight])
    return font


def share_image() -> Image.Image:
    """1200 x 630 for link previews: the name, what the app is for, and the two houses standing on
    the lower edge."""
    big = Image.new("RGB", (2400, 1260), PINK)
    draw = ImageDraw.Draw(big)
    draw_houses(draw, LOGO, 1430, 1260 - 32 * 22.5, 22.5, AUBERGINE)
    image = big.resize((1200, 630), Image.Resampling.LANCZOS)
    draw = ImageDraw.Draw(image)
    draw.text((72, 78), NAME, font=text_font(52, 800), fill=AUBERGINE)
    lines = ("Wszystko, co", "dotyczy mieszkania,", "w jednym miejscu")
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
    icon(512).save(OUT / "icon-512.png", optimize=True)
    share_image().save(OUT / "og-image.jpg", quality=86, optimize=True)
    manifest = {
        "name": NAME,
        "short_name": NAME,
        "start_url": "/",
        "display": "standalone",
        "background_color": CANVAS,
        "theme_color": AUBERGINE,
        "icons": [
            {"src": "/static/apple-touch-icon.png", "sizes": "180x180", "type": "image/png"},
            {"src": "/static/icon-512.png", "sizes": "512x512", "type": "image/png"},
        ],
    }
    (OUT / "site.webmanifest").write_text(
        json.dumps(manifest, indent=2) + "\n", encoding="utf-8", newline="\n"
    )
    print(paths(LOGO, "currentColor"))
    print(f"Wrote the brand images to {OUT}")


if __name__ == "__main__":
    main()
