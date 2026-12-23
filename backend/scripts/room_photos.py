"""The photos of rooms in the app and on the public pages (K2, K3 of stage 12): every section of
the app is a room of the flat (shopping: the kitchen, cleaning: the bathroom, waste: the yard...).

    .venv\\Scripts\\python.exe scripts\\room_photos.py [name...]    (cwd backend; all without names)

Downloads each photo of ``PHOTOS`` from Pixabay (``PIXABAY_API_KEY`` in the environment, never in
the repository), crops it and writes ``frontend/public/rooms/<name>.webp``. The files are
committed; the app does not run this. Pixabay forbids permanent links to its files and the CSP
(``img-src 'self'``) blocks them, so the site serves its own copies.

The Pixabay Content License asks for no attribution; the authors are here for the record. To swap
a photo, put another id (the number at the end of the photo's address) in the table.
"""

import io
import json
import os
import sys
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlencode, urlsplit
from urllib.request import Request, urlopen

from PIL import Image

OUT = Path(__file__).resolve().parent.parent.parent / "frontend" / "public" / "rooms"
API = "https://pixabay.com/api/"
QUALITY = 78


@dataclass(frozen=True)
class Photo:
    pixabay_id: int
    author: str
    size: tuple[int, int]
    # The point of the photo the crop is centred on, as far as it fits (fractions)
    focus: tuple[float, float] = (0.5, 0.5)
    # The part of the photo to keep, 1.0 = the widest crop of that shape
    zoom: float = 1.0


HEADER = (960, 420)
COVER = (1280, 600)

PHOTOS: dict[str, Photo] = {
    # The sections of the app (PageHeader) and the features on the home page
    "lamp": Photo(2596975, "StockSnap", HEADER, (0.7, 0.4)),
    "kitchen": Photo(8714865, "23555986", HEADER, (0.5, 0.6)),
    "bathroom": Photo(6900982, "23555986", HEADER, (0.6, 0.62)),
    "laundry": Photo(6900968, "23555986", HEADER, (0.0, 0.62), 0.72),
    "desk": Photo(5517744, "ricardorv30", HEADER, (0.5, 0.5)),
    "hall": Photo(9563986, "23555986", HEADER, (0.3, 0.6), 0.75),
    "armchair": Photo(9265347, "23555986", HEADER, (0.7, 0.6)),
    "yard": Photo(2270582, "bluebudgie", HEADER, (0.5, 0.5)),
    # The covers of an apartment (CoverArt, Apartment.Theme)
    "cover-modern": Photo(9053405, "23555986", COVER, (0.5, 0.66)),
    "cover-green": Photo(2650994, "Hencyx", COVER, (0.5, 0.62)),
    "cover-loft": Photo(406901, "Life-Of-Pix", COVER, (0.5, 0.6)),
    # The pages without a session, the home page, empty lists
    "welcome": Photo(9265347, "23555986", (1280, 853)),
    "living": Photo(8714871, "23555986", (1280, 853)),
    "terrace": Photo(8385188, "23555986", (1280, 620), (0.5, 0.42)),
    "empty": Photo(2576906, "StockSnap", (480, 320), (0.5, 0.72), 0.8),
}


def get(url: str) -> bytes:
    """Only https and only Pixabay: the address of a photo comes from the answer of the API."""
    parts = urlsplit(url)
    host = parts.hostname or ""
    if parts.scheme != "https" or not (host == "pixabay.com" or host.endswith(".pixabay.com")):
        # without the rest of the address: a query may hold the key
        raise ValueError(f"Not a Pixabay address: {parts.scheme}://{host}")
    request = Request(url, headers={"User-Agent": "Mozilla/5.0"})  # noqa: S310  # nosec B310
    with urlopen(request, timeout=30) as response:  # noqa: S310  # nosec B310
        body: bytes = response.read()
    return body


def download(pixabay_id: int, key: str) -> Image.Image:
    query = urlencode({"key": key, "id": pixabay_id})
    hit = json.loads(get(f"{API}?{query}"))["hits"][0]
    return Image.open(io.BytesIO(get(hit["largeImageURL"]))).convert("RGB")


def crop(image: Image.Image, photo: Photo) -> Image.Image:
    """The largest crop in the shape of ``photo.size`` (times ``zoom``) around its focus."""
    ratio = photo.size[0] / photo.size[1]
    width = min(image.width, image.height * ratio) * photo.zoom
    height = width / ratio
    left = min(max(image.width * photo.focus[0] - width / 2, 0), image.width - width)
    top = min(max(image.height * photo.focus[1] - height / 2, 0), image.height - height)
    box = (left, top, left + width, top + height)
    return image.resize(photo.size, Image.Resampling.LANCZOS, box=box)


def main() -> None:
    key = os.environ.get("PIXABAY_API_KEY")
    if not key:
        sys.exit("Set PIXABAY_API_KEY (.claude/agents-and-plugins.md) in this terminal first.")
    OUT.mkdir(parents=True, exist_ok=True)
    originals: dict[int, Image.Image] = {}
    for name in sys.argv[1:] or PHOTOS:
        photo = PHOTOS[name]
        if photo.pixabay_id not in originals:
            originals[photo.pixabay_id] = download(photo.pixabay_id, key)
        target = OUT / f"{name}.webp"
        crop(originals[photo.pixabay_id], photo).save(target, "WEBP", quality=QUALITY, method=6)
        print(f"{name}: {target.stat().st_size // 1024} kB")


if __name__ == "__main__":
    main()
