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

from PIL import Image, ImageChops, ImageOps
from rich.style import Style
from rich.text import Text

from padel_recommender.http import FetchError, HttpClient, cache_dir

_client: HttpClient | None = None


def _http() -> HttpClient:
    global _client
    if _client is None:
        _client = HttpClient(min_interval=0.2, timeout=15, retries=1, cache=cache_dir() / "images")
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
    """Crop the uniform (white) margins around the product."""
    rgb = _flatten(img)
    bg = Image.new("RGB", rgb.size, rgb.getpixel((0, 0)))
    diff = ImageChops.difference(rgb, bg).convert("L").point(lambda p: 255 if p > threshold else 0)
    box = diff.getbbox()
    if not box:
        return rgb
    # Keep a thin margin of backdrop so the background flood fill can reach it.
    return ImageOps.expand(rgb.crop(box), border=2, fill=rgb.getpixel((0, 0)))


def _close(a: tuple[int, int, int], b: tuple[int, int, int], tolerance: int) -> bool:
    return max(abs(a[0] - b[0]), abs(a[1] - b[1]), abs(a[2] - b[2])) <= tolerance


def background_mask(img: Image.Image, tolerance: int = 24) -> list[list[bool]]:
    """Pixels connected to the border that share the border colour (flood fill).

    Only the photo's backdrop becomes transparent: white parts *inside* the
    racket (e.g. a white frame) are kept.
    """
    w, h = img.size
    px = img.load()
    mask = [[False] * w for _ in range(h)]
    corners = [px[0, 0], px[w - 1, 0], px[0, h - 1], px[w - 1, h - 1]]
    ref = max(corners, key=corners.count)
    stack = [(x, y) for x in range(w) for y in (0, h - 1)]
    stack += [(x, y) for y in range(h) for x in (0, w - 1)]
    while stack:
        x, y = stack.pop()
        if mask[y][x] or not _close(px[x, y], ref, tolerance):
            continue
        mask[y][x] = True
        if x > 0:
            stack.append((x - 1, y))
        if x < w - 1:
            stack.append((x + 1, y))
        if y > 0:
            stack.append((x, y - 1))
        if y < h - 1:
            stack.append((x, y + 1))
    return mask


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
    img = img.resize((new_w, new_h), Image.Resampling.LANCZOS)
    px = img.load()
    bg = background_mask(img)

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
