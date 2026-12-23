from pathlib import Path

from dayloom import title_bar

CSS = Path(__file__).parent.parent / "frontend" / "src" / "index.css"


def test_colors_match_the_page():
    css = CSS.read_text(encoding="utf-8")

    for name, part in {"page": "caption", "text": "text", "line": "border"}.items():
        light, dark = title_bar.LIGHT[part], title_bar.DARK[part]
        assert f"--{name}: light-dark({light}, {dark});" in css


def test_windows_colors_are_backwards():
    assert title_bar.to_colorref("#112233") == 0x332211
