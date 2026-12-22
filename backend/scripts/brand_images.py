"""The icons and the share image of FlatFlow (B7, B8 of stage 9), drawn with Pillow from the logo
of the app (``frontend/src/components/BrandMark.vue``) and DejaVu (``apps/core/fonts``).

    .venv\\Scripts\\python.exe scripts\\brand_images.py      (cwd backend; rerun after a change)

Writes into ``frontend/public/`` (Vite copies it into the build, served under ``/static/``):
``favicon.svg``, ``favicon.ico``, ``apple-touch-icon.png``, ``icon-512.png``, ``og-image.png``,
``site.webmanifest``. The files are committed; the app does not run this.
"""

import json
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

BACKEND = Path(__file__).resolve().parent.parent
OUT = BACKEND.parent / "frontend" / "public"
FONTS = BACKEND / "apps" / "core" / "fonts"
FOREST, SAGE, LEAF, CANVAS = "#1B4332", "#2D6A4F", "#E8F3EE", "#F7F9F8"
NAME = "FlatFlow"
SVG = (
    '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 32 32">'
    f'<rect width="32" height="32" rx="8" fill="{FOREST}"/>'
    f'<path d="M8 23V14l8-6 8 6v9h-5v-6h-6v6z" fill="{LEAF}"/>'
    f'<path d="M16 8c3 3 3 7 0 10-3-3-3-7 0-10z" fill="{SAGE}"/></svg>\n'
)


def mark(size: int, *, rounded: bool = True) -> Image.Image:
    """The logo on a ``size`` square: the house of the 32-unit drawing and its leaf."""
    scale = size / 32
    image = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    radius = round(8 * scale) if rounded else 0
    draw.rounded_rectangle((0, 0, size - 1, size - 1), radius=radius, fill=FOREST)
    house = [(8, 23), (8, 14), (16, 8), (24, 14), (24, 23), (19, 23), (19, 17), (13, 17), (13, 23)]
    draw.polygon([(x * scale, y * scale) for x, y in house], fill=LEAF)
    draw.ellipse((13.8 * scale, 8 * scale, 18.2 * scale, 18 * scale), fill=SAGE)
    return image


def share_image() -> Image.Image:
    """1200 x 630 for link previews: the logo, the name and the line of the home page."""
    image = Image.new("RGB", (1200, 630), CANVAS)
    draw = ImageDraw.Draw(image)
    draw.rectangle((0, 0, 1200, 18), fill=FOREST)
    image.paste(mark(160), (100, 150), mark(160))
    bold = ImageFont.truetype(str(FONTS / "DejaVuSans-Bold.ttf"), 96)
    regular = ImageFont.truetype(str(FONTS / "DejaVuSans.ttf"), 40)
    draw.text((300, 160), NAME, font=bold, fill=FOREST)
    draw.text((304, 290), "Rozliczenia mieszkania", font=regular, fill=SAGE)
    draw.text((304, 345), "bez arkusza kalkulacyjnego", font=regular, fill=SAGE)
    small = ImageFont.truetype(str(FONTS / "DejaVuSans.ttf"), 30)
    draw.text((100, 500), "Media · Zakupy · Sprzątanie · Serwis", font=small, fill="#5C6B64")
    return image


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "favicon.svg").write_text(SVG, encoding="utf-8")
    mark(256).save(OUT / "favicon.ico", sizes=[(16, 16), (32, 32), (48, 48)])
    # iOS rounds the corners itself and shows no transparency
    mark(180, rounded=False).convert("RGB").save(OUT / "apple-touch-icon.png", optimize=True)
    mark(512).save(OUT / "icon-512.png", optimize=True)
    share_image().save(OUT / "og-image.png", optimize=True)
    manifest = {
        "name": NAME,
        "short_name": NAME,
        "start_url": "/",
        "display": "standalone",
        "background_color": CANVAS,
        "theme_color": FOREST,
        "icons": [
            {"src": "/static/apple-touch-icon.png", "sizes": "180x180", "type": "image/png"},
            {"src": "/static/icon-512.png", "sizes": "512x512", "type": "image/png"},
        ],
    }
    (OUT / "site.webmanifest").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    print(f"Wrote the brand images to {OUT}")


if __name__ == "__main__":
    main()
