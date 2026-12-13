from PIL import Image, ImageDraw

from padel_recommender.images import render_image, trim


def _racket_like() -> Image.Image:
    img = Image.new("RGB", (200, 300), "white")
    draw = ImageDraw.Draw(img)
    draw.ellipse((50, 20, 150, 180), fill=(200, 30, 30))
    draw.rectangle((90, 180, 110, 280), fill=(20, 20, 20))
    return img


def test_trim_removes_white_margins():
    trimmed = trim(_racket_like())
    assert trimmed.size[0] <= 102 and trimmed.size[1] <= 262


def test_render_respects_size_and_uses_half_blocks():
    text = render_image(_racket_like(), max_width=20, max_height=10)
    lines = text.plain.split("\n")
    assert len(lines) <= 10
    assert all(len(line) <= 20 for line in lines)
    assert "▀" in text.plain or "▄" in text.plain


def test_render_transparent_png():
    img = Image.new("RGBA", (10, 10), (0, 0, 0, 0))
    img.putpixel((5, 5), (0, 0, 255, 255))
    text = render_image(img, max_width=10, max_height=10)
    assert text.plain.strip()
