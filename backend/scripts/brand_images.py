"""The icons and the share image of Mieszkownik (B7, B8 of stage 9; stage 13), drawn with Pillow
from the logo of the app (``frontend/src/components/BrandMark.vue``).

    .venv\\Scripts\\python.exe scripts\\brand_images.py      (cwd backend; rerun after a change)

The logo is two houses side by side with the lights on: neighbours, or two homes in one app.

Writes into ``frontend/public/`` (Vite copies it into the build, served under ``/static/``):
``favicon.svg``, ``favicon.ico``, ``apple-touch-icon.png``, ``icon-512.png``, ``og-image.jpg``,
``site.webmanifest``. The files are committed; the app does not run this. The share image needs
the font of the app (``pnpm install``).
"""

import json
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

FRONTEND = Path(__file__).resolve().parent.parent.parent / "frontend"
OUT = FRONTEND / "public"
# Latin only: "ó" is there, "ą" or "ł" are not (they sit in the latin-ext file)
FONT = FRONTEND / "node_modules/@fontsource-variable/figtree/files/figtree-latin-wght-normal.woff2"
AUBERGINE, CORAL, YELLOW, PINK = "#3b0f1c", "#ff5a3c", "#ffd75e", "#ffb8ce"
WHITE, CANVAS = "#ffffff", "#fbf4f3"
NAME = "Mieszkownik"
# In a 40 x 39 grid, as in BrandMark.vue
HOUSE = ((0, 12), (9.5, 0), (19, 12), (19, 39), (0, 39))
WINDOW = ((5, 23), (14, 23), (14, 32), (5, 32))
NEXT = 21  # the second house, that much to the right
SVG = (
    '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 32 32">'
    f'<rect width="32" height="32" rx="8" fill="{AUBERGINE}"/>'
    '<g transform="translate(5 5.3) scale(.55)">'
    f'<path d="M0 12 9.5 0 19 12v27H0z" fill="{WHITE}"/>'
    f'<path d="M21 12 30.5 0 40 12v27H21z" fill="{CORAL}"/>'
    f'<path d="M5 23h9v9H5zM26 23h9v9h-9z" fill="{YELLOW}"/></g></svg>\n'
)
SUPERSAMPLING = 8  # Pillow draws slanted edges without smoothing: draw large, then scale down


def houses(draw: ImageDraw.ImageDraw, x: float, y: float, scale: float, first: str) -> None:
    """The logo with its corner at ``x``, ``y``; the ``first`` house has the colour of the text."""
    for shift, colour in ((0, first), (NEXT, CORAL)):
        for shape, fill in ((HOUSE, colour), (WINDOW, YELLOW)):
            draw.polygon([(x + (a + shift) * scale, y + b * scale) for a, b in shape], fill=fill)


def icon(size: int, *, rounded: bool = True) -> Image.Image:
    """The logo on an aubergine square: ``SVG`` in pixels."""
    full = size * SUPERSAMPLING
    scale = full / 32
    image = Image.new("RGBA", (full, full), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    radius = round(8 * scale) if rounded else 0
    draw.rounded_rectangle((0, 0, full - 1, full - 1), radius=radius, fill=AUBERGINE)
    houses(draw, 5 * scale, 5.3 * scale, 0.55 * scale, WHITE)
    return image.resize((size, size), Image.Resampling.LANCZOS)


def text_font(size: int, weight: int) -> ImageFont.FreeTypeFont:
    font = ImageFont.truetype(str(FONT), size)
    font.set_variation_by_axes([weight])
    return font


def share_image() -> Image.Image:
    """1200 x 630 for link previews: the name, what the app is for, and the two houses standing on
    the lower edge."""
    big = Image.new("RGB", (2400, 1260), PINK)
    draw = ImageDraw.Draw(big)
    houses(draw, 1490, 1260 - 39 * 20.5, 20.5, AUBERGINE)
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
    icon(256).save(OUT / "favicon.ico", sizes=[(16, 16), (32, 32), (48, 48)])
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
    print(f"Wrote the brand images to {OUT}")


if __name__ == "__main__":
    main()
