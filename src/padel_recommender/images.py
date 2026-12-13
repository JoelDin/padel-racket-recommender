"""Download racket photos and render them inside the terminal.

Images are drawn with Unicode half blocks (``▀``/``▄``): every character cell
shows two vertically stacked pixels, using true colour when the terminal
supports it (Rich falls back to 256 colours otherwise). Product photos have
white backgrounds, which are made transparent so they look good on dark and
light terminals alike.
"""

from __future__ import annotations

import io
from functools import lru_cache

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageOps
from rich.style import Style
from rich.text import Text

from padel_recommender.http import FetchError, HttpClient, cache_dir

_client: HttpClient | None = None


def _http() -> HttpClient:
    global _client
    if _client is None:
        _client = HttpClient(min_interval=0.2, timeout=10, retries=0, cache=cache_dir() / "images")
    return _client


def fetch_image(url: str) -> Image.Image | None:
    """Download (or read from cache) an image. Returns ``None`` on any failure."""
    if not url:
        return None
    try:
        data = _http().get_bytes(url)
        img = Image.open(io.BytesIO(data))
        img.load()
        return img
    except (FetchError, OSError, ValueError):
        return None


def _flatten(img: Image.Image) -> Image.Image:
    """RGBA/P/L -> RGB on a white background."""
    img = img.convert("RGBA")
    background = Image.new("RGBA", img.size, (255, 255, 255, 255))
    return Image.alpha_composite(background, img).convert("RGB")


def trim(img: Image.Image, threshold: int = 18) -> Image.Image:
    """Crop the uniform (white) margins around the product, keeping a small margin."""
    rgb = _flatten(img)
    bg = Image.new("RGB", rgb.size, rgb.getpixel((0, 0)))
    diff = ImageChops.difference(rgb, bg).convert("L").point(lambda p: 255 if p > threshold else 0)
    box = diff.getbbox()
    if not box:
        return rgb
    cropped = rgb.crop(box)
    # Keep a margin of backdrop so the background flood fill can go around the product.
    margin = max(2, round(0.04 * max(cropped.size)))
    return ImageOps.expand(cropped, border=margin, fill=rgb.getpixel((0, 0)))


def background_mask(
    img: Image.Image, size: tuple[int, int], oversample: int = 4
) -> list[list[bool]]:
    """Which cells of ``img`` resized to ``size`` belong to the photo's backdrop.

    The backdrop is found with a flood fill from the corners, so white parts
    *inside* the racket (a white frame or face) are kept. It works on an
    oversampled copy where edges are thickened, so the faint outline of a white
    racket on a white background still stops the fill.
    """
    w, h = size
    work = img.resize((w * oversample, h * oversample), Image.Resampling.LANCZOS)
    ref = Image.new("RGB", work.size, work.getpixel((0, 0)))
    edges = ImageChops.difference(work, ref).convert("L").point(lambda p: 255 if p > 8 else 0)
    edges = edges.filter(ImageFilter.MaxFilter(3))
    for corner in (
        (0, 0),
        (work.width - 1, 0),
        (0, work.height - 1),
        (work.width - 1, work.height - 1),
    ):
        if edges.getpixel(corner) == 0:
            ImageDraw.floodfill(edges, corner, 128)
    backdrop = edges.point(lambda p: 255 if p == 128 else 0)
    small = backdrop.resize(size, Image.Resampling.BOX)
    return [[small.getpixel((x, y)) > 127 for x in range(w)] for y in range(h)]


def render_image(img: Image.Image, max_width: int = 28, max_height: int = 22) -> Text:
    """Render a PIL image as a Rich ``Text`` made of half-block characters.

    ``max_width``/``max_height`` are in terminal cells (each cell = 1x2 pixels).
    """
    img = trim(img)
    w, h = img.size
    scale = min(max_width / w, (max_height * 2) / h)
    new_w = max(1, round(w * scale))
    new_h = max(2, round(h * scale))
    new_h += new_h % 2  # need an even number of pixel rows
    bg = background_mask(img, (new_w, new_h))
    small = img.resize((new_w, new_h), Image.Resampling.LANCZOS)
    px = small.load()

    text = Text(no_wrap=True, overflow="crop")
    for y in range(0, new_h, 2):
        for x in range(new_w):
            top = px[x, y]
            bottom = px[x, y + 1]
            top_bg, bottom_bg = bg[y][x], bg[y + 1][x]
            if top_bg and bottom_bg:
                text.append(" ")
            elif bottom_bg:
                text.append("▀", Style(color=f"rgb{top}"))
            elif top_bg:
                text.append("▄", Style(color=f"rgb{bottom}"))
            else:
                text.append("▀", Style(color=f"rgb{top}", bgcolor=f"rgb{bottom}"))
        if y + 2 < new_h:
            text.append("\n")
    return text


@lru_cache(maxsize=32)
def racket_picture(url: str, max_width: int = 28, max_height: int = 22) -> Text | None:
    img = fetch_image(url)
    if img is None:
        return None
    return render_image(img, max_width=max_width, max_height=max_height)
