"""The icons and the share image of Kwaternik (B7, B8 of stage 9; K1 of stage 12), drawn with Pillow
from the logo of the app (``frontend/src/components/BrandMark.vue``).

    .venv\\Scripts\\python.exe scripts\\brand_images.py      (cwd backend; rerun after a change)

The logo is a K read as a floor plan: a wall, the arc of an opening door and a quarter of a circle
(a "kwatera", a lodging, comes from "quarter").

Writes into ``frontend/public/`` (Vite copies it into the build, served under ``/static/``):
``favicon.svg``, ``favicon.ico``, ``apple-touch-icon.png``, ``icon-512.png``, ``og-image.jpg``,
``site.webmanifest``. The files are committed; the app does not run this. The share image needs
the font of the app (``pnpm install``) and ``rooms/living.webp`` (``room_photos.py``).
"""

import json
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

FRONTEND = Path(__file__).resolve().parent.parent.parent / "frontend"
OUT = FRONTEND / "public"
# Latin only: "ó" is there, "ą" or "ł" are not (they sit in the latin-ext file)
FONT = (
    FRONTEND / "node_modules/@fontsource-variable/familjen-grotesk/files"
    "/familjen-grotesk-latin-wght-normal.woff2"
)
FOREST, LEAF, MINT, CANVAS, MUTED = "#1B4332", "#E8F3EE", "#74B091", "#F7F9F8", "#5C6B64"
NAME = "Kwaternik"
SVG = (
    '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 32 32">'
    f'<rect width="32" height="32" rx="8" fill="{FOREST}"/>'
    f'<path d="M13.5 16a10 10 0 0 1 10 10h-10z" fill="{MINT}"/>'
    f'<path d="M8.5 6h5v5a5 5 0 0 0 5-5h5a10 10 0 0 1-10 10v10h-5z" fill="{LEAF}"/></svg>\n'
)
SUPERSAMPLING = 8  # Pillow draws arcs without smoothing: draw large, then scale down


def mark(size: int, *, rounded: bool = True) -> Image.Image:
    """The logo on a ``size`` square: the shapes of ``SVG`` in its 32-unit grid."""
    full = size * SUPERSAMPLING
    scale = full / 32
    image = Image.new("RGBA", (full, full), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)

    def disc(x: float, y: float, radius: float) -> tuple[float, float, float, float]:
        r = radius * scale
        return x * scale - r, y * scale - r, x * scale + r, y * scale + r

    radius = round(8 * scale) if rounded else 0
    draw.rounded_rectangle((0, 0, full - 1, full - 1), radius=radius, fill=FOREST)
    draw.pieslice(disc(13.5, 6, 10), 0, 90, fill=LEAF)  # the arc of the door
    draw.pieslice(disc(13.5, 6, 5), 0, 90, fill=FOREST)
    draw.pieslice(disc(13.5, 26, 10), 270, 360, fill=MINT)  # the quarter
    draw.rectangle((8.5 * scale, 6 * scale, 13.5 * scale, 26 * scale - 1), fill=LEAF)  # the wall
    return image.resize((size, size), Image.Resampling.LANCZOS)


def text_font(size: int, weight: int) -> ImageFont.FreeTypeFont:
    font = ImageFont.truetype(str(FONT), size)
    font.set_variation_by_axes([weight])
    return font


def share_image() -> Image.Image:
    """1200 x 630 for link previews: a room whose edge is the quarter of the logo, the name and
    what the app does."""
    image = Image.new("RGB", (1200, 630), CANVAS)
    with Image.open(OUT / "rooms" / "living.webp") as room:
        photo = room.convert("RGB").crop((230, 0, 1160, 853)).resize((687, 630))
    mask = Image.new("L", (687 * 2, 630 * 2), 255)
    ImageDraw.Draw(mask).rectangle((0, 0, 1260, 1260), fill=0)
    ImageDraw.Draw(mask).pieslice((0, -1260, 2520, 1260), 90, 180, fill=255)
    image.paste(photo, (513, 0), mask.resize((687, 630), Image.Resampling.LANCZOS))
    draw = ImageDraw.Draw(image)
    image.paste(mark(112), (80, 90), mark(112))
    draw.text((78, 236), NAME, font=text_font(92, 700), fill=FOREST)
    for line, y in (("Rachunki i zakupy", 372), ("we wspólnym mieszkaniu", 422)):
        draw.text((80, y), line, font=text_font(42, 400), fill=MUTED)
    return image


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "favicon.svg").write_text(SVG, encoding="utf-8", newline="\n")
    mark(256).save(OUT / "favicon.ico", sizes=[(16, 16), (32, 32), (48, 48)])
    # iOS rounds the corners itself and shows no transparency
    mark(180, rounded=False).convert("RGB").save(OUT / "apple-touch-icon.png", optimize=True)
    mark(512).save(OUT / "icon-512.png", optimize=True)
    share_image().save(OUT / "og-image.jpg", quality=86, optimize=True)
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
    (OUT / "site.webmanifest").write_text(
        json.dumps(manifest, indent=2) + "\n", encoding="utf-8", newline="\n"
    )
    print(f"Wrote the brand images to {OUT}")


if __name__ == "__main__":
    main()
