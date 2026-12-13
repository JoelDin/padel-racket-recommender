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
    assert trimmed.size[0] <= 106 and trimmed.size[1] <= 266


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


def test_white_parts_inside_the_racket_are_kept():
    img = Image.new("RGB", (60, 60), "white")
    draw = ImageDraw.Draw(img)
    draw.ellipse((5, 5, 55, 55), fill=(30, 30, 30))
    draw.ellipse((22, 22, 38, 38), fill="white")  # white area enclosed by the dark ring
    text = render_image(img, max_width=30, max_height=15)
    middle = text.plain.split("\n")[len(text.plain.split("\n")) // 2]
    centre = middle[len(middle) // 2]
    assert centre != " "  # drawn as white, not as transparent background
