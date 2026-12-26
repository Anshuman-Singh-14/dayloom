from pathlib import Path

from PIL import Image

from dayloom import icon

PAGE = Path(__file__).parents[1] / "frontend/src/Lily.tsx"


def test_the_file_has_every_size(tmp_path):
    """Without 256, Windows shows a tiny icon in the middle of a large tile."""
    icon.save_icon(tmp_path / "dayloom.ico")

    sizes = Image.open(tmp_path / "dayloom.ico").info["sizes"]
    assert {(16, 16), (24, 24), (32, 32), (48, 48), (256, 256)} <= sizes


def test_only_large_icons_have_the_ring():
    top_of_ring = (128, 24)
    red, green, _, _ = icon.draw_icon().getpixel(top_of_ring)
    assert red > 200 and green < 120  # pink

    red, _, _, _ = icon.draw_icon(small=True).getpixel((60, 24))
    assert red < 60  # only the dark background


def test_the_flower_has_both_sides():
    red = icon.draw_icon().getchannel("R")
    left, right = red.crop((0, 0, 128, 256)), red.crop((128, 0, 256, 256))
    bright = [sum(half.histogram()[128:]) for half in (left, right)]

    assert abs(bright[0] - bright[1]) < 0.03 * bright[0]


def test_the_page_draws_the_same_flower():
    page = PAGE.read_text(encoding="utf-8")

    assert all(path in page for path in (*icon.MIDDLE, *icon.RIGHT))
